"""Atlas dos direitos (atlas.html): integridade de data/atlas.json e comportamento no navegador.

O Chromium dos testes não tem placa gráfica, por isso a página desenha em 2D; `ATLAS.forca` obriga ao WebGL2.

Cada texto passa por provas diferentes, que não se substituem: a frase existe no guia (`frase`), a lei foi lida no Diário da
República (`lei` e `leis`), as condições que a lei pede estão todas ditas (`CONDICOES`), a publicação não se confunde com o
início dos efeitos (`efeitos`), o regime de passagem diz o antes e o depois (`transicao`) e um valor de ensaio nunca passa por
oficial (`ensaio`)."""
import datetime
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
LEIS = DADOS["leis"]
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
    """Um fio contínuo só existe se o guia citado disser o diploma (e o artigo) que a justifica."""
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
    # o último dia dos pedidos é a véspera da mudança: confirma-o a prova da passagem
    *[((n["id"] + "-passagem", (n["transicao"]["antes"] + " " + n["transicao"]["depois"]).replace("30 de dezembro de 2026", "")), "psu-quando-entra-em-vigor.html")
      for n in NOS.values() if n.get("transicao")],
], ids=lambda v: v[0] if isinstance(v, tuple) else "")
def test_numeros_do_mapa_estao_no_guia(quem, pagina):
    """Valores, percentagens, idades, prazos e datas do mapa: os mesmos do guia para onde ele manda."""
    texto = _texto(pagina).replace("\u00a0", " ").replace(" %", "%")
    padrao = r"\d[\d.]*,\d{2} €|\d+%|\d+ anos e \d+ meses|\d+ anos(?! e)|\d+ (?:dias|meses)|\d+ de [a-zç]+ de \d{4}"
    for numero in re.findall(padrao, quem[1]):
        curto = numero.removesuffix(" anos") if numero.endswith(" anos") else numero
        assert re.search(rf"(?<![\d,]){re.escape(curto)}", texto), f"{quem[0]}: «{numero}» não está em {pagina}. Se o guia tem valores novos, falta a alteração em `eventos`."


# «Regulado por» só diz que o guia cita a lei, o que a prova do diploma já confirma
PRESOS = [n for n in NOS.values() if n["pagina"] and n["tipo"] != "diploma"] + [a for a in ARESTAS.values() if a["base"] == "documentada" and a["tipo"] != "REGULATED_BY"]


@pytest.mark.parametrize("o", PRESOS, ids=lambda o: o["id"])
def test_texto_do_mapa_preso_a_frase_do_guia(o):
    """Quando o guia muda (o IAS novo, a PSU em janeiro), a frase sai de lá e o mapa tem de mudar no mesmo PR."""
    texto = o.get("desc") or o["nota"] or f"{NOS[o['de']]['nome']} → {NOS[o['para']]['nome']}"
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


# ---------------------------------------------------------------- rigor legal
def _alteradas(ev):
    """As leis que uma alteração muda."""
    return {n for n in ev["nos"] if NOS[n]["tipo"] == "diploma"} | {ARESTAS[a]["de"] for a in ev["arestas"] if ARESTAS[a]["tipo"] == "AMENDED_BY"}


def test_cada_apoio_e_condicao_diz_a_lei_e_o_dia_em_que_foi_lida():
    for n in NOS.values():
        if n["tipo"] in ("prestacao", "direito", "requisito"):
            assert n.get("lei"), f"{n['id']}: falta a lei"
        for x in n.get("lei", []):
            assert LEIS[x["id"]]["lida"], f"{n['id']}: {x['id']} sem o dia em que foi lida"
            assert re.fullmatch(r"\d+\.º(-[A-Z])?((, \d+\.º(-[A-Z])?)* [ea] \d+\.º(-[A-Z])?)?", x["artigos"]), (n["id"], x["artigos"])
        if n["tipo"] == "diploma" and not n.get("cume"):
            assert LEIS[n["id"]]["nome"] in n["desc"], n["id"]
    for k, lei in LEIS.items():
        assert lei["url"].startswith("https://diariodarepublica.pt/dr/"), k
        assert "lida" not in lei or datetime.date.fromisoformat(lei["lida"]) <= datetime.date.fromisoformat(DADOS["revisto"]), k


def test_lei_alterada_volta_a_ser_lida():
    """Uma alteração a uma lei obriga a reler os textos que se apoiam nela: `lida` nunca é anterior à alteração."""
    for ev in EVENTOS.values():
        for lei in _alteradas(ev) & {k for k in LEIS if "lida" in LEIS[k]}:
            assert LEIS[lei]["lida"] >= ev["data"], f"«{ev['id']}» mudou {LEIS[lei]['nome']}: relê os textos do mapa que a citam e acerta `lida`"


# O que cada texto tem de dizer para não prometer mais do que a lei: o termo e o artigo de onde vem, lido no Diário da República
CONDICOES = {
    "subsidio-desemprego": {"dl220 2.º": ["sem o querer", "inscrito no centro de emprego"], "dl220 22.º": ["descontos suficientes"]},
    "majoracao-desemprego": {"dl220 28.º-A": ["filhos a cargo", "os dois do casal", "monoparental", "É preciso pedir"]},
    "social-desemprego": {"dl220 7.º": ["esgotou o subsídio de desemprego"], "dl220 22.º": ["descontos que não chegam"], "dl220 24.º": ["rendimentos baixos"]},
    "psu": {"dl166 4.º": ["18 anos", "Em regra"], "dl166 8.º": ["vive em Portugal", "rendimentos e bens"]},
    "rsi": {"dl166 57.º": ["rendimentos muito baixos"]},
    "assistencia-filhos": {"dl91 19.º": ["ao mesmo tempo"]},
    "social-parental": {"dl91 3.º": ["rendimentos baixos", "sem descontos suficientes"]},
    "pensao-invalidez": {"dl187 14.º": ["incapacidade permanente"], "dl187 16.º": ["descontou"]},
    "psi": {"dl126a 15.º": ["vive em Portugal", "60% ou mais", "com atestado", "nem sempre chega", "em regra", "antes dos 55 anos", "80% ou mais"]},
    "complemento-dependencia": {"dl265 2.º": ["pensão de velhice, de invalidez ou de sobrevivência", "outro caso previsto na lei"],
                                "dl265 3.º": ["ajuda de outra pessoa", "tem de ser reconhecida"], "dl265 12.º": ["Não se junta a rendimentos de trabalho"]},
    "cuidador": {"dr1 6.º": ["cuidador informal principal", "Não pode ter trabalho pago"], "p100 2.º": ["rendimentos abaixo do limite"]},
    "pensao-velhice": {"dl187 19.º": ["15 anos civis"], "dl187 20.º": ["idade da reforma", "regras próprias"]},
    "antecipada-longas": {"dl187 21.º-A": ["60 anos", "48 anos civis", "descontos registados", "começou a descontar antes dos 17", "46", "bonificado", "não entra"]},
    "g-360": {"dl220 22.º": ["por conta de outrem", "com descontos", "nos 24 meses antes", "se for preciso", "trabalho independente"],
              "dl220 23.º": ["já usados noutro subsídio de desemprego não contam"], "dr1a 72.º": ["subsídio de doença ou parental"]},
    "g-90": {"dl220 72.º": ["recebes durante menos tempo"]},
    "g-6meses-doenca": {"dl28 9.º": ["seguidos ou não"], "dl28 12.º": ["por conta de outrem", "12 dias"]},
    "g-6meses-parental": {"dl91 25.º": ["em regra", "seguidos ou não"]},
    "g-invalidez": {"dl187 16.º": ["3 na invalidez absoluta", "5 na relativa"]},
    "amim60": {"dl126a 15.º": ["Sozinho, não dá direito"]},
    "carreira": {"dl187 12.º": ["menos de 120 dias", "não conta sozinho"]},
}


@pytest.mark.parametrize("no", CONDICOES)
def test_texto_diz_as_condicoes_que_a_lei_pede(no):
    citados = {f"{x['id']} {a}" for x in NOS[no]["lei"] for a in re.findall(r"\d+\.º(?:-[A-Z])?", x["artigos"])}
    # «14.º a 16.º» também cita o 15.º
    citados |= {f"{x['id']} {a}.º" for x in NOS[no]["lei"] for i, f in re.findall(r"(\d+)\.º a (\d+)\.º", x["artigos"]) for a in range(int(i), int(f))}
    for artigo, termos in CONDICOES[no].items():
        assert artigo in citados, f"{no}: «{artigo}» não está em `lei`"
        for termo in termos:
            assert termo in NOS[no]["desc"], f"{no}: falta «{termo}», que vem de {artigo}"


def test_nenhum_texto_promete_um_direito():
    """Nem dá por feito o que só a Segurança Social pode dizer: a lei manda passar para a PSU, não diz que já passou."""
    for n in NOS.values():
        texto = f"{n['desc']} {n.get('transicao', '')}"
        assert not re.search(r"\btens direito\b|automátic|garantido|\b(passaram|já passou|foram convertid|já está a ser pag)", texto), n["id"]


