#!/usr/bin/env python3
"""
scripts/verificar_urls_como_pedir.py

Canário de URLs oficiais do cluster "Como Pedir" (SPEC-CLUSTER-COMO-PEDIR.md,
secção 6.1). Para cada guia do cluster, confirma que os URLs oficiais citados
(`data/urls_como_pedir.json` — nunca hardcoded aqui) continuam a responder
2xx. Falha (`exit 1`) sem mascarar nada — um erro persistente é sempre
reportado, nunca engolido em silêncio (ver CLAUDE.md, "INVARIANTE — NENHUM
ESTADO DE ERRO PODE PARECER SUCESSO").

Dois tipos de falha (ver `_e_definitiva`):
- definitiva (404, 410, domínio inexistente) — falha logo, sem retry: o
  endereço deixou de existir, esperar não muda nada;
- transitória (403, 405, 429, 5xx, timeouts, erros de ligação) — até
  `len(ESPERAS_S) + 1` tentativas, com esperas crescentes. Casos reais que
  motivaram isto (integridade.yml, set. 2026): HTTP 405 intermitente em
  www.sns24.gov.pt, mesmo no GET de recurso, e connect timeouts pontuais em
  autenticacao.gov.pt e registocriminal.justica.gov.pt.

Uma falha transitória que esgota as tentativas é INCONCLUSIVA, não falha:
os portais do Estado recusam ou ignoram de vez em quando os pedidos vindos
dos runners do GitHub (justica.gov.pt deu connect timeout em 3 corridas de
dez. 2026 sem nada de errado com os links). Só passa a falha quando o mesmo
URL fica inconclusivo `DIAS_INCONCLUSIVO_ATE_FALHA` corridas seguidas — a
contagem vive num ficheiro de estado (`--estado`) que o workflow guarda na
cache do Actions entre corridas. Uma falha definitiva conta sempre logo.

Excepção, por domínio (`SEM_ACESSO_DO_RUNNER`): sites que bloqueiam os
runners do GitHub mas abrem normalmente em Portugal. Desde dez. 2026, depois
do ciberataque ao Ministério da Justiça (8/12), justica.gov.pt e subdomínios
e autenticacao.gov.pt dão connect timeout aos runners todos os dias, e
abrem no telemóvel do Nuno (confirmado a 20/12/2026). A 25/12/2026 juntaram-se
portaldasfinancas.gov.pt e www.gov.pt, que não respondem aos runners e abrem
no mesmo telemóvel (confirmado nesse dia). Para estes, ficar sem
resposta nenhuma (sem código HTTP) nunca passa a falha — fica só como aviso
no log. Uma resposta HTTP de erro (404, 410, 5xx, 403…) ou um domínio que
deixe de existir continuam a contar como para qualquer outro URL.

Ligação recusada (issue #494, 25/12/2026), em qualquer domínio: a firewall do
portal responde com uma página própria a dizer que recusa esta ligação
(`classificador_resposta.ligacao_recusada`; HTTP 517, «Access Denied |
DiamWall»). Quem está bloqueado é o runner, não o endereço: fica como aviso no
log, à primeira, e nunca conta como falha. Só essa página conta — um 517 ou um
5xx sem ela segue as regras de sempre. Nunca tentar contornar o bloqueio.

Cada pedido regista o status do HEAD, o do GET de recurso (só feito quando
o HEAD dá ≥ 400) e o URL final, para o próximo caso ser diagnosticável.

`verificar_url()` é pura — recebe `fetch` injectado — para ser testável sem
rede real. Só `main()` usa `requests`, e corre só no workflow
`.github/workflows/canario-urls.yml`.

    python scripts/verificar_urls_como_pedir.py [--relatorio caminho.json] [--estado caminho.json]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

from classificador_resposta import ligacao_recusada

RAIZ = Path(__file__).resolve().parent.parent
CONFIG_URLS = RAIZ / "data" / "urls_como_pedir.json"

# Esperas entre tentativas (segundos): 4 tentativas no total.
ESPERAS_S = (15, 45, 90)
TIMEOUT_S = 15
USER_AGENT = "TensDireito-URLCanary/1.0"
# O GET de recurso apresenta-se como um navegador: o 405 intermitente da
# sns24 persistia no GET com o User-Agent do canário.
CABECALHOS_NAVEGADOR = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/129.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-PT,pt;q=0.9",
}
# Corridas seguidas em que um URL pode ficar inconclusivo antes de contar
# como falha (o canário corre uma vez por dia).
DIAS_INCONCLUSIVO_ATE_FALHA = 3
# Domínio (e subdomínios) → motivo. Só para sites confirmados a abrir num
# navegador em Portugal enquanto não respondem aos runners.
SEM_ACESSO_DO_RUNNER: Dict[str, str] = {
    "justica.gov.pt": "bloqueia os runners do GitHub desde dez. 2026 (abre em Portugal, confirmado a 20/12/2026)",
    "autenticacao.gov.pt": "bloqueia os runners do GitHub desde dez. 2026 (abre em Portugal, confirmado a 20/12/2026)",
    "portaldasfinancas.gov.pt": "corta a ligação aos runners do GitHub desde 25/12/2026 (abre em Portugal, confirmado nesse dia)",
    # Com «www.»: só «gov.pt» isentava todos os sites do Estado.
    "www.gov.pt": "não responde aos runners do GitHub desde 25/12/2026 (abre em Portugal, confirmado nesse dia)",
}
STATUS_DEFINITIVOS = frozenset({404, 410})
ASSINATURAS_DNS = ("NameResolutionError", "Name or service not known", "nodename nor servname")


@dataclass(frozen=True)
class FetchResposta:
    status_code: int
    status_head: Optional[int] = None
    status_get: Optional[int] = None
    url_final: Optional[str] = None
    recusada: bool = False


@dataclass(frozen=True)
class ResultadoUrl:
    url: str
    ok: bool
    status: Optional[int]
    motivo: str
    status_head: Optional[int] = None
    status_get: Optional[int] = None
    url_final: Optional[str] = None
    tentativas: int = 0
    definitiva: bool = False
    recusada: bool = False


def carregar_config(caminho: Path = CONFIG_URLS) -> Dict[str, List[dict]]:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _e_definitiva(status: Optional[int], erro: Optional[str]) -> bool:
    if status is not None:
        return status in STATUS_DEFINITIVOS
    return bool(erro) and any(a in erro for a in ASSINATURAS_DNS)


def verificar_url(
    url: str,
    fetch: Callable[[str], FetchResposta],
    *,
    esperas_s: tuple = ESPERAS_S,
    dormir: Callable[[float], None] = time.sleep,
) -> ResultadoUrl:
    """Até `len(esperas_s) + 1` tentativas; uma falha definitiva ou uma
    ligação recusada pela firewall do site pára logo.
    `fetch` é injectado — nunca chama rede directamente."""
    total = len(esperas_s) + 1
    resposta: Optional[FetchResposta] = None
    erro: Optional[str] = None
    for tentativa in range(1, total + 1):
        resposta, erro = None, None
        try:
            resposta = fetch(url)
        except Exception as exc:  # noqa: BLE001 — qualquer falha de rede conta
            erro = f"erro de rede: {exc}"
        status = resposta.status_code if resposta else None
        if status is not None and 200 <= status < 300:
            return ResultadoUrl(url, True, status, "OK", resposta.status_head,
                                resposta.status_get, resposta.url_final, tentativa)
        motivo = erro or f"HTTP {status}"
        if resposta and resposta.recusada:
            return ResultadoUrl(url, False, status, f"o site recusa a ligação do runner — {motivo}",
                                resposta.status_head, resposta.status_get, resposta.url_final,
                                tentativa, recusada=True)
        if _e_definitiva(status, erro):
            return ResultadoUrl(url, False, status, f"falha definitiva à tentativa {tentativa} — {motivo}",
                                resposta and resposta.status_head, resposta and resposta.status_get,
                                resposta and resposta.url_final, tentativa, True)
        if tentativa < total:
            dormir(esperas_s[tentativa - 1])
    return ResultadoUrl(url, False, status, f"falhou {total}/{total} tentativas — {motivo}",
                        resposta and resposta.status_head, resposta and resposta.status_get,
                        resposta and resposta.url_final, total)


def sem_acesso_do_runner(url: str, dominios=None) -> bool:
    """True se o host do URL é um dos domínios de `SEM_ACESSO_DO_RUNNER`
    (ou subdomínio dele)."""
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    dominios = SEM_ACESSO_DO_RUNNER if dominios is None else dominios
    return any(host == d or host.endswith("." + d) for d in dominios)


def classificar(
    resultados: Dict[str, ResultadoUrl],
    estado_anterior: Dict[str, int],
    limiar: int = DIAS_INCONCLUSIVO_ATE_FALHA,
    dominios_sem_acesso=None,
) -> tuple:
    """Devolve (falhas, inconclusivos, novo_estado, sem_acesso).

    - sem_acesso: URLs em que a firewall do site recusou a ligação, e URLs
      de `SEM_ACESSO_DO_RUNNER` sem resposta HTTP nenhuma — nunca falha nem
      entra na contagem; qualquer outra resposta HTTP de erro conta como
      para qualquer outro URL;

    - falhas: URLs com falha definitiva, ou inconclusivos há `limiar`
      corridas seguidas (ou mais);
    - inconclusivos: {url: corridas seguidas} dos que ainda não chegaram ao
      limiar;
    - novo_estado: {url: corridas seguidas} de todos os inconclusivos —
      um URL que respondeu ou falhou de vez sai do estado (contagem a zero).
    """
    falhas: List[str] = []
    inconclusivos: Dict[str, int] = {}
    novo_estado: Dict[str, int] = {}
    sem_acesso: List[str] = []
    for url, r in resultados.items():
        if r.ok:
            continue
        if r.definitiva:
            falhas.append(url)
            continue
        if r.recusada or (r.status is None and sem_acesso_do_runner(url, dominios_sem_acesso)):
            sem_acesso.append(url)
            continue
        seguidas = int(estado_anterior.get(url, 0)) + 1
        novo_estado[url] = seguidas
        if seguidas >= limiar:
            falhas.append(url)
        else:
            inconclusivos[url] = seguidas
    return sorted(falhas), inconclusivos, novo_estado, sorted(sem_acesso)


def carregar_estado(caminho: Optional[Path]) -> Dict[str, int]:
    """Estado em falta ou ilegível = contagem a zero (a cache do Actions
    pode ter sido apagada) — atrasa um alerta, nunca o inventa."""
    if caminho is None or not caminho.exists():
        return {}
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(dados, dict):
        return {}
    return {k: v for k, v in dados.items() if isinstance(k, str) and isinstance(v, int) and v > 0}


def _fetch_real(url: str) -> FetchResposta:
    import requests

    head = requests.head(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S, allow_redirects=True)
    if head.status_code < 400:
        return FetchResposta(head.status_code, head.status_code, None, head.url)
    # Alguns servidores não respondem bem a HEAD — confirma com GET antes de
    # desistir, nunca falha só por HEAD.
    get = requests.get(url, headers=CABECALHOS_NAVEGADOR, timeout=TIMEOUT_S, allow_redirects=True)
    return FetchResposta(get.status_code, head.status_code, get.status_code, get.url,
                         recusada=get.status_code >= 400 and ligacao_recusada(get.text))


def _fmt(status: Optional[int]) -> str:
    return "—" if status is None else str(status)


def corpo_da_issue(resultados: List[dict], data_utc: str, url_run: str,
                   falhas_urls: Optional[List[str]] = None) -> str:
    """Corpo da issue única `canario-urls`, com os status HEAD/GET de cada URL."""
    if falhas_urls is None:
        falhas_urls = [r["url"] for r in resultados if not r["ok"]]
    falhas = [r for r in resultados if r["url"] in set(falhas_urls)]
    linhas = [
        "@nunovinhas-creator — o canário de URLs oficiais falhou.",
        "",
        f"Corrida: {url_run} ({data_utc} UTC). Esta issue é actualizada a cada "
        "corrida com falhas e fecha-se sozinha na primeira corrida verde.",
        "",
        f"**{len(falhas)} URL(s) a falhar**, de {len(resultados)} verificados:",
        "",
        "| URL | HEAD | GET | URL final | Tentativas | Motivo |",
        "|---|---|---|---|---|---|",
    ]
    em_falha = set(falhas_urls)
    for r in sorted(resultados, key=lambda r: (r["url"] not in em_falha, r["ok"], r["url"])):
        estado = "❌" if r["url"] in em_falha else ("✅" if r["ok"] else "⚠️")
        linhas.append(
            f"| {estado} {r['url']} | {_fmt(r['status_head'])} | {_fmt(r['status_get'])} | "
            f"{r['url_final'] or '—'} | {r['tentativas']} | {r['motivo'].replace('|', '/')} |"
        )
    linhas += [
        "",
        "GET só é feito quando o HEAD dá ≥ 400. 404/410 e domínio inexistente "
        "falham à primeira; o resto tem 4 tentativas, com esperas de 15, 45 e 90 s.",
        f"Sem resposta depois disso (timeout, 5xx, 403/405…) é inconclusivo (⚠️): só conta "
        f"como falha ao fim de {DIAS_INCONCLUSIVO_ATE_FALHA} corridas seguidas. "
        "«O site recusa a ligação do runner» é um bloqueio a este servidor, não um link partido: nunca conta.",
    ]
    return "\n".join(linhas)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Canário de URLs oficiais — Como Pedir")
    parser.add_argument("--relatorio", type=Path, help="grava o resultado em JSON (usado pelo workflow)")
    parser.add_argument("--estado", type=Path,
                        help="contagem de corridas inconclusivas seguidas por URL (lido e reescrito)")
    args = parser.parse_args(argv)

    config = carregar_config()
    resultados: Dict[str, ResultadoUrl] = {}

    print("=== Canário de URLs oficiais — Como Pedir ===")
    for guia, entradas in config.items():
        print(f"\n{guia}:")
        for entrada in entradas:
            url = entrada["url"]
            if url not in resultados:
                resultados[url] = verificar_url(url, _fetch_real)
            r = resultados[url]
            estado = ("OK" if r.ok else "FALHOU" if r.definitiva
                      else "RECUSADO" if r.recusada else "SEM RESPOSTA")
            print(f"  [{estado}] {url} ({entrada.get('descricao', '')}) — HEAD={_fmt(r.status_head)} "
                  f"GET={_fmt(r.status_get)} final={r.url_final or '—'} — {r.motivo}")

    falhas, inconclusivos, novo_estado, sem_acesso = classificar(resultados, carregar_estado(args.estado))
    for url in sem_acesso:
        if resultados[url].recusada:
            print(f"::warning::{url} respondeu com a página de bloqueio da firewall "
                  f"(HTTP {resultados[url].status}) — recusa este servidor, não conta como falha")
        else:
            print(f"::warning::{url} sem resposta — domínio que bloqueia os runners do GitHub "
                  "(SEM_ACESSO_DO_RUNNER), não conta como falha")
    for url, n in sorted(inconclusivos.items()):
        print(f"[INCONCLUSIVO {n}/{DIAS_INCONCLUSIVO_ATE_FALHA}] {url} — ainda não conta como falha")
    print(f"\n=== Resultado: {len(resultados)} URL(s) únicos verificados, {len(falhas)} falha(s), "
          f"{len(inconclusivos)} inconclusivo(s), {len(sem_acesso)} sem acesso do runner ===")
    if args.estado:
        args.estado.parent.mkdir(parents=True, exist_ok=True)
        args.estado.write_text(json.dumps(novo_estado, ensure_ascii=False, indent=2, sort_keys=True),
                               encoding="utf-8")
    if args.relatorio:
        dicts = [asdict(r) for r in resultados.values()]
        url_run = "{}/{}/actions/runs/{}".format(
            os.environ.get("GITHUB_SERVER_URL", "https://github.com"),
            os.environ.get("GITHUB_REPOSITORY", "?"), os.environ.get("GITHUB_RUN_ID", "?"))
        data_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        relatorio = {
            "falhas": falhas,
            "inconclusivos": inconclusivos,
            "sem_acesso_do_runner": sem_acesso,
            "corpo": corpo_da_issue(dicts, data_utc, url_run, falhas) if falhas else "",
            "resultados": dicts,
        }
        args.relatorio.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
