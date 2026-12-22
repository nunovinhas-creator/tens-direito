"""
scripts/corrida_pipeline.py

O que os passos do pipeline diário têm de partilhar para não discordarem
entre si: o dia da corrida, a contagem de dias consecutivos das máquinas de
estados e a leitura/escrita dos registos do scraper (`data/bloqueios.json` e
`data/fontes_mudou.json`).

Dia da corrida: o pipeline arranca muitas vezes com horas de atraso e pode
passar a meia-noite UTC a meio. Um bloqueio registado às 23:58 e lido às
00:03 com «hoje» recalculado era ignorado, e a fonte ficava OK. O primeiro
passo do workflow fixa `PIPELINE_HOJE`; fora do pipeline vale a data actual.

Só biblioteca padrão — `gerir_estado_fontes.py` importa este módulo e não
pode puxar Playwright/BeautifulSoup.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, List, Optional

VARIAVEL_HOJE = "PIPELINE_HOJE"


class RegistosIlegiveis(ValueError):
    """O ficheiro de registos existe mas não se consegue ler por inteiro."""


def hoje_corrida(agora: Optional[datetime] = None) -> str:
    """Dia da corrida (AAAA-MM-DD). `agora` só conta sem PIPELINE_HOJE.

    Um PIPELINE_HOJE inválido é erro: cair para a data actual escondia
    exactamente a divergência que a variável existe para evitar."""
    fixado = os.environ.get(VARIAVEL_HOJE, "").strip()
    if fixado:
        try:
            if date.fromisoformat(fixado).isoformat() == fixado:
                return fixado
        except ValueError:
            pass
        raise ValueError(f"{VARIAVEL_HOJE}={fixado!r} não é uma data AAAA-MM-DD")
    return (agora or datetime.now(timezone.utc)).strftime("%Y-%m-%d")


def contar_dia(anterior: dict, estado: str, contador: str, hoje: str) -> int:
    """Dias consecutivos em `estado`, contando hoje uma só vez: uma 2.ª
    corrida no mesmo dia (workflow_dispatch) não soma. O campo
    `ultimo_dia_contado` só existe nos estados com contagem; num estado
    gravado antes de 2026-12-22 falta, e conta como dia novo."""
    dias = anterior.get(contador, 0)
    if anterior.get("estado") == estado and anterior.get("ultimo_dia_contado") == hoje:
        return dias
    return dias + 1


def dia_do_registo(registo: dict) -> str:
    """Dia da corrida que escreveu o registo. `data` é a hora real; os
    registos anteriores a 2026-12-22 não têm `dia`."""
    return registo.get("dia") or registo["data"][:10]


def ler_registos(caminho: Path) -> List[dict]:
    """Lista de registos; [] se o ficheiro não existir. Qualquer outra coisa
    que não uma lista de registos com `slug` e `data` é RegistosIlegiveis —
    nunca «sem registos»."""
    if not caminho.exists():
        return []
    try:
        registos = json.loads(caminho.read_text(encoding="utf-8"))
    except ValueError as exc:  # inclui JSONDecodeError e UnicodeDecodeError
        raise RegistosIlegiveis(f"{caminho.name} malformado: {exc}") from exc
    if not isinstance(registos, list):
        raise RegistosIlegiveis(f"{caminho.name} malformado: esperada uma lista")
    for r in registos:
        if not (isinstance(r, dict) and isinstance(r.get("slug"), str)
                and isinstance(r.get("data"), str)):
            raise RegistosIlegiveis(f"{caminho.name} malformado: registo sem slug ou data: {r!r}")
    return registos


def escrever_json_atomico(caminho: Path, dados: Any, *, sort_keys: bool = False) -> None:
    """Ficheiro temporário na mesma pasta + os.replace: uma escrita
    interrompida deixa o ficheiro anterior intacto, nunca metade do novo."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd, temporario = tempfile.mkstemp(dir=caminho.parent, prefix=f".{caminho.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2, sort_keys=sort_keys)
        os.chmod(temporario, 0o644)  # mkstemp cria 0600
        os.replace(temporario, caminho)
    except BaseException:
        Path(temporario).unlink(missing_ok=True)
        raise