SEM_EFEITOS = {  # publicadas sem data de efeitos no mapa, e porquê
    "idade-2026": "o ano está no título", "idade-2027": "o ano está no título",
    "amim-2025": "regras do pedido, sem data própria", "amim-atrasos": "ordem aos serviços, sem data própria",
}


def test_publicacao_e_efeitos_nunca_se_confundem():
    for ev in EVENTOS.values():
        datetime.date.fromisoformat(ev["data"])
        if ev["estado"] != "confirmada":
            assert ev["efeitos"] is None, f"{ev['id']}: sem publicação não há data de efeitos"
        elif ev["efeitos"]:
            datetime.date.fromisoformat(ev["efeitos"])
        else:
            assert ev["id"] in SEM_EFEITOS, f"{ev['id']}: diz em `efeitos` o dia em que se aplica"


def test_so_os_apoios_que_acabam_tem_prazo_para_pedir():
    """`ate` numa ligação aparece como «Pedidos novos só até…»: só serve para um apoio que a lei fecha a pedidos novos."""
    assert {a["para"] for a in ARESTAS.values() if a["ate"]} == {"social-desemprego", "social-parental"}


def test_passagem_para_a_psu_nos_dois_lados_da_data():
    """Na véspera e no próprio dia, o mapa diz a mesma lei: quem pede de novo, quem já recebe e o que aparece em cada situação."""
    lei = EVENTOS["dl166"]
    com = {n["id"]: n["transicao"] for n in NOS.values() if n.get("transicao")}
    assert {k for k, t in com.items() if t.get("acaba")} == {"rsi", "social-desemprego", "social-parental"} and "psu" in com
    vespera = (datetime.date.fromisoformat(lei["efeitos"]) - datetime.timedelta(1)).isoformat()
    for k, t in com.items():
        assert t["data"] == lei["efeitos"], k
        assert t["frase"] in _texto(NOS[k]["pagina"]), k
        for texto in (t["antes"], t["depois"]):
            assert _por_extenso(t["data"]) in texto, k
        if not t.get("acaba"):
            continue
        assert re.search(r"Quem já os? recebe\b", t["antes"]) and re.search(r"quem já os? recebia\b", t["depois"], re.I), f"{k}: e quem já recebe?"
        assert re.match(rf"Só se podem? pedir até {_por_extenso(vespera)}\.", t["antes"]) and re.search(r"já não se podem? pedir", t["depois"]), k
        troca = ARESTAS[f"psu--REPLACES--{k}"]
        assert troca["desde"] == t["data"] and troca["artigo"].rstrip(".º") in str([x["artigos"] for x in NOS[k]["lei"]]), k
        for a in ARESTAS.values():
            if a["para"] == k and NOS[a["de"]]["tipo"] == "situacao":
                assert a["ate"] == vespera, a["id"]
                assert ARESTAS[f"{a['de']}--RELATED_TO--psu"]["desde"] == t["data"], a["de"]
    # o rendimento social passa para a PSU (artigo 57.º); os subsídios sociais em curso acabam no fim do prazo (artigo 61.º)
    assert "sem pedir" in com["rsi"]["antes"] and "sem ser preciso pedir" in com["rsi"]["depois"]
    # um pedido entregue a tempo e ainda sem resposta: o decreto-lei não o diz, e o mapa não inventa
    for k in ("social-desemprego", "social-parental"):
        assert "até ao fim do prazo" in com[k]["antes"] and "tem de pedir a Prestação Social Única" in com[k]["depois"]
        assert "ainda esperas resposta, confirma na Segurança Social" in com[k]["depois"]


def test_ias_de_2027_so_entra_com_a_portaria_e_o_guia():
    """A previsão do guia nunca passa para o mapa. Um valor novo sem diploma no site faz falhar as provas das alterações."""
    assert "ensaio" not in DADOS, "dados de ensaio não se publicam"
    previsto = re.search(r"valor previsto de (\d+,\d{2}) €", _texto("ias-2027.html"))
    if previsto:  # enquanto o guia só tiver a previsão
        assert previsto.group(1) not in json.dumps(DADOS, ensure_ascii=False), "a previsão do IAS não é um valor oficial"
        assert max(e["efeitos"] for e in EVENTOS.values() if e["de"] == "ias") == "2026-01-01"
    inventado = {"id": "ias-2027", "data": "2026-12-30", "fonte": "Portaria n.º 999/2026/1", "pagina": "ias-2027.html", "artigo": None}
    with pytest.raises(AssertionError, match="não cita 999/2026/1"):
        test_alteracao_publicada_tem_o_diploma_e_a_data_no_site(inventado)


# ---------------------------------------------------------------- no Google e no resto do site
def test_pagina_aberta_ao_google_com_a_data_da_ultima_revisao():
    sopa = BeautifulSoup((RAIZ / "atlas.html").read_text(encoding="utf-8"), "html.parser")
    assert sopa.find("meta", attrs={"name": "robots"})["content"] == "index, follow"
    ficha = next(b for b in (json.loads(s.string) for s in sopa.find_all("script", type="application/ld+json")) if b["@type"] == "WebPage")
    assert ficha["name"] == sopa.title.string and ficha["description"] == sopa.find("meta", attrs={"name": "description"})["content"]
    assert f"Verificado a {_por_extenso(DADOS['revisto'])} pela redação" in _texto("atlas.html"), "a data à vista é a de `revisto`"
    assert DADOS["revisto"] <= ficha["dateModified"]


@pytest.mark.parametrize("guia", sorted({n["pagina"] for n in NOS.values() if n["pagina"]}))
def test_guia_liga_de_volta_ao_mapa(guia):
    """Do mapa vai-se ao guia e do guia ao mapa, sempre a um nó que existe (`atlas` em data/clusters.json)."""
    destinos = re.findall(r'href="/atlas\.html#([^"]+)"', (RAIZ / guia).read_text(encoding="utf-8"))
    assert destinos, f"{guia} está no mapa e não lhe liga: falta `atlas` em data/clusters.json"
    assert set(destinos) <= set(NOS), guia


def test_pagina_inicial_leva_ao_mapa():
    faixa = BeautifulSoup((RAIZ / "index.html").read_text(encoding="utf-8"), "html.parser").select_one("main .atlas-banda")
    assert faixa.a["href"] == "/atlas.html" and faixa.h2.get_text() == "Atlas dos direitos"
    assert faixa.img["loading"] == "lazy" and faixa.img["alt"] == "" and (RAIZ / faixa.img["src"].lstrip("/")).is_file()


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
            # Só isto. «--use-angle=swiftshader» passa todo o desenho da página, e não só o WebGL, para uma placa simulada: no CI,
            # estes testes chegaram a demorar onze minutos e a suite passou do limite
            args=["--enable-unsafe-swiftshader"],
        )
        yield b
        b.close()


TELEMOVEL = {"width": 390, "height": 800}
COMPUTADOR = {"width": 1280, "height": 800}


@pytest.fixture
def abrir(navegador, site):
    contextos = []

    # em 2D e parado, para os testes não andarem à espera do desenho; os que tratam do movimento pedem-no
    def _abrir(ancora="", quando="2026-12-23T12:00:00Z", antes="window.ATLAS = {gl: false, parado: true, nivel: 2}", ecra=TELEMOVEL, dados=None, espera=True, **contexto):
        c = navegador.new_context(viewport=ecra, **contexto)
        contextos.append(c)
        pagina = c.new_page()
        erros = []
        pagina.on("pageerror", lambda e: erros.append(str(e)))
        # as ligações a outros sites estão cortadas de propósito; tudo o resto é erro
        pagina.on("console", lambda m: erros.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text else None)
        pagina.route(re.compile(r"^https?://(?!127\.0\.0\.1)"), lambda r: r.abort())
        if dados is not None:
            pagina.route("**/data/atlas.json", lambda r: r.fulfill(body=dados, content_type="application/json"))
        pagina.clock.set_fixed_time(quando)
        pagina.add_init_script("try { localStorage.setItem('td_consentimento', 'recusado') } catch (e) {}")
        pagina.add_init_script(antes)
        pagina.goto(f"{site}/atlas.html{ancora}")
        if espera:
            pagina.wait_for_selector("#atlas[data-pronto]")
        return pagina, erros

    yield _abrir
    for c in contextos:
        c.close()


def _titulo(p):
    return p.locator("#atlas-ficha h2").inner_text()


def _dia(p):
    return p.locator("#atlas-dia > h3").inner_text()


def _abre_mudancas(p):
    """O painel está fechado à partida: abre-se em «O que mudou»."""
    p.click("#atlas-pega")
    p.wait_for_selector("#atlas-mudancas-titulo", state="visible")
    p.evaluate("Promise.all(document.getAnimations().map(a => a.finished.catch(() => 0))).then(() => 0)")  # o painel acabou de deslizar


def _fechado(p):
    p.wait_for_selector("#atlas-corpo", state="hidden")
    return True


