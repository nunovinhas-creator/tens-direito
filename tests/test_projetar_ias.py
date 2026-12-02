"""scripts/projetar_ias.py — encontra os valores ligados ao IAS e projecta-os."""

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import projetar_ias as p  # noqa: E402


def test_formato_portugues():
    assert p.fmt(Decimal("128911.2")) == "128.911,20"
    assert p.fmt(Decimal("537.13")) == "537,13"


def test_rotulo_prefere_multiplicador_mensal_e_x14_no_abono():
    t = p.tabela_valores(p.IAS_ACTUAL)
    assert t[Decimal("32227.80")][1] == "60 × IAS"
    assert t[Decimal("3759.91")][1] == "0,5 × IAS × 14"


def test_relatorio_real_projecta_o_tecto_do_subsidio_de_desemprego():
    texto = p.relatorio(Decimal("555.39"))
    linha = next(x for x in texto.splitlines() if x.startswith("| 2,5 × IAS |"))
    assert "1.342,83 €" in linha and "1.388,48 €" in linha
    assert "subsidio-desemprego.html" in linha


def test_main_nunca_escreve_em_paginas(tmp_path, capsys):
    saida = tmp_path / "r.md"
    assert p.main(["--ias-novo", "555.39", "--markdown", str(saida)]) == 0
    assert saida.read_text(encoding="utf-8").startswith("# Valores que dependem do IAS")
