"""Atlas dos direitos (atlas.html): integridade de data/atlas.json e comportamento no navegador.

O Chromium dos testes não tem placa gráfica, por isso a página desenha em 2D; `ATLAS.forca` obriga ao WebGL2."""
import functools
import glob
import http.server
import json
import os
import re
import threading
from functools import lru_cache
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

RAIZ = Path(__file__).resolve().parent.parent
DADOS = json.loads((RAIZ / "data" / "atlas.json").read_text(encoding="utf-8"))
NOS = {n["id"]: n for n in DADOS["nos"]}
ARESTAS = {a["id"]: a for a in DADOS["ligacoes"]}
EVENTOS = {e["id"]: e for e in DADOS["eventos"]}
AREAS = {"parentalidade", "protecao", "desemprego", "carreira", "incapacidade", "doenca"}
TIPOS = {"situacao", "prestacao", "direito", "requisito", "instituicao", "valor", "diploma"}
RELACOES = {"GIVES_ACCESS_TO", "REQUIRES", "CALCULATED_WITH", "REGULATED_BY", "ADMINISTERED_BY", "RELATED_TO",
            "CAN_ACCUMULATE_WITH", "REPLACES", "AMENDED_BY"}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


@lru_cache(maxsize=None)
def _texto(pagina):
    sopa = BeautifulSoup((RAIZ / pagina).read_text(encoding="utf-8"), "html.parser")
    return re.sub(r"\s+", " ", sopa.get_text(" "))


def _por_extenso(iso):
    ano, mes, dia = map(int, iso.split("-"))
    return f"{dia} de {MESES[mes - 1]} de {ano}"


def _data(carimbo):
    if "/" in carimbo:
        d, m, a = carimbo.split("/")
        return int(a), int(m), int(d)
    d, _, m, _, a = carimbo.split()
    return int(a), MESES.index(m) + 1, int(d)


# ---------------------------------------------------------------- dados
def test_identificadores_unicos_e_referencias_validas():
    assert len(NOS) == len(DADOS["nos"]) and len(ARESTAS) == len(DADOS["ligacoes"]) and len(EVENTOS) == len(DADOS["eventos"])
    for n in NOS.values():
        assert n["tipo"] in TIPOS and n["area"] in AREAS and n["nome"] and n["desc"], n["id"]
    for a in ARESTAS.values():
        assert a["de"] in NOS and a["para"] in NOS, a["id"]
        assert a["tipo"] in RELACOES and a["base"] in ("documentada", "tematica"), a["id"]
    for ev in EVENTOS.values():
        assert ev["estado"] in ("confirmada", "por-publicar", "detetada")
        assert ev["nos"] and set(ev["nos"]) <= set(NOS) and set(ev["arestas"]) <= set(ARESTAS), ev["id"]
        assert ev["de"] is None or ev["de"] in NOS, ev["id"]
        assert (RAIZ / ev["pagina"]).is_file(), ev["id"]
    ligados = {a[k] for a in ARESTAS.values() for k in ("de", "para")}
    assert set(NOS) == ligados, "nós sem nenhuma ligação"


def test_no_cume_so_a_constituicao_ligada_a_todas_as_leis():
    assert [n["id"] for n in NOS.values() if n.get("cume")] == ["constituicao"]
    leis = {n["id"] for n in NOS.values() if n["tipo"] == "diploma"} - {"constituicao"}
    assert {a["para"] for a in ARESTAS.values() if a["de"] == "constituicao"} == leis
    assert all(a["base"] == "tematica" for a in ARESTAS.values() if "constituicao" in (a["de"], a["para"]))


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
        if artigo and not re.search(rf"(artigos?|art\.)\s*{re.escape(str(artigo).split(',')[0].rstrip('.º'))}", texto, re.I):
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


