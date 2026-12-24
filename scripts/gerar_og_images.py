#!/usr/bin/env python3
"""
scripts/gerar_og_images.py

Imagens de partilha social POR PÁGINA (2026-07-07, evolução do
adicionar_og_image.py do mesmo dia): em vez da imagem única do site,
cada página ganha a sua própria imagem 1200×630 com o título real do
artigo (o `og:title`, curado à mão) e o guia/cluster a que pertence —
estilo jornal. Renderizadas com Chromium real (Playwright) a partir de
um template HTML com a identidade do site («Sublinhado», ver CLAUDE.md →
"IDENTIDADE VISUAL": o assunto do guia sublinhado a marcador), guardadas
em `assets/img/og/<slug>.jpg` (JPEG q80 — PNG seria várias vezes mais
pesado no repositório, sem ganho visível numa pré-visualização social).
Mudar o template não muda títulos: é preciso `--write --force`.

Script de SESSÃO MANUAL (mesma categoria de sincronizar_clusters.py)
— nunca corre no pipeline automático. Correr ao publicar uma página
nova ou ao mudar um <title>/og:title:

  python scripts/gerar_og_images.py            # dry-run
  python scripts/gerar_og_images.py --write    # gera + actualiza metas

Idempotente por manifest: `assets/img/og/manifest.json` guarda o
título/chip usados em cada imagem — uma página só é re-renderizada se
o título ou o chip tiverem mudado (ou a imagem não existir; `--force`
regenera tudo). A actualização das metas `og:image`/`og:image:alt` no
HTML é sempre idempotente (no-op se já estiverem certas).

O chip (canto do cartão) vem de `data/clusters.json` (fonte única):
nome do cluster para artigos/ferramentas/pillars; "Gerador de
documentos" para o hub e as minutas; "Simuladores e calculadoras" para
o hub de simuladores; sem chip nas institucionais.
"""
from __future__ import annotations

import argparse
import base64
import html as _html
import json
import re
from pathlib import Path

# Mesma regra que o gerador do arquivo por ano usa — nunca uma cópia local.
from gerar_noticias import PADRAO_ARQUIVO_ANO

RAIZ = Path(__file__).resolve().parent.parent
DIR_OG = RAIZ / "assets" / "img" / "og"
MANIFEST = DIR_OG / "manifest.json"
DOMINIO = "https://tensdireito.com"
LARGURA, ALTURA = 1200, 630
QUALIDADE_JPEG = 80
ALTURA_TITULO = 300   # px livres entre a marca e o rodapé do cartão
MAX_ASSUNTO = 46      # caracteres que ainda cabem em duas linhas sublinhadas

_RE_OG_TITLE = re.compile(r'<meta property="og:title" content="([^"]*)">')
_RE_OG_IMAGE = re.compile(r'(<meta property="og:image" content=")[^"]*(">)')
_RE_OG_ALT = re.compile(r'(<meta property="og:image:alt" content=")[^"]*(">)')

# Letra dos títulos do site, embutida em base64: a página do cartão é criada
# com set_content() (origem about:blank), de onde não se lêem ficheiros locais.
FONTE = RAIZ / "assets" / "fonts" / "schibsted-grotesk.woff2"

# Página com fundo próprio em vez do verde liso: o Atlas mostra a rede, como na
# entrada dele na página inicial. O escuro por cima deixa ler o título. Mudar a
# imagem não muda o título: apagar o .jpg da página e correr com --write.
FUNDOS = {"atlas.html": RAIZ / "assets" / "img" / "atlas-rede.webp"}

