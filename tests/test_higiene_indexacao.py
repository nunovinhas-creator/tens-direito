"""
Auditoria de indexação e higiene SEO técnica (2026-07-04) — rede de
segurança permanente. Falha se:

  1. um URL do sitemap.xml não tiver ficheiro correspondente no repo;
  2. uma página pública indexável não estiver no sitemap.xml, sem estar
     na lista `EXCLUSOES_SITEMAP` (deliberadas e justificadas abaixo);
  3. uma página pública não tiver `<link rel="canonical">`
     auto-referente, absoluto, sem `www` e sem `/index.html` explícito;
  4. uma página pública com FAQPage não tiver o objecto `Article`
     JSON-LD válido (author/publisher/datePublished/dateModified);
  5. uma página pública for órfã — inalcançável a partir de
     `index.html` navegando só por `href`s internos das próprias
     páginas (a mesma nav/HTML estático que o Google rastreia);
  6. qualquer bloco `<script type="application/ld+json">` de qualquer
     página não for JSON válido (`json.loads()` falha) — lacuna real
     encontrada a 2026-08-20 (Search Console reportou "','ou'}' em
     falta" em amim-beneficios-fiscais.html): os testes existentes que
     tocam em JSON-LD ou filtram por `@type` antes de fazer parse (só
     valida o bloco Article, nunca os outros) ou engolem
     `json.JSONDecodeError` em silêncio à procura de um tipo
     específico (BreadcrumbList) — nenhum garantia que TODOS os blocos
     de TODAS as páginas são JSON parseável. Este teste fecha essa
     lacuna, sem filtrar por tipo;
  7. uma página pública não tiver linha na tabela "PÁGINAS PUBLICADAS"
     de CLAUDE.md, sem estar em `EXCLUSOES_TABELA_PAGINAS`, ou uma
     linha dessa tabela apontar para um ficheiro que já não existe —
     lacuna real encontrada a 2026-09-14 (comparação directa tabela ×
     ficheiros reais: 12 páginas publicadas, indexadas e no sitemap
     nunca chegaram a ganhar linha, algumas sem nenhuma menção em
     CLAUDE.md). Mesmo padrão de `EXCLUSOES_SITEMAP`/`EXCLUSOES_ORFAS`
     — a tabela continua curada à mão (título curto, data de
     publicação), nunca gerada; este teste só garante que nenhuma
     página fica de fora em silêncio.

Corre no job "testes-python" do CI (`integridade.yml`), a cada push a
`main` — mesmo padrão de `test_nav_coerencia.py`/`test_breadcrumb_coerencia.py`.
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

from sincronizar_clusters import encontrar_paginas  # noqa: E402

SITEMAP = RAIZ / "sitemap.xml"
DOMINIO = "https://tensdireito.com"

# Páginas públicas que existem mas são deliberadamente excluídas do
# sitemap — justificação por página, nunca "esquecimento":
EXCLUSOES_SITEMAP = {
    "atlas.html": "piloto do Atlas dos direitos: noindex e sem ligações de outras páginas até o Nuno decidir publicá-lo",
    "404.html": "página de erro, robots noindex, sem conteúdo editorial (ver CLAUDE.md 'PÁGINAS INSTITUCIONAIS')",
    "verificador-apoios.html": (
        "removida a 2026-08-19 (zero impressões em 3 meses no Search Console) — o ficheiro "
        "continua a existir só como página-fantasma de redirecionamento (meta refresh + "
        "canonical externo para /simuladores.html, ver EXCLUSOES_CANONICAL_EXTERNO), "
        "deliberadamente fora do sitemap e sem nenhum link de entrada"
    ),
}

PAGINAS = encontrar_paginas()
IDS = [str(p.relative_to(RAIZ)) for p in PAGINAS]

# Arquivo de notícias por ano (noticias-AAAA.html), gerado pelo pipeline a
# partir de noticias.html: noindex, fora do sitemap e da tabela «PÁGINAS
# PUBLICADAS» (aparece um por ano, sem sessão manual), mas sempre ligado a
# partir de noticias.html — por isso continua sujeito ao teste de órfãs.
_RE_ARQUIVO_ANO = re.compile(r"^noticias-\d{4}\.html$")


def _url_para_ficheiro(url: str) -> str:
    caminho = url.replace(f"{DOMINIO}/", "")
    return "index.html" if caminho == "" else caminho


def _ficheiro_para_url(rel: str) -> str:
    return f"{DOMINIO}/" if rel == "index.html" else f"{DOMINIO}/{rel}"


def _urls_sitemap() -> list[str]:
    tree = ET.parse(SITEMAP)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    return [u.find("s:loc", ns).text for u in tree.findall("s:url", ns)]


# ── Passo 1: sitemap vs ficheiros reais ───────────────────────────────────

def test_sitemap_sem_www_http_ou_index_explicito():
    locs = "\n".join(_urls_sitemap())
    assert "www." not in locs
    assert "http://" not in locs
    assert "/index.html" not in locs


@pytest.mark.parametrize("url", _urls_sitemap())
def test_url_do_sitemap_tem_ficheiro_correspondente(url):
    rel = _url_para_ficheiro(url)
    assert (RAIZ / rel).exists(), f"sitemap referencia {url}, sem ficheiro {rel}"


@pytest.mark.parametrize("caminho", PAGINAS, ids=IDS)
def test_pagina_publica_esta_no_sitemap_ou_tem_exclusao_justificada(caminho):
    rel = str(caminho.relative_to(RAIZ))
    urls_sitemap = set(_urls_sitemap())
    url_esperado = _ficheiro_para_url(rel)
    if _RE_ARQUIVO_ANO.match(rel):
        assert url_esperado not in urls_sitemap
        assert '<meta name="robots" content="noindex, follow">' in caminho.read_text(encoding="utf-8")
        return
    if rel in EXCLUSOES_SITEMAP:
        assert url_esperado not in urls_sitemap, (
            f"{rel} está marcada como exclusão deliberada do sitemap mas aparece lá — "
            "actualizar EXCLUSOES_SITEMAP ou o sitemap"
        )
        return
    assert url_esperado in urls_sitemap, (
        f"{rel} é uma página pública mas não está no sitemap.xml e não consta de "
        "EXCLUSOES_SITEMAP — adicionar ao sitemap ou justificar a exclusão"
    )


# ── Passo 2: canónicas ─────────────────────────────────────────────────────

_RE_CANONICAL = re.compile(r'<link rel="canonical" href="([^"]+)">')

# Excepção única e deliberada: página-fantasma de redirecionamento — o
# GitHub Pages não faz 301 do lado do servidor, por isso a canónica aponta
# para o destino real (/simuladores.html), nunca para si própria. Nunca
# adicionar aqui por conveniência — só para uma página comprovadamente
# retirada de circulação, com meta refresh a acompanhar (ver
# verificador-apoios.html e o commit que a criou).
EXCLUSOES_CANONICAL_EXTERNO = {
    "verificador-apoios.html": f"{DOMINIO}/simuladores.html",
}


@pytest.mark.parametrize("caminho", PAGINAS, ids=IDS)
def test_pagina_tem_canonica_auto_referente(caminho):
    html = caminho.read_text(encoding="utf-8")
    m = _RE_CANONICAL.search(html)
    assert m, f"{caminho.name}: sem <link rel=\"canonical\">"

    href = m.group(1)
    assert href.startswith(f"{DOMINIO}/"), f"{caminho.name}: canónica não é absoluta/sem www: {href}"
    assert "www." not in href
    assert not href.endswith("/index.html"), f"{caminho.name}: canónica aponta a index.html explícito"

    rel = str(caminho.relative_to(RAIZ))
    esperado = EXCLUSOES_CANONICAL_EXTERNO.get(rel, _ficheiro_para_url(rel))
    assert href == esperado, f"{caminho.name}: canónica {href} != esperado {esperado}"

    # nunca duplicada
    assert len(_RE_CANONICAL.findall(html)) == 1, f"{caminho.name}: mais de uma tag canonical"


# ── Passo 4b: Article JSON-LD ──────────────────────────────────────────────

def _paginas_com_faqpage():
    return [p for p in PAGINAS if '"@type": "FAQPage"' in p.read_text(encoding="utf-8")]


_PAGINAS_FAQ = _paginas_com_faqpage()
_IDS_FAQ = [str(p.relative_to(RAIZ)) for p in _PAGINAS_FAQ]


def test_pelo_menos_20_paginas_de_conteudo_reais():
    assert len(_PAGINAS_FAQ) >= 20


@pytest.mark.parametrize("caminho", _PAGINAS_FAQ, ids=_IDS_FAQ)
def test_pagina_de_conteudo_tem_article_jsonld_valido(caminho):
    html = caminho.read_text(encoding="utf-8")
    blocos = re.findall(r'<script type="application/ld\+json">([\s\S]*?)</script>', html)
    artigos = [json.loads(b) for b in blocos if '"@type": "Article"' in b]
    assert len(artigos) == 1, f"{caminho.name}: esperava 1 bloco Article, encontrou {len(artigos)}"

    artigo = artigos[0]
    assert artigo["@context"] == "https://schema.org"
    assert artigo["headline"]
    assert artigo["author"]["@id"] == f"{DOMINIO}/sobre.html#nvlabs"
    assert artigo["publisher"]["@id"] == f"{DOMINIO}/sobre.html#nvlabs"
    assert re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", artigo["datePublished"])
    assert re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", artigo["dateModified"])

    rel = str(caminho.relative_to(RAIZ))
    assert artigo["mainEntityOfPage"] == _ficheiro_para_url(rel)


_PAGINAS_ARTICLE = [p for p in PAGINAS if '"@type": "Article"' in p.read_text(encoding="utf-8")]


@pytest.mark.parametrize(
    "caminho", _PAGINAS_ARTICLE, ids=[str(p.relative_to(RAIZ)) for p in _PAGINAS_ARTICLE]
)
def test_article_diz_quem_assina_e_tem_imagem(caminho):
    """A Google lê cada página sozinha: com só o `@id`, o nome do autor fica
    noutra página. Sem isto: `adicionar_article_jsonld.py --write`."""
    html = caminho.read_text(encoding="utf-8")
    blocos = re.findall(r'<script type="application/ld\+json">([\s\S]*?)</script>', html)
    artigo = next(d for d in map(json.loads, blocos) if isinstance(d, dict) and d.get("@type") == "Article")
    assert artigo["author"] == {
        "@type": "Organization",
        "@id": f"{DOMINIO}/sobre.html#nvlabs",
        "name": "NV Labs",
        "url": f"{DOMINIO}/sobre.html#nvlabs",
    }
    og_image = re.search(r'<meta property="og:image" content="([^"]+)">', html).group(1)
    assert artigo["image"] == og_image
    assert (RAIZ / og_image.removeprefix(f"{DOMINIO}/")).is_file()


def test_sincronizar_article_e_idempotente():
    from adicionar_article_jsonld import sincronizar_autor_e_imagem

    for caminho in _PAGINAS_ARTICLE:
        html = caminho.read_text(encoding="utf-8")
        assert sincronizar_autor_e_imagem(html) == html, caminho.name


# ── Passo 4a: páginas órfãs ─────────────────────────────────────────────────

_RE_HREF_INTERNO = re.compile(r'href="(/[a-zA-Z0-9_\-/]*\.html)"')


def _links_internos(caminho: Path) -> set[str]:
    html = caminho.read_text(encoding="utf-8")
    return {m.group(1).lstrip("/") for m in _RE_HREF_INTERNO.finditer(html)}


def _grafo_alcancavel_a_partir_do_index() -> set[str]:
    grafo = {str(p.relative_to(RAIZ)): _links_internos(p) for p in PAGINAS}
    existentes = set(grafo)
    alcancado = {"index.html"}
    fila = deque(["index.html"])
    while fila:
        actual = fila.popleft()
        for destino in grafo.get(actual, set()):
            if destino in existentes and destino not in alcancado:
                alcancado.add(destino)
                fila.append(destino)
    return alcancado


_ALCANCAVEIS = _grafo_alcancavel_a_partir_do_index()

# Páginas deliberadamente sem links de entrada — mesma lista/motivo de
# EXCLUSOES_SITEMAP (404 só é atingida por URLs partidos; o simulador da
# PSU está pronto mas por publicar).
EXCLUSOES_ORFAS = set(EXCLUSOES_SITEMAP)


@pytest.mark.parametrize("caminho", PAGINAS, ids=IDS)
def test_pagina_publica_nao_e_orfa(caminho):
    rel = str(caminho.relative_to(RAIZ))
    if rel in EXCLUSOES_ORFAS:
        assert rel not in _ALCANCAVEIS, (
            f"{rel} está marcada como exclusão deliberada (nunca linkada) mas é alcançável — "
            "actualizar EXCLUSOES_ORFAS se isso for intencional agora"
        )
        return
    assert rel in _ALCANCAVEIS, (
        f"{rel} é uma página pública mas não é alcançável a partir de index.html "
        "seguindo apenas hrefs internos — página órfã, sem sinal de rastreio para o Google"
    )


# ── Passo 6: TODOS os blocos ld+json são JSON válido ────────────────────────
#
# Diferente de test_pagina_de_conteudo_tem_article_jsonld_valido (só
# valida o bloco Article) e de _extrair_breadcrumb_jsonld em
# test_breadcrumb_coerencia.py (engole JSONDecodeError à procura de
# BreadcrumbList) — este teste faz json.loads() em CADA bloco, sem
# filtrar por @type, para que um FAQPage/HowTo/BreadcrumbList/Article
# com sintaxe partida nunca passe despercebido de novo.

_RE_LDJSON = re.compile(r'<script type="application/ld\+json">([\s\S]*?)</script>')


@pytest.mark.parametrize("caminho", PAGINAS, ids=IDS)
def test_todos_os_blocos_ldjson_sao_json_valido(caminho):
    html = caminho.read_text(encoding="utf-8")
    blocos = _RE_LDJSON.findall(html)
    for i, bloco in enumerate(blocos):
        try:
            json.loads(bloco)
        except json.JSONDecodeError as e:
            pytest.fail(
                f"{caminho.name}: bloco ld+json #{i} não é JSON válido — {e}"
            )


# ── Passo 7: tabela "PÁGINAS PUBLICADAS" de CLAUDE.md ───────────────────────
#
# CLAUDE.md documenta cada página pública numa tabela curada à mão
# (ficheiro/título curto/data de publicação) — nunca gerada por script, a
# curadoria do título fica. Sem guardrail nenhum, isto já divergiu da
# realidade em silêncio: 12 páginas publicadas, indexadas e no sitemap
# ficaram de fora da tabela (2026-09-14, algumas sem nenhuma outra menção
# em todo o CLAUDE.md). Mesmo padrão de EXCLUSOES_SITEMAP/EXCLUSOES_ORFAS
# — as duas direcções: uma página pública sem linha falha, e uma linha
# sem ficheiro correspondente falha também.

CLAUDE_MD = RAIZ / "CLAUDE.md"

# Páginas públicas deliberadamente fora da tabela "PÁGINAS PUBLICADAS" —
# justificação por página, nunca "esquecimento":
EXCLUSOES_TABELA_PAGINAS = {
    "atlas.html": "piloto do Atlas dos direitos: noindex e sem ligações de outras páginas até o Nuno decidir publicá-lo",
    "verificador-apoios.html": (
        "removida a 2026-08-19 (zero impressões em 3 meses no Search Console) — mesma "
        "página-fantasma de redirecionamento já excluída de EXCLUSOES_SITEMAP/"
        "EXCLUSOES_ORFAS acima, sem conteúdo editorial a documentar"
    ),
}


def _tabela_paginas_publicadas_claude_md() -> set[str]:
    texto = CLAUDE_MD.read_text(encoding="utf-8")
    m = re.search(r"^## PÁGINAS PUBLICADAS\n\n(.*?)\n\n---", texto, re.S | re.M)
    assert m, "secção 'PÁGINAS PUBLICADAS' não encontrada em CLAUDE.md"
    linhas = re.findall(r"^\| `([^`]+\.html)` \|", m.group(1), re.M)
    assert linhas, "tabela 'PÁGINAS PUBLICADAS' não tem nenhuma linha reconhecida"
    return set(linhas)


_TABELA_CLAUDE_MD = _tabela_paginas_publicadas_claude_md()


@pytest.mark.parametrize("caminho", PAGINAS, ids=IDS)
def test_pagina_publica_esta_na_tabela_claude_md_ou_tem_exclusao_justificada(caminho):
    rel = str(caminho.relative_to(RAIZ))
    if _RE_ARQUIVO_ANO.match(rel):
        assert rel not in _TABELA_CLAUDE_MD
        return
    if rel in EXCLUSOES_TABELA_PAGINAS:
        assert rel not in _TABELA_CLAUDE_MD, (
            f"{rel} está marcada como exclusão deliberada da tabela 'PÁGINAS PUBLICADAS' "
            "mas tem lá uma linha — actualizar EXCLUSOES_TABELA_PAGINAS ou a tabela"
        )
        return
    assert rel in _TABELA_CLAUDE_MD, (
        f"{rel} é uma página pública mas não tem linha na tabela 'PÁGINAS PUBLICADAS' de "
        "CLAUDE.md, e não consta de EXCLUSOES_TABELA_PAGINAS — acrescentar a linha ou "
        "justificar a exclusão"
    )


@pytest.mark.parametrize(
    "ficheiro", sorted(_TABELA_CLAUDE_MD), ids=sorted(_TABELA_CLAUDE_MD)
)
def test_linha_da_tabela_claude_md_tem_ficheiro_correspondente(ficheiro):
    assert (RAIZ / ficheiro).exists(), (
        f"CLAUDE.md lista '{ficheiro}' na tabela 'PÁGINAS PUBLICADAS' mas o ficheiro não "
        "existe — página removida/renomeada sem actualizar a tabela"
    )