def _quadros(p):
    return p.evaluate("AtlasDireitos.estado.quadros")


def _sossega(p):
    """Espera até o mapa deixar de desenhar. Num computador lento demora mais."""
    antes = -1
    for _ in range(60):
        agora = _quadros(p)
        if agora == antes:
            return
        antes = agora
        p.wait_for_timeout(500)
    raise AssertionError("o mapa não pára de desenhar")


def _com_foco(p):
    return p.evaluate("(e => e.id || e.dataset.chip || e.textContent.trim())(document.activeElement)")


def _painel_assenta(p):
    """O painel acabou de deslizar e o mapa já viu onde ele ficou."""
    p.wait_for_timeout(550)
    p.evaluate("passa(1500, 25)")


# Um relógio que só anda quando se manda: `passa(ms, passo)` faz passar o tempo com uma imagem de `passo` em `passo` ms
RELOGIO = """;(() => {
    let agora = 1000, fila = [], n = 0;
    performance.now = () => agora;
    window.requestAnimationFrame = f => (fila.push(f), ++n);
    window.passa = (ms, passo) => {
        const fim = agora + ms - .01, antes = window.AtlasDireitos ? AtlasDireitos.estado.quadros : 0;
        while (agora < fim) { agora += passo; const l = fila; fila = []; l.forEach(f => f(agora)); }
        return AtlasDireitos.estado.quadros - antes;
    };
})()"""
# as mesmas contas, sem pintar: para quando só interessa o ritmo ou o sítio das coisas
SEM_TINTA = """;['stroke', 'fill', 'fillText', 'strokeText', 'drawImage', 'fillRect', 'clearRect'].forEach(k => { CanvasRenderingContext2D.prototype[k] = () => {}; })"""


def _estado(p):
    return p.locator("#atlas-estado").text_content().replace("\u00a0", " ")


def _com_uma_lei_por_publicar():
    """A licença parental como estava antes de sair: promulgada a 21/12/2026, por publicar. Hoje nenhuma lei do mapa está assim."""
    d = json.loads(json.dumps(DADOS))
    ev = next(e for e in d["eventos"] if e["id"] == "parental-2027")
    ev.update(data="2026-12-21", efeitos=None, estado="por-publicar", titulo="Licença parental: lei promulgada, por publicar",
              resumo="Ainda não está em vigor.", antes=None, fonte="Promulgação de 21/12/2026")
    d["eventos"].sort(key=lambda e: e["data"], reverse=True)
    return json.dumps(d)


def _publicadas_ate(dia):
    return {k: e for k, e in EVENTOS.items() if e["data"] <= dia}


def test_periodo_conta_as_publicadas_e_separa_as_que_faltam_publicar(abrir):
    p, erros = abrir(ecra=COMPUTADOR, dados=_com_uma_lei_por_publicar())
    assert _estado(p) == "12 alterações nos últimos 12 meses · 1 por publicar."
    _abre_mudancas(p)
    p.click('[data-janela="30"]')
    assert _estado(p) == "1 alteração nos últimos 30 dias · 1 por publicar."
    p.click('[data-janela="0"]')
    # a lei por publicar do ensaio ocupa o lugar de «parental-2027», publicada a 30 de dezembro
    assert p.locator("#atlas-lista [data-ev]").count() == len(_publicadas_ate("2026-12-30"))
    assert p.locator("#atlas-lista .por-publicar").all_inner_texts() == [
        "21 dez\n2026\nLicença parental: lei promulgada, por publicar\nPor publicar: ainda não está em vigor"]
    assert not erros


def test_periodo_sem_alteracoes_tem_mensagem_neutra(abrir):
    p, erros = abrir(quando="2026-07-15T12:00:00Z", ecra=COMPUTADOR)
    _abre_mudancas(p)
    p.click('[data-janela="30"]')
    assert _estado(p) == "Sem alterações nos últimos 30 dias."
    assert p.locator("#atlas-lista").inner_text() == "Este mapa não regista alterações neste período."
    assert p.locator("#atlas-fita").get_attribute("aria-valuetext") == "Sem alterações neste período"
    p.click("#atlas-rever")
    assert p.locator("#atlas-rever").inner_text() == "Rever" and not erros


def test_o_futuro_nunca_aparece(abrir):
    """Uma alteração com data posterior a hoje não entra no mapa, nem na ficha do apoio."""
    p, _ = abrir(quando="2026-08-01T12:00:00Z", ecra=COMPUTADOR)
    _abre_mudancas(p)
    p.click('[data-janela="0"]')
    assert p.locator('#atlas-lista [data-ev="dl166"]').count() == 0
    p.evaluate("AtlasDireitos.abre('psu')")
    assert p.locator("#atlas-ficha [data-ev]").count() == 0


LUZ = "AtlasDireitos.estado.cometas.filter(c => String(c.cor) === '205,239,106').length"


def test_so_o_que_foi_publicado_larga_luz(abrir):
    p, erros = abrir(ecra=COMPUTADOR, dados=_com_uma_lei_por_publicar())
    _abre_mudancas(p)
    p.click('#atlas-lista [data-ev="parental-2027"]')
    assert _dia(p) == "21 de dezembro de 2026" and p.evaluate(LUZ) == 0
    assert "ainda não está em vigor" in p.locator("#atlas-dia").inner_text()
    p.get_by_role("button", name="Ver todas as alterações").click()
    p.click('#atlas-lista [data-ev="dl166"]')
    assert p.evaluate(LUZ) > 0
    ficha = p.locator("#atlas-dia").inner_text()
    for t in ("Decreto-Lei n.º 166/2026", "Publicação em Diário da República: 13/08/2026", "Produz efeitos a 31/12/2026", "Antes:"):
        assert t in ficha
    assert not erros


def test_a_psu_entra_sozinha_no_dia_em_que_comeca(abrir):
    """Sem mexer em nada: na véspera não está lá; à meia-noite de Lisboa, aparece e acende o mapa."""
    p, _ = abrir(quando="2026-12-30T23:59:00Z", ecra=COMPUTADOR)
    assert p.locator('#atlas-lista [data-ev$="-comeca"]').count() == 0
    p, erros = abrir(quando="2026-12-31T00:01:00Z", ecra=COMPUTADOR)
    _abre_mudancas(p)
    comecam = [e["comeca"] for e in EVENTOS.values() if e.get("comeca")]
    assert p.locator('#atlas-lista [data-ev$="-comeca"] span b').all_inner_texts() == comecam
    # no mesmo dia saíram também os valores de 2027
    primeiras = p.locator("#atlas-lista [data-ev]").evaluate_all("l => l.map(b => b.dataset.ev)")[:3]
    assert set(primeiras) == {"dl166-comeca", "ias-2027", "pensoes-2027"}
    assert _estado(p) == "13 alterações nos últimos 12 meses."
    p.click('#atlas-lista [data-ev="dl166-comeca"]')
    assert _dia(p) == "31 de dezembro de 2026" and p.evaluate(LUZ) > 0
    assert "Publicação em Diário da República: 13/08/2026. Produz efeitos a 31/12/2026." in p.locator("#atlas-dia").inner_text()
    p.evaluate("AtlasDireitos.abre('psu')")
    assert p.locator("#atlas-ficha [data-ev] span b").all_inner_texts()[1:] == ["Começa a Prestação Social Única", "Publicada a Prestação Social Única"]  # o 1.º é o IAS de 2027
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
    assert _fechado(p) and p.evaluate("AtlasDireitos.estado.sel") is None
    p.click('[data-por="area"]')
    p.click('[data-chip="incapacidade"]')
    assert _titulo(p) == "Incapacidade"
    assert p.locator('[data-chip="incapacidade"]').get_attribute("aria-pressed") == "true"
    p.keyboard.press("Escape")
    assert _fechado(p) and not erros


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
    """A linha do tempo continua à mão, e com o foco, enquanto se anda de dia em dia."""
    p, erros = abrir(ecra=COMPUTADOR, dados=_com_uma_lei_por_publicar())
    _abre_mudancas(p)
    fita = p.locator("#atlas-fita")
    fita.focus()
    p.keyboard.press("ArrowLeft")
    assert fita.get_attribute("aria-valuetext") == "23 de dezembro de 2026: Idade da reforma: 67 anos em 2028"
    assert _dia(p) == "23 de dezembro de 2026" and _com_foco(p) == "atlas-fita"
    p.keyboard.press("ArrowLeft")
    assert fita.get_attribute("aria-valuetext").startswith("21 de dezembro de 2026")
    p.keyboard.press("Home")
    assert fita.get_attribute("aria-valuenow") == "1" and _dia(p) == "29 de dezembro de 2025"
    p.click("#atlas-rever")
    assert p.locator("#atlas-rever").inner_text() == "Parar"
    assert _estado(p) == "A rever: 29 de dezembro de 2025."
    p.click("#atlas-rever")
    assert p.locator("#atlas-rever").inner_text() == "Rever" and not erros