_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-PT">
<head>
<meta charset="UTF-8">
<style>
  @font-face {{
    font-family: "TD Titulos"; font-weight: 400 900;
    src: url("data:font/woff2;base64,{fonte}") format("woff2");
  }}
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{
    width: 1200px; height: 630px; padding: 60px 72px 54px;
    font-family: "TD Titulos", sans-serif;
    background: #0F766E; color: #fff;
    display: flex; flex-direction: column; justify-content: space-between;
    overflow: hidden;
  }}
  .linha {{ display: flex; align-items: center; justify-content: space-between; }}
  .marca {{ display: flex; align-items: center; gap: 6px; font-size: 46px; font-weight: 800; letter-spacing: -0.9px; }}
  .marca span {{
    color: #0A3B36; padding: 6px 16px 9px;
    background: center / 100% 100% no-repeat url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 30' preserveAspectRatio='none'%3E%3Cpath fill='%23CDEF6A' d='M1 5L40 1.5L99 0L97.5 15L100 28L55 30L1.5 28.5L0 16Z'/%3E%3C/svg%3E");
  }}
  .chip {{ font-size: 28px; font-weight: 600; }}
  .titulo {{ font-size: 100px; font-weight: 800; text-wrap: balance; }}
  .assunto {{ line-height: 1.24; letter-spacing: -0.03em; }}
  .assunto mark {{
    color: #0A3B36; background: #CDEF6A; padding: 0 0.16em 0.04em; margin-left: -0.16em;
    -webkit-box-decoration-break: clone; box-decoration-break: clone;
  }}
  .resto {{ font-size: 0.62em; font-weight: 600; line-height: 1.22; letter-spacing: -0.015em; margin-top: 0.36em; }}
  .resto:first-child {{ font-size: 0.8em; font-weight: 700; margin-top: 0; }}
  .rodape {{ font-size: 28px; font-weight: 600; }}
  .selo {{ display: flex; align-items: center; gap: 14px; }}
  {fundo_css}
</style>
</head>
<body>
  <div class="linha">
    <div class="marca">Tens<span>Direito</span></div>
    {chip_html}
  </div>
  <div class="titulo">{titulo_html}</div>
  <div class="linha rodape">
    <div class="selo">
      <svg width="34" height="34" viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg">
        <path d="M5 16.5L12 23.5 27 8" fill="none" stroke="#CDEF6A" stroke-width="5.4"/>
      </svg>
      Verificado em fontes oficiais
    </div>
    <div>tensdireito.com</div>
  </div>
  <script>
    // O maior tamanho que cabe: títulos de 5 a 80 caracteres no mesmo cartão.
    document.fonts.ready.then(function () {{
      var t = document.querySelector('.titulo');
      for (var px = 100; px > 40 && (t.offsetHeight > {altura_titulo} || t.scrollWidth > t.clientWidth); px -= 2) {{
        t.style.fontSize = px + 'px';
      }}
      document.documentElement.dataset.pronto = '1';
    }});
  </script>
