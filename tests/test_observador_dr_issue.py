"""Issues do Observador do DR: corre o JavaScript real
(scripts/issue_observador_dr.js) em Node, com um GitHub falso."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
JS = RAIZ / "scripts" / "issue_observador_dr.js"

HARNESS = r"""
const m = require(process.argv[1]);
const cenario = JSON.parse(process.argv[2]);
const chamadas = [];
const issues = cenario.issues || [];
// Como a API real: nunca mais de `per_page` (30 por omissão, 100 no máximo).
const pagina = (a, lista) => {
  const n = Math.min(a.per_page || 30, 100), p = a.page || 1;
  return { data: lista.slice((p - 1) * n, p * n) };
};
const github = { paginate: async (metodo, a) => {
  const tudo = [];
  for (let page = 1; ; page++) {
    const { data } = await metodo({ ...a, page });
    if (!data.length) return tudo;
    tudo.push(...data);
  }
}, rest: { issues: {
  getLabel: async () => { if (!cenario.label) throw new Error('404'); },
  createLabel: async a => chamadas.push(['createLabel', a.name]),
  listForRepo: async a => pagina(a, issues.filter(i => (a.state === 'all' || i.state === a.state) &&
    i.labels.includes(a.labels) && !(a.since && i.updated_at && i.updated_at < a.since))),
  listComments: async a => pagina(a, issues.find(i => i.number === a.issue_number).comentarios || []),
  create: async a => chamadas.push(['create', a.title, a.body, a.labels, a.assignees]),
  createComment: async a => chamadas.push(['comment', a.issue_number, a.body]),
  update: async a => chamadas.push(['update', a.issue_number, a.state]),
}}};
const fs = { existsSync: () => cenario.dados !== null,
             readFileSync: () => JSON.stringify(cenario.dados) };
m.executar({ github, context: { repo: { owner: 'o', repo: 'r' } }, fs, hoje: '2026-12-09',
             correu: cenario.correu !== false })
 .then(r => console.log(JSON.stringify({ r, chamadas })))
 .catch(e => { console.error(e); process.exit(1); });
