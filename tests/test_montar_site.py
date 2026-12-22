"""scripts/montar_site.py e publicar-site.yml — só o site vai para tensdireito.com.

Caso real (2026-12-22): o GitHub Pages publicava a raiz do repositório. Abriam
no site o CLAUDE.md, o HISTORICO.md, a pasta .claude/ e, pior, cópias de teste
de páginas da Segurança Social com logótipo e botão «Iniciar sessão».
"""
from __future__ import annotations

import functools
import http.server
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import montar_site as m  # noqa: E402
from sincronizar_clusters import encontrar_paginas  # noqa: E402

WORKFLOW = yaml.safe_load((RAIZ / ".github/workflows/publicar-site.yml").read_text(encoding="utf-8"))
CONFIRMAR = RAIZ / "scripts" / "confirmar_internos_fora.sh"
INTERNOS_CONFIRMADOS = re.findall(r'^  "/([^"]+)"$', CONFIRMAR.read_text(encoding="utf-8"), re.M)


@pytest.mark.parametrize("caminho", [
    "index.html", "404.html", "p/familia.html", "documentos/carta-acompanhamento-csi.html",
    "assets/js/nav.js", "assets/img/og/index.jpg", "assets/fonts/schibsted-grotesk.woff2",
    "calendario/pensoes.ics", "scripts/pesquisa.js", "data/calendario_barra.json",
    "dados/parametros.json", "robots.txt", "sitemap.xml", "favicon.ico",
    "e1f343c25e428f134b42fcff1fb5f751.txt",
])
def test_ficheiros_do_site_entram(caminho):
    assert m.e_publico(caminho)


@pytest.mark.parametrize("caminho", [
    "CLAUDE.md", "HISTORICO.md", "ROADMAP.md", "README.md", "NOTAS-NOVAS.md", "requirements.txt",
    "_config.yml", ".gitignore", ".claude/rules/security.md", ".github/workflows/x.yml",
    "scripts/montar_site.py", "scripts/urls_criticas.txt", "scripts/issue_observador_dr.js",
    "data/noticias.json", "data/scraped/dre_psu_latest.json", "dados/parametros/abono.yaml",
    "dados/fontes/Lei-2-2022.pdf", "tests/fixtures/x.html", "docs/FONTE-CALENDARIO.md",
    "assets/notas.md", "assets/img/og/manifest.json", "p/rascunho.md", "shadow_history/x.md",
])
def test_ficheiros_internos_ficam_de_fora(caminho):
    assert not m.e_publico(caminho)


def test_repositorio_real_monta_sem_problemas():
    publicos = [f for f in m.ficheiros_no_git() if m.e_publico(f)]
    assert m.problemas(publicos) == []


def test_todas_as_paginas_reais_sao_publicadas():
    for pagina in encontrar_paginas():
        assert m.e_publico(pagina.relative_to(RAIZ).as_posix()), pagina


