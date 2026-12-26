"""
Testes para scripts/sincronizar_clusters.py — injecção idempotente de
navegação de clusters a partir de data/clusters.json.

Todos os testes isolam o sistema de ficheiros com `tmp_path` e um
clusters.json de teste — nunca tocam nos ficheiros reais do repositório.
"""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from sincronizar_clusters import (
    carregar_clusters,
    processar_pagina,
    processar_home,
    validar_consistencia,
    artigos_relacionados,
    contagem_str,
    extrair_verificado_em,
    render_home_cards,
)

RAIZ = Path(__file__).parent.parent

_CLUSTERS_TESTE = {
    "clusters": [
        {
            "id": "cluster-a",
            "nome": "Cluster A",
            "descricao_curta": "Descrição do cluster A.",
            "icone": "🅰️",
            "pillar": "/p/cluster-a.html",
            "paginas": [
                {"slug": "artigo-1.html", "titulo": "Artigo 1", "tipo": "artigo", "destaque": True},
                {"slug": "artigo-2.html", "titulo": "Artigo 2", "tipo": "artigo", "destaque": False},
            ],
            "relacionados": ["cluster-b"],
        },
        {
            "id": "cluster-b",
            "nome": "Cluster B",
            "descricao_curta": "Descrição do cluster B.",
            "icone": "🅱️",
            "pillar": "/p/cluster-b.html",
            "paginas": [
                {"slug": "artigo-3.html", "titulo": "Artigo 3", "tipo": "artigo", "destaque": True},
            ],
            "relacionados": [],
        },
    ]
}

_ARTIGO_COM_MARCADORES = """<!DOCTYPE html>
<html lang="pt">
<head><title>Artigo 1</title></head>
<body>
  <main>
    <!-- CLUSTER-BADGE:INICIO -->
    <!-- CLUSTER-BADGE:FIM -->
    <h1>Artigo 1</h1>
    <p>Conteúdo do artigo.</p>
    <!-- RELACIONADOS:INICIO -->
    <!-- RELACIONADOS:FIM -->
  </main>
</body>
</html>
"""

_ARTIGO_SEM_MARCADORES = """<!DOCTYPE html>
<html lang="pt">
<head><title>Artigo 1</title></head>
<body>
  <main>
    <h1>Artigo 1</h1>
    <p>Conteúdo sem nenhum marcador de cluster.</p>
  </main>
</body>
</html>
"""

_PILLAR_COM_MARCADORES = """<!DOCTYPE html>
<html lang="pt">
<head>
  <title>Cluster A</title>
  <!-- PILLAR-JSONLD:INICIO -->
  <!-- PILLAR-JSONLD:FIM -->
</head>
<body>
  <ul>
    <!-- PILLAR-LISTA:INICIO -->
    <!-- PILLAR-LISTA:FIM -->
  </ul>
</body>
</html>
"""

_HOME_COM_MARCADOR = """<!DOCTYPE html>
<html lang="pt">
<body>
  <section id="guias-de-apoios">
    <!-- CLUSTERS:HOME:INICIO -->
    <!-- CLUSTERS:HOME:FIM -->
  </section>
  <div class="urgente-cards" role="list">
        <!-- PRAZOS:HOME:INICIO -->
        <!-- PRAZOS:HOME:FIM -->
  </div>
</body>
</html>
"""


def _clusters(tmp_path):
    caminho = tmp_path / "clusters.json"
    caminho.write_text(json.dumps(_CLUSTERS_TESTE, ensure_ascii=False), encoding="utf-8")
    return carregar_clusters(caminho)


def _escrever(tmp_path, nome, conteudo):
    caminho = tmp_path / nome
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(conteudo, encoding="utf-8")
    return caminho


# ── Injecção básica ──────────────────────────────────────────────────────

def test_injeta_badge_e_relacionados_num_artigo_membro(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "artigo-1.html", _ARTIGO_COM_MARCADORES)

    resultado = processar_pagina(caminho, clusters, raiz=tmp_path)

    assert resultado.alterado is True
    conteudo = caminho.read_text(encoding="utf-8")
    assert "Cluster A" in conteudo
    assert "Artigo 2" in conteudo  # irmão do mesmo cluster, sugerido como relacionado
    assert "/noticias.html" in conteudo


