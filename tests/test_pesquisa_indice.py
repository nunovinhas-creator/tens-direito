"""
Testes de consistência do índice de pesquisa (scripts/pesquisa.js) —
`cluster`/`clusterNome`/`tipo` têm de bater certo com data/clusters.json
(fonte única para essa parte dos dados; título/descrição/keywords
continuam curados à mão em pesquisa.js, porque clusters.json não tem
essa riqueza). Corre sobre os ficheiros reais do repositório — mesma
filosofia de test_breadcrumb_coerencia.py/test_nav_coerencia.py.
"""
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

from sincronizar_clusters import carregar_clusters, encontrar_paginas  # noqa: E402

PESQUISA_JS = (RAIZ / "scripts" / "pesquisa.js").read_text(encoding="utf-8")

# Fora do sistema de clusters e sem entrada esperada no índice de pesquisa
# (decisão documentada no CLAUDE.md — index.html tem a sua própria pesquisa
# do hero, 404.html não faz sentido como resultado de pesquisa).
# simulador-psu.html foi activado na Fase 2 (Decreto-Lei n.º 166/2026) e
# tem entrada normal em scripts/pesquisa.js — já não consta desta lista.
# verificador-apoios.html removida a 2026-08-19 — o ficheiro que resta é
# só uma página-fantasma de redirecionamento para /simuladores.html,
# nunca deve aparecer como resultado de pesquisa.
NAO_INDEXADAS = {"index.html", "404.html", "verificador-apoios.html"}


def carregar_indice_pesquisa():
    m = re.search(r"var paginas = \[([\s\S]*?)\n\];", PESQUISA_JS)
    assert m, "Não encontrei 'var paginas = [...]' em scripts/pesquisa.js"
    corpo = m.group(1)
    entradas = []
    for bloco in re.findall(r"\{[\s\S]*?\}", corpo):
        def campo(nome, bloco=bloco):
            m2 = re.search(nome + r":\s*'([^']*)'", bloco)
            return m2.group(1) if m2 else None
        entradas.append({
            "url": campo("url"),
            "titulo": campo("titulo"),
            "descricao": campo("descricao"),
            "keywords": campo("keywords"),
            "cluster": campo("cluster"),
            "clusterNome": campo("clusterNome"),
            "tipo": campo("tipo"),
        })
    return entradas


INDICE = carregar_indice_pesquisa()
CLUSTERS = carregar_clusters()


def test_indice_nao_esta_vazio():
    assert len(INDICE) >= 20


@pytest.mark.parametrize(
    "caminho",
    # noticias-AAAA.html: arquivo por ano, noindex, gerado pelo pipeline —
    # fora do índice como as próprias notícias (a pesquisa liga a noticias.html).
    [p for p in encontrar_paginas() if not re.match(r"^noticias-\d{4}\.html$", p.name)],
    ids=lambda p: str(p.relative_to(RAIZ)),
)
def test_todas_as_paginas_elegiveis_estao_no_indice(caminho):
    if caminho.name in NAO_INDEXADAS:
        pytest.skip(f"{caminho.name} deliberadamente fora do índice de pesquisa")
    slug = str(caminho.relative_to(RAIZ))
    urls_indexados = {e["url"].lstrip("/") for e in INDICE}
    assert slug in urls_indexados, f"{slug} não está em scripts/pesquisa.js"


@pytest.mark.parametrize("entrada", INDICE, ids=lambda e: e["url"])
def test_url_de_cada_entrada_corresponde_a_ficheiro_real(entrada):
    caminho = RAIZ / entrada["url"].lstrip("/")
    assert caminho.exists(), f"{entrada['url']} não corresponde a nenhum ficheiro real"


@pytest.mark.parametrize("entrada", [e for e in INDICE if e["cluster"]], ids=lambda e: e["url"])
def test_cluster_da_entrada_bate_certo_com_clusters_json(entrada):
    slug = entrada["url"].lstrip("/")
    cluster_real = next((c for c in CLUSTERS if c.id == entrada["cluster"]), None)
    assert cluster_real is not None, f"cluster '{entrada['cluster']}' não existe em clusters.json"
    assert entrada["clusterNome"] == cluster_real.nome

    e_pillar = cluster_real.pillar.lstrip("/") == slug
    membro = next((p for p in cluster_real.paginas if p.slug == slug), None)

    assert e_pillar or membro is not None, (
        f"{slug} diz pertencer ao cluster '{entrada['cluster']}' mas não é "
        f"nem o pillar nem uma página membro em clusters.json"
    )
    if e_pillar:
        assert entrada["tipo"] == "pillar"
    else:
        assert entrada["tipo"] == membro.tipo


@pytest.mark.parametrize(
    "entrada", [e for e in INDICE if e["url"].lstrip("/") not in {
        p.slug for c in CLUSTERS for p in c.paginas
    } and e["url"].lstrip("/") not in {c.pillar.lstrip("/") for c in CLUSTERS}],
    ids=lambda e: e["url"],
)
def test_paginas_fora_de_clusters_nao_tem_cluster_atribuido(entrada):
    assert entrada["cluster"] is None
    assert entrada["clusterNome"] is None


# Viragem para 2027: os títulos do abono diziam 2026 e a descrição do CSI
# mostrava o valor de 2026, com as páginas já certas e a suite verde.
RE_ANO = re.compile(r"\b20\d{2}(?:/20\d{2})?\b")
RE_EUROS = re.compile(r"(\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d+(?:,\d{2})?)\s*€")


def _euros(texto):
    valores = RE_EUROS.findall(texto.replace("\xa0", " "))
    return {float(v.replace(".", "").replace(",", ".")) for v in valores}


def _pagina(entrada):
    return (RAIZ / entrada["url"].lstrip("/")).read_text(encoding="utf-8")


def _anos_a_mais(titulo_indice, titulo_pagina):
    return set(RE_ANO.findall(titulo_indice)) - set(RE_ANO.findall(titulo_pagina))


@pytest.mark.parametrize("entrada", INDICE, ids=lambda e: e["url"])
def test_ano_do_titulo_e_o_do_title_da_pagina(entrada):
    title = re.search(r"<title>(.*?)</title>", _pagina(entrada), re.S).group(1)
    assert not _anos_a_mais(entrada["titulo"], title), (
        f"scripts/pesquisa.js diz «{entrada['titulo']}»; o <title> é «{title}»"
    )


@pytest.mark.parametrize("entrada", INDICE, ids=lambda e: e["url"])
def test_valores_em_euros_sao_os_da_description_da_pagina(entrada):
    html = _pagina(entrada)
    title = re.search(r"<title>(.*?)</title>", html, re.S).group(1)
    desc = re.search(r'<meta name="description" content="(.*?)"', html, re.S)
    oficiais = _euros(title + " " + (desc.group(1) if desc else ""))
    a_mais = _euros(entrada["titulo"] + " " + entrada["descricao"]) - oficiais
    assert not a_mais, f"{entrada['url']}: {a_mais} não está no <title>/description da página"


def test_os_canarios_apanham_os_erros_da_viragem_para_2027():
    assert _anos_a_mais("Abono de família 2026", "Abono de Família 2027: valores") == {"2026"}
    assert _anos_a_mais("Bolsa de mérito 2026", "Bolsa de mérito 2026/2027") == {"2026"}
    assert _euros("abaixo de 8.040€/ano, até 670€/mês") == {8040, 670}
    assert _euros("16,20 € e 1.342,83 €") == {16.2, 1342.83}