def test_ligacao_direta_e_ecra_inteiro(abrir):
    p, erros = abrir("#dl166")
    assert _titulo(p) == "DL 166/2026"
    p.keyboard.press("Escape")
    assert "#" not in p.url and _fechado(p)
    p.click("#atlas-mais")
    p.click("#atlas-cheio")
    p.wait_for_function("(r => r.top === 0 && r.height === innerHeight)(document.getElementById('atlas').getBoundingClientRect())")
    p.keyboard.press("Escape")
    p.wait_for_function("document.getElementById('atlas').getBoundingClientRect().top > 0")
    assert not erros


def test_desistir_do_ecra_inteiro_antes_de_ele_chegar(abrir):
    """O navegador só o dá uns instantes depois de pedido. Quem já carregou em Escape volta à página, não fica lá preso."""
    p, erros = abrir(antes="""
        window.ATLAS = {gl: false, parado: true, nivel: 2};
        const pede = Element.prototype.requestFullscreen;
        window.chegou = 0;
        Element.prototype.requestFullscreen = function (o) {
            return new Promise(f => setTimeout(f, 500)).then(() => pede.call(this, o)).then(() => { chegou = 1; });
        };""")
    p.click("#atlas-mais")
    p.click("#atlas-cheio")
    p.keyboard.press("Escape")
    p.wait_for_function("chegou")
    p.wait_for_function("!document.fullscreenElement && document.getElementById('atlas').getBoundingClientRect().top > 0", timeout=5000)
    assert p.get_attribute("#atlas-cheio", "aria-pressed") == "false" and not erros


@pytest.mark.parametrize("ecra", [TELEMOVEL, COMPUTADOR], ids=["telemovel", "computador"])
@pytest.mark.parametrize("plano", [False, True], ids=["relevo", "plano"])
def test_o_que_se_escolhe_junta_se_e_cabe_no_ecra(abrir, ecra, plano):
    """Qualquer nó: tudo a que está ligado fica à vista, com o nome escrito e sem ficar debaixo do painel."""
    p, _ = abrir(antes="window.ATLAS = {gl: false, parado: true, nivel: 2}" + RELOGIO + SEM_TINTA, ecra=ecra, reduced_motion="reduce")
    if plano:
        p.click("#atlas-mais")
        p.click("#atlas-plano")
    mal = p.evaluate("""() => {
        const S = AtlasDireitos.estado, mal = [];
        for (const id of [...S.por.keys()]) {
            AtlasDireitos.abre(id);
            passa(64, 16); // com movimento reduzido não há voo: quatro imagens chegam
            const t = S.W < 820, larg = t ? S.W : S.W - 400, alto = t ? S.H * .52 : S.H - 40, l = [...S.foco];
            l.filter(n => n.sx < 4 || n.sx > larg - 4 || n.sy < 4 || n.sy > alto - 4).forEach(n => mal.push(id + ': ' + n.id + ' fora do ecrã'));
            if (l.length <= 16) l.filter(n => !n.quero).forEach(n => mal.push(id + ': ' + n.id + ' sem nome'));
        }
        return mal;
    }""")
    assert not mal


@pytest.mark.parametrize("largura,altura", [(320, 568), (360, 740), (390, 800), (412, 915), (820, 1180), (1280, 800), (1920, 1080)])
def test_as_situacoes_de_vida_e_a_constituicao_tem_sempre_nome(abrir, largura, altura):
    """Por umas se começa e à volta da outra está tudo: na vista de toda a rede têm o nome escrito, mesmo com a câmara a balançar."""
    p, _ = abrir(antes="window.ATLAS = {gl: false, nivel: 2}" + RELOGIO + SEM_TINTA, ecra={"width": largura, "height": altura})
    p.add_style_tag(content=".atlas-topo p { letter-spacing: .1em }")  # há aparelhos com a letra bem mais larga do que a deste
    p.evaluate("document.fonts.ready")
    p.evaluate("passa(12000, 100)")
    for instante in range(50, 150, 10):  # uma volta inteira da câmara, vista de dez em dez segundos
        p.evaluate("t => { AtlasDireitos.estado.t = t; passa(1500, 100); }", instante)
        faltam = p.evaluate("[...AtlasDireitos.estado.por.values()].filter(n => (n.tipo === 'situacao' || n.id === 'constituicao') && !n.quero).map(n => [n.id, n.sx | 0, n.sy | 0])")
        assert not faltam


@pytest.mark.parametrize("ecra", [{"width": 412, "height": 915}, COMPUTADOR], ids=["telemovel", "computador"])
def test_os_nomes_das_areas_aparecem_e_nunca_tapam_um_no(abrir, ecra):
    """Com a câmara a balançar: quase todos escritos, nenhum em cima de um nó. O que não tem um sítio limpo espera por ele."""
    p, erros = abrir(antes="window.ATLAS = {gl: false, nivel: 2}" + RELOGIO + SEM_TINTA, ecra=ecra)
    p.evaluate("document.fonts.ready")
    p.evaluate("passa(12000, 100)")
    vistos = set()
    for _ in range(40):
        p.evaluate("passa(2000, 100)")
        nomes = dict(p.evaluate("""() => AtlasDireitos.nomes().map(([a, [x, y, w, h]]) => [a, Math.min(...AtlasDireitos.estado.nos.map(n =>
            Math.hypot(Math.max(x - n.sx, 0, n.sx - x - w), Math.max(y - n.sy, 0, n.sy - y - h))))])"""))
        assert len(nomes) >= 4 and min(nomes.values()) > 5
        vistos |= set(nomes)
    assert len(vistos) >= 5 and not erros


def test_cada_ligacao_diz_o_que_quer_dizer_e_em_que_se_baseia(abrir):
    """Todas, uma a uma: os dois lados, o sentido da relação e a lei com o artigo, ou o aviso de que só junta temas."""
    p, erros = abrir(ecra=COMPUTADOR)
    fichas = p.evaluate("""() => Object.fromEntries(AtlasDireitos.estado.lig.map(l => {
        AtlasDireitos.abreLigacao(l.id);
        return [l.id, document.getElementById('atlas-ficha').textContent.replace(/\\s+/g, ' ')];
    }))""")
    assert set(fichas) == {a for a in ARESTAS if (ARESTAS[a]["ate"] or "9") >= "2026-12-23"}
    for k, texto in fichas.items():
        a = ARESTAS[k]
        for lado in ("de", "para"):
            assert NOS[a[lado]]["nome"] in texto, k
        if a["base"] == "documentada":
            assert "Ligação com base na lei" in texto and f"Lei: {a['fonte']}" in texto and (not a["artigo"] or a["artigo"] in texto), k
            assert not a["nota"] or a["nota"] in texto, k
        elif a["tipo"] == "ADMINISTERED_BY":
            assert "Este serviço trata do apoio." in texto, k
        else:
            assert "Não quer dizer que tens direito, nem que podes acumular apoios." in texto and "Lei:" not in texto, k
        if (a["desde"] or "") > "2026-12-23":
            assert "Só a partir de " + "/".join(reversed(a["desde"].split("-"))) in texto, k
    assert not erros


def _ponto_da_ligacao(p, ligacao):
    """Um ponto do ecrã em cima de um fio, procurado como faz quem passa o rato."""
    return p.evaluate("""id => {
        const S = AtlasDireitos.estado, l = S.lig.find(x => x.id === id), tela = document.getElementById('atlas-tela'), r = tela.getBoundingClientRect();
        for (let u = .3; u < .72; u += .04) for (let d = -70; d <= 70; d += 5) {
            const x = r.left + l.a.sx + (l.b.sx - l.a.sx) * u, y = r.top + l.a.sy + (l.b.sy - l.a.sy) * u + d;
            tela.dispatchEvent(new PointerEvent('pointermove', {clientX: x, clientY: y, pointerType: 'mouse'}));
            if (S.sobreLig === l) return [x, y];
        }
        return null;
    }""", ligacao)


def test_no_mapa_escolhe_se_um_no_uma_ligacao_ou_uma_area(abrir):
    p, erros = abrir(ecra=COMPUTADOR, reduced_motion="reduce")
    _sossega(p)
    p.mouse.click(*_ponto_da_ligacao(p, "subsidio-doenca--REQUIRES--cit"))
    assert _titulo(p) == "Ligação com base na lei" and "Decreto-Lei n.º 28/2004" in p.locator("#atlas-ficha").inner_text()
    assert _estado(p).startswith("A mostrar: ligação entre Subsídio de doença e ")
    p.keyboard.press("Escape")
    assert _fechado(p)
    _sossega(p)
    x, y, w, h = p.evaluate("AtlasDireitos.nomes().find(o => o[0] === 'desemprego')[1]")
    topo = p.evaluate("document.getElementById('atlas').getBoundingClientRect().top")
    p.mouse.click(x + w / 2, topo + y + h / 2)
    assert _titulo(p) == "Desemprego"
    x, y = p.evaluate("(n => [n.sx, n.sy])(AtlasDireitos.estado.por.get('subsidio-desemprego'))")
    p.mouse.click(x, topo + y)
    assert _titulo(p) == "Subsídio de desemprego"
    p.mouse.click(120, topo + 260)  # tocar no vazio volta à rede toda
    assert _fechado(p) and p.evaluate("AtlasDireitos.estado.foco") is None and not erros