def test_injeta_lista_numa_pillar_page(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "p/cluster-a.html", _PILLAR_COM_MARCADORES)

    resultado = processar_pagina(caminho, clusters, raiz=tmp_path)

    assert resultado.alterado is True
    conteudo = caminho.read_text(encoding="utf-8")
    assert "<li><a href=\"/artigo-1.html\">Artigo 1</a></li>" in conteudo
    assert "<li><a href=\"/artigo-2.html\">Artigo 2</a></li>" in conteudo


def _extrair_pillar_jsonld(conteudo):
    m = re.search(r"<!-- PILLAR-JSONLD:INICIO -->(.*?)<!-- PILLAR-JSONLD:FIM -->", conteudo, re.DOTALL)
    assert m, "marcador PILLAR-JSONLD não encontrado"
    bloco = re.search(r'<script type="application/ld\+json">(.*?)</script>', m.group(1), re.DOTALL)
    assert bloco, "sem <script> JSON-LD dentro do marcador"
    return json.loads(bloco.group(1).strip())


def test_injeta_jsonld_collectionpage_itemlist_numa_pillar(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "p/cluster-a.html", _PILLAR_COM_MARCADORES)

    resultado = processar_pagina(caminho, clusters, raiz=tmp_path)

    assert resultado.alterado is True
    d = _extrair_pillar_jsonld(caminho.read_text(encoding="utf-8"))
    assert d["@type"] == "CollectionPage"
    assert d["@id"] == "https://tensdireito.com/p/cluster-a.html#collection"
    assert d["url"] == "https://tensdireito.com/p/cluster-a.html"
    assert d["isPartOf"]["@id"] == "https://tensdireito.com/#website"
    il = d["mainEntity"]
    assert il["@type"] == "ItemList"
    # 1:1 com clusters.json: ordem, position sequencial, url absoluto
    assert il["numberOfItems"] == 2
    assert [it["position"] for it in il["itemListElement"]] == [1, 2]
    assert [it["url"] for it in il["itemListElement"]] == [
        "https://tensdireito.com/artigo-1.html",
        "https://tensdireito.com/artigo-2.html",
    ]
    assert [it["name"] for it in il["itemListElement"]] == ["Artigo 1", "Artigo 2"]
    assert all(it["url"].startswith("https://tensdireito.com/") for it in il["itemListElement"])


def test_pillar_jsonld_idempotente(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "p/cluster-a.html", _PILLAR_COM_MARCADORES)

    processar_pagina(caminho, clusters, raiz=tmp_path)
    primeiro = caminho.read_text(encoding="utf-8")
    r2 = processar_pagina(caminho, clusters, raiz=tmp_path)

    assert r2.alterado is False
    assert caminho.read_text(encoding="utf-8") == primeiro


def test_pillar_sem_marcador_jsonld_e_reportada_sem_escrever(tmp_path):
    clusters = _clusters(tmp_path)
    # PILLAR-LISTA presente mas PILLAR-JSONLD em falta → reportado, nada escrito.
    html = "<html><head></head><body><ul><!-- PILLAR-LISTA:INICIO -->\n<!-- PILLAR-LISTA:FIM --></ul></body></html>"
    caminho = _escrever(tmp_path, "p/cluster-a.html", html)

    resultado = processar_pagina(caminho, clusters, raiz=tmp_path)

    assert resultado.alterado is False
    assert "PILLAR-JSONLD" in resultado.motivo
    assert caminho.read_text(encoding="utf-8") == html


# ── PILLAR-JSONLD sobre os ficheiros REAIS (guarda contra drift) ──────────

_CLUSTERS_REAIS = carregar_clusters()


@pytest.mark.parametrize("cluster", _CLUSTERS_REAIS, ids=[c.id for c in _CLUSTERS_REAIS])
def test_pillar_jsonld_real_bate_com_clusters_json(cluster):
    caminho = RAIZ / cluster.pillar.lstrip("/")
    d = _extrair_pillar_jsonld(caminho.read_text(encoding="utf-8"))
    itens = d["mainEntity"]["itemListElement"]
    assert d["mainEntity"]["numberOfItems"] == len(cluster.paginas)
    assert [it["position"] for it in itens] == list(range(1, len(cluster.paginas) + 1))
    assert [it["url"] for it in itens] == [
        f"https://tensdireito.com/{p.slug}" for p in cluster.paginas
    ]
    assert [it["name"] for it in itens] == [p.titulo for p in cluster.paginas]


