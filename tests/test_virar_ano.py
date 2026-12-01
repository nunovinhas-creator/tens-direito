"""Testes de scripts/virar_ano.py — viragem de ano dos metadados."""
import sys
from datetime import datetime
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import virar_ano as va  # noqa: E402
from sincronizar_clusters import encontrar_paginas  # noqa: E402


def _cls(texto: str, ano: str = "2026") -> str:
    i = texto.index(ano)
    return va.classificar(texto, i, i + len(ano))


@pytest.mark.parametrize("texto,esperado", [
    ("Abono de Família 2026: até 190,98 €", "solto"),
    ("Simulador da PSU (Decreto-Lei n.º 166/2026)", "citacao"),
    ("Portaria n.º 71/2026/1", "citacao"),
    ("timeline completa até 31/12/2026", "data"),
    ("efeitos a 31 de dezembro de 2026", "data"),
    ("pagamento em dezembro 2026", "data"),
    ("Ação Social Escolar 2026/2027", "ano_letivo"),
    ("Bolsa 2025/2026", "ano_letivo"),
])
def test_classificar(texto, esperado):
    assert _cls(texto) == esperado


PAGINA = """<html><head><title>Guia X 2026: DL 166/2026 e prazo 31/12/2026</title>
<meta name="description" content="Tudo sobre o guia X em 2026.">
<meta property="og:title" content="Guia X 2026">
<script type="application/ld+json">{"headline": "Guia X 2026"}</script>
</head><body><h1>Guia X 2026</h1><p>Em 2026 o valor é 10 €.</p></body></html>"""


def test_trocar_so_ano_solto_e_so_nas_zonas():
    novo, n = va.trocar(PAGINA, 2026, 2027)
    assert n == 5
    assert "<title>Guia X 2027: DL 166/2026 e prazo 31/12/2026</title>" in novo
    assert 'content="Tudo sobre o guia X em 2027."' in novo
    assert '"headline": "Guia X 2027"' in novo
    assert "<h1>Guia X 2027</h1>" in novo
    assert "<p>Em 2026 o valor é 10 €.</p>" in novo  # corpo intocado


def test_trocar_e_idempotente():
    uma, _ = va.trocar(PAGINA, 2026, 2027)
    duas, n = va.trocar(uma, 2026, 2027)
    assert n == 0 and duas == uma


def test_main_sem_write_nao_escreve(tmp_path, monkeypatch):
    (tmp_path / "p").mkdir()
    (tmp_path / "documentos").mkdir()
    pag = tmp_path / "passe-sub23.html"
    pag.write_text(PAGINA, encoding="utf-8")
    monkeypatch.setattr(va, "GRUPOS", {"passe-sub23.html": ("B", "teste")})
    va.main(["--para", "2027", "--grupo", "B", "--raiz", str(tmp_path)])
    assert pag.read_text(encoding="utf-8") == PAGINA
    va.main(["--para", "2027", "--grupo", "B", "--write", "--raiz", str(tmp_path)])
    assert "<title>Guia X 2027" in pag.read_text(encoding="utf-8")


def test_grupos_sem_entradas_orfas():
    """Toda a entrada de GRUPOS aponta para uma página que existe."""
    orfas = [p for p in va.GRUPOS if not (RAIZ / p).exists()]
    assert not orfas, f"Entradas de GRUPOS sem ficheiro: {orfas}"


def test_toda_a_pagina_a_virar_tem_grupo_decidido():
    """Uma página com o ano corrente no title/description vai falhar
    tests/test_anos_metadados.py a 1 de janeiro. Tem de ter um grupo
    decidido em GRUPOS — nunca o "B" por omissão."""
    ano = datetime.now().year
    sem_grupo = [
        str(p.relative_to(RAIZ))
        for p in encontrar_paginas(RAIZ)
        if va.precisa_de_viragem(p.read_text(encoding="utf-8"), ano)
        and str(p.relative_to(RAIZ)) not in va.GRUPOS
    ]
    assert not sem_grupo, (
        f"Páginas com {ano} no title/description sem grupo em "
        f"scripts/virar_ano.py::GRUPOS: {sem_grupo}"
    )
