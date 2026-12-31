"""Dia e parâmetros legais usados pelos testes do Step 4c do pipeline diário.

São os de hoje — no pipeline, os do dia da corrida (PIPELINE_HOJE), com que
o Step 1d gerou dados/parametros.json. `tests/test_virar_ano.py` corre os mesmos testes com
ENSAIO_DATA=<1 de janeiro> para saber, antes do tempo, se o pipeline pára
nesse dia: os parâmetros passam então a ser os que o pipeline vai gerar nessa
data (valores com vigência futura já escritos nos YAML), nunca o ficheiro
publicado.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PARAMETROS_JSON = RAIZ / "dados" / "parametros.json"

_ENSAIO = os.environ.get("ENSAIO_DATA")
_DIA = _ENSAIO or os.environ.get("PIPELINE_HOJE")
HOJE = date.fromisoformat(_DIA) if _DIA else date.today()

sys.path.insert(0, str(RAIZ / "scripts"))
from gerar_parametros_json import consolidar  # noqa: E402

FIM_DE_2026 = date(2026, 12, 31)
INICIO_DE_2027 = date(2027, 1, 1)


def parametros_em(dia: date) -> dict:
    """As prestações do parametros.json tal como o pipeline o gera nesse dia.
    Os casos com contas feitas à mão usam um dia fixo: não mudam na viragem do ano."""
    return consolidar(dia)["prestacoes"]


if _ENSAIO:
    PARAMETROS_JSON = Path(tempfile.mkdtemp(prefix="ensaio-")) / "parametros.json"
    PARAMETROS_JSON.write_text(json.dumps(consolidar(HOJE), ensure_ascii=False), encoding="utf-8")
