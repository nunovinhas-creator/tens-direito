"""Testes de scripts/virar_ano.py — viragem de ano dos metadados — e ensaio
do primeiro dia do ano no pipeline diário (Step 4c)."""
import os
import subprocess
import sys
from datetime import date, datetime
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


PESQUISA = """var paginas = [
  {url: '/passe-sub23.html',
   titulo: 'Passe sub-23 gratuito 2026',
   descricao: 'Regras de 2026, Portaria n.º 7-A/2026 e prazo até 31/12/2026.',
   keywords: 'passe 2026'},
  {url: '/abono-de-familia.html',
   titulo: 'Abono de família 2026',
   descricao: 'Valores de 2026.',
   keywords: 'abono'},
];"""


def test_trocar_pesquisa_so_nas_paginas_pedidas_e_so_ano_solto():
    novo, n = va.trocar_pesquisa(PESQUISA, {"passe-sub23.html"}, 2026, 2027)
    assert n == 2
    assert "titulo: 'Passe sub-23 gratuito 2027'" in novo
    assert "'Regras de 2027, Portaria n.º 7-A/2026 e prazo até 31/12/2026.'" in novo
    assert "titulo: 'Abono de família 2026'" in novo


def test_todas_as_entradas_da_pesquisa_sao_reconhecidas():
    """O formato do índice é o que trocar_pesquisa() sabe ler."""
    js = (RAIZ / "scripts" / "pesquisa.js").read_text(encoding="utf-8")
    indice = js[: js.index("\n];")]
    assert len(va._ENTRADA_PESQUISA.findall(js)) == indice.count("{url: '/")


# ── O primeiro dia do ano ─────────────────────────────────────────────────


def test_ensaio_do_step_4c_no_primeiro_dia_do_ano():
    """Os dois ficheiros do Step 4c, com a data e os parâmetros legais de 1 de
    janeiro (tests/dia_dos_testes.py). Vermelho aqui: o pipeline diário pára
    nesse dia. Depois da viragem, quem vigia é o próprio Step 4c."""
    if date.today().year > va.ANO_A_VIRAR:
        return
    dia = f"{va.ANO_A_VIRAR + 1}-01-01"
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", "--tb=line",
         "tests/test_valores_ancora.py", "tests/test_anos_metadados.py"],
        cwd=RAIZ, env={**os.environ, "ENSAIO_DATA": dia}, capture_output=True, text=True,
    )
    assert r.returncode == 0, f"A {dia} o pipeline diário parava:\n{r.stdout[-4000:]}{r.stderr[-1000:]}"


def test_o_ensaio_corre_os_mesmos_testes_que_o_pipeline():
    pipeline = (RAIZ / ".github" / "workflows" / "pipeline-diario.yml").read_text(encoding="utf-8")
    assert "pytest tests/test_valores_ancora.py tests/test_anos_metadados.py -q" in pipeline
    for wf in (RAIZ / ".github" / "workflows").glob("*.yml"):
        assert "ENSAIO_DATA" not in wf.read_text(encoding="utf-8"), f"{wf.name}: ENSAIO_DATA é só para o ensaio"


@pytest.mark.parametrize("pagina, ano, pode", [
    ("prestacao-social-para-a-inclusao.html", 2026, True),  # A
    ("irs-jovem.html", 2026, True),             # C
    ("rsi.html", 2026, True),                   # M
    ("creche-gratuita.html", 2026, False),      # B: já devia ter virado
    ("pagina-nova.html", 2026, False),          # sem grupo
    ("prestacao-social-para-a-inclusao.html", 2025, False),  # outro ano
])
def test_pode_manter_ano(pagina, ano, pode):
    assert va.pode_manter_ano(pagina, ano) is pode


def test_ninguem_passou_do_prazo_para_manter_o_ano_anterior():
    """As páginas dos grupos A, C e M mantêm o ano anterior só até à data de
    MANTEM_ANO_ATE. Este teste não corre no pipeline diário: avisa na suite,
    sem parar o site."""
    fora = va.fora_de_prazo(RAIZ, date.today())
    assert not fora, (
        f"Páginas ainda com {va.ANO_A_VIRAR} no title/description depois do prazo do "
        f"seu grupo ({va.MANTEM_ANO_ATE}): {fora}"
    )


def test_fora_de_prazo_muda_no_dia_seguinte_ao_limite():
    limite = va.MANTEM_ANO_ATE["A"]
    assert "abono-de-familia.html" not in va.fora_de_prazo(RAIZ, limite)
    depois = va.fora_de_prazo(RAIZ, date(limite.year, limite.month + 1, 1))
    ainda = va.precisa_de_viragem((RAIZ / "abono-de-familia.html").read_text(encoding="utf-8"), va.ANO_A_VIRAR)
    assert ("abono-de-familia.html" in depois) is ainda
    assert "noticias-2026.html" not in va.fora_de_prazo(RAIZ, date(2030, 1, 1))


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