def test_injeta_cartoes_na_home(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "index.html", _HOME_COM_MARCADOR)

    resultado = processar_home(caminho, clusters, raiz=tmp_path)

    assert resultado.alterado is True
    conteudo = caminho.read_text(encoding="utf-8")
    assert "Cluster A" in conteudo
    assert "Cluster B" in conteudo
    assert "2 guias" in conteudo  # cluster-a tem 2 artigos
    assert "1 guia<" in conteudo  # cluster-b tem 1 artigo (singular, não "1 guias")
    # Desde 2026-11-13 a homepage não lista artigos soltos ("Guias principais"
    # e "Atualizado recentemente" saíram) — só os temas.
    assert "/artigo-1.html" not in conteudo


# ── Idempotência (obrigatória) ───────────────────────────────────────────

def test_correr_duas_vezes_nao_altera_na_segunda(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "artigo-1.html", _ARTIGO_COM_MARCADORES)

    r1 = processar_pagina(caminho, clusters, raiz=tmp_path)
    conteudo_apos_primeira = caminho.read_text(encoding="utf-8")

    r2 = processar_pagina(caminho, clusters, raiz=tmp_path)
    conteudo_apos_segunda = caminho.read_text(encoding="utf-8")

    assert r1.alterado is True
    assert r2.alterado is False
    assert "já sincronizado" in r2.motivo
    assert conteudo_apos_primeira == conteudo_apos_segunda


def test_home_correr_duas_vezes_e_estavel(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "index.html", _HOME_COM_MARCADOR)

    processar_home(caminho, clusters, raiz=tmp_path)
    conteudo_apos_primeira = caminho.read_text(encoding="utf-8")
    r2 = processar_home(caminho, clusters, raiz=tmp_path)

    assert r2.alterado is False
    assert caminho.read_text(encoding="utf-8") == conteudo_apos_primeira


# ── Marcador em falta ────────────────────────────────────────────────────

def test_pagina_sem_marcadores_nao_e_alterada(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "artigo-1.html", _ARTIGO_SEM_MARCADORES)
    conteudo_antes = caminho.read_text(encoding="utf-8")

    resultado = processar_pagina(caminho, clusters, raiz=tmp_path)

    assert resultado.alterado is False
    assert "marcador(es) em falta" in resultado.motivo
    assert "CLUSTER-BADGE" in resultado.motivo
    assert "RELACIONADOS" in resultado.motivo
    assert caminho.read_text(encoding="utf-8") == conteudo_antes


def test_home_sem_marcador_nao_e_alterada(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "index.html", "<html><body>sem marcador aqui</body></html>")
    conteudo_antes = caminho.read_text(encoding="utf-8")

    resultado = processar_home(caminho, clusters, raiz=tmp_path)

    assert resultado.alterado is False
    assert "em falta" in resultado.motivo
    assert caminho.read_text(encoding="utf-8") == conteudo_antes


# ── dry-run ──────────────────────────────────────────────────────────────

def test_dry_run_nao_escreve_ficheiro(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "artigo-1.html", _ARTIGO_COM_MARCADORES)
    conteudo_antes = caminho.read_text(encoding="utf-8")

    resultado = processar_pagina(caminho, clusters, raiz=tmp_path, escrever=False)

    assert resultado.alterado is True
    assert "dry-run" in resultado.motivo
    assert caminho.read_text(encoding="utf-8") == conteudo_antes


# ── Validação de consistência ────────────────────────────────────────────

def test_pagina_no_json_sem_ficheiro_e_reportada(tmp_path):
    clusters = _clusters(tmp_path)
    # Nenhum ficheiro artigo-1.html/artigo-2.html/artigo-3.html criado em tmp_path,
    # nem as respectivas pillar pages.
    problemas = validar_consistencia(clusters, raiz=tmp_path)

    assert any("artigo-1.html" in p for p in problemas)
    assert any("artigo-3.html" in p for p in problemas)
    assert any("p/cluster-a.html" in p for p in problemas)


def test_ficheiro_sem_entrada_no_json_e_reportado(tmp_path):
    clusters = _clusters(tmp_path)
    for pagina in ("artigo-1.html", "artigo-2.html"):
        _escrever(tmp_path, pagina, _ARTIGO_COM_MARCADORES)
    _escrever(tmp_path, "artigo-3.html", _ARTIGO_COM_MARCADORES)
    _escrever(tmp_path, "p/cluster-a.html", "<html></html>")
    _escrever(tmp_path, "p/cluster-b.html", "<html></html>")
    _escrever(tmp_path, "orfao.html", "<html><body>página sem cluster</body></html>")

    problemas = validar_consistencia(clusters, raiz=tmp_path)

    assert any("orfao.html" in p for p in problemas)
    assert not any("artigo-1.html' no JSON" in p for p in problemas)