@pytest.mark.parametrize("largura,altura", [(320, 568), (360, 640), (390, 800), (768, 1024), (820, 1180), (844, 390), (1024, 768), (1100, 800), (1240, 800), (1419, 800), (1440, 900)])
def test_comandos_dentro_do_ecra_e_sem_se_taparem(abrir, largura, altura):
    p, erros = abrir(ecra={"width": largura, "height": altura})
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    medir = """() => {
        const ve = e => e && getComputedStyle(e).visibility === 'visible' && e.getBoundingClientRect().width > 1,
            caixa = e => { if (e.tagName !== 'H2') return e.getBoundingClientRect(); const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); },
            l = ['.atlas-topo h1', '.atlas-entrada a', '#atlas-visita', '#atlas-ler', '#atlas-dica', '#atlas-pesquisa', '#atlas-pausa', '#atlas-mais', '.atlas-por', '#atlas-pega b', '#atlas-mudancas-titulo', '#atlas-fecha-mudancas']
                .map(s => [s, document.querySelector(s)]).filter(x => ve(x[1])).map(x => [x[0], caixa(x[1])]);
        const mal = l.filter(x => x[1].left < 0 || x[1].right > innerWidth + .5).map(x => x[0] + ' fora');
        l.forEach((a, i) => l.slice(i + 1).forEach(b => {
            if (Math.min(a[1].right, b[1].right) - Math.max(a[1].left, b[1].left) > 1 && Math.min(a[1].bottom, b[1].bottom) - Math.max(a[1].top, b[1].top) > 1) mal.push(a[0] + ' tapa ' + b[0]);
        }));
        const chips = document.getElementById('atlas-chips'), pega = document.getElementById('atlas-pega');
        if (ve(pega) && innerWidth >= 820 && caixa(chips).right > caixa(pega).left) mal.push('as situações passam por baixo de «O que mudou»');
        document.querySelectorAll('#atlas button, #atlas .atlas-entrada a').forEach(b => { if (ve(b) && b.offsetParent && caixa(b).height < 40) mal.push((b.id || b.textContent) + ' baixo'); });
        return mal;
    }"""
    assert not p.evaluate(medir)
    _abre_mudancas(p)
    assert not p.evaluate(medir) and not erros


def test_abre_vivo_e_para_quando_se_pede(abrir):
    """A rede nasce, respira e a câmara balança devagar. «Parar» deixa tudo onde está e o mapa deixa de desenhar."""
    p, erros = abrir(antes="window.ATLAS = {gl: false, nivel: 2}" + RELOGIO + SEM_TINTA, ecra=COMPUTADOR)
    assert p.evaluate("passa(500, 50)") > 5 and p.evaluate("AtlasDireitos.estado.entra") < 2, "a rede ainda está a nascer"
    p.evaluate("passa(12000, 25)")
    assert p.locator("#atlas-pausa").get_attribute("aria-label") == "Parar o movimento"
    lugar = "JSON.stringify([...AtlasDireitos.estado.por.values()].map(n => [n.sx, n.sy].map(Math.round)))"
    antes = p.evaluate(lugar)
    p.evaluate("passa(3000, 25)")
    assert p.evaluate(lugar) != antes, "o mapa está vivo"
    p.click("#atlas-pausa")
    assert p.locator("#atlas-pausa").get_attribute("aria-label") == "Animar o mapa" and p.locator("#atlas-pausa").inner_text() == "Animar"
    p.evaluate("passa(4000, 25)")
    antes = p.evaluate(lugar)
    assert p.evaluate("passa(3000, 25)") == 0, "parado, não desenha nada"
    p.click('[data-chip="s-doenca"]')
    p.evaluate("passa(4000, 25)")
    _painel_assenta(p)
    assert _titulo(p) == "Estou doente e não posso trabalhar" and p.evaluate(lugar) != antes, "parado, continua a responder a quem lhe toca"
    assert p.evaluate("passa(3000, 25)") == 0 and not erros


def test_movimento_reduzido(abrir):
    """Sem voos nem luz a correr; e quem o liga com o mapa animado pára-o logo."""
    p, erros = abrir(antes="window.ATLAS = {gl: false}", ecra=COMPUTADOR, reduced_motion="reduce")
    assert p.evaluate("AtlasDireitos.estado.entra") >= 9, "a rede aparece já feita, sem nascer aos poucos"
    p.evaluate("document.fonts.ready")
    _sossega(p)
    um = p.evaluate("document.getElementById('atlas-tela').toDataURL()")
    p.wait_for_timeout(500)
    assert um == p.evaluate("document.getElementById('atlas-tela').toDataURL()")
    _abre_mudancas(p)
    p.click('#atlas-lista [data-ev="dl166"]')
    assert p.evaluate("(s => s.cometas.length + s.marcos.length + s.nos.filter(n => n.calor).length)(AtlasDireitos.estado)") == 0
    p.wait_for_function("!AtlasDireitos.camara.voo", timeout=2000)
    p.emulate_media(reduced_motion="no-preference")
    p.click("#atlas-pausa")
    assert not p.evaluate("AtlasDireitos.estado.parado")
    p.emulate_media(reduced_motion="reduce")
    p.wait_for_function("AtlasDireitos.estado.parado")
    assert p.locator("#atlas-pausa").inner_text() == "Animar" and not erros


def test_visita_guiada_so_avanca_quando_se_pede(abrir):
    p, erros = abrir()
    p.click("#atlas-visita")
    assert _titulo(p) == "A tua situação" and "passo 1 de 6" in p.locator("#atlas-ficha").inner_text()
    assert p.evaluate("document.activeElement === document.querySelector('#atlas-ficha h2')")
    p.wait_for_timeout(1200)
    assert "passo 1 de 6" in p.locator("#atlas-ficha").inner_text()
    titulos = [_titulo(p)]
    while p.get_by_role("button", name="Seguinte").count():
        p.get_by_role("button", name="Seguinte").click()
        titulos.append(_titulo(p))
        assert p.evaluate("document.activeElement === document.querySelector('#atlas-ficha h2')"), "cada passo começa a ler-se no título"
    assert titulos == ["A tua situação", "Os apoios", "As condições", "Quem trata, o IAS e as leis", "A Constituição", "O que mudou"]
    p.get_by_role("button", name="Anterior").click()
    assert _titulo(p) == "A Constituição"
    p.get_by_role("button", name="Seguinte").click()
    p.get_by_role("button", name="Terminar").click()
    assert _com_foco(p) == "atlas-visita" and _fechado(p) and not erros


@pytest.mark.parametrize("largura", [320, 360, 390, 1280])
def test_lista_diz_tudo_o_que_o_mapa_mostra(abrir, largura):
    """A lista é uma porta de entrada completa: todos os nós, todas as ligações dos dois lados e todas as alterações."""
    p, erros = abrir(quando="2026-12-30T12:00:00Z", ecra={"width": largura, "height": 800})
    lista = p.locator("#atlas-texto")
    p.evaluate("document.querySelectorAll('#atlas-texto details').forEach(d => { d.open = true })")
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), "a página não pode deslizar para o lado"
    assert set(p.evaluate("[...document.querySelectorAll('#atlas-texto details')].map(d => d.id)")) == {f"lista-{n}" for n in NOS} | {f"lista-ev-{e}" for e in _publicadas_ate("2026-12-30")}
    ditas = p.evaluate("[...document.querySelectorAll('#atlas-texto [data-lig]')].map(l => l.dataset.lig)")
    assert sorted(ditas) == sorted([a for a in ARESTAS if (ARESTAS[a]["ate"] or "9") >= "2026-12-23"] * 2)
    texto = re.sub(r"\s+", " ", lista.inner_text())
    for n in NOS.values():
        assert n["desc"] in texto and n["nome"] in texto, n["id"]
        for x in n.get("lei", []):
            assert f"{LEIS[x['id']]['nome']}, artigo" in texto, n["id"]
    for ev in _publicadas_ate("2026-12-30").values():
        assert ev["titulo"] in texto and ev["resumo"] in texto, ev["id"]
    assert "Estares nesta situação não chega para teres direito" in texto and "A lei pode pedir mais" in texto
    baixos = p.evaluate("[...document.querySelectorAll('#atlas-texto summary, #atlas-texto nav a, #atlas-texto button')].filter(e => e.getBoundingClientRect().height < 40).length")
    assert baixos == 0 and not erros


