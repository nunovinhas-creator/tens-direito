"""Identidade visual «Sublinhado» — `assets/css/branding.css`.

Uma letra, um desenho ou um ícone em falta não dá erro nenhum no
navegador: a página fica só mais feia, em silêncio. O mesmo com texto da cor
do fundo: o axe não o conta como violação (contraste 1:1 fica em
"incomplete"), por isso `test_acessibilidade.py` passa com texto invisível.
Estes testes tornam essas falhas visíveis.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))
from sincronizar_clusters import encontrar_paginas  # noqa: E402
from test_acessibilidade import (  # noqa: E402
    browser,  # noqa: F401  (fixture)
    pytestmark as so_com_chromium,
    servidor,  # noqa: F401  (fixture)
)

CSS = (RAIZ / "assets" / "css" / "branding.css").read_text(encoding="utf-8")
SEM_COMENTARIOS = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)


def test_ficheiros_referidos_existem():
    caminhos = re.findall(r'url\("(/[^"]+)"\)', SEM_COMENTARIOS)
    assert caminhos, "nenhum ficheiro referido — o padrão deste teste deixou de servir"
    em_falta = [c for c in caminhos if not (RAIZ / c.lstrip("/")).is_file()]
    assert not em_falta, f"branding.css refere ficheiros que não existem: {em_falta}"


def test_todas_as_paginas_carregam_a_identidade():
    """Tem de vir depois do último <style>: antes dele, os estilos da página ganham."""
    paginas = list(encontrar_paginas(RAIZ))
    assert paginas, "nenhuma página encontrada — o padrão deste teste deixou de servir"
    erradas = []
    for pagina in paginas:
        html = pagina.read_text(encoding="utf-8")
        ligacao = html.find('<link rel="stylesheet" href="/assets/css/branding.css">')
        if ligacao == -1 or ligacao < html.rfind("<style"):
            erradas.append(str(pagina.relative_to(RAIZ)))
    assert not erradas, f"páginas sem branding.css depois do <style>: {erradas}"


@pytest.mark.parametrize("classe", ["tema-card", "sim-card"])
def test_cada_cartao_da_pagina_inicial_tem_icone(classe):
    html = (RAIZ / "index.html").read_text(encoding="utf-8")
    hrefs = re.findall(rf'<a href="([^"]+)" class="{classe}"', html)
    assert hrefs, f"nenhum .{classe} em index.html"
    sem_icone = [h for h in hrefs if f'.{classe}[href="{h}"] .emoji' not in SEM_COMENTARIOS]
    assert not sem_icone, f"cartões sem ícone em branding.css: {sem_icone}"


def test_impressao_nao_e_afectada():
    """Fora de `@media screen` só ficam a letra e a atribuição NV Labs."""
    resto, i = "", 0
    while (inicio := SEM_COMENTARIOS.find("@media screen", i)) != -1:
        resto += SEM_COMENTARIOS[i:inicio]
        nivel, j = 0, SEM_COMENTARIOS.index("{", inicio)
        while True:
            nivel += {"{": 1, "}": -1}.get(SEM_COMENTARIOS[j], 0)
            j += 1
            if nivel == 0:
                break
        i = j
    resto += SEM_COMENTARIOS[i:]
    selectores = [s.strip() for s in re.findall(r"([^{}]+)\{", resto)]
    fora = [s for s in selectores if s != "@font-face" and "footer-nvlabs" not in s]
    assert not fora, f"regras fora de @media screen: {fora}"


# Texto das zonas que a identidade pinta: cor calculada contra o fundo opaco
# mais próximo e, onde há um traço por trás, também contra o marcador.
LEGIBILIDADE_JS = """
() => {
  const rgb = c => (c.match(/[\\d.]+/g) || []).map(Number);
  const lum = c => {
    const [r, g, b] = c.map(v => (v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const racio = (a, b) => {
    const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
    return (x + 0.05) / (y + 0.05);
  };
  const MARCADOR = [205, 239, 106];
  const ZONAS = '.barra-topo-regiao, .destaque-banda, .nav-wrap, .hero, .urgente-banda, main h2, main .badge, main .card strong';
  document.querySelectorAll('main details').forEach(d => { d.open = true; });
  const maus = [];
  const textos = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (textos.nextNode()) {
    const texto = textos.currentNode.nodeValue.trim();
    const el = textos.currentNode.parentElement;
    if (!texto || !el.closest(ZONAS) || el.closest('svg, script, style') || !el.getClientRects().length) continue;
    const estilo = getComputedStyle(el);
    const px = parseFloat(estilo.fontSize);
    if (px === 0 || estilo.visibility === 'hidden') continue;
    const fundos = [];
    let no = el;
    for (; no; no = no.parentElement) {
      const c = getComputedStyle(no);
      if (c.backgroundImage !== 'none') fundos.push(MARCADOR);
      const cor = rgb(c.backgroundColor);
      if (cor.length === 3 || cor[3] === 1) { fundos.push(cor.slice(0, 3)); break; }
    }
    if (!no) fundos.push([255, 255, 255]);
    const minimo = px >= 24 || (px >= 18.66 && Number(estilo.fontWeight) >= 700) ? 3 : 4.5;
    const pior = Math.min(...fundos.map(f => racio(rgb(estilo.color).slice(0, 3), f)));
    if (pior < minimo) maus.push(`${pior.toFixed(2)}:1 em «${texto.slice(0, 50)}»`);
  }
  return maus;
}
"""


@so_com_chromium
def test_texto_legivel_sobre_os_fundos_da_identidade(servidor, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(servidor) else r.abort())
    maus = {}
    try:
        for pagina in sorted(encontrar_paginas(RAIZ)):
            if re.search(r'http-equiv="refresh"', pagina.read_text(encoding="utf-8"), re.I):
                continue  # página de redireccionamento: o destino já é visitado
            rel = str(pagina.relative_to(RAIZ))
            page.goto(f"{servidor}/{rel}", wait_until="load", timeout=30000)
            if encontrados := page.evaluate(LEGIBILIDADE_JS):
                maus[rel] = encontrados
    finally:
        page.close()
    assert not maus, f"texto ilegível: {maus}"