def test_pagina_excluida_nao_e_reportada_como_orfa(tmp_path):
    clusters = _clusters(tmp_path)
    for pagina in ("artigo-1.html", "artigo-2.html", "artigo-3.html"):
        _escrever(tmp_path, pagina, _ARTIGO_COM_MARCADORES)
    _escrever(tmp_path, "p/cluster-a.html", "<html></html>")
    _escrever(tmp_path, "p/cluster-b.html", "<html></html>")
    _escrever(tmp_path, "index.html", "<html></html>")
    _escrever(tmp_path, "sobre.html", "<html></html>")

    problemas = validar_consistencia(clusters, raiz=tmp_path)

    assert problemas == []


# ── Contagem por tipo (guias vs simuladores) ────────────────────────────

def test_contagem_separa_guias_de_simuladores(tmp_path):
    clusters = _clusters(tmp_path)
    cluster_a = clusters[0]  # 2 artigos, sem ferramentas

    assert contagem_str(cluster_a) == "2 guias"


def test_contagem_com_um_artigo_e_uma_ferramenta():
    from sincronizar_clusters import Cluster, Pagina

    cluster = Cluster(
        id="x", nome="X", descricao_curta="", icone="🔧", pillar="/p/x.html",
        paginas=[
            Pagina(slug="a.html", titulo="A", tipo="artigo", destaque=True),
            Pagina(slug="b.html", titulo="B", tipo="artigo", destaque=False),
            Pagina(slug="c.html", titulo="C", tipo="artigo", destaque=False),
            Pagina(slug="d.html", titulo="D", tipo="artigo", destaque=False),
            Pagina(slug="e.html", titulo="E", tipo="ferramenta", destaque=False),
        ],
        relacionados=[],
    )

    assert contagem_str(cluster) == "4 guias · 1 simulador"


# ── Regras de relevância de "relacionados" ──────────────────────────────

def test_relacionados_prioriza_irmaos_depois_clusters_relacionados(tmp_path):
    clusters = _clusters(tmp_path)
    cluster_a = clusters[0]

    resultado = artigos_relacionados(clusters, cluster_a, "artigo-1.html")

    slugs = [p.slug for p in resultado]
    assert slugs == ["artigo-2.html", "artigo-3.html"]  # irmão primeiro, depois cluster-b


def test_relacionados_nunca_inclui_a_propria_pagina(tmp_path):
    clusters = _clusters(tmp_path)
    cluster_a = clusters[0]

    resultado = artigos_relacionados(clusters, cluster_a, "artigo-1.html")

    assert "artigo-1.html" not in [p.slug for p in resultado]


def test_relacionados_com_grupo_comecam_pelo_mesmo_grupo():
    from sincronizar_clusters import Cluster, Pagina

    def pg(slug, grupo=""):
        return Pagina(slug=slug, titulo=slug, tipo="artigo", destaque=False, grupo=grupo)

    cluster = Cluster(
        id="c", nome="C", descricao_curta="", icone="", pillar="/p/c.html",
        paginas=[pg("a1.html", "a"), pg("a2.html", "a"), pg("b1.html", "b"),
                 pg("b2.html", "b"), pg("a3.html", "a"), pg("x.html")],
        relacionados=[],
    )

    assert [p.slug for p in artigos_relacionados([cluster], cluster, "b2.html")] == [
        "b1.html", "a1.html", "a2.html", "a3.html"]
    assert [p.slug for p in artigos_relacionados([cluster], cluster, "a3.html")] == [
        "a1.html", "a2.html", "b1.html", "b2.html"]
    # Página sem grupo: ordem do cluster, como antes.
    assert [p.slug for p in artigos_relacionados([cluster], cluster, "x.html")] == [
        "a1.html", "a2.html", "b1.html", "b2.html"]


# ── Secção final: dois blocos separados ─────────────────────────────────

def test_render_relacionados_separa_irmaos_de_cross_cluster(tmp_path):
    from sincronizar_clusters import render_relacionados

    clusters = _clusters(tmp_path)
    cluster_a = clusters[0]

    html = render_relacionados(clusters, cluster_a, "artigo-1.html")

    pos_titulo_irmaos = html.index("Artigos relacionados")
    pos_artigo2 = html.index("Artigo 2")
    pos_titulo_cross = html.index("Pode também interessar")
    pos_artigo3 = html.index("Artigo 3")
    pos_noticias = html.index("/noticias.html")

    assert pos_titulo_irmaos < pos_artigo2 < pos_titulo_cross < pos_artigo3 < pos_noticias


