#!/usr/bin/env python3
"""
Monta a pasta que vai para tensdireito.com: só os ficheiros do site.

O GitHub Pages publicava a raiz do repositório inteira. Ficheiros internos
(CLAUDE.md, HISTORICO.md, .claude/, tests/, data/scraped/…) abriam no site,
incluindo cópias de teste de páginas da Segurança Social com botão «Iniciar
sessão» (2026-12-22).

É uma lista do que ENTRA, nunca do que fica de fora: um ficheiro novo só é
publicado se couber nas regras abaixo. Só conta o que está no git, por isso
nada do que um workflow deixe no disco sai por engano.

Falha (exit 1, com a lista) se:
  - um ficheiro publicado pedir outro que ficou de fora — assim uma página
    nova que leia dados novos avisa no PR, em vez de partir em produção;
  - uma página do sitemap ou de scripts/urls_criticas.txt não estiver lá;
  - aparecer uma extensão que não é de site.

Uso:
    python3 scripts/montar_site.py --destino _site
    python3 scripts/montar_site.py --verificar      # não escreve nada
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DOMINIO = "https://tensdireito.com"

# Raiz do repositório: páginas e os ficheiros que os navegadores, os motores
# de pesquisa e o IndexNow (<chave>.txt) pedem por um nome fixo.
PADROES_RAIZ = (
    re.compile(r"[^/]+\.html"),
    re.compile(r"favicon\.(svg|ico)"),
    re.compile(r"apple-touch-icon\.png"),
    re.compile(r"(robots\.txt|sitemap\.xml|CNAME)"),
    re.compile(r"[0-9a-f]{32}\.txt"),
)

# Pastas do site: só estas extensões.
PASTAS = {
    "assets": {".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico", ".woff2", ".txt", ".mp4"},
    "p": {".html"},
    "documentos": {".html"},
    "calendario": {".ics"},
}

# Ficheiros soltos em pastas internas de que as páginas precisam. Página nova
# que leia outro ficheiro: acrescentá-lo aqui.
FICHEIROS = {
    "scripts/pesquisa.js",
    "data/calendario_barra.json",
    "data/calendario_pagamentos.json",
    "data/atlas.json",
    "dados/parametros.json",
    "dados/condicoes.json",
}

EXTENSOES_DE_SITE = {
    ".html", ".css", ".js", ".json", ".svg", ".png", ".jpg", ".jpeg", ".webp",
    ".ico", ".woff2", ".ics", ".xml", ".txt", ".mp4", "",
}

RE_ATRIBUTO = re.compile(r"""(?:src|href|data-barra-dados)\s*=\s*["']([^"']+)["']""")
RE_LITERAL = re.compile(
    r"""["'`(]/((?:data|dados|scripts|assets|calendario|p|documentos)/[A-Za-z0-9_./-]+\.[a-z0-9]+)"""
)
RE_COMENTARIO_JS = re.compile(r"/\*.*?\*/|^\s*//.*?$", re.S | re.M)


def e_publico(caminho: str) -> bool:
    if caminho in FICHEIROS:
        return True
    if "/" not in caminho:
        return any(p.fullmatch(caminho) for p in PADROES_RAIZ)
    pasta = caminho.split("/", 1)[0]
    return Path(caminho).suffix.lower() in PASTAS.get(pasta, set())


def ficheiros_no_git(raiz: Path = RAIZ) -> list[str]:
    saida = subprocess.run(
        ["git", "ls-files", "-z"], cwd=raiz, check=True, capture_output=True
    ).stdout.decode("utf-8")
    return sorted(f for f in saida.split("\0") if f)


def _alvo(url: str, origem: str) -> str | None:
    """Caminho no repositório pedido por `url`, ou None se for externo."""
    url = url.strip()
    for prefixo in (DOMINIO, "webcal://tensdireito.com"):
        if url.startswith(prefixo):
            url = url[len(prefixo):] or "/"
    if not url or url.startswith(("#", "//", "?")) or re.match(r"[a-z][a-z0-9+.-]*:", url, re.I):
        return None
    url = re.split(r"[?#]", url, maxsplit=1)[0]
    if any(c in url for c in "{}$<> +"):  # montado em JavaScript
        return None
    if url == "/":
        return "index.html"
    if url.startswith("/"):
        return url[1:]
    return (Path(origem).parent / url).as_posix()


def pedidos(caminho: str, texto: str) -> set[str]:
    """Ficheiros do próprio site que `caminho` pede."""
    alvos = set()
    if caminho.endswith(".html"):
        alvos = {_alvo(u, caminho) for u in RE_ATRIBUTO.findall(texto)}
    if caminho.endswith((".html", ".js")):
        alvos |= set(RE_LITERAL.findall(RE_COMENTARIO_JS.sub(" ", texto)))
    return {a for a in alvos if a}


def problemas(publicos: list[str], raiz: Path = RAIZ) -> list[str]:
    conjunto = set(publicos)
    erros = [
        f"extensão que não é de site: {f}"
        for f in publicos
        if Path(f).suffix.lower() not in EXTENSOES_DE_SITE
    ]
    for f in publicos:
        if f.endswith((".html", ".js")):
            texto = (raiz / f).read_text(encoding="utf-8")
            erros += [f"{f} pede {a}, que não é publicado" for a in sorted(pedidos(f, texto) - conjunto)]
    listas = {
        "sitemap.xml": re.findall(r"<loc>([^<]+)</loc>", (raiz / "sitemap.xml").read_text(encoding="utf-8")),
        "scripts/urls_criticas.txt": [
            linha.strip()
            for linha in (raiz / "scripts/urls_criticas.txt").read_text(encoding="utf-8").splitlines()
            if linha.strip() and not linha.strip().startswith("#")
        ],
    }
    for nome, urls in listas.items():
        erros += [f"{nome} tem {u}, que não é publicado" for u in urls if _alvo(u, "index.html") not in conjunto]
    return erros


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    modo = ap.add_mutually_exclusive_group(required=True)
    modo.add_argument("--destino", type=Path, help="pasta nova onde montar o site")
    modo.add_argument("--verificar", action="store_true", help="só confirma, não escreve")
    args = ap.parse_args(argv)

    todos = ficheiros_no_git()
    publicos = [f for f in todos if e_publico(f)]
    erros = problemas(publicos)
    for e in erros:
        print(f"::error::{e}")
    if erros:
        return 1

    if args.destino:
        if args.destino.exists():
            print(f"::error::{args.destino} já existe — o destino tem de ser uma pasta nova")
            return 1
        for f in publicos:
            saida = args.destino / f
            saida.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(RAIZ / f, saida)
    print(f"{len(publicos)} ficheiros do site · {len(todos) - len(publicos)} ficheiros internos de fora")
    return 0


if __name__ == "__main__":
    sys.exit(main())
