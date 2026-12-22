#!/usr/bin/env python3
"""
scripts/gerir_estado_fontes.py

Máquina de estados das fontes do scraper (Fase 2 do robustecimento do
Shadow Mode / higiene de Issues). Lê os registos de hoje escritos por
`scraper_playwright.py` — `data/bloqueios.json` (não se conseguiu ler) e
`data/fontes_mudou.json` (respondeu, mas o conteúdo esperado desapareceu) —
e `data/estado_fontes.json` (corrida anterior, se existir) e calcula o novo
estado por fonte monitorizada:

- `OK`        — `{estado, dias_consecutivos_bloqueado: 0, ultima_ok: hoje}`
- `BLOQUEADO` — `{estado, dias_consecutivos_bloqueado: n,
                  ultimo_dia_contado, ultima_ok}`
- `MUDOU`     — `{estado, dias_consecutivos_bloqueado: 0,
                  dias_consecutivos_mudou: n, ultimo_dia_contado, ultima_ok}`

Uma 2.ª corrida no mesmo dia (`ultimo_dia_contado` igual a hoje) não soma.

As duas contagens nunca se somam: são problemas diferentes (acesso negado
vs. página que mudou), com Issues diferentes. Só `OK` actualiza `ultima_ok`.

Um ficheiro de registos malformado é erro (exit 1), nunca «sem bloqueios»:
sem o conseguir ler, todas as fontes passavam a OK.

Puramente funcional na parte de decisão (`calcular_novo_estado`,
`fontes_para_issue`) — não cria, fecha nem comenta nenhuma Issue; isso
é feito pelo passo GitHub Actions seguinte no pipeline, que lê
`data/estado_fontes.json` já actualizado. Este módulo também não
importa `scraper_playwright` nem Playwright/BeautifulSoup — a lista de
fontes monitorizadas é a mesma lista usada no step "Detectar mudanças"
de `pipeline-diario.yml`, mantida aqui em sincronia deliberada (ver
`SLUGS_MONITORIZADOS`).

Regra: só se abre Issue (`fonte-bloqueada` ou `fonte-mudou`) ao 3.º dia
consecutivo (`LIMIAR_DIAS_PARA_ISSUE`) — bloqueios de 1-2 dias a fontes
oficiais são frequentemente transitórios e ficam só registados aqui,
sem ruído no GitHub.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from corrida_pipeline import (
    RegistosIlegiveis, contar_dia, dia_do_registo, escrever_json_atomico, hoje_corrida, ler_registos,
)

LIMIAR_DIAS_PARA_ISSUE = 3

# Mesmas fontes do mapa `fontes` no step "Detectar mudanças" de
# pipeline-diario.yml — mantidas aqui à parte porque este módulo não
# importa scraper_playwright (evita puxar Playwright/BeautifulSoup só
# para calcular um estado).
SLUGS_MONITORIZADOS = (
    "seg_social_abono",
    "seg_social_rsi",
    "igefe_mega",
    "iefp_desemprego",
    "dre_psu",
    # Watchlist do cluster Habitação (Sessão 3, 2026-07-20) — mesma
    # máquina de estados de fontes bloqueadas do dre_psu.
    "dre_habitacao_paer",
    "dre_habitacao_garantia",
    # Sentinela do IAS (2026-07-28) — mesma máquina de estados.
    "dre_ias",
    # Sentinela irmão do dre_psu (2026-08-16, Fase 2, Commit 5/5) — vigia
    # as Portarias de regulamentação do DL 166/2026 (art. 17.º; arts.
    # 32.º/59.º) que o próprio dre_psu já não cobre. Mesma máquina de
    # estados.
    "dre_psu_regulamentacao",
    # Sentinela irmão do dre_habitacao_garantia (2026-09-15) — vigia uma
    # Portaria de prorrogação/alteração da Garantia Pública (DL 44/2024)
    # que o próprio dre_habitacao_garantia (só Decreto-Lei) não cobre.
    # Mesma máquina de estados.
    "dre_habitacao_garantia_portaria",
    # dre_smn retirado a 2026-12-09 (cego; coberto pelo Observador do DR).
)


def calcular_novo_estado(
    estado_anterior: Dict[str, dict],
    slugs_bloqueados_hoje: List[str],
    todos_os_slugs: List[str],
    *,
    hoje: str,
    slugs_mudou_hoje: Iterable[str] = (),
) -> Dict[str, dict]:
    """Calcula o estado do dia para cada fonte monitorizada.

    Uma fonte sem registo de hoje é tratada como recuperada/OK — reinicia
    os contadores e actualiza `ultima_ok`. Passar de BLOQUEADO a MUDOU (ou o
    contrário) recomeça a contagem do estado novo em 1.
    """
    estado_anterior = estado_anterior or {}
    bloqueados_hoje = set(slugs_bloqueados_hoje or [])
    mudou_hoje = set(slugs_mudou_hoje or [])
    novo_estado: Dict[str, dict] = {}

    for slug in todos_os_slugs:
        anterior = estado_anterior.get(slug) or {}
        ultima_ok = anterior.get("ultima_ok")

        if slug in bloqueados_hoje:
            novo_estado[slug] = {
                "estado": "BLOQUEADO",
                "dias_consecutivos_bloqueado": contar_dia(
                    anterior, "BLOQUEADO", "dias_consecutivos_bloqueado", hoje),
                "ultimo_dia_contado": hoje,
                "ultima_ok": ultima_ok,
            }
        elif slug in mudou_hoje:
            novo_estado[slug] = {
                "estado": "MUDOU",
                "dias_consecutivos_bloqueado": 0,
                "dias_consecutivos_mudou": contar_dia(anterior, "MUDOU", "dias_consecutivos_mudou", hoje),
                "ultimo_dia_contado": hoje,
                "ultima_ok": ultima_ok,
            }
        else:
            novo_estado[slug] = {
                "estado": "OK",
                "dias_consecutivos_bloqueado": 0,
                "ultima_ok": hoje,
            }

    return novo_estado


def _no_limiar(estado: Dict[str, dict], nome: str, contador: str, limiar: int) -> List[str]:
    return sorted(
        slug
        for slug, info in (estado or {}).items()
        if info.get("estado") == nome and info.get(contador, 0) >= limiar
    )


def fontes_para_issue(estado: Dict[str, dict], *, limiar: int = LIMIAR_DIAS_PARA_ISSUE) -> List[str]:
    """Slugs bloqueados com `dias_consecutivos_bloqueado >= limiar` hoje —
    candidatos a Issue (criada ao atingir o limiar, comentada nos dias
    seguintes enquanto o bloqueio persistir; dedup fica a cargo do passo
    que consome esta lista, por título já contém o slug)."""
    return _no_limiar(estado, "BLOQUEADO", "dias_consecutivos_bloqueado", limiar)


def fontes_mudou_para_issue(estado: Dict[str, dict], *, limiar: int = LIMIAR_DIAS_PARA_ISSUE) -> List[str]:
    """O mesmo para MUDOU (Issue `fonte-mudou`)."""
    return _no_limiar(estado, "MUDOU", "dias_consecutivos_mudou", limiar)


def fontes_recuperadas(estado_anterior: Dict[str, dict], estado_novo: Dict[str, dict]) -> List[str]:
    """Slugs que estavam BLOQUEADO ou MUDOU no estado anterior e passaram a
    OK nesta execução — candidatos a fecho automático da Issue
    correspondente (se existir)."""
    estado_anterior = estado_anterior or {}
    return sorted(
        slug
        for slug, novo in (estado_novo or {}).items()
        if (estado_anterior.get(slug) or {}).get("estado") in ("BLOQUEADO", "MUDOU")
        and novo.get("estado") == "OK"
    )


def carregar_estado(caminho: Path) -> Dict[str, dict]:
    if not caminho.exists():
        return {}
    try:
        conteudo = json.loads(caminho.read_text(encoding="utf-8"))
        return conteudo if isinstance(conteudo, dict) else {}
    except json.JSONDecodeError as exc:
        # Nunca em silêncio: cair para {} aqui reinicia a contagem de dias
        # consecutivos bloqueado de TODAS as fontes -- se acontecer sem
        # aviso nenhum, uma fonte já a meio da contagem para Issue nunca
        # a atinge.
        print(f"⚠ {caminho.name} malformado ({exc}) — estado das fontes reiniciado a partir de zero.")
        return {}


def guardar_estado(caminho: Path, estado: Dict[str, dict]) -> None:
    escrever_json_atomico(caminho, estado, sort_keys=True)


def _slugs_de_hoje(caminho: Path, hoje: str) -> List[str]:
    """Fontes com registo da corrida de hoje. RegistosIlegiveis passa para
    quem chama: um ficheiro ilegível nunca conta como «nenhuma»."""
    return sorted({r["slug"] for r in ler_registos(caminho) if dia_do_registo(r) == hoje})


def main(*, raiz: Optional[Path] = None, hoje: Optional[str] = None) -> Dict[str, dict]:
    raiz = raiz or Path(__file__).resolve().parent.parent
    hoje = hoje or hoje_corrida()
    dados = raiz / "data"
    caminho_estado = dados / "estado_fontes.json"

    bloqueados = _slugs_de_hoje(dados / "bloqueios.json", hoje)
    mudou = _slugs_de_hoje(dados / "fontes_mudou.json", hoje)

    estado_anterior = carregar_estado(caminho_estado)
    estado_novo = calcular_novo_estado(
        estado_anterior, bloqueados, list(SLUGS_MONITORIZADOS), hoje=hoje, slugs_mudou_hoje=mudou
    )
    guardar_estado(caminho_estado, estado_novo)

    para_issue = fontes_para_issue(estado_novo)
    mudou_para_issue = fontes_mudou_para_issue(estado_novo)
    recuperadas = fontes_recuperadas(estado_anterior, estado_novo)
    print(f"Estado de fontes actualizado ({hoje}): {len(para_issue)} bloqueada(s) e "
          f"{len(mudou_para_issue)} MUDOU para issue, {len(recuperadas)} recuperada(s)")
    for slug in para_issue:
        print(f"  - {slug}: {estado_novo[slug]['dias_consecutivos_bloqueado']} dia(s) consecutivos bloqueado")
    for slug in mudou_para_issue:
        print(f"  - {slug}: {estado_novo[slug]['dias_consecutivos_mudou']} dia(s) consecutivos MUDOU")
    for slug in recuperadas:
        print(f"  - {slug}: recuperou hoje")

    return estado_novo


if __name__ == "__main__":
    try:
        main()
    except RegistosIlegiveis as exc:
        print(f"::error::{exc} — estado das fontes por calcular; corrigir o ficheiro à mão.")
        sys.exit(1)