def test_render_relacionados_omite_cabecalho_sem_itens(tmp_path):
    from sincronizar_clusters import render_relacionados

    clusters = _clusters(tmp_path)
    cluster_b = clusters[1]  # sem irmãos (1 só página) nem relacionados[]

    html = render_relacionados(clusters, cluster_b, "artigo-3.html")

    assert "Artigos relacionados" not in html
    assert "Pode também interessar" not in html
    assert "/noticias.html" in html


def test_favoritos_da_google_uma_vez_por_guia_e_sem_script(tmp_path):
    """Só a ligação directa: o script da Google (publisher.js) faria um pedido
    a terceiros em cada visita, antes de a pessoa carregar."""
    from sincronizar_clusters import render_relacionados

    clusters = _clusters(tmp_path)
    html = render_relacionados(clusters, clusters[0], "artigo-1.html")

    assert html.count('href="https://www.google.com/preferences/favorites?q=tensdireito.com"') == 1
    assert 'target="_blank" rel="noopener"' in html
    assert "<script" not in html


# ── Ligação ao Atlas dos direitos (`atlas` em clusters.json) ─────────────

def test_so_as_paginas_com_no_ligam_ao_atlas(tmp_path):
    from sincronizar_clusters import render_pillar_lista, render_relacionados

    dados = json.loads(json.dumps(_CLUSTERS_TESTE))
    dados["clusters"][0]["atlas"] = "s-desemprego"
    dados["clusters"][0]["paginas"][0]["atlas"] = "rsi"
    (tmp_path / "clusters.json").write_text(json.dumps(dados), encoding="utf-8")
    clusters = carregar_clusters(tmp_path / "clusters.json")
    a, b = clusters

    assert '<a href="/atlas.html#rsi">🗺️ Ver este tema no Atlas dos direitos →</a>' in render_relacionados(clusters, a, "artigo-1.html")
    assert "/atlas.html" not in render_relacionados(clusters, a, "artigo-2.html")
    # Na página de tema, o último item da lista, com o nome que o nó tem no mapa
    ultimo = render_pillar_lista(a, {}).splitlines()[-1].strip()
    assert ultimo == '<li><a href="/atlas.html#s-desemprego">«Fiquei desempregado» no Atlas dos direitos</a> <span class="badge">Mapa</span></li>'
    assert "/atlas.html" not in render_pillar_lista(b, {})


def test_no_que_nao_existe_no_atlas_e_reportado(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "atlas.json").write_text(json.dumps({"nos": [{"id": "rsi", "nome": "RSI"}]}), encoding="utf-8")
    dados = json.loads(json.dumps(_CLUSTERS_TESTE))
    dados["clusters"][0]["paginas"][0]["atlas"] = "rsi"
    dados["clusters"][0]["paginas"][1]["atlas"] = "nao-existe"
    (tmp_path / "clusters.json").write_text(json.dumps(dados), encoding="utf-8")

    problemas = [x for x in validar_consistencia(carregar_clusters(tmp_path / "clusters.json"), tmp_path) if "data/atlas.json" in x]

    assert problemas == ["'artigo-2.html' liga ao nó 'nao-existe', que não existe em data/atlas.json"]


# ── Referência a clusters.css ────────────────────────────────────────────

def test_injeta_referencia_clusters_css_num_artigo_membro(tmp_path):
    clusters = _clusters(tmp_path)
    caminho = _escrever(tmp_path, "artigo-1.html", _ARTIGO_COM_MARCADORES)

    processar_pagina(caminho, clusters, raiz=tmp_path)

    conteudo = caminho.read_text(encoding="utf-8")
    assert conteudo.count("/assets/css/clusters.css") == 1
    assert conteudo.index("clusters.css") < conteudo.index("</head>")