</body>
</html>
"""


def encontrar_paginas() -> list[Path]:
    """Páginas com imagem própria. Fica de fora o arquivo de notícias por
    ano (noticias-AAAA.html, `PADRAO_ARQUIVO_ANO`): é regenerado pelo
    pipeline, que lhe escreve a og:image de noticias.html — sem render,
    sem entrada no manifest, sem reescrita de metas aqui (issue #391)."""
    return [
        p
        for p in (
            sorted(RAIZ.glob("*.html"))
            + sorted((RAIZ / "p").glob("*.html"))
            + sorted((RAIZ / "documentos").glob("*.html"))
        )
        if not PADRAO_ARQUIVO_ANO.match(p.name)
    ]


def slug_imagem(rel: str) -> str:
    """abono-de-familia.html → abono-de-familia; p/familia.html → p-familia."""
    return rel[: -len(".html")].replace("/", "-")


def titulo_para_cartao(og_title: str) -> str:
    """O cartão já tem o wordmark 'Tens Direito' — remover a marca do
    título quando presente (ex.: index.html, 404.html) para não duplicar."""
    t = og_title.strip()
    for prefixo in ("Tens Direito — ", "Tens Direito - "):
        if t.startswith(prefixo):
            return t[len(prefixo):]
    for sufixo in (" — Tens Direito", " - Tens Direito", " | Tens Direito"):
        if t.endswith(sufixo):
            return t[: -len(sufixo)]
    return t


def _mapa_chips() -> dict[str, str]:
    """rel-path → texto do chip, a partir de data/clusters.json (fonte
    única). Páginas fora de qualquer categoria não têm chip."""
    mapa: dict[str, str] = {}
    clusters = json.loads((RAIZ / "data" / "clusters.json").read_text(encoding="utf-8"))["clusters"]
    for c in clusters:
        mapa[c["pillar"].lstrip("/")] = c["nome"]
        for pag in c["paginas"]:
            mapa[pag["slug"]] = c["nome"]
    mapa["documentos.html"] = "Gerador de documentos"
    for doc in sorted((RAIZ / "documentos").glob("*.html")):
        mapa[f"documentos/{doc.name}"] = "Gerador de documentos"
    mapa["simuladores.html"] = "Simuladores e calculadoras"
    mapa["verificador-apoios.html"] = "Simuladores e calculadoras"
    # Simulador universal: cross-cluster por construção — mesmo chip do hub.
    mapa["simulador-universal.html"] = "Simuladores e calculadoras"
    return mapa


def partir_titulo(titulo: str) -> tuple[str, str]:
    """(assunto, resto): o assunto sai sublinhado a marcador, o resto por
    baixo a branco. Corta no primeiro «: » ou travessão. Um título curto sem
    corte é todo assunto; um longo não leva marcador — uma mancha de quatro
    linhas já não destaca nada."""
    partes = re.split(r":\s+|\s+[—–]\s+", titulo, maxsplit=1)
    if len(partes) == 2 and len(partes[0]) <= MAX_ASSUNTO:
        return partes[0], partes[1]
    if len(titulo) <= MAX_ASSUNTO:
        return titulo, ""
    return "", titulo


def _css_do_fundo(imagem: Path | None) -> str:
    if imagem is None:
        return ""
    dados = base64.b64encode(imagem.read_bytes()).decode("ascii")
    return (
        "body { background: linear-gradient(90deg, rgba(2,14,12,.8) 20%, rgba(2,14,12,0) 70%), "
        f'url("data:image/webp;base64,{dados}") right -150px center / 1200px auto no-repeat #020E0C; }}'
    )


def render_html_cartao(titulo: str, chip: str | None, fundo: Path | None = None) -> str:
    assunto, resto = partir_titulo(titulo)
    titulo_html = ""
    if assunto:
        titulo_html += f'<div class="assunto"><mark>{_html.escape(assunto)}</mark></div>'
    if resto:
        titulo_html += f'<div class="resto">{_html.escape(resto)}</div>'
    return _TEMPLATE.format(
        fonte=base64.b64encode(FONTE.read_bytes()).decode("ascii"),
        titulo_html=titulo_html,
        chip_html=f'<div class="chip">{_html.escape(chip)}</div>' if chip else "",
        altura_titulo=ALTURA_TITULO,
        fundo_css=_css_do_fundo(fundo),
    )


def actualizar_metas(texto: str, url_imagem: str, alt: str) -> tuple[str, bool]:
    """Aponta og:image/og:image:alt da página à sua própria imagem.
    Idempotente. Exige as tags já presentes (inseridas por
    adicionar_og_image.py) — nunca as cria do zero aqui."""
    novo = _RE_OG_IMAGE.sub(lambda m: m.group(1) + url_imagem + m.group(2), texto, count=1)
    novo = _RE_OG_ALT.sub(lambda m: m.group(1) + _html.escape(alt, quote=True) + m.group(2), novo, count=1)
    return novo, novo != texto


def _localizar_chromium() -> str | None:
    """Mesma estratégia de fallback documentada em tests/: env var →
    /opt/pw-browsers → cache por omissão do Playwright."""
    import glob
    import os
    candidatos = []
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env:
        candidatos.append(env)
    candidatos += ["/opt/pw-browsers", os.path.expanduser("~/.cache/ms-playwright")]
    for base in candidatos:
        for padrao in ("chromium", "chromium-*/chrome-linux*/chrome"):
            achados = sorted(glob.glob(os.path.join(base, padrao)))
            if achados:
                return achados[-1]
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help="Gera as imagens e actualiza as metas")
    parser.add_argument("--force", action="store_true", help="Regenera todas as imagens, mesmo sem mudança")
    args = parser.parse_args()

    manifest: dict[str, dict] = {}
    if MANIFEST.exists():
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    chips = _mapa_chips()
    plano: list[tuple[Path, str, str, str, str | None, bool]] = []
    for caminho in encontrar_paginas():
        rel = str(caminho.relative_to(RAIZ))
        texto = caminho.read_text(encoding="utf-8")
        m = _RE_OG_TITLE.search(texto)
        if not m:
            print(f"[AVISO] {rel}: sem og:title — página saltada, rever manualmente")
            continue
        og_title = _html.unescape(m.group(1))
        titulo = titulo_para_cartao(og_title)
        chip = chips.get(rel)
        slug = slug_imagem(rel)
        imagem = DIR_OG / f"{slug}.jpg"
        precisa_render = (
            args.force
            or not imagem.exists()
            or manifest.get(slug, {}).get("titulo") != titulo
            or manifest.get(slug, {}).get("chip") != chip
        )
        plano.append((caminho, rel, slug, titulo, chip, precisa_render))

    a_renderizar = [p for p in plano if p[5]]
    print(f"{len(plano)} página(s); {len(a_renderizar)} imagem(ns) a renderizar.")

    if not args.write:
        for _, rel, slug, titulo, chip, render in plano:
            estado = "render" if render else "ok"
            print(f"[dry-run:{estado}] {rel} → assets/img/og/{slug}.jpg | {titulo!r}" + (f" | chip={chip!r}" if chip else ""))
        print("\nCorre com --write para aplicar.")
        return

    DIR_OG.mkdir(parents=True, exist_ok=True)

    if a_renderizar:
        from playwright.sync_api import sync_playwright

        exe = _localizar_chromium()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=exe) if exe and not exe.endswith("pw-browsers") else pw.chromium.launch()
            page = browser.new_page(viewport={"width": LARGURA, "height": ALTURA}, device_scale_factor=1)
            for _, rel, slug, titulo, chip, render in plano:
                if not render:
                    continue
                page.set_content(render_html_cartao(titulo, chip, FUNDOS.get(rel)))
                page.wait_for_selector("html[data-pronto]", state="attached")
                page.screenshot(path=str(DIR_OG / f"{slug}.jpg"), type="jpeg", quality=QUALIDADE_JPEG)
                print(f"[render] assets/img/og/{slug}.jpg")
            browser.close()

    metas_alteradas = 0
    for caminho, rel, slug, titulo, chip, _ in plano:
        url = f"{DOMINIO}/assets/img/og/{slug}.jpg"
        texto = caminho.read_text(encoding="utf-8")
        novo, mudou = actualizar_metas(texto, url, titulo)
        if mudou:
            caminho.write_text(novo, encoding="utf-8")
            metas_alteradas += 1
            print(f"[meta] {rel}: og:image → {url}")
        manifest[slug] = {"titulo": titulo, "chip": chip, "pagina": rel}

    # remover imagens/entradas órfãs (página apagada/renomeada)
    slugs_validos = {p[2] for p in plano}
    for antigo in list(manifest):
        if antigo not in slugs_validos:
            (DIR_OG / f"{antigo}.jpg").unlink(missing_ok=True)
            del manifest[antigo]
            print(f"[limpeza] assets/img/og/{antigo}.jpg (página já não existe)")

    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"\n{len(a_renderizar)} imagem(ns) renderizada(s); {metas_alteradas} página(s) com metas actualizadas.")


if __name__ == "__main__":
    main()