def test_do_mapa_para_a_lista_e_da_lista_para_o_mapa(abrir):
    p, erros = abrir()
    p.click("#atlas-ver-lista")
    assert _com_foco(p) == "atlas-texto-titulo" and p.evaluate("Math.abs(scrollY) > 300")
    p.locator("#lista-s-desemprego summary").click()
    p.locator('#lista-s-desemprego [data-lig$="--subsidio-desemprego"] a').click()
    assert p.evaluate("document.activeElement === document.querySelector('#lista-subsidio-desemprego summary') && document.getElementById('lista-subsidio-desemprego').open")
    p.locator('#lista-subsidio-desemprego [data-mapa]').click()
    assert _titulo(p) == "Subsídio de desemprego" and p.evaluate("document.getElementById('atlas').getBoundingClientRect().top >= 0")
    assert p.evaluate("document.activeElement === document.querySelector('#atlas-ficha h2')")
    p, erros2 = abrir("#lista-psi")
    assert p.locator("#lista-psi").evaluate("d => d.open") and not erros and not erros2


def test_a_pagina_desliza_por_cima_do_mapa(abrir):
    """O mapa enche o ecrã: a roda do rato e o dedo continuam a levar à lista. Aproxima com Ctrl, com os botões e no ecrã inteiro."""
    p, erros = abrir(ecra=COMPUTADOR)
    _sossega(p)
    dist = "(c => c.voo ? c.voo.para.dist : c.dist)(AtlasDireitos.camara)"
    d = p.evaluate(dist)
    p.mouse.move(400, 450)
    p.mouse.wheel(0, 300)
    p.wait_for_function("scrollY > 100")
    assert p.evaluate(dist) == d
    p.evaluate("scrollTo(0, 0)")
    p.keyboard.down("Control")
    p.mouse.wheel(0, -100)
    p.keyboard.up("Control")
    p.wait_for_function(f"{dist} < {d}")
    p.click("#atlas-longe")
    assert p.evaluate(dist) > d
    p.click("#atlas-mais")
    p.click("#atlas-centrar")
    p.click("#atlas-perto")
    assert p.evaluate(dist) < d and not erros
    p, _ = abrir()
    toque = "getComputedStyle(document.getElementById('atlas-tela')).touchAction"
    assert p.evaluate(toque) == "pan-y"
    p.click("#atlas-mais")
    p.click("#atlas-cheio")
    assert p.evaluate(toque) == "none"


def test_teclado_do_principio_ao_fim(abrir):
    """Sem rato: a ordem começa nas entradas, cada painel recebe o foco no título e devolve-o a quem o abriu."""
    p, erros = abrir(ecra=COMPUTADOR)
    p.evaluate("(e => { e.tabIndex = -1; e.focus() })(document.getElementById('atlas'))")
    ordem = []
    for _ in range(17):
        p.keyboard.press("Tab")
        ordem.append(_com_foco(p))
    situacoes = [n["id"] for n in DADOS["nos"] if n["tipo"] == "situacao"]
    assert ordem == ["atlas-visita", "atlas-ler", "atlas-ver-lista", "atlas-pesquisa", "atlas-tela", "Situação", "Área", *situacoes, "atlas-pega",
                     "atlas-pausa", "atlas-perto", "atlas-longe", "atlas-mais"], "o painel fechado não recebe o foco"
    p.keyboard.press("Enter")
    p.keyboard.press("Tab")
    assert _com_foco(p) == "atlas-centrar"
    p.keyboard.press("Escape")
    assert _com_foco(p) == "atlas-mais" and p.locator("#atlas-opcoes").is_hidden()
    p.focus("#atlas-pega")
    p.keyboard.press("Enter")
    assert _com_foco(p) == "atlas-mudancas-titulo"
    for nome in ("7 dias", "30 dias", "12 meses", "Tudo", "atlas-fita", "atlas-rever"):
        p.keyboard.press("Tab")
        assert _com_foco(p) == nome
    p.keyboard.press("Escape")
    assert _com_foco(p) == "atlas-pega" and _fechado(p)
    titulo = "document.activeElement === document.querySelector('#atlas-ficha h2')"
    p.focus('[data-chip="s-doenca"]')
    p.keyboard.press("Enter")
    assert _titulo(p) == "Estou doente e não posso trabalhar" and p.evaluate(titulo)
    p.keyboard.press("Tab")
    while _com_foco(p) != "Subsídio de doença":
        p.keyboard.press("Tab")
        assert p.evaluate("document.getElementById('atlas-ficha').contains(document.activeElement)"), "a ligação tem de estar na ficha"
    p.keyboard.press("Enter")
    assert _titulo(p) == "Subsídio de doença" and p.evaluate(titulo)
    p.keyboard.press("Escape")
    assert _com_foco(p) == "s-doenca", "ao fechar, o foco volta ao botão que abriu a ficha"
    p.focus("#atlas-pesquisa")
    p.keyboard.type("dependencia")
    assert re.fullmatch(r"\d+ resultados", p.locator("#atlas-achados").text_content())
    p.keyboard.press("ArrowDown")
    p.keyboard.press("Enter")
    assert p.evaluate(titulo)
    p.keyboard.press("Escape")
    assert _com_foco(p) == "atlas-pesquisa"
    p.focus("#atlas-ler")
    p.keyboard.press("Enter")
    assert _com_foco(p) == "Como ler o mapa"
    p.keyboard.press("Escape")
    assert _com_foco(p) == "atlas-ler"
    p.focus("#atlas-tela")
    yaw = p.evaluate("AtlasDireitos.camara.yaw")
    p.keyboard.press("ArrowLeft")
    assert p.evaluate("AtlasDireitos.camara.yaw") != yaw and not erros


def test_painel_do_telemovel_nao_deixa_foco_por_baixo(abrir):
    p, _ = abrir()
    p.click('[data-chip="s-reforma"]')
    assert p.locator(".atlas-escolha").evaluate("e => e.inert")
    p.keyboard.press("Escape")
    assert not p.locator(".atlas-escolha").evaluate("e => e.inert") and _com_foco(p) == "s-reforma"


def test_leitor_de_ecra(abrir):
    """O que se ouve: nomes de todos os comandos, o que o mapa é, o que está escolhido e cada ligação dita por palavras."""
    p, _ = abrir(ecra=COMPUTADOR)
    _abre_mudancas(p)
    p.click("#atlas-mais")
    for papel, nome in (("button", "Visita guiada"), ("link", "Ver em lista"), ("searchbox", "Procurar no mapa"), ("button", "Mapa plano"),
                        ("button", "Animar o mapa"), ("button", "Como ler"), ("button", "Ecrã inteiro"), ("button", "Aproximar"), ("button", "Afastar"),
                        ("button", "Mais opções"), ("button", "Centrar o mapa"), ("button", "Rever"), ("slider", "Linha do tempo das alterações"),
                        ("heading", "O que mudou"), ("heading", "O mapa em lista")):
        assert p.get_by_role(papel, name=nome, exact=papel != "button").first.is_visible(), nome
    assert "lista por baixo do mapa" in p.locator("#atlas-tela").get_attribute("aria-label")
    sem_nome = p.evaluate("""[...document.querySelectorAll('#atlas button, #atlas a, #atlas-texto button, #atlas-texto a')]
        .filter(e => !(e.getAttribute('aria-label') || e.textContent).trim()).length""")
    assert sem_nome == 0
    p.click('[data-chip="s-incapacidade"]')
    assert p.locator("#atlas-estado[role=status]").text_content() == "A mostrar: Tenho uma incapacidade."
    p.click('#atlas-ficha [data-no="psi"]')
    ouvido = p.locator("#atlas-ficha").aria_snapshot()
    for t in ('heading "Prestação Social para a Inclusão" [level=2]', 'heading "Exige" [level=3]', 'heading "Regulado por" [level=3]', 'heading "Pode acumular com" [level=3]',
              "Só com incapacidade de 80% ou mais", 'link "Ler o guia: Prestação Social para a Inclusão"', 'link "Decreto-Lei n.º 126-A/2017"'):
        assert t in ouvido, t


@pytest.mark.parametrize("fuso", ["Europe/Lisbon", "America/New_York", "Asia/Tokyo", "Pacific/Kiritimati"])
@pytest.mark.parametrize("sem_o_ficheiro", [False, True], ids=["com-hoje-lisboa", "sem-hoje-lisboa"])
def test_o_dia_e_sempre_o_de_lisboa(abrir, fuso, sem_o_ficheiro):
    """No verão, Lisboa está uma hora à frente da hora universal. A PSU saiu a 13 de agosto: às 23h30 universais do dia 12 já é dia 13."""
    antes = "window.ATLAS = {gl: false};" + ("Object.defineProperty(window, 'tdHojeLisboa', {get: () => undefined, set: () => {}})" if sem_o_ficheiro else "")
    for quando, dia, publicada in (("2026-08-12T22:59:00Z", "2026-08-12", 0), ("2026-08-12T23:01:00Z", "2026-08-13", 1)):
        p, erros = abrir(quando=quando, antes=antes, ecra=COMPUTADOR, timezone_id=fuso)
        assert p.evaluate("AtlasDireitos.estado.quando") == dia
        assert p.locator('#atlas-lista [data-ev="dl166"]').count() == publicada and not erros