@pytest.mark.parametrize("ev", [e for e in EVENTOS.values() if e["estado"] == "confirmada"], ids=lambda e: e["id"])
def test_alteracao_publicada_tem_o_diploma_e_a_data_no_site(ev):
    """Nenhuma alteração aparece no mapa sem que o guia ou `fontes.html` digam o mesmo diploma, com a mesma data."""
    numero = re.search(r"\d+(-[A-Z])?/\d{4}(/\d)?", ev["fonte"]).group(0)
    ano, mes, dia = map(int, ev["data"].split("-"))
    assert f"/{ano}" in numero, "o ano do diploma e o da publicação têm de coincidir"
    assert numero in _texto(ev["pagina"]), f"{ev['pagina']} não cita {numero}"
    data = rf"{re.escape(numero)},? de {dia} de {MESES[mes - 1]}"
    assert re.search(data, _texto(ev["pagina"])) or re.search(data, _texto("fontes.html")), f"{numero} sem a data de publicação"
    if ev["artigo"]:
        assert re.search(rf"art(igo|\.)\s*{re.escape(ev['artigo'].rstrip('.º'))}", _texto(ev["pagina"])), ev["artigo"]


@pytest.mark.parametrize("quem,pagina", [
    *[((e["id"], " ".join(filter(None, (e["titulo"], e["resumo"], e["antes"])))), e["pagina"]) for e in EVENTOS.values()],
    *[((n["id"], n["nome"] + ". " + n["desc"]), n["pagina"]) for n in NOS.values() if n["pagina"]],
], ids=lambda v: v[0] if isinstance(v, tuple) else "")
def test_numeros_do_mapa_estao_no_guia(quem, pagina):
    """Valores, percentagens, idades, prazos e datas do mapa: os mesmos do guia para onde ele manda."""
    texto = _texto(pagina).replace("\u00a0", " ").replace(" %", "%")
    padrao = r"\d[\d.]*,\d{2} €|\d+%|\d+ anos e \d+ meses|\d+ anos(?! e)|\d+ (?:dias|meses)|\d+ de [a-zç]+ de \d{4}"
    for numero in re.findall(padrao, quem[1]):
        curto = numero.removesuffix(" anos") if numero.endswith(" anos") else numero
        assert re.search(rf"(?<![\d,]){re.escape(curto)}", texto), f"{quem[0]}: «{numero}» não está em {pagina}. Se o guia tem valores novos, falta a alteração em `eventos`."


PRESOS = [n for n in NOS.values() if n["pagina"] and n["tipo"] != "diploma"] + [a for a in ARESTAS.values() if a["tipo"] == "CALCULATED_WITH"]


@pytest.mark.parametrize("o", PRESOS, ids=lambda o: o["id"])
def test_texto_do_mapa_preso_a_frase_do_guia(o):
    """Quando o guia muda (o IAS novo, a PSU em janeiro), a frase sai de lá e o mapa tem de mudar no mesmo PR."""
    texto = o.get("desc") or o["nota"]
    assert o.get("frase"), f"falta a `frase` do guia que sustenta «{texto}»"
    assert o["frase"] in _texto(o["pagina"]), (
        f"{o['pagina']} já não diz «{o['frase']}». Relê o guia e acerta em data/atlas.json o texto de «{o['id']}» («{texto}») e a `frase`. "
        "Se houve uma alteração, acrescenta-a a `eventos`.")


def _usam_o_ias(dia):
    return {a["id"]: a["de"] for a in ARESTAS.values() if a["para"] == "ias" and (a["desde"] or "") <= dia}


