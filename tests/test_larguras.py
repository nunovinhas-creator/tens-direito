"""Nenhuma página pode ser mais larga do que o ecrã, em nenhuma largura.

Motivo real (2026-12-21): entre 701 e 1160px o menu do topo não cabia, saía
do ecrã e a página inteira deslizava para o lado — em TODAS as páginas, em
tablets e telemóveis deitados. Os outros testes só abrem as páginas a 375px
ou a 1280px, por isso nunca o viram.

Mais dois defeitos que só se vêem com a página desenhada:
- frase partida: texto corrido num `display: flex` (cada ligação ou negrito
  vira uma coluna) ou um negrito do meio da frase em linha própria, porque a
  regra do título da caixa (`.aviso strong { display: block }`) apanha todos
  os negritos dela — o certo é `.aviso > strong:first-child`;
- tabela larga que desliza dentro da sua caixa sem se lá chegar pelo teclado
  (WCAG 2.1.1) — `iniciarTabelas()` em `assets/js/nav.js`.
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
    pytestmark,  # noqa: F401  (mesmo skip sem Chromium)
    servidor,  # noqa: F401  (fixture)
)

# A letra do corpo é a do aparelho, e a dos servidores do GitHub (DejaVu Sans)
# é bem mais larga do que as habituais: uma página pode passar aqui e falhar
# lá. É folga útil — num telemóvel com letra maior acontece o mesmo.
#
# Telemóvel pequeno, médio e comum; deitado; tablets ao alto e deitado; os
# dois lados do corte do menu (nav.css); computador.
LARGURAS = [320, 360, 390, 667, 768, 844, 1024, 1160, 1161, 1280]

# Uma página de redireccionamento muda de endereço a meio do teste; o destino
# já está na lista.
PAGINAS = sorted(
    str(p.relative_to(RAIZ)) for p in encontrar_paginas(RAIZ)
    if not re.search(r'http-equiv="refresh"', p.read_text(encoding="utf-8"), re.I)
)

EXCESSO_JS = "document.documentElement.scrollWidth - document.documentElement.clientWidth"

PARTIDO_JS = """
() => {
  const partidos = [];
  for (const el of document.querySelectorAll('main strong, main b, main em, main code, main mark')) {
    const antes = (el.previousSibling && el.previousSibling.nodeType === 3 ? el.previousSibling.nodeValue : '').trim();
    if (el.getClientRects().length && getComputedStyle(el).display === 'block' && antes && !/[.:!?;—]$/.test(antes)) {
      partidos.push(antes.slice(-40) + ' ⏎ ' + el.textContent.trim().slice(0, 40));
    }
  }
  for (const el of document.querySelectorAll('header *, main *, footer *')) {
    const estilo = getComputedStyle(el);
    if (!/flex|grid/.test(estilo.display) || /column/.test(estilo.flexDirection) || !el.getClientRects().length) continue;
    const filhos = [...el.childNodes].filter(n => n.nodeType === 3 ? n.nodeValue.trim()
      : n.nodeType === 1 && n.getClientRects().length && getComputedStyle(n).position !== 'absolute');
    const texto = (el.innerText || '').trim().replace(/\\s+/g, ' ');
    // Rótulos curtos (botão com ícone, selo) são flex de propósito; uma frase não.
    if (filhos.length > 1 && filhos.some(n => n.nodeType === 3) && texto.length > 45) partidos.push(texto.slice(0, 80));
  }
  return partidos;
}
"""

TABELAS_JS = """
() => [...document.querySelectorAll('.tabela-wrap')]
  .filter(c => (c.scrollWidth > c.clientWidth + 1) !== (c.getAttribute('tabindex') === '0'))
  .map(c => (c.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 60))
"""


@pytest.fixture(scope="module")
def page(servidor, browser):  # noqa: F811
    p = browser.new_page()
    p.route("**/*", lambda r: r.continue_() if r.request.url.startswith(servidor) else r.abort())
    yield p
    p.close()


def _abrir(page, url, largura):
    page.set_viewport_size({"width": largura, "height": 800})
    page.goto(url, wait_until="load", timeout=30000)
    page.evaluate("document.fonts.ready.then(() => null)")  # a letra dos títulos, senão mede a de recurso
    page.evaluate("document.querySelectorAll('main details').forEach(d => { d.open = true; })")


@pytest.mark.parametrize("pagina", PAGINAS)
def test_cabe_no_ecra_em_todas_as_larguras(servidor, page, pagina):  # noqa: F811
    _abrir(page, f"{servidor}/{pagina}", LARGURAS[0])
    # A ligação «Saltar para o conteúdo» só aparece com o foco do teclado.
    espreita = page.evaluate("document.querySelector('.skip-link')?.getBoundingClientRect().bottom ?? 0")
    assert espreita <= 0, f"{pagina}: «Saltar para o conteúdo» à vista {espreita}px no topo do ecrã"
    excessos = {}
    for largura in LARGURAS:
        page.set_viewport_size({"width": largura, "height": 800})
        if (excesso := page.evaluate(EXCESSO_JS)) > 0:
            excessos[f"{largura}px"] = f"+{excesso}px"
    assert not excessos, f"{pagina}: mais larga do que o ecrã a {excessos}"


@pytest.mark.parametrize("pagina", PAGINAS)
def test_texto_inteiro_e_tabelas_ao_alcance_do_teclado(servidor, page, pagina):  # noqa: F811
    _abrir(page, f"{servidor}/{pagina}", 390)
    partidos = page.evaluate(PARTIDO_JS)
    assert not partidos, f"{pagina}: frase partida (display: flex ou block a meio do texto): {partidos}"
    # O nav.js só mede as tabelas dos <details> abertos acima no desenho seguinte.
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => setTimeout(r, 0)))")
    fora = page.evaluate(TABELAS_JS)
    assert not fora, f"{pagina}: tabela que desliza sem se lá chegar pelo teclado (ou o contrário): {fora}"


def test_mes_seguinte_do_calendario_cabe_no_ecra(servidor, browser):  # noqa: F811
    """O topo do mês seguinte está num <template> até à meia-noite do dia 1.
    Em janeiro de 2027, «sem data — confirma na Segurança Social» numa coluna
    que não partia linhas fazia a página inteira deslizar no telemóvel."""
    html = (RAIZ / "calendario-pagamentos-seguranca-social.html").read_text(encoding="utf-8")
    for mes in re.findall(r'<template id="cal-vista-(\d{4}-\d{2})"', html):
        pagina = browser.new_page(viewport={"width": 320, "height": 800})
        try:
            pagina.clock.install(time=f"{mes}-01T09:00:00Z")
            pagina.goto(f"{servidor}/calendario-pagamentos-seguranca-social.html")
            pagina.wait_for_selector(f'#cal-corrente[data-mes="{mes}"]', state="attached")
            assert pagina.evaluate(EXCESSO_JS) <= 0, mes
        finally:
            pagina.close()