"""


def correr(cenario: dict) -> dict:
    if shutil.which("node") is None:
        pytest.skip("node não disponível")
    res = subprocess.run(["node", "-e", HARNESS, str(JS), json.dumps(cenario)],
                         capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.strip().splitlines()[-1])


def corr(titulo, tipo, paginas, i="1"):
    return {"id": i, "titulo": titulo, "serie": "I", "data": "2026-12-09", "sumario": "Sumário.",
            "emissor": "Trabalho", "link": "https://diariodarepublica.pt/x", "regras": ["r"],
            "regras_detalhe": [{"id": "r", "titulo": "Portaria do IAS de 2027", "tipo": tipo,
                                "paginas": paginas, "nota": "Correr projetar_ias.py"}]}


def dados(correspondencias=(), estado="OK", falhas=0):
    return {"correspondencias": list(correspondencias), "estado": estado, "falhas_consecutivas": falhas,
            "ultima_falha": {"datas": ["2026-12-08"], "motivos": ["2026-12-08: HTTP 503"]} if falhas else None,
            "limiar_issue": 3, "datas_lidas": ["2026-12-09"], "datas_falhadas": []}


def criadas(saida):
    return [c for c in saida["chamadas"] if c[0] == "create"]


def test_correspondencias_criam_uma_issue_atribuida_com_mencao_e_pendentes_primeiro():
    s = correr({"label": True, "dados": dados([
        corr("Decreto-Lei n.º 9/2026", "tema", ["p/familia.html"], "2"),
        corr("Portaria n.º 600/2026/1", "pendente", ["ias-2027.html"], "1")])})
    (c,) = criadas(s)
    _, titulo, corpo, labels, assignees = c
    assert titulo == "📜 DR — 2 actos a verificar (2026-12-09)"
    assert corpo.startswith("@nunovinhas-creator")
    assert assignees == ["nunovinhas-creator"] and labels == ["dr-observador", "verificar"]
    assert corpo.index("🎯") < corpo.index("Portaria n.º 600/2026/1") < corpo.index("🔎") \
        < corpo.index("Decreto-Lei n.º 9/2026")
    assert "`ias-2027.html`" in corpo and "Correr projetar_ias.py" in corpo


def test_segunda_corrida_no_mesmo_dia_comenta_em_vez_de_duplicar():
    s = correr({"label": True, "dados": dados([corr("Portaria n.º 1/2026", "pendente", ["ias-2027.html"])]),
                "issues": [{"number": 7, "title": "📜 DR — 1 acto a verificar (2026-12-09)", "state": "closed",
                            "labels": ["dr-observador"]}]})
    assert criadas(s) == []
    assert [c[:2] for c in s["chamadas"] if c[0] == "comment"] == [["comment", 7]]
    assert ["update", 7, "open"] in s["chamadas"]    # fechada de manhã: volta a abrir


def test_sem_correspondencias_nao_cria_nada():
    s = correr({"label": True, "dados": dados()})
    assert criadas(s) == [] and not [c for c in s["chamadas"] if c[0] == "comment"]


def test_tres_corridas_sem_leitura_abrem_fonte_bloqueada_e_recuperacao_fecha():
    s = correr({"label": True, "dados": dados(estado="BLOQUEADO", falhas=3)})
    (c,) = criadas(s)
    assert c[1] == "⚠️ Observador do DR sem leitura" and c[3] == ["fonte-bloqueada", "dr-observador"]
    assert "HTTP 503" in c[2] and c[4] == ["nunovinhas-creator"]
    # Duas falhas: ainda não abre.
    assert criadas(correr({"label": True, "dados": dados(estado="BLOQUEADO", falhas=2)})) == []
    # Volta a ler: comenta e fecha a aberta.
    s = correr({"label": True, "dados": dados(),
                "issues": [{"number": 5, "title": "⚠️ Observador do DR sem leitura", "state": "open",
                            "labels": ["fonte-bloqueada", "dr-observador"]}]})
    assert ["update", 5, "closed"] in s["chamadas"]


def test_script_que_nao_correu_abre_issue_e_fecha_quando_volta():
    s = correr({"label": True, "dados": None, "correu": False})
    (c,) = criadas(s)
    assert c[1] == "⚠️ Observador do DR não correu" and c[2].startswith("@nunovinhas-creator")
    # Mesmo com outcome success, sem ficheiro de saída também conta como não correu.
    assert criadas(correr({"label": True, "dados": None}))[0][1] == "⚠️ Observador do DR não correu"
    s = correr({"label": True, "dados": dados(),
                "issues": [{"number": 9, "title": "⚠️ Observador do DR não correu", "state": "open",
                            "labels": ["dr-observador", "verificar"]}]})
    assert ["update", 9, "closed"] in s["chamadas"]


def test_label_criada_quando_falta():
    s = correr({"label": False, "dados": dados()})
    assert ["createLabel", "dr-observador"] in s["chamadas"]


# ─── Sem duplicados quando uma corrida é repetida ─────────────────────────

def issue_dr(numero, dia, corpo="", comentarios=(), **extra):
    return {"number": numero, "title": f"📜 DR — 1 acto a verificar ({dia})", "state": "closed",
            "labels": ["dr-observador"], "body": corpo, "updated_at": f"{dia}T12:00:00Z",
            "comentarios": [{"body": c} for c in comentarios], **extra}


def publicacoes(saida):
    return [c for c in saida["chamadas"] if c[0] in ("create", "comment")]


ACTO = corr("Portaria n.º 600/2026/1", "pendente", ["ias-2027.html"], "1206654089")


def test_acto_novo_e_publicado_com_marcador():
    s = correr({"label": True, "dados": dados([ACTO]), "issues": [issue_dr(3, "2026-12-08", "<!-- dr-id:77 -->")]})
    (c,) = publicacoes(s)
    assert c[0] == "create" and c[2].count("<!-- dr-id:1206654089 -->") == 1


def test_acto_ja_publicado_nao_se_repete():
    # O corpo é o que o próprio script escreveu na corrida anterior.
    corpo = criadas(correr({"label": True, "dados": dados([ACTO])}))[0][2]
    s = correr({"label": True, "dados": dados([ACTO]), "issues": [issue_dr(3, "2026-12-08", corpo)]})
    assert publicacoes(s) == [] and s["r"]["jaPublicados"] == 1


def test_acto_publicado_so_num_comentario_nao_se_repete():
    comentarios = ["visto"] * 130 + ["🔁 <!-- dr-id:1206654089 -->"]      # fora da 1.ª página
    s = correr({"label": True, "dados": dados([ACTO]),
                "issues": [issue_dr(3, "2026-12-08", "outro", comentarios)]})
    assert publicacoes(s) == []


def test_procura_em_todas_as_paginas_de_issues():
    muitas = [issue_dr(1000 + i, "2026-12-08", state="open") for i in range(130)]
    s = correr({"label": True, "dados": dados([ACTO]),
                "issues": muitas + [issue_dr(3, "2026-11-20", "<!-- dr-id:1206654089 -->")]})
    assert publicacoes(s) == []


def test_so_o_que_falta_e_publicado_e_contado():
    novo = corr("Decreto-Lei n.º 9/2026", "tema", ["p/familia.html"], "2")
    s = correr({"label": True, "dados": dados([ACTO, novo]),
                "issues": [issue_dr(3, "2026-12-08", "<!-- dr-id:1206654089 -->")]})
    (c,) = publicacoes(s)
    assert c[1] == "📜 DR — 1 acto a verificar (2026-12-09)"
    assert "Decreto-Lei n.º 9/2026" in c[2] and "Portaria n.º 600/2026/1" not in c[2]


def test_issues_com_mais_de_45_dias_nao_contam():
    antiga = issue_dr(3, "2026-10-20", "<!-- dr-id:1206654089 -->")
    recente = issue_dr(4, "2026-10-26", "<!-- dr-id:1206654089 -->")
    assert len(publicacoes(correr({"label": True, "dados": dados([ACTO]), "issues": [antiga]}))) == 1
    assert publicacoes(correr({"label": True, "dados": dados([ACTO]), "issues": [antiga, recente]})) == []