def test_ias_novo_acende_todos_os_apoios_que_o_usam():
    do_ias = sorted((e for e in EVENTOS.values() if e["de"] == "ias"), key=lambda e: e["data"])
    for ev in do_ias:
        usam = _usam_o_ias(ev["efeitos"])
        assert ev["nos"][0] == "ias", ev["id"]
        trocados = sorted(set(ev["nos"]) ^ {"ias", *usam.values()}) + sorted(set(ev["arestas"]) ^ set(usam))
        assert not trocados, f"«{ev['id']}» tem a mais ou a menos: {trocados}"
    valor = re.search(r"\d+,\d{2} €", do_ias[-1]["titulo"]).group(0)
    assert valor in NOS["ias"]["desc"], "o texto do IAS tem de dizer o valor mais recente"
    # a PSU e o complemento por dependência só usam o IAS a partir de 31/12/2026: o de 2027 já lhes chega
    assert set(_usam_o_ias("2027-01-01").values()) - set(_usam_o_ias("2026-01-01").values()) == {"psu", "complemento-dependencia"}


def test_dia_em_que_a_lei_comeca_esta_no_guia():
    comecam = [e for e in EVENTOS.values() if e.get("comeca")]
    assert "dl166" in {e["id"] for e in comecam}
    for e in comecam:
        assert e["estado"] == "confirmada" and e["efeitos"] > e["data"], e["id"]
        assert _por_extenso(e["efeitos"]) in _texto(e["pagina"]), e["id"]


def test_licenca_parental_no_mapa_acompanha_o_guia():
    """Quando a lei sair, o guia muda de estado e esta entrada tem de passar a `confirmada`, com diploma e data."""
    guia = BeautifulSoup((RAIZ / "subsidio-parental.html").read_text(encoding="utf-8"), "html.parser")
    por_publicar = guia.select_one('[data-estado-legislativo="aprovado-por-publicar"]') is not None
    estado = EVENTOS["parental-2027"]["estado"]
    assert (estado == "por-publicar") == por_publicar, "actualiza «parental-2027» em data/atlas.json: o guia mudou de estado"


