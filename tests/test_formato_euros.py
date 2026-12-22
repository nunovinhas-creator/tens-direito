"""Euros à portuguesa em todo o site: «1.234,50 €», nunca «€1234.50».

Motivo real (2026-12-22): cinco simuladores (abono, CSI, RSI, desemprego e
doença) escreviam o resultado à inglesa, ao lado de textos que usam o ponto
para os milhares.

O meio cêntimo arredonda para cima, como na tabela das famílias monoparentais
do guia prático da Segurança Social. toFixed() corta-o quase metade das vezes:
o simulador da PSU dizia 268,56 € na tabela e 268,57 € no texto da página.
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
    _PLAYWRIGHT_DISPONIVEL,
    _CHROMIUM_PATH,
    browser,  # noqa: F401  (fixture)
    servidor,  # noqa: F401  (fixture)
)

# «€12», «€${valor}» ou '€' + valor.
EURO_ANTES_DO_NUMERO = re.compile(r"""€(?:\d|\$\{)|(['"])€\1\s*\+""")

FICHEIROS = encontrar_paginas(RAIZ) + sorted((RAIZ / "assets" / "js").glob("*.js")) + [RAIZ / "scripts" / "pesquisa.js"]

SIMULADORES = [
    p.name for p in sorted(RAIZ.glob("simulador-*.html"))
    if "function formatarEuro(" in p.read_text(encoding="utf-8")
]

CASOS = [
    (0, "0,00 €"),
    (-0.001, "0,00 €"),
    (7.5, "7,50 €"),
    (999.994, "999,99 €"),
    (1234.5, "1.234,50 €"),
    (1150853, "1.150.853,00 €"),
    (537.13 * 0.5, "268,57 €"),
    # Abono de 2026 com a majoração de 50%, como no guia prático das majorações
    # do ISS, I.P., de 03/07/2026. Estas contas dão todas meio cêntimo.
    (161.65 * 1.5, "242,48 €"),
    (132.07 * 1.5, "198,11 €"),
    (88.43 * 1.5, "132,65 €"),
    (75.13 * 1.5, "112,70 €"),
    (59.33 * 1.5, "89,00 €"),
    (54.35 * 1.5, "81,53 €"),
    (44.77 * 1.5, "67,16 €"),
]

# Todos os meios cêntimos até 5.000 €, contra a conta feita só com inteiros.
MEIOS_CENTIMOS = """() => {
  const errados = [];
  for (let c = 0; c < 500000; c++) {
    const meio = (c * 10 + 5) / 1000, certo = String(c + 1).padStart(3, '0');
    const euros = certo.slice(0, -2).replace(/\\B(?=(\\d{3})+$)/g, '.') + ',' + certo.slice(-2);
    if (formatarEuro(meio).replace(/[\\s€]/g, '') !== euros) errados.push(meio);
    else if (typeof arredondarCentimos === 'function' && Math.round(arredondarCentimos(meio) * 100) !== c + 1) errados.push(meio);
  }
  return [errados.length, errados.slice(0, 3)];
}"""


@pytest.mark.parametrize("ficheiro", FICHEIROS, ids=lambda p: str(p.relative_to(RAIZ)))
def test_o_euro_vem_depois_do_numero(ficheiro):
    achados = [
        f"linha {n}: …{linha[max(0, m.start() - 30):m.end() + 20].strip()}…"
        for n, linha in enumerate(ficheiro.read_text(encoding="utf-8").splitlines(), 1)
        for m in EURO_ANTES_DO_NUMERO.finditer(linha)
    ]
    assert not achados, f"{ficheiro.name}: euro antes do número — {achados}"


def test_ha_simuladores_para_verificar():
    esperados = ("abono", "csi", "rsi", "subsidio-desemprego", "subsidio-doenca", "psu", "imt-jovem")
    assert {f"simulador-{s}.html" for s in esperados} <= set(SIMULADORES)


precisa_de_browser = pytest.mark.skipif(
    not (_PLAYWRIGHT_DISPONIVEL and _CHROMIUM_PATH),
    reason="Playwright/Chromium não disponível neste ambiente",
)


@pytest.fixture
def abrir(servidor, browser):  # noqa: F811
    paginas = []

    def _abrir(nome):
        page = browser.new_page()
        paginas.append(page)
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(servidor) else r.abort())
        page.goto(f"{servidor}/{nome}", wait_until="load", timeout=30000)
        return page

    yield _abrir
    for page in paginas:
        page.close()


@precisa_de_browser
@pytest.mark.parametrize("pagina", SIMULADORES)
def test_formatarEuro_igual_em_todos_os_simuladores(abrir, pagina):
    obtido = abrir(pagina).evaluate("vs => vs.map(v => formatarEuro(v))", [v for v, _ in CASOS])
    # O espaço antes do € nunca quebra: o € não cai sozinho na linha de baixo.
    assert obtido == [e.replace(" ", "\u00a0") for _, e in CASOS]


@precisa_de_browser
@pytest.mark.parametrize("pagina", SIMULADORES)
def test_o_meio_centimo_arredonda_para_cima(abrir, pagina):
    assert abrir(pagina).evaluate(MEIOS_CENTIMOS) == [0, []]


@precisa_de_browser
def test_psu_a_tabela_e_o_texto_dizem_o_mesmo_valor_de_referencia(abrir):
    page = abrir("simulador-psu.html")
    linha = page.locator("main table tr", has_text="Valor de Referência")
    linha.wait_for(timeout=5000)
    na_tabela = re.search(r"\d+,\d\d", linha.locator("td").nth(1).inner_text())
    no_texto = re.search(r"Valor de Referência (\d+,\d\d)", page.locator("main").inner_text())
    assert na_tabela and no_texto
    assert na_tabela[0] == no_texto[1]
