"""A ligação ao Artigo Certo vive nas páginas de LIGACOES e em mais nenhuma, e diz
sempre que o treino completo é pago (CLAUDE.md, "ARTIGO CERTO")."""
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

RAIZ = Path(__file__).resolve().parent.parent
DOMINIO = "artigo-certo.treino-provas.workers.dev"
BASE = f"https://{DOMINIO}"
UTM = "utm_source=tensdireito&utm_medium=site&utm_campaign="
LIGACOES = {
    "index.html": f"{BASE}/diagnostico/geral?{UTM}home",
    "sobre.html": f"{BASE}/?{UTM}sobre",
    "p/trabalho-rendimento.html": f"{BASE}/diagnostico/geral?{UTM}trabalho",
}


def test_so_nas_paginas_previstas():
    # Também em assets/ e data/: o menu, a barra e os cartões vêm de lá.
    ficheiros = [f for padrao in ("*.html", "p/*.html", "documentos/*.html", "assets/**/*.js",
                                  "scripts/*.js", "scripts/*.py", "data/*.json") for f in RAIZ.glob(padrao)]
    com = {f.relative_to(RAIZ).as_posix() for f in ficheiros
           if DOMINIO in f.read_text(encoding="utf-8")}
    assert com == set(LIGACOES)


@pytest.mark.parametrize("pagina,destino", LIGACOES.items())
def test_uma_ligacao_com_o_destino_certo_e_o_aviso_de_pago(pagina, destino):
    html = (RAIZ / pagina).read_text(encoding="utf-8")
    assert html.count(DOMINIO) == 1
    (a,) = BeautifulSoup(html, "html.parser").select(f'main a[href*="{DOMINIO}"]')
    assert a["href"] == destino
    assert a["target"] == "_blank" and a["rel"] == ["noopener"]
    bloco = a.find_parent("div")
    assert "treino completo pago" in bloco.get_text(" ", strip=True)
    assert not {"fonte-bloco", "cluster-escolar"} & set(bloco["class"])


def test_no_pillar_fica_entre_a_lista_de_guias_e_as_fontes():
    html = (RAIZ / "p/trabalho-rendimento.html").read_text(encoding="utf-8")
    assert html.index("PILLAR-LISTA:FIM") < html.index(DOMINIO) < html.index('<div class="fonte-bloco">')
