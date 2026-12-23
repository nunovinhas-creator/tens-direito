"""Atlas dos direitos (atlas.html): integridade de data/atlas.json e comportamento no navegador."""
import functools
import glob
import http.server
import json
import os
import re
import threading
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

RAIZ = Path(__file__).resolve().parent.parent
DADOS = json.loads((RAIZ / "data" / "atlas.json").read_text(encoding="utf-8"))
NOS = {n["id"]: n for n in DADOS["nos"]}
ARESTAS = {a["id"]: a for a in DADOS["ligacoes"]}
RELACOES = {"GIVES_ACCESS_TO", "REQUIRES", "REGULATED_BY", "ADMINISTERED_BY", "RELATED_TO",
            "CAN_ACCUMULATE_WITH", "REPLACES", "AMENDED_BY"}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def _texto(pagina):
    sopa = BeautifulSoup((RAIZ / pagina).read_text(encoding="utf-8"), "html.parser")
    return re.sub(r"\s+", " ", sopa.get_text(" "))


def _data(carimbo):
    if "/" in carimbo:
        d, m, a = carimbo.split("/")
        return int(a), int(m), int(d)
    d, _, m, _, a = carimbo.split()
    return int(a), MESES.index(m) + 1, int(d)


def test_identificadores_unicos_e_referencias_validas():
    assert len(NOS) == len(DADOS["nos"]) and len(ARESTAS) == len(DADOS["ligacoes"])
    for a in ARESTAS.values():
        assert a["de"] in NOS and a["para"] in NOS, a["id"]
        assert a["tipo"] in RELACOES and a["base"] in ("documentada", "tematica"), a["id"]
    for ev in DADOS["eventos"]:
        assert ev["estado"] in ("confirmada", "por-publicar", "detetada")
        assert set(ev["nos"]) <= set(NOS) and set(ev["arestas"]) <= set(ARESTAS), ev["id"]
    ligados = {a[k] for a in ARESTAS.values() for k in ("de", "para")}
    assert set(NOS) == ligados, "nós sem nenhuma ligação"


def test_ligacao_documentada_tem_o_diploma_e_o_artigo_no_guia_citado():
    """Uma linha cheia só existe se o guia citado disser o diploma (e o artigo) que a justifica."""
    falhas = []
    for a in ARESTAS.values():
        if a["base"] != "documentada":
            continue
        texto = _texto(a["pagina"])
        numero = re.search(r"\d+(-[A-Z])?/\d{2,4}", a["fonte"] or "")
        if not numero or numero.group(0) not in texto:
            falhas.append((a["id"], "diploma"))
        artigo = a.get("artigo")
        if artigo and not re.search(rf"(artigo|art\.)\s*{re.escape(str(artigo).split(',')[0].rstrip('.º'))}", texto, re.I):
            falhas.append((a["id"], "artigo"))
    assert not falhas


def test_paginas_existem_e_data_de_verificacao_nunca_e_posterior_a_do_guia():
    for n in NOS.values():
        if not n["pagina"]:
            continue
        assert (RAIZ / n["pagina"]).is_file(), n["id"]
        if "verificado" in n:
            datas = re.findall(r"Verificado a (\d{1,2} de \w+ de \d{4}|\d{2}/\d{2}/\d{4})", _texto(n["pagina"]))
            assert datas and _data(n["verificado"]) <= max(map(_data, datas)), n["id"]


@pytest.fixture(scope="module")
def site():
    class Silencioso(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Silencioso, directory=str(RAIZ)))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}"
    servidor.shutdown()


@pytest.fixture(scope="module")
def navegador():
    sync_api = pytest.importorskip("playwright.sync_api")
    base = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "/opt/pw-browsers")
    exe = sorted(glob.glob(os.path.join(base, "chromium-*/chrome-linux*/chrome")))
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe[-1] if exe else None)
        yield b
        b.close()


def _abrir(navegador, site, ancora="", quando="2026-12-23T12:00:00Z", antes=None, **contexto):
    pagina = navegador.new_context(**{"viewport": {"width": 375, "height": 740}, **contexto}).new_page()
    erros = []
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.route(re.compile(r"^https?://(?!127\.0\.0\.1)"), lambda r: r.abort())
    pagina.clock.set_fixed_time(quando)
    if antes:
        pagina.add_init_script(antes)
    pagina.goto(f"{site}/atlas.html{ancora}")
    pagina.wait_for_selector("#atlas[data-pronto]")
    return pagina, erros


def test_periodo_sem_alteracoes_mostra_mensagem_neutra(navegador, site):
    p, erros = _abrir(navegador, site)
    estado = p.locator("#atlas-estado")
    assert estado.inner_text() == "Sem alterações publicadas nos últimos 30 dias · 1 por publicar."
    p.click('[data-janela="365"]')
    assert "3 alterações publicadas nos últimos 12 meses" in estado.inner_text()
    assert not erros


def test_modos_painel_e_regresso(navegador, site):
    p, erros = _abrir(navegador, site)
    p.click('[data-modo="situacao"]')
    p.click('[data-filtro="s-desemprego"]')
    p.click('[data-modo="alteracoes"]')
    painel = p.locator("#atlas-painel")
    assert "Ainda por publicar" in painel.inner_text() or "AINDA POR PUBLICAR" in painel.inner_text()
    assert "ainda não está em vigor" in painel.inner_text()
    p.click('[data-modo="livre"]')
    assert painel.is_hidden()
    p.fill("#atlas-pesquisa", "inclus")
    p.click("#atlas-resultados button")
    assert painel.locator("h2").inner_text() == "Prestação Social para a Inclusão"
    assert "só com incapacidade de 80%" in painel.inner_text().lower()
    p.keyboard.press("Escape")
    assert painel.is_hidden() and not erros


def test_ligacao_direta_toque_no_mapa_e_sem_deslocamento_horizontal(navegador, site):
    p, erros = _abrir(navegador, site, "#dl166")
    primeiro = next(iter(NOS))
    p.goto(f"{site}/atlas.html?x#{primeiro}")
    p.wait_for_selector("#atlas[data-pronto]")
    assert p.locator("#atlas-painel h2").inner_text() == NOS[primeiro]["nome"]
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not erros


def test_movimento_reduzido_nao_anima(navegador, site):
    p, erros = _abrir(navegador, site, reduced_motion="reduce")
    p.wait_for_timeout(300)
    um = p.evaluate("document.getElementById('atlas-tela').toDataURL()")
    p.wait_for_timeout(500)
    assert um == p.evaluate("document.getElementById('atlas-tela').toDataURL()")
    assert p.locator("#atlas-pausa").inner_text() == "▶ Animar" and not erros


def test_sem_canvas_fica_a_lista(navegador, site):
    p, erros = _abrir(navegador, site, antes="HTMLCanvasElement.prototype.getContext = () => null")
    assert p.locator("#atlas-painel [data-no]").count() == len(NOS)
    assert not erros


def test_axe_com_painel_aberto(navegador, site):
    p, _ = _abrir(navegador, site)
    p.click("#atlas-lista")
    p.add_script_tag(path=str(RAIZ / "tests" / "vendor" / "axe-core" / "axe.min.js"))
    violacoes = p.evaluate("async () => (await axe.run(document.getElementById('atlas'))).violations.map(v => v.id)")
    assert not violacoes
