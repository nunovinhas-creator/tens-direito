"""O menu do telemóvel é igual em todas as páginas, com a pesquisa alinhada.

Motivo real (2026-12-22): os títulos dos resultados saíam centrados e o resto
à esquerda, porque `.nav-mobile-menu a` pesa mais do que `.resultado-item`. E o
`<style>` de cada página chegava ao menu: a margem de `.nav-search` estreitava
o campo na página inicial, e as regras `details` das perguntas frequentes
mudavam a altura da linha «Apoios». Nada disto dá erro nem alarga a página, por
isso nenhum outro teste o via.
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

# Uma página de redireccionamento não tem menu; o destino já está na lista.
PAGINAS = sorted(
    str(p.relative_to(RAIZ)) for p in encontrar_paginas(RAIZ)
    if not re.search(r'http-equiv="refresh"', p.read_text(encoding="utf-8"), re.I)
)

MEDIR_JS = """
() => {
  const menu = document.getElementById('navMobileMenu');
  document.querySelector('.nav-toggle').click();
  const caixa = e => e.getBoundingClientRect();
  const lados = e => [caixa(e).left, caixa(e).right].map(Math.round);
  const campo = menu.querySelector('input[type="search"]');
  const acordeao = menu.querySelector('.nav-mobile-acordeao');
  acordeao.open = false;
  const medidas = {
    menu: lados(menu.querySelector('.nav-mobile-grid')),
    campo: lados(campo),
    folga: Math.round(caixa(acordeao).height - caixa(acordeao.querySelector('summary')).height),
  };
  campo.value = 'abono';
  campo.dispatchEvent(new Event('input', { bubbles: true }));
  const itens = [...menu.querySelectorAll('.resultado-item')];
  medidas.resultados = itens.length;
  medidas.campoComResultados = lados(campo);
  medidas.desalinhados = itens
    .filter(a => [...a.children].some(c => Math.abs(caixa(c).left - caixa(a).left) > 1))
    .map(a => a.innerText.split('\\n')[0].slice(0, 50));
  return medidas;
}
"""


@pytest.fixture(scope="module")
def page(servidor, browser):  # noqa: F811
    p = browser.new_page(viewport={"width": 390, "height": 844})
    p.route("**/*", lambda r: r.continue_() if r.request.url.startswith(servidor) else r.abort())
    yield p
    p.close()


@pytest.mark.parametrize("pagina", PAGINAS)
def test_menu_igual_em_todas_as_paginas(servidor, page, pagina):  # noqa: F811
    page.goto(f"{servidor}/{pagina}", wait_until="load", timeout=30000)
    m = page.evaluate(MEDIR_JS)
    assert m["resultados"], f"{pagina}: a pesquisa do menu não deu resultados para «abono»"
    assert not m["desalinhados"], f"{pagina}: resultados desalinhados no menu: {m['desalinhados']}"
    assert m["campo"] == m["campoComResultados"] == m["menu"], (
        f"{pagina}: o campo de pesquisa não ocupa a largura do menu: {m}"
    )
    assert m["folga"] <= 1, f"{pagina}: a linha «Apoios» tem mais {m['folga']}px do que o seu texto"
