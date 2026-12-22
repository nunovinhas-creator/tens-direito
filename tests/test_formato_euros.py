"""Euros à portuguesa em todo o site: «1.234,50 €», nunca «€1234.50».

Motivo real (2026-12-22): cinco simuladores (abono, CSI, RSI, desemprego e
doença) escreviam o resultado à inglesa, ao lado de textos que usam o ponto
para os milhares.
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

# O da PSU usa toLocaleString, que só põe o ponto a partir de 10.000.
SIMULADORES = [
    p.name for p in sorted(RAIZ.glob("simulador-*.html"))
    if "function formatarEuro(" in p.read_text(encoding="utf-8") and p.name != "simulador-psu.html"
]

CASOS = [
    (0, "0,00 €"),
    (-0.001, "0,00 €"),
    (7.5, "7,50 €"),
    (999.994, "999,99 €"),
    (1234.5, "1.234,50 €"),
    (1150853, "1.150.853,00 €"),
]


@pytest.mark.parametrize("ficheiro", FICHEIROS, ids=lambda p: str(p.relative_to(RAIZ)))
def test_o_euro_vem_depois_do_numero(ficheiro):
    achados = [
        f"linha {n}: …{linha[max(0, m.start() - 30):m.end() + 20].strip()}…"
        for n, linha in enumerate(ficheiro.read_text(encoding="utf-8").splitlines(), 1)
        for m in EURO_ANTES_DO_NUMERO.finditer(linha)
    ]
    assert not achados, f"{ficheiro.name}: euro antes do número — {achados}"


def test_ha_simuladores_para_verificar():
    assert {f"simulador-{s}.html" for s in ("abono", "csi", "rsi", "subsidio-desemprego", "subsidio-doenca")} <= set(SIMULADORES)


@pytest.mark.skipif(
    not (_PLAYWRIGHT_DISPONIVEL and _CHROMIUM_PATH),
    reason="Playwright/Chromium não disponível neste ambiente",
)
@pytest.mark.parametrize("pagina", SIMULADORES)
def test_formatarEuro_igual_em_todos_os_simuladores(servidor, browser, pagina):  # noqa: F811
    page = browser.new_page()
    try:
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(servidor) else r.abort())
        page.goto(f"{servidor}/{pagina}", wait_until="load", timeout=30000)
        obtido = page.evaluate("vs => vs.map(v => formatarEuro(v))", [v for v, _ in CASOS])
    finally:
        page.close()
    # Espaço que não quebra ou espaço simples: para quem lê, é igual.
    assert [t.replace("\u00a0", " ") for t in obtido] == [e for _, e in CASOS]
