"""Issues «REVER» do pipeline diário (datas antigas nas páginas) em janeiro.

A 1 de janeiro todas as datas do ano que acabou passam a antigas no mesmo
dia. Sem estas guardas o pipeline abria uma Issue por página (mais de 50 em
2027) e, como `listForRepo` só devolve 30, repetia as outras todos os dias.

- `agrupar_alertas` (scripts/verificar_datas.py): acima de um limite, uma só
  Issue com a lista;
- o JavaScript real do passo, corrido em Node com um `github` falso (mesmo
  padrão de tests/test_canario_urls_workflow.py), nunca repete uma Issue
  aberta e fecha as que já não têm alerta.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
from sincronizar_clusters import encontrar_paginas  # noqa: E402
from verificar_datas import (  # noqa: E402
    MAX_ISSUES_POR_PAGINA,
    PAGINA_DA_LISTA,
    TIPOS_COM_ISSUE_PROPRIA,
    agrupar_alertas,
    detectar_alertas,
    e_auto_gerado,
)

WF = yaml.safe_load((RAIZ / ".github" / "workflows" / "pipeline-diario.yml").read_text(encoding="utf-8"))
SCRIPT = next(
    p for p in WF["jobs"]["pipeline"]["steps"] if p.get("name") == "Abrir Issues de datas expiradas"
)["with"]["script"]


def _alerta(pagina, tipo="data_mes_ano"):
    return {"pagina": pagina, "tipo": tipo, "titulo": f"📅 REVER: {pagina} — Data com mês e ano", "corpo": "c"}


def test_ate_ao_limite_ha_uma_issue_por_pagina():
    alertas = [_alerta(f"p{i}.html") for i in range(MAX_ISSUES_POR_PAGINA)]
    assert agrupar_alertas(alertas, 2027) == alertas


def test_acima_do_limite_ha_uma_so_com_todas_as_paginas():
    alertas = [_alerta(f"p{i}.html") for i in range(MAX_ISSUES_POR_PAGINA + 1)]
    [lista] = agrupar_alertas(alertas, 2027)
    assert lista["pagina"] == PAGINA_DA_LISTA
    assert f"REVER: {PAGINA_DA_LISTA} — {len(alertas)} páginas" in lista["titulo"]
    assert all(f"`{a['pagina']}`" in lista["corpo"] for a in alertas)


@pytest.mark.parametrize("tipo", TIPOS_COM_ISSUE_PROPRIA)
def test_revisoes_com_data_marcada_nunca_vao_para_a_lista(tipo):
    marcada = _alerta("subsidio-parental.html", tipo)
    alertas = [_alerta(f"p{i}.html") for i in range(40)] + [marcada]
    agrupados = agrupar_alertas(alertas, 2027)
    assert marcada in agrupados and len(agrupados) == 2
    assert "subsidio-parental.html" not in agrupados[-1]["corpo"]


def test_primeiro_dia_de_janeiro_com_as_paginas_reais_abre_poucas_issues():
    """As páginas publicadas, com a data do próximo 1 de janeiro da viragem
    decidida em scripts/virar_ano.py."""
    from virar_ano import ANO_A_VIRAR

    alertas = []
    for p in encontrar_paginas(RAIZ):
        if not e_auto_gerado(p.name):
            a = detectar_alertas(p.read_text(encoding="utf-8"), str(p.relative_to(RAIZ)), ANO_A_VIRAR + 1, 1, dia=1)
            if a:
                alertas.append(a)
    proprias = [a for a in alertas if a["tipo"] in TIPOS_COM_ISSUE_PROPRIA]
    assert len(agrupar_alertas(alertas, ANO_A_VIRAR + 1)) <= len(proprias) + MAX_ISSUES_POR_PAGINA


def _correr(tmp_path, alertas, abertas):
    if shutil.which("node") is None:
        pytest.skip("node não disponível")
    assert "'data/alertas_datas.json'" in SCRIPT
    caminho = tmp_path / "alertas.json"
    caminho.write_text(json.dumps(alertas, ensure_ascii=False), encoding="utf-8")
    script = SCRIPT.replace("'data/alertas_datas.json'", json.dumps(str(caminho)))
    harness = (
        "const chamadas = [];\n"
        f"const abertas = {json.dumps(abertas, ensure_ascii=False)};\n"
        "const reg = (tipo) => async (a) => { chamadas.push([tipo, a]); return {data: {}}; };\n"
        # Como na API: listForRepo sozinho dá uma página de 30; paginate dá tudo.
        "const listForRepo = async (a) => ({data: abertas.slice(0, a.per_page || 30)});\n"
        "const github = {paginate: async (f) => { if (f !== listForRepo) throw new Error('f'); return abertas; },\n"
        "  rest: {issues: {listForRepo, create: reg('create'), update: reg('update'), createComment: reg('comment')}}};\n"
        "const context = {repo: {owner: 'o', repo: 'r'}};\n"
        "(async () => {\n" + script + "\n})().then(() => {\n"
        "  process.stdout.write('\\n@@' + JSON.stringify(chamadas));\n"
        "});\n"
    )
    res = subprocess.run(["node", "-e", harness], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.split("@@")[-1])


def test_segundo_dia_nao_repete_nenhuma_issue_mesmo_com_mais_de_30_abertas(tmp_path):
    alertas = [_alerta(f"p{i}.html") for i in range(53)]
    primeiro = _correr(tmp_path, alertas, [])
    assert [t for t, _ in primeiro] == ["create"] * 53
    abertas = [{"number": i, "title": a["title"]} for i, (_, a) in enumerate(primeiro, 1)]
    assert _correr(tmp_path, alertas, abertas) == []


def test_issue_da_lista_mantem_se_e_fecha_quando_a_lista_acaba(tmp_path):
    lista = agrupar_alertas([_alerta(f"p{i}.html") for i in range(40)], 2027)
    [(tipo, criada)] = _correr(tmp_path, lista, [])
    assert tipo == "create"
    aberta = [{"number": 9, "title": criada["title"]}]
    # No dia seguinte há menos páginas: o título muda, a Issue é a mesma.
    assert _correr(tmp_path, agrupar_alertas([_alerta(f"p{i}.html") for i in range(30)], 2027), aberta) == []
    fecho = _correr(tmp_path, [_alerta("p1.html")], aberta)
    assert [t for t, _ in fecho] == ["create", "comment", "update"]
    assert fecho[2][1]["issue_number"] == 9 and fecho[2][1]["state"] == "closed"
