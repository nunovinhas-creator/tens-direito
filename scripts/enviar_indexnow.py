#!/usr/bin/env python3
"""Avisa o IndexNow (Bing, Yandex, Seznam…) das páginas alteradas.

Uso:
  python scripts/enviar_indexnow.py --commit <sha>        # HTML alterados nesse commit
  python scripts/enviar_indexnow.py --urls URL [URL ...]   # envio manual
  … --dry-run                                              # só lista, não envia

O URL de cada página é o `<link rel="canonical">` da própria página — nunca
construído a partir do caminho do ficheiro. Páginas `noindex`, sem canónica
ou fora das pastas publicadas (raiz, p/, documentos/) ficam de fora.

A chave vem do ficheiro `<chave>.txt` na raiz (o IndexNow exige que esteja
lá, com a chave como único conteúdo); nunca está escrita neste script.

Nenhum estado de erro pode parecer sucesso: só 200/202 contam como enviado;
qualquer outra resposta, ou falha de rede, sai com código 1.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Tuple

RAIZ = Path(__file__).resolve().parent.parent
HOST = "tensdireito.com"
ENDPOINT = "https://api.indexnow.org/indexnow"
PASTAS_PUBLICADAS = ("", "p", "documentos")
RE_CHAVE = re.compile(r"^[0-9a-f]{32}$")
RE_CANONICA = re.compile(r'<link rel="canonical" href="([^"]+)"')
RE_ROBOTS = re.compile(r'<meta name="robots" content="([^"]*)"', re.I)
RESPOSTAS_OK = {200, 202}


def ler_chave(raiz: Path = RAIZ) -> str:
    candidatas = [
        p for p in raiz.glob("*.txt")
        if RE_CHAVE.match(p.stem) and p.read_text(encoding="utf-8").strip() == p.stem
    ]
    if len(candidatas) != 1:
        raise SystemExit(f"IndexNow: esperado 1 ficheiro-chave na raiz, encontrados {len(candidatas)}")
    return candidatas[0].stem


def e_pagina_publicada(caminho: str) -> bool:
    p = Path(caminho)
    return p.suffix == ".html" and str(p.parent) in {".", *PASTAS_PUBLICADAS}


def url_da_pagina(ficheiro: Path) -> Optional[str]:
    """Canónica da página, ou None se a página não deve ser enviada."""
    if not ficheiro.exists():
        return None
    html = ficheiro.read_text(encoding="utf-8")
    robots = RE_ROBOTS.search(html)
    if robots and "noindex" in robots.group(1).lower():
        return None
    canonica = RE_CANONICA.search(html)
    if not canonica or not canonica.group(1).startswith(f"https://{HOST}/"):
        return None
    return canonica.group(1)


def urls_dos_ficheiros(ficheiros: Iterable[str], raiz: Path = RAIZ) -> List[str]:
    urls = []
    for f in ficheiros:
        if not e_pagina_publicada(f):
            continue
        url = url_da_pagina(raiz / f)
        if url and url not in urls:
            urls.append(url)
    return urls


def ficheiros_do_commit(sha: str, raiz: Path = RAIZ) -> List[str]:
    saida = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=AMR", f"{sha}~1", sha],
        cwd=raiz, capture_output=True, text=True, check=True,
    ).stdout
    return [linha for linha in saida.splitlines() if linha]


def _post(url: str, corpo: bytes) -> Tuple[int, str]:
    pedido = urllib.request.Request(
        url, data=corpo, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def enviar(urls: List[str], chave: str, post: Callable[[str, bytes], Tuple[int, str]] = _post) -> int:
    corpo = json.dumps({
        "host": HOST,
        "key": chave,
        "keyLocation": f"https://{HOST}/{chave}.txt",
        "urlList": urls,
    }).encode("utf-8")
    try:
        estado, texto = post(ENDPOINT, corpo)
    except (urllib.error.URLError, OSError) as e:
        print(f"::error::IndexNow: falha de rede — {e}")
        return 1
    if estado in RESPOSTAS_OK:
        print(f"IndexNow: {len(urls)} URL(s) aceites (HTTP {estado})")
        return 0
    print(f"::error::IndexNow recusou o envio (HTTP {estado}): {texto[:300]}")
    return 1


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    grupo = ap.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--commit")
    grupo.add_argument("--urls", nargs="+")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    if args.urls:
        urls = [u for u in args.urls if u.startswith(f"https://{HOST}/")]
        if len(urls) != len(args.urls):
            print(f"::error::IndexNow: só URLs de https://{HOST}/")
            return 1
    else:
        urls = urls_dos_ficheiros(ficheiros_do_commit(args.commit))

    if not urls:
        print("IndexNow: nenhuma página publicada alterada — nada a enviar")
        return 0
    for u in urls:
        print(f"  {u}")
    if args.dry_run:
        return 0
    return enviar(urls, ler_chave())


if __name__ == "__main__":
    sys.exit(main())
