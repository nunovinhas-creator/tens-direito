"""Uma fonte que não foi lida nunca aparece como OK (2026-12-22).

Seis caminhos em que aparecia, um bloco de testes por cada:

1. MUDOU só ia para avisos.log: a fonte ficava OK com `ultima_ok` de hoje, e
   uma Issue de bloqueio aberta fechava-se;
2. um snapshot do Wayback com a página de «Iniciar sessão» era aceite, e as
   fontes de pesquisa interactiva recebiam a página sem pesquisa;
3. um 404 ou 500 com a âncora no menu e texto suficiente dava OK;
4. um bloqueio das 23:58 era ignorado se o estado fosse calculado às 00:03;
5. com bloqueios.json malformado, todas as fontes passavam a OK;
6. conteúdo suspeito aparecia como «✓ OK» no resumo e contava como leitura.

Isolado em tmp_path; o passo das Issues é o JavaScript real do workflow,
corrido em Node com um `github` falso.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import gerir_estado_fontes as gef  # noqa: E402
import preparar_canal  # noqa: E402
import scraper_playwright as sp  # noqa: E402
from classificador_resposta import Estado, classificar_resposta  # noqa: E402

PASSOS = yaml.safe_load(
    (RAIZ / ".github/workflows/pipeline-diario.yml").read_text(encoding="utf-8")
)["jobs"]["pipeline"]["steps"]

ABONO = "seg_social_abono"  # Playwright, com âncora
IEFP = "iefp_desemprego"    # HTTP, com âncora
PSU = "dre_psu"             # pesquisa interactiva

TEXTO = "Informação geral do portal sobre os serviços ao cidadão. " * 40
PAGINA_SEM_ANCORA = f"<html><title>Portal</title><body><p>{TEXTO}</p></body></html>"
PAGINA_ABONO = f"<html><title>Abono</title><body><h1>Abono de família</h1><p>{TEXTO}</p></body></html>"
PAGINA_IEFP = f"<html><title>IEFP</title><body><h1>Subsídio de desemprego</h1><p>{TEXTO}</p></body></html>"
PAGINA_LOGIN = "<html><title>Iniciar sessão</title><body><p>Introduza o NISS e a palavra-passe.</p></body></html>"


def _fonte(slug):
    return next(f for f in sp.FONTES_PLAYWRIGHT if f["slug"] == slug)


def _relogio(iso):
    return SimpleNamespace(now=lambda tz=None: dt.datetime.fromisoformat(iso + "+00:00"))


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    """Repositório falso; sem rede, sem esperas, sem PIPELINE_HOJE herdado."""
    scraped = tmp_path / "data" / "scraped"
    scraped.mkdir(parents=True)
    monkeypatch.setattr(sp, "SCRAPED_DIR", scraped)
    monkeypatch.setattr(sp, "AVISOS_LOG", scraped / "avisos.log")
    monkeypatch.setattr(sp, "BLOQUEIOS_PATH", tmp_path / "data" / "bloqueios.json")
    monkeypatch.delenv("PIPELINE_HOJE", raising=False)
    esperas = []
    monkeypatch.setattr(sp.time, "sleep", esperas.append)
    monkeypatch.setattr(sp, "_fetch_json_wayback", lambda u: {})
    return SimpleNamespace(dir=tmp_path, dados=tmp_path / "data", scraped=scraped, esperas=esperas)


def _ler_playwright(monkeypatch, slug, html, status=200):
    """scrape_playwright real, com a navegação trocada pela resposta dada."""
    pedidos = []

    def _obter(*a, **k):
        pedidos.append(1)
        return "https://exemplo.pt/", html, status

    monkeypatch.setattr(sp, "_obter_html", _obter)
    monkeypatch.setattr(sp, "_obter_html_pesquisa", _obter)
    page = SimpleNamespace(url="https://exemplo.pt/", evaluate=lambda js: "", is_closed=lambda: True)
    page.context = SimpleNamespace(new_page=lambda: page)
    return sp.scrape_playwright(page, _fonte(slug)), len(pedidos)


def _bloqueios(raiz):
    caminho = raiz.dados / "bloqueios.json"
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else []


# ── 1. MUDOU com estado próprio ─────────────────────────────────────────────

def test_mudou_tem_estado_contagem_e_ultima_ok_proprios(raiz, monkeypatch):
    dias = {}
    for dia, html in [("2026-03-01", PAGINA_ABONO), ("2026-03-02", PAGINA_SEM_ANCORA),
                      ("2026-03-03", PAGINA_SEM_ANCORA), ("2026-03-04", PAGINA_SEM_ANCORA),
                      ("2026-03-05", PAGINA_ABONO)]:
        monkeypatch.setattr(sp, "datetime", _relogio(f"{dia}T09:00:00"))
        _ler_playwright(monkeypatch, ABONO, html)
        estado = gef.main(raiz=raiz.dir, hoje=dia)
        dias[dia] = (estado[ABONO], gef.fontes_para_issue(estado), estado)

    assert dias["2026-03-01"][0]["estado"] == "OK"
    for n, dia in enumerate(["2026-03-02", "2026-03-03", "2026-03-04"], 1):
        info, para_issue_bloqueio, estado = dias[dia]
        assert info == {"estado": "MUDOU", "dias_consecutivos_bloqueado": 0,
                        "dias_consecutivos_mudou": n, "ultimo_dia_contado": dia,
                        "ultima_ok": "2026-03-01"}, dia
        assert para_issue_bloqueio == []
        assert gef.fontes_mudou_para_issue(estado) == ([ABONO] if n >= 3 else [])
    assert _bloqueios(raiz) == []
    assert dias["2026-03-05"][0] == {"estado": "OK", "dias_consecutivos_bloqueado": 0,
                                     "ultima_ok": "2026-03-05"}


def test_bloqueado_e_mudou_nunca_partilham_contagem():
    anterior = {ABONO: {"estado": "BLOQUEADO", "dias_consecutivos_bloqueado": 5, "ultima_ok": "2026-02-01"}}
    mudou = gef.calcular_novo_estado(anterior, [], [ABONO], hoje="2026-03-01", slugs_mudou_hoje=[ABONO])
    assert mudou[ABONO] == {"estado": "MUDOU", "dias_consecutivos_bloqueado": 0,
                            "dias_consecutivos_mudou": 1, "ultimo_dia_contado": "2026-03-01",
                            "ultima_ok": "2026-02-01"}
    bloqueado = gef.calcular_novo_estado(mudou, [ABONO], [ABONO], hoje="2026-03-02")
    assert bloqueado[ABONO] == {"estado": "BLOQUEADO", "dias_consecutivos_bloqueado": 1,
                                "ultimo_dia_contado": "2026-03-02", "ultima_ok": "2026-02-01"}


def test_no_mesmo_dia_vale_a_ultima_leitura(raiz, monkeypatch):
    monkeypatch.setattr(sp, "datetime", _relogio("2026-03-02T09:00:00"))
    for html, esperado in [(PAGINA_LOGIN, "BLOQUEADO"), (PAGINA_SEM_ANCORA, "MUDOU"),
                           (PAGINA_LOGIN, "BLOQUEADO"), (PAGINA_SEM_ANCORA, "MUDOU"), (PAGINA_ABONO, "OK")]:
        _ler_playwright(monkeypatch, ABONO, html)
        assert gef.main(raiz=raiz.dir, hoje="2026-03-02")[ABONO]["estado"] == esperado


def _passo_das_issues(raiz, abertas=(), hoje="2026-03-04"):
    """Corre o JavaScript real de «Abrir Issues se mudanças detectadas» na
    raiz falsa. Devolve [(tipo, argumentos)]."""
    if shutil.which("node") is None:
        pytest.skip("node não disponível")
    script = next(p for p in PASSOS if p.get("name") == "Abrir Issues se mudanças detectadas")["with"]["script"]
    harness = (
        "const chamadas = [];\n"
        f"const abertas = {json.dumps(list(abertas), ensure_ascii=False)};\n"
        "const reg = (tipo) => async (a) => { chamadas.push([tipo, a]); return {data: {}}; };\n"
        "const github = {rest: {issues: {\n"
        "  listForRepo: async (a) => ({data: abertas.filter(i => i.labels.includes(a.labels))}),\n"
        "  create: reg('create'), update: reg('update'), createComment: reg('comment')}}};\n"
        "const context = {repo: {owner: 'o', repo: 'r'}};\n"
        "(async () => {\n" + script + "\n})().then(() => {\n"
        "  process.stdout.write('\\n@@' + JSON.stringify(chamadas));\n"
        "});\n"
    )
    res = subprocess.run(["node", "-e", harness], cwd=raiz.dir, capture_output=True, text=True,
                         timeout=30, env={**os.environ, "PIPELINE_HOJE": hoje})
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.split("@@")[-1])


def _gravar_estado(raiz, **estados):
    (raiz.dados / "estado_fontes.json").write_text(json.dumps(estados), encoding="utf-8")


def _mudou(n):
    return {"estado": "MUDOU", "dias_consecutivos_bloqueado": 0, "dias_consecutivos_mudou": n,
            "ultima_ok": "2026-03-01"}


_OK = {"estado": "OK", "dias_consecutivos_bloqueado": 0, "ultima_ok": "2026-03-04"}


def test_issue_propria_ao_terceiro_dia(raiz, monkeypatch):
    monkeypatch.setattr(sp, "datetime", _relogio("2026-03-04T09:00:00"))
    _ler_playwright(monkeypatch, ABONO, PAGINA_SEM_ANCORA)
    _gravar_estado(raiz, **{ABONO: _mudou(2)})
    assert _passo_das_issues(raiz) == []

    _gravar_estado(raiz, **{ABONO: _mudou(3)})
    [(tipo, issue)] = _passo_das_issues(raiz)
    assert tipo == "create"
    assert issue["labels"] == ["fonte-mudou", "verificar"]
    assert ABONO in issue["title"] and "BLOQUEADO" not in issue["title"]
    linhas = issue["body"].splitlines()
    assert "- `ancoras_nao_encontradas`" in linhas and "**URL:** https://exemplo.pt/" in linhas
    assert "2026-03-01" in issue["body"]  # última leitura com sucesso

    aberta = [{"number": 7, "title": issue["title"], "labels": issue["labels"]}]
    _gravar_estado(raiz, **{ABONO: _mudou(4)})
    [(tipo, comentario)] = _passo_das_issues(raiz, aberta)
    assert (tipo, comentario["issue_number"]) == ("comment", 7)

    _gravar_estado(raiz, **{ABONO: _OK})
    fecho = _passo_das_issues(raiz, aberta)
    assert [t for t, _ in fecho] == ["comment", "update"]
    assert fecho[1][1]["issue_number"] == 7 and fecho[1][1]["state"] == "closed"


def test_mudou_nao_fecha_a_issue_de_bloqueio(raiz):
    aberta = [{"number": 5, "title": f"⚠️ Scraper BLOQUEADO em {ABONO} (2026-02-20)",
               "labels": ["fonte-bloqueada", "verificar"]}]
    _gravar_estado(raiz, **{ABONO: _mudou(1)})
    assert _passo_das_issues(raiz, aberta) == []


def test_slug_que_e_prefixo_de_outro_tem_issue_sua(raiz):
    aberta = [{"number": 8, "title": "🧭 Fonte sem o conteúdo esperado: dre_psu_regulamentacao (2026-03-01)",
               "labels": ["fonte-mudou", "verificar"]}]
    _gravar_estado(raiz, dre_psu=_mudou(3), dre_psu_regulamentacao=_mudou(5))
    chamadas = _passo_das_issues(raiz, aberta)
    assert sorted(t for t, _ in chamadas) == ["comment", "create"]
    assert next(a for t, a in chamadas if t == "create")["title"].startswith(
        "🧭 Fonte sem o conteúdo esperado: dre_psu (")


# ── 2. Wayback ──────────────────────────────────────────────────────────────

def _arquivo(monkeypatch, html, status=200, url_final=None):
    """Snapshot de há um dia com `html`. Devolve a lista de consultas."""
    consultas = []
    ts = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime("%Y%m%d%H%M%S")
    url = f"https://web.archive.org/web/{ts}/https://exemplo.pt/"

    def _consultar(u):
        consultas.append(u)
        return {"archived_snapshots": {"closest": {"available": True, "timestamp": ts, "url": url}}}

    monkeypatch.setattr(sp, "_fetch_json_wayback", _consultar)
    monkeypatch.setattr(sp.requests, "get", lambda *a, **k: SimpleNamespace(
        text=html, status_code=status, url=url_final or url, raise_for_status=lambda: None))
    return consultas


@pytest.mark.parametrize("html", [PAGINA_LOGIN, PAGINA_SEM_ANCORA], ids=["login", "sem-ancora"])
def test_snapshot_sem_a_pagina_real_conta_como_bloqueado(raiz, monkeypatch, html):
    consultas = _arquivo(monkeypatch, html)
    resultado, _ = _ler_playwright(monkeypatch, ABONO, PAGINA_LOGIN)
    assert consultas and resultado is None
    assert [b["slug"] for b in _bloqueios(raiz)] == [ABONO]
    assert not list(raiz.scraped.glob("*.json"))


def test_snapshot_que_redirecciona_para_o_login_e_recusado(raiz, monkeypatch):
    """O arquivo também guarda o redirecionamento: o endereço final traz o
    do portal de autenticação."""
    html = PAGINA_SEM_ANCORA
    _arquivo(monkeypatch, html,
             url_final="https://web.archive.org/web/2026/https://www.seg-social.pt/ptss/pssd/home?r=1")
    resultado, _ = _ler_playwright(monkeypatch, ABONO, PAGINA_LOGIN)
    assert resultado is None and len(_bloqueios(raiz)) == 1


def test_snapshot_valido_continua_a_nao_contar_como_dia_bloqueado(raiz, monkeypatch):
    _arquivo(monkeypatch, PAGINA_ABONO)
    resultado, _ = _ler_playwright(monkeypatch, ABONO, PAGINA_LOGIN)
    assert resultado["status"] == "ok_via_arquivo"
    assert _bloqueios(raiz) == []
    assert (raiz.scraped / f"{ABONO}_latest.json").exists()


@pytest.mark.parametrize("slug", [f["slug"] for f in sp.FONTES_PLAYWRIGHT if f.get("pesquisa_interactiva")])
def test_pesquisa_interactiva_nunca_consulta_o_arquivo(raiz, monkeypatch, slug):
    consultas = _arquivo(monkeypatch, PAGINA_ABONO)
    resultado, _ = _ler_playwright(monkeypatch, slug, PAGINA_LOGIN)
    assert consultas == [] and resultado is None
    assert [b["slug"] for b in _bloqueios(raiz)] == [slug]


# ── 3. Status HTTP ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("status, estado", [
    (404, Estado.MUDOU), (410, Estado.MUDOU),
    (400, Estado.BLOQUEADO), (403, Estado.BLOQUEADO), (451, Estado.BLOQUEADO),
    (500, Estado.BLOQUEADO), (502, Estado.BLOQUEADO), (504, Estado.BLOQUEADO),
    (200, Estado.OK),
])
def test_erro_http_com_a_ancora_no_menu_nunca_e_ok(status, estado):
    for slug in (ABONO, "fonte_sem_ancora"):
        c = classificar_resposta(status_code=status, corpo=PAGINA_ABONO,
                                 url_final="https://exemplo.pt/", config=sp._fonte_config(slug))
        assert c.estado == estado, (slug, c)
        if estado != Estado.OK:
            assert c.motivos == [f"status_http={status}"]


@pytest.mark.parametrize("status, pedidos", [(404, 1), (410, 1), (500, sp.TENTATIVAS_BLOQUEIO)])
def test_404_e_410_nao_repetem_as_esperas(raiz, monkeypatch, status, pedidos):
    resultado, feitos = _ler_playwright(monkeypatch, ABONO, PAGINA_ABONO, status)
    assert resultado is None
    assert (feitos, len(raiz.esperas)) == (pedidos, pedidos - 1)

    raiz.esperas.clear()
    feitos_http = []
    monkeypatch.setattr(sp.requests, "get", lambda *a, **k: feitos_http.append(1) or SimpleNamespace(
        text=PAGINA_IEFP, status_code=status, url="https://www.iefp.pt/"))
    assert sp.scrape_http(_fonte(IEFP)) is None
    assert (len(feitos_http), len(raiz.esperas)) == (pedidos, pedidos - 1)

    estado = gef.main(raiz=raiz.dir)
    esperado = "BLOQUEADO" if status == 500 else "MUDOU"
    assert {estado[s]["estado"] for s in (ABONO, IEFP)} == {esperado}


# ── 4. Meia-noite UTC ───────────────────────────────────────────────────────

DIA, DEPOIS_DA_MEIA_NOITE = "2026-03-10", "2026-03-11T00:03:00"


def test_bloqueio_antes_da_meia_noite_conta_no_estado_calculado_depois(raiz, monkeypatch):
    """O scraper bloqueia às 23:58 (iefp) e às 00:03 (abono); o estado é
    calculado sem data explícita, como no pipeline."""
    monkeypatch.setenv("PIPELINE_HOJE", DIA)
    monkeypatch.setattr(sp, "datetime", _relogio(f"{DIA}T23:58:00"))
    sp._registar_falha_rede(IEFP, "https://www.iefp.pt/")
    monkeypatch.setattr(sp, "datetime", _relogio(DEPOIS_DA_MEIA_NOITE))
    sp._registar_falha_rede(ABONO, "https://www.seg-social.pt/")

    estado = gef.main(raiz=raiz.dir)
    assert {s for s, i in estado.items() if i["estado"] == "BLOQUEADO"} == {IEFP, ABONO}
    assert estado[PSU]["ultima_ok"] == DIA
    # A hora real do bloqueio não se perde nem se falsifica.
    assert [b["data"][:16] for b in _bloqueios(raiz)] == [f"{DIA}T23:58", "2026-03-11T00:03"]

    # A corrida seguinte, já no dia 11, não herda o bloqueio das 00:03.
    monkeypatch.setenv("PIPELINE_HOJE", "2026-03-11")
    assert gef.main(raiz=raiz.dir)[ABONO]["estado"] == "OK"


def test_ficheiro_diario_fica_com_o_dia_da_corrida(raiz, monkeypatch):
    monkeypatch.setenv("PIPELINE_HOJE", DIA)
    monkeypatch.setattr(sp, "datetime", _relogio(DEPOIS_DA_MEIA_NOITE))
    resultado, _ = _ler_playwright(monkeypatch, ABONO, PAGINA_ABONO)
    assert (raiz.scraped / f"{ABONO}_{DIA}.json").exists()
    assert resultado["data_acesso"].startswith("2026-03-11T00:03")


def test_aviso_escrito_depois_da_meia_noite_abre_a_issue_desta_corrida(raiz, monkeypatch):
    monkeypatch.setenv("PIPELINE_HOJE", DIA)
    monkeypatch.setattr(sp, "datetime", _relogio(DEPOIS_DA_MEIA_NOITE))
    sp._registar_aviso("dre_ias", "dre_ias_portaria_detectada:- Portaria n.º 999/2026/1")

    [(tipo, issue)] = _passo_das_issues(raiz, hoje=DIA)
    assert tipo == "create" and "Portaria n.º 999/2026/1" in issue["body"]
    avisos = raiz.scraped / "avisos.log"
    assert len(preparar_canal.avisos_de_hoje(avisos, DIA)) == 1

    # Na corrida seguinte o mesmo aviso já não é «de hoje».
    assert _passo_das_issues(raiz, hoje="2026-03-11") == []
    assert preparar_canal.avisos_de_hoje(avisos, "2026-03-11") == []


def test_detalhe_do_bloqueio_depois_da_meia_noite_chega_a_issue(raiz, monkeypatch):
    monkeypatch.setenv("PIPELINE_HOJE", DIA)
    monkeypatch.setattr(sp, "datetime", _relogio(DEPOIS_DA_MEIA_NOITE))
    sp._registar_falha_rede(ABONO, "https://www.seg-social.pt/")
    _gravar_estado(raiz, **{ABONO: {"estado": "BLOQUEADO", "dias_consecutivos_bloqueado": 3, "ultima_ok": None}})
    [(_, issue)] = _passo_das_issues(raiz, hoje=DIA)
    assert "falha de rede em todas as tentativas" in issue["body"]


def test_canal_usa_os_avisos_da_corrida_mas_as_datas_de_pagamento_reais(raiz, monkeypatch):
    """Uma corrida começada ontem encontra os avisos de ontem; um pagamento
    de hoje já não pode ser anunciado como «Amanhã»."""
    hoje = dt.datetime.now(dt.timezone.utc).date()
    ontem = (hoje - dt.timedelta(days=1)).isoformat()
    monkeypatch.setenv("PIPELINE_HOJE", ontem)
    (raiz.scraped / "avisos.log").write_text(
        f"{ontem} {hoje.isoformat()}T00:03:00+00:00 AVISO slug=dre_ias "
        "motivo=dre_ias_portaria_detectada:- Portaria n.º 999/2026/1\n", encoding="utf-8")
    (raiz.dados / "calendario_pagamentos.json").write_text(json.dumps({"meses": [{
        "ano": hoje.year, "mes": hoje.month,
        "pagamentos": [{"dia": hoje.day, "prestacoes": ["rsi"], "metodo": "transferencia"}],
    }]}), encoding="utf-8")
    rascunho = preparar_canal.main(raiz=raiz.dir, saida=raiz.dir / "saida.json")
    assert [b["gatilho"] for b in rascunho["blocos"]] == ["alteracao_legal"]


def test_parametros_legais_seguem_o_dia_da_corrida(raiz, monkeypatch):
    """O Step 1d gera parametros.json e o Step 4c volta a compará-lo: a 31 de
    dezembro, um dia recalculado depois da meia-noite trocava os valores."""
    from gerar_parametros_json import consolidar

    monkeypatch.setenv("PIPELINE_HOJE", "2026-12-31")
    antes = consolidar()["prestacoes"]
    monkeypatch.setenv("PIPELINE_HOJE", "2027-01-01")
    depois = consolidar()
    assert depois["gerado_em"] == "2027-01-01"
    assert depois["prestacoes"] != antes


def test_pipeline_hoje_invalido_e_erro(raiz, monkeypatch):
    for valor in ("hoje", "2026-13-01", "20260310"):
        monkeypatch.setenv("PIPELINE_HOJE", valor)
        with pytest.raises(ValueError, match="PIPELINE_HOJE"):
            gef.main(raiz=raiz.dir)


def test_workflow_fixa_o_dia_no_primeiro_passo():
    assert "PIPELINE_HOJE=$(date -u +%Y-%m-%d)" in PASSOS[0]["run"]
    assert "GITHUB_ENV" in PASSOS[0]["run"]


def test_nenhum_passo_recalcula_o_dia():
    """Todas as formas de calcular «hoje» usadas no workflow passam por
    PIPELINE_HOJE. Fora disto só ficam horas reais, para mostrar."""
    for passo in PASSOS[1:]:
        texto = passo.get("run", "") + passo.get("with", {}).get("script", "")
        for m in re.finditer(r"new Date\(\)\.toISOString\(\)\.slice\(0, 10\)", texto):
            assert texto[:m.start()].endswith("process.env.PIPELINE_HOJE || "), passo["name"]
        for m in re.finditer(r"\$\(date ", texto):
            assert texto[:m.start()].endswith("${PIPELINE_HOJE:-"), passo["name"]
        assert not re.search(r"datetime\.now|date\.today|utcnow", texto), passo["name"]


# ── 5. bloqueios.json malformado ────────────────────────────────────────────

@pytest.mark.parametrize("ficheiro", ["bloqueios.json", "fontes_mudou.json"])
@pytest.mark.parametrize("conteudo", ['[{"slug": "dre_psu", "da', "", "{}", "null", '["x"]', '[{"slug": "dre_psu"}]'],
                         ids=["cortado", "vazio", "objecto", "null", "nao-registo", "sem-data"])
def test_registos_malformados_param_e_nao_tocam_no_estado(tmp_path, ficheiro, conteudo):
    """O script real, como o pipeline o corre."""
    (tmp_path / "scripts").mkdir()
    for nome in ("gerir_estado_fontes.py", "corrida_pipeline.py"):
        if (RAIZ / "scripts" / nome).exists():
            shutil.copy(RAIZ / "scripts" / nome, tmp_path / "scripts" / nome)
    dados = tmp_path / "data"
    dados.mkdir()
    (dados / ficheiro).write_text(conteudo, encoding="utf-8")
    anterior = json.dumps({PSU: {"estado": "BLOQUEADO", "dias_consecutivos_bloqueado": 2, "ultima_ok": None}})
    (dados / "estado_fontes.json").write_text(anterior, encoding="utf-8")

    res = subprocess.run([sys.executable, str(tmp_path / "scripts" / "gerir_estado_fontes.py")],
                         capture_output=True, text=True)
    assert res.returncode == 1
    assert f"::error::{ficheiro} malformado" in res.stdout
    assert (dados / "estado_fontes.json").read_text(encoding="utf-8") == anterior


def test_escrita_interrompida_deixa_o_ficheiro_anterior_intacto(raiz, monkeypatch):
    sp._registar_falha_rede(IEFP, "https://www.iefp.pt/")
    antes = (raiz.dados / "bloqueios.json").read_bytes()
    destinos = []

    def _falha(origem, destino):
        destinos.append(Path(destino).name)
        raise OSError("disco cheio")

    monkeypatch.setattr(os, "replace", _falha)
    with pytest.raises(OSError, match="disco cheio"):
        sp._registar_falha_rede(ABONO, "https://www.seg-social.pt/")
    assert destinos == ["bloqueios.json"]
    assert (raiz.dados / "bloqueios.json").read_bytes() == antes
    assert [p.name for p in raiz.dados.iterdir() if p.is_file()] == ["bloqueios.json"]


def test_registos_publicados_sao_legiveis():
    """Os ficheiros reais do repositório passam na validação que pára o job."""
    from corrida_pipeline import ler_registos

    assert ler_registos(RAIZ / "data" / "bloqueios.json")
    ler_registos(RAIZ / "data" / "fontes_mudou.json")


# ── 6. Resumo do scraper ────────────────────────────────────────────────────

def test_conteudo_suspeito_nao_e_ok_nem_conta_como_leitura(raiz, monkeypatch, capsys):
    # A página passa no classificador, mas os selectores não extraem nada.
    vazia = f"<html><body><div>Abono de família {TEXTO}</div></body></html>"
    resultado, _ = _ler_playwright(monkeypatch, ABONO, vazia)
    assert resultado["aviso"].startswith("conteúdo suspeito")

    resultados = {}
    sp._reportar_resultado(resultados, ABONO, resultado)
    saida = capsys.readouterr().out
    assert "✓ OK" not in saida and "Conteúdo suspeito" in saida
    assert resultados == {ABONO: "suspeito"}
    assert sp.codigo_saida(resultados) == sp.SAIDA_TODAS_FALHARAM
    assert sp.codigo_saida({**resultados, IEFP: "ok"}) == 0