# ---------------------------------------------------------------- navegador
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
        b = p.chromium.launch(
            executable_path=exe[-1] if exe else None,
            args=["--use-angle=swiftshader", "--use-gl=angle", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
        )
        yield b
        b.close()


TELEMOVEL = {"width": 390, "height": 800}
COMPUTADOR = {"width": 1280, "height": 800}


@pytest.fixture
def abrir(navegador, site):
    contextos = []

    def _abrir(ancora="", quando="2026-12-23T12:00:00Z", antes="window.ATLAS = {gl: false}", ecra=TELEMOVEL, **contexto):
        c = navegador.new_context(viewport=ecra, **contexto)
        contextos.append(c)
        pagina = c.new_page()
        erros = []
        pagina.on("pageerror", lambda e: erros.append(str(e)))
        pagina.on("console", lambda m: erros.append(m.text) if "Atlas:" in m.text else None)
        pagina.route(re.compile(r"^https?://(?!127\.0\.0\.1)"), lambda r: r.abort())
        pagina.clock.set_fixed_time(quando)
        pagina.add_init_script("try { localStorage.setItem('td_consentimento', 'recusado') } catch (e) {}")
        pagina.add_init_script(antes)
        pagina.goto(f"{site}/atlas.html{ancora}")
        pagina.wait_for_selector("#atlas[data-pronto]")
        return pagina, erros

    yield _abrir
    for c in contextos:
        c.close()


def _titulo(p):
    return p.locator("#atlas-ficha h2").inner_text()


def _sossega(p):
    """Parado, o mapa ainda desenha até `acordado`, para acabar o que estava a meio. Num computador lento demora mais."""
    p.wait_for_function("!AtlasDireitos.camara.voo && performance.now() > AtlasDireitos.estado.acordado + 600", timeout=30000)


def _estado(p):
    return p.locator("#atlas-estado").text_content().replace("\u00a0", " ")


def test_periodo_conta_as_publicadas_e_separa_as_que_faltam_publicar(abrir):
    p, erros = abrir(ecra=COMPUTADOR)
    assert _estado(p) == "12 alterações nos últimos 12 meses · 1 por publicar."
    p.click('[data-janela="30"]')
    assert _estado(p) == "1 alteração nos últimos 30 dias · 1 por publicar."
    p.click('[data-janela="0"]')
    assert p.locator("#atlas-lista [data-ev]").count() == len(EVENTOS)
    assert p.locator("#atlas-lista .por-publicar").all_inner_texts() == [
        "21 dez\n2026\nLicença parental: lei promulgada, por publicar\nPor publicar: ainda não está em vigor"]
    assert not erros


def test_periodo_sem_alteracoes_tem_mensagem_neutra(abrir):
    p, erros = abrir(quando="2026-07-15T12:00:00Z", ecra=COMPUTADOR)
    p.click('[data-janela="30"]')
    assert _estado(p) == "Sem alterações nos últimos 30 dias."
    assert p.locator("#atlas-lista").inner_text() == "Este mapa não regista alterações neste período."
    assert p.locator("#atlas-fita").get_attribute("aria-valuetext") == "Sem alterações neste período"
    p.click("#atlas-rever")
    assert p.locator("#atlas-rever").inner_text() == "Rever" and not erros


def test_o_futuro_nunca_aparece(abrir):
    """Uma alteração com data posterior a hoje não entra no mapa, nem na ficha do apoio."""
    p, _ = abrir(quando="2026-08-01T12:00:00Z", ecra=COMPUTADOR)
    p.click('[data-janela="0"]')
    assert p.locator('#atlas-lista [data-ev="dl166"]').count() == 0
    p.evaluate("AtlasDireitos.abre('psu')")
    assert p.locator("#atlas-ficha [data-ev]").count() == 0


LUZ = "(() => { const s = AtlasDireitos.estado, l = '205,239,106'; return s.bandas.length + s.cometas.filter(c => String(c.cor) === l).length })()"


def test_so_o_que_foi_publicado_larga_luz(abrir):
    p, erros = abrir(ecra=COMPUTADOR)
    p.click("#atlas-3d")
    p.click('#atlas-lista [data-ev="parental-2027"]')
    assert _titulo(p) == "21 de dezembro de 2026" and p.evaluate(LUZ) == 0
    assert "ainda não está em vigor" in p.locator("#atlas-ficha").inner_text()
    p.click("#atlas-ficha .atlas-fechar")
    p.click('#atlas-lista [data-ev="dl166"]')
    assert p.evaluate(LUZ) > 0
    ficha = p.locator("#atlas-ficha").inner_text()
    for t in ("Decreto-Lei n.º 166/2026", "Publicação em Diário da República: 13/08/2026", "Produz efeitos a 31/12/2026", "Antes:"):
        assert t in ficha
    assert not erros


def test_a_psu_entra_sozinha_no_dia_em_que_comeca(abrir):
    """Sem mexer em nada: na véspera não está lá; à meia-noite de Lisboa, é a primeira da lista e acende o mapa."""
    p, _ = abrir(quando="2026-12-30T23:59:00Z", ecra=COMPUTADOR)
    assert p.locator('#atlas-lista [data-ev$="-comeca"]').count() == 0
    p, erros = abrir(quando="2026-12-31T00:01:00Z", ecra=COMPUTADOR)
    comecam = [e["comeca"] for e in EVENTOS.values() if e.get("comeca")]
    assert p.locator('#atlas-lista [data-ev$="-comeca"] span b').all_inner_texts() == comecam
    assert p.locator("#atlas-lista [data-ev]").first.get_attribute("data-ev") == "dl166-comeca"
    assert _estado(p) == "10 alterações nos últimos 12 meses · 1 por publicar."
    p.click("#atlas-3d")
    p.click('#atlas-lista [data-ev="dl166-comeca"]')
    assert _titulo(p) == "31 de dezembro de 2026" and p.evaluate(LUZ) > 0
    assert "Publicação em Diário da República: 13/08/2026. Produz efeitos a 31/12/2026." in p.locator("#atlas-ficha").inner_text()
    p.evaluate("AtlasDireitos.abre('psu')")
    assert p.locator("#atlas-ficha [data-ev] span b").all_inner_texts() == ["Começa a Prestação Social Única", "Publicada a Prestação Social Única"]
    assert not erros


def test_ias_mostra_os_apoios_onde_entra(abrir):
    p, erros = abrir(ecra=COMPUTADOR)
    p.fill("#atlas-pesquisa", "indexante")
    p.click('#atlas-resultados [data-no="ias"]')
    assert "Valor de referência" in p.locator("#atlas-ficha").inner_text() and "Entra nas contas de" in p.locator("#atlas-ficha").inner_text()
    assert set(p.locator("#atlas-ficha .atlas-nos [data-no]").evaluate_all("l => l.map(b => b.dataset.no)")) == set(_usam_o_ias("2027-01-01").values())
    p.click('#atlas-ficha [data-no="subsidio-desemprego"]')
    assert "O valor máximo é 2,5 vezes o IAS." in p.locator("#atlas-ficha").inner_text()
    assert not erros


def test_situacao_area_e_regresso(abrir):
    p, erros = abrir()
    painel = p.locator("#atlas-corpo")
    assert painel.is_hidden()
    p.click('[data-chip="s-desemprego"]')
    assert _titulo(p) == "Fiquei desempregado" and p.locator("#atlas-pega").inner_text() == "Voltar ao mapa"
    assert "não chega para teres direito" in painel.inner_text()
    assert _estado(p) == "A mostrar: Fiquei desempregado."  # também se ouve
    p.click('#atlas-ficha [data-no="subsidio-desemprego"]')
    assert _titulo(p) == "Subsídio de desemprego"
    p.click("#atlas-pega")
    assert painel.is_hidden() and p.evaluate("AtlasDireitos.estado.sel") is None
    p.click('[data-por="area"]')
    p.click('[data-chip="incapacidade"]')
    assert _titulo(p) == "Incapacidade"
    assert p.locator('[data-chip="incapacidade"]').get_attribute("aria-pressed") == "true"
    p.keyboard.press("Escape")
    assert painel.is_hidden() and not erros


def test_procurar(abrir):
    p, erros = abrir()
    p.fill("#atlas-pesquisa", "inclusao")  # sem acentos também encontra
    p.click("#atlas-resultados button")
    assert _titulo(p) == "Prestação Social para a Inclusão"
    assert "só com incapacidade de 80%" in p.locator("#atlas-ficha").inner_text().lower()
    p.keyboard.press("Escape")
    p.fill("#atlas-pesquisa", "zzz")
    assert p.locator("#atlas-resultados").inner_text() == "Sem resultados neste mapa."
    assert not erros


def test_linha_do_tempo_com_o_teclado(abrir):
    p, erros = abrir(ecra=COMPUTADOR)
    fita = p.locator("#atlas-fita")
    fita.focus()
    p.keyboard.press("ArrowLeft")
    assert fita.get_attribute("aria-valuetext") == "23 de dezembro de 2026: Idade da reforma: 67 anos em 2028"
    p.keyboard.press("ArrowLeft")
    assert fita.get_attribute("aria-valuetext").startswith("21 de dezembro de 2026")
    p.keyboard.press("Home")
    assert fita.get_attribute("aria-valuenow") == "1" and _titulo(p) == "29 de dezembro de 2025"
    p.click("#atlas-rever")
    assert p.locator("#atlas-rever").inner_text() == "Parar"
    assert _estado(p) == "A rever: 29 de dezembro de 2025."
    p.click("#atlas-rever")
    assert p.locator("#atlas-rever").inner_text() == "Rever" and not erros


def test_ligacao_direta_e_ecra_inteiro(abrir):
    p, erros = abrir("#dl166")
    assert _titulo(p) == "DL 166/2026"
    p.keyboard.press("Escape")
    assert "#" not in p.url
    p.click("#atlas-cheio")
    assert p.evaluate("(r => [r.top, r.height])(document.getElementById('atlas').getBoundingClientRect())") == [0, TELEMOVEL["height"]]
    p.keyboard.press("Escape")
    assert p.evaluate("document.getElementById('atlas').getBoundingClientRect().top") > 0 and not erros


@pytest.mark.parametrize("no", ["s-desemprego", "s-reforma", "psu", "ias", "constituicao"])
@pytest.mark.parametrize("ecra", [TELEMOVEL, COMPUTADOR], ids=["telemovel", "computador"])
@pytest.mark.parametrize("vista", ["#atlas-3d", "#atlas-plano"], ids=["3d", "plano"])
def test_o_que_se_escolhe_cabe_no_ecra(abrir, no, ecra, vista):
    """A câmara enquadra o nó escolhido e tudo a que está ligado, sem ficar nada debaixo do painel."""
    p, _ = abrir(ecra=ecra, reduced_motion="reduce")
    p.click(vista)
    p.evaluate("id => AtlasDireitos.abre(id)", no)
    _sossega(p)
    fora = p.evaluate("""() => {
        const S = AtlasDireitos.estado, t = S.W < 820, larg = t ? S.W : S.W - 340, alto = t ? S.H * .44 : S.H - S.pe;
        return [...S.foco].filter(n => !n.cume && (S.sel.cume ? 0 : n.sx < 4 || n.sx > larg - 4 || n.sy < 4 || n.sy > alto - 4)).map(n => n.id + ' ' + [n.sx, n.sy].map(Math.round));
    }""")
    assert not fora


@pytest.mark.parametrize("largura", [320, 360, 390, 768, 820, 1024, 1100, 1240, 1419, 1440])
def test_comandos_dentro_do_ecra_e_sem_se_taparem(abrir, largura):
    p, erros = abrir(ecra={"width": largura, "height": 800})
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    problemas = p.evaluate("""() => {
        const l = ['.atlas-topo h1', '#atlas-estado', '.atlas-procura', '.atlas-cmd', '.atlas-pe', innerWidth < 820 ? '.atlas-pega' : '#atlas-mudancas-titulo']
            .map(s => [s, document.querySelector(s).getBoundingClientRect()]);
        document.querySelectorAll('.atlas-cmd button').forEach(b => { if (b.offsetParent) l.push([b.id, b.getBoundingClientRect()]); });
        const mal = l.filter(x => x[1].left < 0 || x[1].right > innerWidth + .5).map(x => x[0] + ' fora');
        l.slice(0, 6).forEach((a, i) => l.slice(i + 1, 6).forEach(b => {
            if (Math.min(a[1].right, b[1].right) - Math.max(a[1].left, b[1].left) > 1 && Math.min(a[1].bottom, b[1].bottom) - Math.max(a[1].top, b[1].top) > 1) mal.push(a[0] + ' tapa ' + b[0]);
        }));
        document.querySelectorAll('#atlas button').forEach(b => { const r = b.getBoundingClientRect(); if (b.offsetParent && r.height < 38) mal.push((b.id || b.textContent) + ' baixo'); });
        return mal;
    }""")
    assert not problemas and not erros


def test_so_o_filme_anda_sozinho(abrir):
    p, _ = abrir(ecra=COMPUTADOR)
    p.click("#atlas-3d")
    p.wait_for_function("!AtlasDireitos.camara.voo && performance.now() > AtlasDireitos.camara.parado")
    rumo = p.evaluate("AtlasDireitos.camara.yaw")
    p.wait_for_timeout(500)
    assert p.evaluate("AtlasDireitos.camara.yaw") == rumo
    p.click("#atlas-filme")
    p.wait_for_function("r => AtlasDireitos.camara.yaw !== r", arg=rumo)


def test_movimento_reduzido_nao_anima(abrir):
    p, erros = abrir(reduced_motion="reduce")
    _sossega(p)
    um = p.evaluate("document.getElementById('atlas-tela').toDataURL()")
    p.wait_for_timeout(500)
    assert um == p.evaluate("document.getElementById('atlas-tela').toDataURL()")
    assert p.locator("#atlas-pausa").get_attribute("aria-label") == "Animar o mapa"
    assert p.locator("#atlas-3d").get_attribute("aria-pressed") == "true" and not erros


def test_parar_para_mesmo(abrir):
    p, _ = abrir(ecra=COMPUTADOR)
    p.click("#atlas-pausa")
    _sossega(p)
    um = p.evaluate("AtlasDireitos.estado.quadros")
    p.wait_for_timeout(500)
    assert p.evaluate("AtlasDireitos.estado.quadros") == um and p.locator("#atlas-pausa").inner_text() == "Animar"


def test_sem_canvas_fica_o_texto(abrir):
    p, erros = abrir(antes="HTMLCanvasElement.prototype.getContext = () => null")
    assert p.locator("#atlas-tudo-corpo [data-no]").count() == len(NOS)
    assert p.locator("#atlas-lista").is_visible() and p.locator('#atlas-tudo-corpo [data-no="psu"]').is_visible()
    p.click('[data-chip="s-doenca"]')
    assert _titulo(p) == "Estou doente e não posso trabalhar" and not erros


def test_cena_em_webgl_compila_e_desenha(abrir):
    """Os programas da cena compilam e a imagem tem montanha, céu e luz: nunca fica preta nem de uma só cor."""
    p, erros = abrir(antes="window.ATLAS = {forca: true, nivel: 3}", ecra={"width": 480, "height": 640})
    p.wait_for_function("document.getElementById('atlas').dataset.cena === 'webgl'", timeout=60000)
    p.wait_for_function("AtlasDireitos.estado.nos.every(n => n.vida > .8)", timeout=60000)
    cores = p.evaluate("""() => new Promise(feito => {
        const c = AtlasDireitos.cena(), desenha = c.quadro, tela = document.getElementById('atlas-cena');
        c.quadro = d => {
            desenha(d); // a imagem só se pode ler logo a seguir a ser desenhada
            const k = document.createElement('canvas'); k.width = k.height = 40;
            const x = k.getContext('2d'); x.drawImage(tela, 0, 0, 40, 40);
            const p = x.getImageData(0, 0, 40, 40).data, s = new Set(); let verde = 0, luz = 0;
            for (let i = 0; i < p.length; i += 4) { s.add(p[i] >> 3 | (p[i + 1] >> 3) << 5 | (p[i + 2] >> 3) << 10); verde += p[i + 1] - p[i]; luz = Math.max(luz, p[i + 1]); }
            c.quadro = desenha; feito([s.size, verde / 1600, luz]);
        };
    })""")
    assert cores[0] > 60 and cores[1] > 4 and cores[2] > 120, cores
    assert not erros


@pytest.mark.parametrize("ecra", [TELEMOVEL, COMPUTADOR], ids=["telemovel", "computador"])
def test_axe_com_ficha_alteracao_e_legenda(abrir, ecra):
    p, _ = abrir(ecra=ecra, reduced_motion="reduce")
    p.add_script_tag(path=str(RAIZ / "tests" / "vendor" / "axe-core" / "axe.min.js"))
    axe = "async () => (await axe.run(document.getElementById('atlas'))).violations.map(v => v.id + ': ' + v.nodes.map(n => n.target).join(' '))"
    passos = {
        "entrada": lambda: None,
        "situação": lambda: p.click('[data-chip="s-filho"]'),
        "alteração": lambda: p.evaluate("document.querySelector('#atlas-lista [data-ev=dl166]').click()"),
        "legenda": lambda: p.evaluate("document.getElementById('atlas-ler').click()"),
        "mapa em texto": lambda: p.click("#atlas-legenda .atlas-guia"),
    }
    for nome, passo in passos.items():
        passo()
        assert not p.evaluate(axe), nome
    assert p.locator("#atlas-tudo-corpo [data-no]").count() == len(NOS) and p.locator("#atlas-tudo-corpo").is_visible()