def test_ferramenta_nao_precisa_de_badge_nem_relacionados(tmp_path):
    """Simuladores (tipo: ferramenta) são páginas-membro mas não recebem
    navegação contextual — o hero claro que usam é incompatível com o
    texto branco de clusters.css. Ver decisão documentada no CLAUDE.md."""
    clusters_dados = {
        "clusters": [{
            "id": "cluster-a", "nome": "Cluster A", "descricao_curta": "",
            "icone": "🅰️", "pillar": "/p/cluster-a.html",
            "paginas": [
                {"slug": "artigo-1.html", "titulo": "Artigo 1", "tipo": "artigo", "destaque": True},
                {"slug": "sim-1.html", "titulo": "Simulador 1", "tipo": "ferramenta", "destaque": False},
            ],
            "relacionados": [],
        }]
    }
    caminho_json = tmp_path / "clusters.json"
    caminho_json.write_text(json.dumps(clusters_dados, ensure_ascii=False), encoding="utf-8")
    clusters = carregar_clusters(caminho_json)

    pagina_sim = _escrever(tmp_path, "sim-1.html", "<html><head><title>Sim</title></head><body><main><h1>Simulador 1</h1></main></body></html>")
    conteudo_antes = pagina_sim.read_text(encoding="utf-8")

    resultado = processar_pagina(pagina_sim, clusters, raiz=tmp_path)

    assert resultado.alterado is False
    assert "sem entrada" not in resultado.motivo  # é membro do cluster...
    assert "falta" not in resultado.motivo  # ...mas não exige marcadores
    assert pagina_sim.read_text(encoding="utf-8") == conteudo_antes


def test_clusters_css_nao_duplica_em_pagina_ja_com_referencia(tmp_path):
    clusters = _clusters(tmp_path)
    pagina_com_css = _ARTIGO_COM_MARCADORES.replace(
        "<head><title>Artigo 1</title></head>",
        '<head><title>Artigo 1</title><link rel="stylesheet" href="/assets/css/clusters.css"></head>',
    )
    caminho = _escrever(tmp_path, "artigo-1.html", pagina_com_css)

    processar_pagina(caminho, clusters, raiz=tmp_path)

    conteudo = caminho.read_text(encoding="utf-8")
    assert conteudo.count("/assets/css/clusters.css") == 1


# ── "Atualizado recentemente" — extracção de "Verificado a" real ─────────

def test_extrai_data_verificado_formato_barra(tmp_path):
    caminho = _escrever(tmp_path, "artigo-1.html", "<p>Verificado a 24/06/2026</p>")
    assert extrair_verificado_em(caminho).isoformat() == "2026-06-24"


def test_extrai_data_verificado_formato_extenso_com_de(tmp_path):
    caminho = _escrever(tmp_path, "artigo-1.html", "<p>Verificado a 1 de julho de 2026</p>")
    assert extrair_verificado_em(caminho).isoformat() == "2026-07-01"


def test_extrai_data_verificado_formato_extenso_sem_de(tmp_path):
    caminho = _escrever(tmp_path, "artigo-1.html", "<p>Verificado a 24 junho 2026</p>")
    assert extrair_verificado_em(caminho).isoformat() == "2026-06-24"


def test_extrai_ultima_ocorrencia_quando_ha_varias(tmp_path):
    """A convenção do site é várias notas "Verificado a" por secção — a
    canónica é sempre a última, perto do bloco de fontes no fim do corpo."""
    conteudo = (
        "<p>Verificado a 10/01/2026</p>"
        "<p>Verificado a 15/03/2026</p>"
        "<p>Verificado a 1 de julho de 2026</p>"
    )
    caminho = _escrever(tmp_path, "artigo-1.html", conteudo)
    assert extrair_verificado_em(caminho).isoformat() == "2026-07-01"


def test_extrai_devolve_none_sem_data_valida(tmp_path):
    caminho = _escrever(tmp_path, "artigo-1.html", "<p>Sem nenhuma data de verificação aqui.</p>")
    assert extrair_verificado_em(caminho) is None


def test_extrai_devolve_none_para_ficheiro_inexistente(tmp_path):
    assert extrair_verificado_em(tmp_path / "nao-existe.html") is None


def test_render_home_cards_compacto_sem_descricao(tmp_path):
    """Homepage curta (2026-11-13): cada tema é só ícone, nome e contagem —
    a descrição longa fica na página do tema."""
    clusters = _clusters(tmp_path)
    html_gerado = render_home_cards(clusters)
    assert 'class="tema-card"' in html_gerado
    assert 'class="tema-nome"' in html_gerado and 'class="tema-conta"' in html_gerado
    assert 'aria-hidden="true"' in html_gerado
    for c in clusters:
        if not c.oculta_em_apoios:
            assert c.descricao_curta not in html_gerado
