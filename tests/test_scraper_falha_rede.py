"""
Issue #367 (2026-11-02): dge.mec.pt ficou inacessível a partir de 23/10
(timeout / ligação recusada). `scrape_playwright()` e `scrape_http()`
devolviam None sem registar nada em data/bloqueios.json — por isso
gerir_estado_fontes.py marcava `dge_manuais` e `mega_datas` como OK, com
`ultima_ok` de hoje, sem um único ficheiro diário desde 22/10. Uma falha
de rede em todas as tentativas é cegueira e conta para a mesma máquina de
estados (3 dias consecutivos → issue fonte-bloqueada).

Isolado em tmp_path — nunca toca em data/bloqueios.json real.
"""
import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import scraper_playwright as sp  # noqa: E402
from gerir_estado_fontes import SLUGS_MONITORIZADOS, calcular_novo_estado  # noqa: E402


def _isolar(tmp_path, monkeypatch):
    monkeypatch.setattr(sp, "SCRAPED_DIR", tmp_path)
    monkeypatch.setattr(sp, "AVISOS_LOG", tmp_path / "avisos.log")
    monkeypatch.setattr(sp, "BLOQUEIOS_PATH", tmp_path / "bloqueios.json")


def _fonte(slug):
    return next(f for f in sp.FONTES_PLAYWRIGHT if f["slug"] == slug)


def test_playwright_falha_de_rede_regista_bloqueio(tmp_path, monkeypatch):
    _isolar(tmp_path, monkeypatch)
    monkeypatch.setattr(sp, "_obter_html", lambda *a, **k: None)

    fonte = _fonte("seg_social_abono")
    assert sp.scrape_playwright(page=None, fonte=fonte) is None

    bloqueios = json.loads((tmp_path / "bloqueios.json").read_text(encoding="utf-8"))
    assert [b["slug"] for b in bloqueios] == ["seg_social_abono"]
    assert bloqueios[0]["url"] == fonte["url"]
    assert bloqueios[0]["motivos"] == ["falha de rede em todas as tentativas"]
    assert not list(tmp_path.glob("seg_social_abono_*.json"))


def test_http_falha_de_rede_regista_bloqueio(tmp_path, monkeypatch):
    _isolar(tmp_path, monkeypatch)

    def _sem_rede(*a, **k):
        raise requests.ConnectionError("ligação recusada")

    monkeypatch.setattr(sp.requests, "get", _sem_rede)
    monkeypatch.setattr(sp.time, "sleep", lambda s: None)

    assert sp.scrape_http(_fonte("iefp_desemprego")) is None

    bloqueios = json.loads((tmp_path / "bloqueios.json").read_text(encoding="utf-8"))
    assert [b["slug"] for b in bloqueios] == ["iefp_desemprego"]
    assert bloqueios[0]["motivos"] == ["falha de rede em todas as tentativas"]


def test_falha_de_rede_conta_para_a_maquina_de_estados():
    """Com a entrada em bloqueios.json, a fonte deixa de ficar OK: o
    contador sobe e, ao 3.º dia, é elegível para issue."""
    anterior = {"igefe_mega": {"estado": "BLOQUEADO", "dias_consecutivos_bloqueado": 2,
                               "ultima_ok": "2026-10-22"}}
    novo = calcular_novo_estado(anterior, ["igefe_mega"], SLUGS_MONITORIZADOS, hoje="2026-11-02")
    assert novo["igefe_mega"] == {"estado": "BLOQUEADO", "dias_consecutivos_bloqueado": 3,
                                   "ultimo_dia_contado": "2026-11-02", "ultima_ok": "2026-10-22"}


def test_fontes_dge_retiradas():
    """dge.mec.pt deixou de responder (issue #367): nenhuma fonte vigiada
    nem monitorizada aponta para lá."""
    assert not [f["slug"] for f in sp.FONTES_PLAYWRIGHT if "dge.mec.pt" in f["url"]]
    for slug in ("dge_ase", "dge_manuais", "mega_datas"):
        assert slug not in SLUGS_MONITORIZADOS


# ── Código de saída quando nenhuma fonte é lida (2026-12-16) ────────────────

def test_codigo_saida_zero_com_pelo_menos_uma_fonte_lida():
    assert sp.codigo_saida({"a": "falhou", "b": "ok"}) == 0
    assert sp.codigo_saida({"a": "erro: x", "b": "ok_via_arquivo"}) == 0
    assert sp.codigo_saida({}) == 0


def test_codigo_saida_dois_quando_todas_falham():
    assert sp.codigo_saida({"a": "falhou", "b": "erro: TimeoutError"}) == sp.SAIDA_TODAS_FALHARAM == 2


def _passos_pipeline():
    import yaml
    wf = yaml.safe_load((Path(__file__).parent.parent / ".github/workflows/pipeline-diario.yml")
                        .read_text(encoding="utf-8"))
    return next(iter(wf["jobs"].values()))["steps"]


def _correr_passo_scrape(codigo_python, tmp_path):
    """Corre o bloco bash real do passo, com o script trocado por um que
    sai com `codigo_python`."""
    import subprocess
    passo = next(p for p in _passos_pipeline() if p.get("id") == "scrape")
    script = passo["run"].replace("python scripts/scraper_playwright.py", f"(exit {codigo_python})")
    saida = tmp_path / "out"
    saida.write_text("")
    r = subprocess.run(["bash", "-e", "-c", script], env={"GITHUB_OUTPUT": str(saida), "PATH": "/usr/bin:/bin"})
    return r.returncode, saida.read_text()


def test_passo_scrape_so_continua_com_o_codigo_dois(tmp_path):
    assert _correr_passo_scrape(0, tmp_path) == (0, "")
    # Excepção não apanhada: nada registado em bloqueios.json — tem de parar.
    assert _correr_passo_scrape(1, tmp_path) == (1, "")
    codigo, saida = _correr_passo_scrape(2, tmp_path)
    assert codigo == 0 and "todas_falharam=true" in saida


def test_passo_final_deixa_o_job_vermelho_quando_todas_falharam():
    passos = _passos_pipeline()
    # Logo antes do deploy e do smoke.
    i = next(i for i, p in enumerate(passos) if p.get("name") == "Falhar se nenhuma fonte foi lida")
    assert "garantir_deploy_pages.sh" in passos[i + 1]["run"] and "smoke_producao.sh" in passos[i + 2]["run"]
    ultimo = passos[i]
    assert "steps.scrape.outputs.todas_falharam == 'true'" in ultimo["if"]
    assert "!cancelled()" in ultimo["if"]
    assert "exit 1" in ultimo["run"]
    scrape = next(p for p in passos if p.get("id") == "scrape")
    assert "continue-on-error" not in scrape  # um timeout continua a parar o job