def test_direitos_de_quem_ja_recebe_continuam_ditos(abrir):
    """Na véspera e à meia-noite de 31 de dezembro: o que aparece em «Fiquei desempregado» e o que se diz do subsídio que acaba."""
    def ve(quando):
        p, erros = abrir(quando=quando, ecra=COMPUTADOR)
        p.click('[data-chip="s-desemprego"]')
        situacao = p.locator("#atlas-ficha").inner_text()
        p.evaluate("AtlasDireitos.abre('social-desemprego')")
        assert not erros
        return situacao, p.locator("#atlas-ficha").inner_text(), " ".join(p.locator("#lista-social-desemprego summary, #lista-social-parental summary").all_inner_texts())

    situacao, ficha, lista = ve("2026-12-30T23:59:00Z")
    assert re.search(r"Subsídio social de desemprego\s+Pedidos novos só até 30/12/2026", situacao) and re.search(r"Prestação Social Única\s+A partir de 31/12/2026", situacao)
    assert "Só se pode pedir até 30 de dezembro de 2026." in ficha and "Pedidos novos só até 30/12/2026" in lista
    situacao, ficha, lista = ve("2026-12-31T00:01:00Z")
    assert "Subsídio social de desemprego" not in situacao and "Prestação Social Única" in situacao and "A partir de" not in situacao
    assert "já não se pode pedir" in ficha and "Quem já o recebia nesse dia continua a recebê-lo até ao fim do prazo" in ficha
    assert "Já não aceita pedidos novos" in ficha and re.search(r"Subsídio social de desemprego \(antigo\)\s+Já não aceita pedidos novos", lista)
    assert re.search(r"Subsídios sociais de parentalidade \(antigos\)\s+Já não aceitam pedidos novos", lista)


def test_pagina_aberta_de_um_dia_para_o_outro(abrir):
    p, erros = abrir(quando="2026-12-30T23:58:00Z", ecra=COMPUTADOR)
    p.evaluate("AtlasDireitos.abre('rsi')")
    assert "Só se pode pedir até 30 de dezembro de 2026." in p.locator("#atlas-ficha").inner_text()
    p.clock.set_fixed_time("2026-12-31T00:02:00Z")
    p.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    assert "Desde 31 de dezembro de 2026 já não se pode pedir" in p.locator("#atlas-ficha").inner_text()
    assert p.locator('#atlas-lista [data-ev="dl166-comeca"]').count() == 1
    assert p.locator("#atlas-texto details").count() == len(NOS) + len(EVENTOS) + sum(1 for e in EVENTOS.values() if e.get("comeca")) and not erros


def _ias_de_ensaio():
    d = json.loads(json.dumps(DADOS))
    d["ensaio"] = True
    ano = next(e for e in d["eventos"] if e["id"] == "ias-2026")
    d["eventos"].insert(0, {**ano, "id": "ias-2027", "data": "2026-12-30", "efeitos": "2027-01-01", "titulo": "Indexante dos Apoios Sociais: 999,99 € em 2027",
                            "fonte": "Portaria n.º 999/2026/1", "antes": "537,13 € em 2026.", "nos": ["ias", *_usam_o_ias("2027-01-01").values()], "arestas": list(_usam_o_ias("2027-01-01"))})
    return json.dumps(d)


def test_ias_novo_so_aparece_no_dia_em_que_sai_e_um_ensaio_nunca_passa_por_oficial(abrir):
    for quando, ve in (("2026-12-29T23:59:00Z", 0), ("2026-12-30T00:01:00Z", 1)):
        p, erros = abrir(quando=quando, ecra=COMPUTADOR, dados=_ias_de_ensaio())
        assert p.locator('#atlas-lista [data-ev="ias-2027"]').count() == ve
        assert p.locator("#lista-ev-ias-2027").count() == ve
        assert p.locator(".atlas-ensaio").inner_text() == "Ensaio: dados de teste, sem valor oficial." and p.locator(".atlas-ensaio").is_visible()
        assert not erros
    _abre_mudancas(p)
    p.click('#atlas-lista [data-ev="ias-2027"]')
    assert "Produz efeitos a 01/01/2027" in p.locator("#atlas-dia").inner_text()
    p, _ = abrir(ecra=COMPUTADOR)
    assert p.locator(".atlas-ensaio").count() == 0


# ---------------------------------------------------------------- desempenho
@pytest.mark.parametrize("hz", [60, 90, 120, 144])
def test_modo_leve_faz_trinta_imagens_por_segundo(abrir, hz):
    p, erros = abrir(antes="window.ATLAS = {gl: false, nivel: 1}" + RELOGIO + SEM_TINTA, ecra=COMPUTADOR)
    p.evaluate("passa(11000, 100)")
    assert 28 <= p.evaluate("hz => passa(2000, 1000 / hz) / 2", hz) <= 30 and not erros


def test_poupa_bateria_quando_so_anda_a_luz(abrir):
    """Telemóvel: metade das imagens assim que se deixa de mexer; ao fim de três minutos sem lhe tocarem, nenhuma. Um toque acorda-o."""
    p, erros = abrir(antes="window.ATLAS = {gl: false, nivel: 0}" + RELOGIO + SEM_TINTA)
    p.evaluate("passa(14000, 100)")
    assert 28 <= p.evaluate("passa(1000, 1000 / 60)") <= 31
    p.click('[data-chip="s-doenca"]')
    assert p.evaluate("passa(1000, 1000 / 60)") > 50, "a mexer, todas as imagens"
    _painel_assenta(p)
    p.evaluate("passa(190000, 1000)")
    assert p.evaluate("passa(3000, 1000 / 60)") == 0
    p.keyboard.press("Escape")
    assert p.evaluate("passa(1000, 1000 / 60)") > 50 and not erros


def test_aparelho_lento_passa_a_2d_e_devolve_a_memoria(abrir):
    """A 5 imagens por segundo desce nível a nível, chega a 2D e larga a placa gráfica. Antes ficava preso no último nível."""
    p, erros = abrir(antes="window.ATLAS = {forca: true}" + RELOGIO, ecra={"width": 480, "height": 640})
    p.wait_for_function("passa(32, 16) >= 0 && AtlasDireitos.estado.gl", timeout=60000)
    p.evaluate("(c => { c.quadro = () => {}; c.ocupada = () => false })(AtlasDireitos.cena())")  # só interessa o ritmo, não o desenho
    p.evaluate("passa(3000, 16)")
    p.evaluate("passa(30000, 200)")
    assert p.evaluate("document.getElementById('atlas').dataset.cena") == "2d" and p.evaluate("AtlasDireitos.cena()") is None
    assert p.evaluate("(c => [c.width, c.height, c.getContext('webgl2').isContextLost()])(document.getElementById('atlas-cena'))") == [1, 1, True]
    p.click('[data-chip="s-doenca"]')
    assert p.evaluate("passa(1000, 200)") > 0 and _titulo(p) == "Estou doente e não posso trabalhar"
    p.keyboard.press("Escape")
    p.evaluate("passa(40000, 200)")
    assert p.evaluate("AtlasDireitos.estado.parado") and not erros, "nem em 2D acompanha: fica parado"


def test_sem_placa_grafica_a_rede_quieta_tem_os_fios_todos(abrir):
    """A mexer, dois fios por ligação. Quieta, um retrato com todos, feito aos poucos; e só a luz continua a andar por cima."""
    p, erros = abrir(antes="window.ATLAS = {gl: false}" + RELOGIO + """;(o => {
        window.tracos = window.noRetrato = 0;
        CanvasRenderingContext2D.prototype.stroke = function (...a) { tracos++; noRetrato += this.canvas.className === 'atlas-folha'; return o.apply(this, a); };
    })(CanvasRenderingContext2D.prototype.stroke);""", ecra=COMPUTADOR)
    retrato = "document.querySelectorAll('.atlas-folha')[2]"
    luz = f"(c => {{ const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let s = 0; for (let i = 1; i < d.length; i += 40) s += d[i]; return s / (d.length / 40); }})({retrato})"
    p.evaluate("passa(9000, 50)")
    assert p.evaluate(f"{retrato}.style.opacity || '0'") == "0", "enquanto nasce, não há retrato"
    p.evaluate("passa(4000, 16)")
    assert p.evaluate("noRetrato") > 3500, "o retrato leva os fios todos, os ramos e o tecido"
    assert p.evaluate(f"{retrato}.style.opacity") == "1"
    parada = p.evaluate(luz)
    assert parada > 25
    p.evaluate("tracos = 0")
    imagens = p.evaluate("passa(1000, 1000 / 60)")
    assert 28 <= imagens <= 31 and p.evaluate("tracos") / imagens < 160, "em repouso só se desenha a luz, a esfera e os nós"
    p.evaluate("AtlasDireitos.abre('s-doenca')")
    p.evaluate("passa(100, 16)")
    assert p.evaluate(f"{retrato}.style.opacity") == "0", "o retrato antigo sai logo que alguma coisa se mexe"
    p.evaluate("passa(6000, 16)")
    assert p.evaluate(f"{retrato}.style.opacity") == "1" and p.evaluate(luz) != parada and not erros


