"""Title e meta description dentro dos limites do Bing (e do corte do Google).

O Bing Webmaster Tools marca como erro um <title> com mais de 70 caracteres
e uma description fora de 25–160 (2026-12-07: 16 titles e 62 descriptions
fora). Só páginas indexáveis — as `noindex` não aparecem em resultados.
"""
import html
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
from sincronizar_clusters import encontrar_paginas  # noqa: E402

MAX_TITLE = 70
MIN_DESC, MAX_DESC = 25, 160


def _indexaveis():
    for p in encontrar_paginas(RAIZ):
        t = p.read_text(encoding="utf-8")
        robots = re.search(r'<meta name="robots" content="([^"]*)"', t, re.I)
        if robots and "noindex" in robots.group(1).lower():
            continue
        yield p


PAGINAS = sorted(_indexaveis())


@pytest.mark.parametrize("pagina", PAGINAS, ids=lambda p: str(p.relative_to(RAIZ)))
def test_title_e_description_dentro_dos_limites(pagina):
    t = pagina.read_text(encoding="utf-8")
    titulo = html.unescape(re.search(r"<title>(.*?)</title>", t, re.S).group(1).strip())
    m = re.search(r'<meta name="description" content="([^"]*)"', t)
    assert m, "sem meta description"
    desc = html.unescape(m.group(1))
    assert len(titulo) <= MAX_TITLE, f"title com {len(titulo)} caracteres (máx. {MAX_TITLE}): {titulo}"
    assert MIN_DESC <= len(desc) <= MAX_DESC, f"description com {len(desc)} caracteres ({MIN_DESC}–{MAX_DESC}): {desc}"


def test_ha_paginas_para_verificar():
    assert len(PAGINAS) > 50
