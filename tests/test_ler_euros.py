"""Os simuladores lêem os euros como se escrevem em Portugal.

Motivo real (2026-12-22): com `type="number"`, o simulador do CSI recusava
5.634 € de pensões (só aceitava dezenas) e o do abono só aceitava centenas. Nos
outros, o ponto dos milhares era lido como vírgula e o resultado saía errado sem
aviso: «1.200» no subsídio de desemprego dava 537,13 € em vez de 780 €, e
«250.000» no IMT Jovem dava 2,00 € de poupança em vez de 9.042,04 €.

O simulador universal está em `test_simulador_universal_pagina.py`.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from dia_dos_testes import HOJE

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(Path(__file__).parent))
from test_acessibilidade import (  # noqa: E402
    browser,  # noqa: F401  (fixture)
    pytestmark,  # noqa: F401  (mesmo skip sem Chromium)
    servidor,  # noqa: F401  (fixture)
)

LER_EUROS_JS = RAIZ / "assets" / "js" / "ler-euros.js"

ESCRITO_E_LIDO = [
    ("1200", 1200), ("1.200", 1200), ("1 200", 1200), ("1.200,50", 1200.5), ("1200,5", 1200.5),
    ("1200.50", 1200.5), ("1200,", 1200), ("1.200 €", 1200), ("1.150.853", 1150853), ("0", 0), ("0,50", 0.5),
    ("05634", 5634), ("05.634", 5634),  # o «0» que já estava no campo
    ("", None), ("abc", None), ("-5", None), ("1.2000", None), ("0.500", None), ("1,234.56", None), ("1200,505", None),
]

# Página → (campos a preencher, campo em euros, valor com milhares e cêntimos, o que o resultado tem de mostrar).
SIMULADORES = {
    "simulador-abono.html": ({"numCriancas": "1", "idade1": "24"}, "rendimento", 23456.78, "11.728,39"),
    "simulador-csi.html": ({"idadeAnos": "70"}, "pensoesRequerente", 5634.30, "5.634,30"),
    "simulador-subsidio-doenca.html": ({"duracaoDias": "30"}, "salario", 1234.56, "41,15"),
    "simulador-imt-jovem.html": ({"chkIdade": True, "chkNaoDependente": True, "chkSemPropriedade": True},
                                 "valorCompra", 340000.50, {2026: "9.461,50", 2027: "1.859,50"}[HOJE.year]),  # acima do limite de isenção do ano
    "simulador-psu.html": ({"numAdultos": "6"}, "outrosRendimentos", 1034.50, None),
    "simulador-rsi.html": ({"adultos": "6", "dataNascimento": "1980-05-04"}, "outros", 1034.50, "1.034,50"),
    "simulador-subsidio-desemprego.html": ({"dataNascimento": "1974-03-03", "meses": "60"}, "remuneracao", 1234.56, "48,01"),
}


def _escritas(valor):
    """O mesmo valor, como cada pessoa o pode escrever."""
    inteiro, centimos = f"{valor:.2f}".split(".")
    milhares = f"{int(inteiro):,}"
    return [f"{inteiro}.{centimos}", f"{inteiro},{centimos}", f"{milhares.replace(',', '.')},{centimos}",
            f"{milhares.replace(',', ' ')},{centimos} €"]


@pytest.fixture(scope="module")
def page(servidor, browser):  # noqa: F811
    contexto = browser.new_context(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    contexto.add_init_script("try { localStorage.setItem('td_consentimento', 'recusado'); } catch (e) {}")
    p = contexto.new_page()
    p.route("**/*", lambda r: r.continue_() if r.request.url.startswith(servidor) else r.abort())
    yield p
    contexto.close()


def _abrir(page, servidor, pagina):  # noqa: F811
    campos, campo, _, _ = SIMULADORES[pagina]
    page.goto(f"{servidor}/{pagina}", wait_until="load", timeout=30000)
    botao = page.locator("main form button[type=submit]")
    page.wait_for_function("b => !b.disabled", arg=botao.element_handle(), timeout=10000)
    for nome, valor in campos.items():
        e = page.locator(f"#{nome}")
        if valor is True:
            e.check()
        elif e.evaluate("n => n.tagName") == "SELECT":
            e.select_option(valor)
        else:
            e.fill(valor)
    return page.locator(f"#{campo}"), botao


def _calcular(page, campo, botao, escrito):
    page.evaluate("document.getElementById('resultado').innerHTML = ''")
    campo.fill(escrito)
    botao.click()
    return page.evaluate("document.getElementById('resultado').innerText").replace("\u00a0", " ").strip()


@pytest.mark.parametrize("escrito, lido", ESCRITO_E_LIDO)
def test_ler_euros(page, escrito, lido):
    page.goto("about:blank")
    page.add_script_tag(path=str(LER_EUROS_JS))
    assert page.evaluate("t => lerEuros(t)", escrito) == lido


@pytest.mark.parametrize("pagina", SIMULADORES)
def test_o_mesmo_valor_escrito_de_varias_formas(servidor, page, pagina):  # noqa: F811
    _, _, valor, esperado = SIMULADORES[pagina]
    campo, botao = _abrir(page, servidor, pagina)
    resultados = {escrito: _calcular(page, campo, botao, escrito) for escrito in _escritas(valor)}
    assert all(resultados.values()), f"{pagina}: não calculou — {[e for e, r in resultados.items() if not r]}"
    assert len(set(resultados.values())) == 1, f"{pagina}: resultados diferentes para o mesmo valor: {resultados}"
    assert next(iter(resultados.values())) != _calcular(page, campo, botao, "1,20"), f"{pagina}: leu {valor} como 1,20"
    if esperado:
        assert esperado in next(iter(resultados.values()))


@pytest.mark.parametrize("pagina", SIMULADORES)
def test_valor_que_nao_se_percebe_da_aviso_e_nao_calcula(servidor, page, pagina):  # noqa: F811
    campo, botao = _abrir(page, servidor, pagina)
    assert _calcular(page, campo, botao, "1,234.56") == ""
    aviso = campo.evaluate("e => e.validationMessage") + " ".join(page.locator(".erro-campo.show").all_inner_texts())
    assert "valor" in aviso, f"{pagina}: não calculou, mas também não disse porquê"
    assert _calcular(page, campo, botao, "1.234,56"), f"{pagina}: corrigido o valor, continua bloqueado"


def test_campos_do_conjuge_escondidos_nao_bloqueiam(servidor, page):  # noqa: F811
    campo, botao = _abrir(page, servidor, "simulador-csi.html")
    page.select_option("#situacao", "casal")
    page.fill("#pensoesConjuge", "abc")
    assert _calcular(page, campo, botao, "5634") == ""
    page.select_option("#situacao", "isolado")
    assert "5.634,00 €" in _calcular(page, campo, botao, "5634")


def test_limpar_tira_o_aviso_e_os_campos_do_conjuge(servidor, page):  # noqa: F811
    campo, botao = _abrir(page, servidor, "simulador-csi.html")
    page.select_option("#situacao", "casal")
    assert _calcular(page, campo, botao, "abc") == ""
    page.click("main form button[type=reset]")
    page.wait_for_selector("#conjugeGrid", state="hidden")
    assert campo.evaluate("e => e.validationMessage") == ""
    page.fill("#idadeAnos", "70")
    assert "5.634,00 €" in _calcular(page, campo, botao, "5634")


def test_casa_por_zero_euros_nao_calcula(servidor, page):  # noqa: F811
    campo, botao = _abrir(page, servidor, "simulador-imt-jovem.html")
    assert _calcular(page, campo, botao, "0") == ""
    assert "1 €" in campo.evaluate("e => e.validationMessage")


@pytest.mark.parametrize("pagina", sorted(p.name for p in RAIZ.glob("simulador-*.html")))
def test_nenhum_campo_em_euros_e_type_number(pagina):
    html = (RAIZ / pagina).read_text(encoding="utf-8")
    rotulos = {m[1]: m[2] for m in re.finditer(r'<label for="([^"]+)"[^>]*>(.*?)</label>', html, re.S)}
    for campo in re.finditer(r'<input[^>]*type="number"[^>]*>', html):
        nome = re.search(r'\bid="([^"]+)"', campo[0])
        assert not (nome and "€" in rotulos.get(nome[1], "")), (
            f'{pagina}: #{nome[1]} é em euros — usar type="text" inputmode="decimal" e lerCampoEuros()'
        )