def test_um_soluco_nao_tira_fios_a_ninguem(abrir):
    """Só um aparelho lento de forma continuada desce de nível. Antes, uma imagem de um quarto de segundo bastava, e para sempre."""
    p, erros = abrir(antes="window.ATLAS = {gl: false}" + RELOGIO + SEM_TINTA, ecra=COMPUTADOR)
    p.evaluate("passa(16000, 16)")
    for _ in range(5):
        p.evaluate("passa(400, 400)")
        p.evaluate("passa(1500, 16)")
    assert p.evaluate("AtlasDireitos.estado.nivel") == 0
    p.evaluate("passa(8000, 120)")
    assert p.evaluate("AtlasDireitos.estado.nivel") == 1 and p.evaluate("document.querySelectorAll('.atlas-folha')[2].style.opacity") == "0" and not erros


def test_placa_grafica_perdida_nao_deixa_o_mapa_em_branco(abrir):
    p, _ = abrir(antes="window.ATLAS = {forca: true, nivel: 4, parado: true}", ecra={"width": 480, "height": 640})
    p.wait_for_function("document.getElementById('atlas').dataset.cena === 'webgl'", timeout=60000)
    _sossega(p)  # parado, ninguém está a desenhar para dar por isso
    p.evaluate("document.getElementById('atlas-cena').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()")
    p.wait_for_function("document.getElementById('atlas').dataset.cena === '2d'", timeout=30000)
    _sossega(p)
    assert p.locator(".atlas-folha").count() == 3, "o fundo volta à página"
    assert p.evaluate("(c => c.getContext('2d').getImageData(0, 0, c.width, c.height).data.filter((v, i) => i % 4 === 3 && v).length)(document.getElementById('atlas-tela'))") > 5000


def test_escondida_ou_fora_do_ecra_nao_desenha(abrir):
    p, erros = abrir(antes="window.ATLAS = {gl: false, nivel: 1}", ecra=COMPUTADOR)
    _abre_mudancas(p)
    p.click("#atlas-rever")
    p.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, get: () => true}); document.dispatchEvent(new Event('visibilitychange'))")
    p.wait_for_timeout(200)
    n = _quadros(p)
    p.wait_for_timeout(600)
    assert _quadros(p) == n and p.locator("#atlas-rever").inner_text() == "Rever"
    p.evaluate("Object.defineProperty(document, 'hidden', {configurable: true, get: () => false}); document.dispatchEvent(new Event('visibilitychange'))")
    p.wait_for_function("n => AtlasDireitos.estado.quadros > n + 3", arg=n)
    p.evaluate("document.getElementById('atlas-texto').lastElementChild.lastElementChild.scrollIntoView()")
    p.wait_for_function("!AtlasDireitos.estado.visivel")
    n = _quadros(p)
    p.wait_for_timeout(600)
    assert _quadros(p) <= n + 1 and not erros


def test_sem_canvas_fica_o_texto(abrir):
    p, erros = abrir(quando="2026-12-30T12:00:00Z", antes="HTMLCanvasElement.prototype.getContext = () => null")
    assert p.locator("#atlas-lista").is_visible() and p.locator("#lista-psu").is_visible() and p.locator("[data-mapa]").count() == 0
    assert p.locator("#atlas-texto details").count() == len(NOS) + len(_publicadas_ate("2026-12-30"))
    assert p.locator(".atlas-cmd").is_hidden() and p.locator("#atlas-visita").is_hidden() and p.locator("#atlas-dica").is_hidden()
    p.click('[data-chip="s-doenca"]')
    assert _titulo(p) == "Estou doente e não posso trabalhar" and not erros


def test_dados_em_falta_mandam_para_os_guias(abrir):
    p, _ = abrir(dados="", espera=False)
    p.wait_for_selector('#atlas-estado a[href="/#guias-de-apoios"]', state="attached")
    assert "Não foi possível carregar o mapa" in _estado(p)


def test_cena_em_webgl_compila_e_desenha(abrir):
    """Os programas da cena compilam e a imagem tem fios, células e fundo: nunca fica preta nem de uma só cor."""
    p, erros = abrir(antes="window.ATLAS = {forca: true, nivel: 3, parado: true}", ecra={"width": 480, "height": 640})
    p.wait_for_function("document.getElementById('atlas').dataset.cena === 'webgl'", timeout=60000)
    cores = p.evaluate("""() => new Promise(feito => {
        const c = AtlasDireitos.cena(), desenha = c.quadro, tela = document.getElementById('atlas-cena');
        c.quadro = d => {
            desenha(d); // a imagem só se pode ler logo a seguir a ser desenhada
            const k = document.createElement('canvas'); k.width = k.height = 60;
            const x = k.getContext('2d'); x.drawImage(tela, 0, 0, 60, 60);
            const p = x.getImageData(0, 0, 60, 60).data, s = new Set(); let verde = 0, luz = 0;
            for (let i = 0; i < p.length; i += 4) { s.add(p[i] >> 3 | (p[i + 1] >> 3) << 5 | (p[i + 2] >> 3) << 10); verde += p[i + 1] - p[i]; luz = Math.max(luz, p[i + 1]); }
            c.quadro = desenha; feito([s.size, verde / 3600, luz]);
        };
        dispatchEvent(new Event('resize')); document.getElementById('atlas-perto').click();
    })""")
    assert cores[0] > 60 and cores[1] > 4 and cores[2] > 100, cores
    assert not erros


def test_a_mesma_rede_para_os_mesmos_dados(abrir):
    """A rede não muda de forma entre visitas, nenhum nó fica em cima de outro e nenhum fio fica por fazer."""
    p, erros = abrir()
    tece = """async () => {
        const d = await (await fetch('/data/atlas.json')).json(), por = new Map(d.nos.map(n => [n.id, n])), R = AtlasRede,
            grupo = n => n.cume ? 'cume' : {situacao: 'situacao', prestacao: 'apoio', direito: 'apoio', requisito: 'condicao', instituicao: 'quem', valor: 'valor', diploma: 'lei'}[n.tipo],
            lig = d.ligacoes.map(l => ({id: l.id, doc: l.base === 'documentada', a: por.get(l.de), b: por.get(l.para)})),
            areas = ['parentalidade', 'protecao', 'desemprego', 'carreira', 'incapacidade', 'doenca'];
        R.dispoe(d.nos, lig, grupo);
        R.prepara(d.nos, lig, areas);
        const m = R.tece(d.nos, lig, areas, 1), u = new Uint32Array(m.dados.byteLength % 4 ? m.dados.slice(0, m.dados.byteLength & ~3) : m.dados);
        let h = 7;
        for (let i = 0; i < u.length; i++) h = Math.imul(h ^ u[i], 16777619) >>> 0;
        const perto = d.nos.flatMap((a, i) => d.nos.slice(i + 1).filter(b => Math.hypot(a.casa[0] - b.casa[0], (a.casa[1] - b.casa[1])) < 26).map(b => a.id + ' em cima de ' + b.id));
        return {h, total: m.total, trocos: m.trocos, perto, numeros: d.nos.every(n => n.casa.every(Number.isFinite))};
    }"""
    uma, outra = p.evaluate(tece), p.evaluate(tece)
    assert uma == outra
    assert uma["numeros"] and not uma["perto"]
    assert len(DADOS["nos"]) + 15 < 256 and len(DADOS["ligacoes"]) < 256, "cada fio guarda o seu nó e a sua ligação num só byte"
    assert list(uma["trocos"]) == ["ligacoes", "ramos", "tecido", "longe", "esfera"] and all(n > 0 for _, n in uma["trocos"].values()) and not erros


@pytest.mark.parametrize("ecra", [TELEMOVEL, COMPUTADOR], ids=["telemovel", "computador"])
def test_axe_com_ficha_alteracao_e_legenda(abrir, ecra):
    p, _ = abrir(ecra=ecra, reduced_motion="reduce")
    p.add_script_tag(path=str(RAIZ / "tests" / "vendor" / "axe-core" / "axe.min.js"))
    axe = "async () => (await axe.run({include: ['#atlas', '#atlas-texto']})).violations.map(v => v.id + ': ' + v.nodes.map(n => n.target).join(' '))"
    passos = {
        "entrada": lambda: None,
        "situação": lambda: p.click('[data-chip="s-filho"]'),
        "alteração": lambda: p.evaluate("document.querySelector('#atlas-lista [data-ev=dl166]').click()"),
        "ligação": lambda: p.evaluate("AtlasDireitos.abreLigacao('psu--REPLACES--rsi')"),
        "legenda": lambda: p.evaluate("document.getElementById('atlas-ler').click()"),
        "opções": lambda: p.evaluate("document.getElementById('atlas-mais').click()"),
        "lista": lambda: p.click("#atlas-legenda .atlas-guia"),
        "lista toda aberta": lambda: p.evaluate("document.querySelectorAll('#atlas-texto details').forEach(d => { d.open = true })"),
        "visita": lambda: p.click("#atlas-visita"),
    }
    for nome, passo in passos.items():
        passo()
        assert not p.evaluate(axe), nome