def _repo(tmp_path, ficheiros):
    base = {"sitemap.xml": "<urlset></urlset>", "scripts/urls_criticas.txt": "/\n",
            "index.html": "<p>olá</p>"}
    for nome, texto in {**base, **ficheiros}.items():
        f = tmp_path / nome
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(texto, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return [f for f in m.ficheiros_no_git(tmp_path) if m.e_publico(f)]


@pytest.mark.parametrize("html", [
    "<script>fetch('/data/novidade.json')</script>",
    '<script src="/scripts/outro.js"></script>',
    '<a href="https://tensdireito.com/data/novidade.json">x</a>',
    '<a href="/nao-existe.html">x</a>',
])
def test_pagina_que_pede_um_ficheiro_de_fora_falha(tmp_path, html):
    publicos = _repo(tmp_path, {"index.html": html, "data/novidade.json": "{}", "scripts/outro.js": ""})
    erros = m.problemas(publicos, tmp_path)
    assert len(erros) == 1 and "não é publicado" in erros[0], erros


def test_ligacoes_externas_e_ancoras_nao_contam(tmp_path):
    publicos = _repo(tmp_path, {
        "index.html": '<a href="https://www.seg-social.pt/x">a</a><a href="#topo">b</a>'
                      '<a href="mailto:x">c</a><a href="/?pesquisa=abono">d</a><a href="/">e</a>'})
    assert m.problemas(publicos, tmp_path) == []


def test_pagina_do_sitemap_ou_critica_em_falta_falha(tmp_path):
    publicos = _repo(tmp_path, {
        "sitemap.xml": "<urlset><url><loc>https://tensdireito.com/rsi.html</loc></url></urlset>",
        "scripts/urls_criticas.txt": "# lista\n/\n/csi.html\n"})
    erros = m.problemas(publicos, tmp_path)
    assert len(erros) == 2, erros


def test_monta_so_o_publico_e_igual_ao_original(tmp_path):
    destino = tmp_path / "site"
    assert m.main(["--destino", str(destino)]) == 0
    montados = sorted(f.relative_to(destino).as_posix() for f in destino.rglob("*") if f.is_file())
    assert montados == [f for f in m.ficheiros_no_git() if m.e_publico(f)]
    assert (destino / "index.html").read_bytes() == (RAIZ / "index.html").read_bytes()
    assert m.main(["--destino", str(destino)]) == 1, "nunca escreve por cima de uma pasta que já existe"


def test_ficheiros_por_nome_existem():
    for f in m.FICHEIROS:
        assert (RAIZ / f).is_file(), f


# --- cópias de páginas de outros sites -------------------------------------

def test_copias_de_paginas_de_outros_sites_nunca_sao_html():
    """Guardadas como .html.txt: mesmo que a pasta volte a ser publicada por
    engano, o navegador mostra texto e não uma página que parece verdadeira."""
    for f in m.ficheiros_no_git():
        if f.endswith((".html", ".htm")) and not m.e_publico(f):
            texto = (RAIZ / f).read_text(encoding="utf-8", errors="replace").lower()
            assert "<title>" not in texto, f"{f}: página completa fora do site — guardar como .html.txt"


# --- publicar-site.yml ------------------------------------------------------

def test_workflow_so_publica_o_main_e_nunca_um_pr():
    jobs = WORKFLOW["jobs"]
    checkout = jobs["montar"]["steps"][0]
    assert checkout["with"]["ref"].endswith("|| 'main' }}")
    fonte = next(p for p in jobs["montar"]["steps"] if p.get("id") == "fonte")["run"]
    assert 'workflow) [ "$EVENTO" = "pull_request" ] || publicar=true' in fonte
    assert "exit 1" in fonte, "fonte desconhecida nunca pode passar por sucesso"
    assert jobs["publicar"]["if"] == "needs.montar.outputs.publicar == 'true'"
    assert jobs["confirmar"]["needs"] == "publicar"


def test_workflow_da_permissao_de_publicar_so_ao_job_que_publica():
    assert WORKFLOW["permissions"] == {"contents": "read"}
    com_escrita = [n for n, j in WORKFLOW["jobs"].items() if j.get("permissions", {}).get("pages") == "write"]
    assert com_escrita == ["publicar"]


def test_uma_publicacao_de_cada_vez():
    c = WORKFLOW["concurrency"]
    assert "'main'" in c["group"]
    assert c["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"


# --- confirmar_internos_fora.sh ---------------------------------------------

def test_lista_de_internos_e_mesmo_de_internos():
    assert len(INTERNOS_CONFIRMADOS) >= 8
    for f in INTERNOS_CONFIRMADOS:
        assert not m.e_publico(f), f
    reais = [f for f in INTERNOS_CONFIRMADOS if (RAIZ / f).is_file()]
    assert len(reais) >= len(INTERNOS_CONFIRMADOS) - 1, "a lista ficou desactualizada"


@pytest.mark.skipif(shutil.which("curl") is None, reason="precisa de curl")
@pytest.mark.parametrize("expostos, codigo", [([], 0), (["CLAUDE.md"], 1)])
def test_confirmar_falha_se_um_interno_abrir(tmp_path, expostos, codigo):
    (tmp_path / "index.html").write_text("site")
    for f in expostos:
        (tmp_path / f).write_text("interno")

    class Calado(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Calado, directory=str(tmp_path)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        res = subprocess.run(
            ["bash", str(CONFIRMAR)], capture_output=True, text=True, timeout=60,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "DOMINIO": f"http://127.0.0.1:{srv.server_port}",
                 "TENTATIVAS": "1", "ESPERA_S": "0", "NO_PROXY": "127.0.0.1"})
    finally:
        srv.shutdown()
    assert res.returncode == codigo, res.stdout + res.stderr
    assert ("::error::" in res.stdout) == bool(expostos)
