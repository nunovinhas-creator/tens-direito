#!/usr/bin/env python3
"""Lista os valores do site que dependem do IAS e projecta-os para outro IAS.

Sessão manual, só leitura — nunca escreve em páginas nem em YAML.

Procura, em todas as páginas publicadas e em ``dados/parametros/*.yaml``, os
valores em euros que são exactamente ``m × IAS_actual`` (arredondados ao
cêntimo) para um multiplicador ``m`` "redondo" (ver ``MULTIPLICADORES``), e
mostra o valor equivalente com o IAS novo.

Uso:
    python scripts/projetar_ias.py --ias-novo <valor>
    python scripts/projetar_ias.py --ias-novo <valor> --markdown relatorio.md

Limites conhecidos (por isso é uma lista para conferir, nunca para aplicar às
cegas):
- um valor que por coincidência é m × IAS aparece na lista mesmo que não
  dependa do IAS — confirmar a base legal antes de mudar;
- valores derivados de IAS de anos anteriores (rendimentos de 2024/2025, etc.)
  não são apanhados, de propósito — não mudam com a portaria nova;
- percentagens e valores sem relação com o IAS (portarias próprias: abono,
  RSI, PSI, CSI) ficam de fora — mudam por portaria própria.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

from sincronizar_clusters import encontrar_paginas  # noqa: E402

IAS_ACTUAL = Decimal("555.39")

# Multiplicadores mensais usados em diplomas de prestações e no IRS.
_BASE = [
    "0.2", "0.25", "0.3", "0.35", "0.4", "0.5", "0.6", "0.7", "0.75", "0.8",
    "1", "1.1", "1.15", "1.2", "1.25", "1.3", "1.4", "1.5", "1.75", "2",
    "2.5", "3", "3.5", "4", "4.5", "5", "6", "8", "9", "10", "12",
    "15", "16", "18", "20", "24", "25", "30", "40", "48", "50", "55",
    "60", "72", "80", "100", "120", "240", "450",
]
MULTIPLICADORES: dict[Decimal, str] = {}
for b in _BASE:
    MULTIPLICADORES[Decimal(b)] = f"{b.replace('.', ',')} × IAS"
# Valores anuais (14 meses). Só depois dos mensais, para que 60 fique
# «60 × IAS» e não «5 × IAS × 12».
for b in _BASE:
    MULTIPLICADORES.setdefault(Decimal(b) * 14, f"{b.replace('.', ',')} × IAS × 14")
    MULTIPLICADORES.setdefault(Decimal(b) * 12, f"{b.replace('.', ',')} × IAS × 12")

RE_EUR = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+|\d+),(\d{2})(?!\d)")
RE_YAML_VALOR = re.compile(r"^\s*valor:\s*(\d+(?:\.\d+)?)\s*$")


def cent(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def fmt(x: Decimal) -> str:
    inteiro, dec = f"{cent(x):.2f}".split(".")
    grupos = []
    while len(inteiro) > 3:
        grupos.insert(0, inteiro[-3:])
        inteiro = inteiro[:-3]
    grupos.insert(0, inteiro)
    return ".".join(grupos) + "," + dec


def tabela_valores(ias: Decimal) -> dict[Decimal, tuple[Decimal, str]]:
    """valor arredondado → (multiplicador, rótulo)."""
    out: dict[Decimal, tuple[Decimal, str]] = {}
    for m, rotulo in sorted(MULTIPLICADORES.items()):
        v = cent(m * ias)
        if v >= Decimal("50"):  # valores pequenos dão coincidências a mais
            out.setdefault(v, (m, rotulo))
    return out


def texto_visivel(html: str) -> str:
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?s)<!--.*?-->", " ", html)
    return re.sub(r"<[^>]+>", " ", html)


def recolher(ias: Decimal) -> dict[Decimal, dict[str, int]]:
    alvo = tabela_valores(ias)
    achados: dict[Decimal, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for caminho in encontrar_paginas(RAIZ):
        nome = caminho.relative_to(RAIZ).as_posix()
        if re.fullmatch(r"noticias(-\d{4})?\.html", nome):
            continue  # notícias citam valores de outros anos, de propósito
        texto = texto_visivel(caminho.read_text(encoding="utf-8"))
        for inteiro, dec in RE_EUR.findall(texto):
            v = Decimal(inteiro.replace(".", "") + "." + dec)
            if v in alvo:
                achados[v][nome] += 1
    for yaml in sorted((RAIZ / "dados" / "parametros").glob("*.yaml")):
        for linha in yaml.read_text(encoding="utf-8").splitlines():
            m = RE_YAML_VALOR.match(linha)
            if m:
                v = cent(Decimal(m.group(1)))
                if v in alvo:
                    achados[v][yaml.relative_to(RAIZ).as_posix()] += 1
    return achados


def relatorio(ias_novo: Decimal) -> str:
    alvo = tabela_valores(IAS_ACTUAL)
    achados = recolher(IAS_ACTUAL)
    linhas = [
        f"# Valores que dependem do IAS — {fmt(IAS_ACTUAL)} € → {fmt(ias_novo)} €",
        "",
        "Gerado por `scripts/projetar_ias.py`. Lista para conferir: confirma a "
        "base legal de cada valor antes de o mudar.",
        "",
        "| Multiplicador | Valor actual | Valor novo | Onde aparece |",
        "|---|---|---|---|",
    ]
    for v in sorted(achados):
        m, rotulo = alvo[v]
        onde = ", ".join(
            f"{p} ({n})" if n > 1 else p for p, n in sorted(achados[v].items())
        )
        linhas.append(f"| {rotulo} | {fmt(v)} € | {fmt(m * ias_novo)} € | {onde} |")
    linhas += ["", f"Total: {len(achados)} valores distintos."]
    return "\n".join(linhas) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ias-novo", required=True, type=Decimal)
    ap.add_argument("--markdown", type=Path, help="grava o relatório neste ficheiro")
    args = ap.parse_args(argv)
    texto = relatorio(args.ias_novo)
    if args.markdown:
        args.markdown.write_text(texto, encoding="utf-8")
    print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
