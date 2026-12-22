"""Scraper e estado das fontes: seis correcções de 2026-12-22, um bloco cada.

1. uma 2.ª corrida no mesmo dia somava um dia consecutivo;
2. a Issue de `dre_psu` confundia-se com a de `dre_psu_regulamentacao`;
3. com o DRE em baixo, cada uma das 6 fontes insistia por si;
4. uma excepção passageira gastava logo a fonte do dia;
5. só se guardavam 30 actos por pesquisa, e os novos podem vir no fim;
6. `--mode=detect` fazia o mesmo que o scrape completo.

Os blocos 3 e 4 correm o `main()` real com um browser falso e um relógio
falso (cada espera avança-o); o 2 e o 5 correm o JavaScript real do workflow.
"""
from __future__ import annotations

import inspect
import json
import os
import re
import shutil
import subprocess
from types import SimpleNamespace

import pytest

import test_fontes_sem_leitura as tfs
from test_fontes_sem_leitura import RAIZ, gef, raiz, sp  # noqa: F401  (raiz é uma fixture)

import gerir_estado_feeds as geff

PESQUISA = [f["slug"] for f in sp.FONTES_PLAYWRIGHT if f.get("pesquisa_interactiva")]


# ── 1. Dias consecutivos ────────────────────────────────────────────────────

@pytest.mark.parametrize("ficheiro, contador, para_issue", [
    ("bloqueios.json", "dias_consecutivos_bloqueado", gef.fontes_para_issue),
    ("fontes_mudou.json", "dias_consecutivos_mudou", gef.fontes_mudou_para_issue),
])
def test_segunda_corrida_no_mesmo_dia_nao_soma(raiz, monkeypatch, ficheiro, contador, para_issue):  # noqa: F811
    contagens = []
    for dia in ["2026-03-01", "2026-03-01", "2026-03-01", "2026-03-02", "2026-03-02", "2026-03-03"]:
        monkeypatch.setenv("PIPELINE_HOJE", dia)
        (raiz.dados / ficheiro).write_text(json.dumps(
            [{"slug": tfs.ABONO, "dia": dia, "data": f"{dia}T09:00:00+00:00"}]), encoding="utf-8")
        estado = gef.main(raiz=raiz.dir)
        assert estado[tfs.ABONO]["ultimo_dia_contado"] == dia
        contagens.append((estado[tfs.ABONO][contador], para_issue(estado)))
    assert contagens == [(1, []), (1, []), (1, []), (2, []), (2, []), (3, [tfs.ABONO])]


def test_recuperar_e_voltar_a_falhar_no_mesmo_dia_recomeca_em_um():
    dia = "2026-03-05"
    estado = {tfs.ABONO: {"estado": "BLOQUEADO", "dias_consecutivos_bloqueado": 4,
                          "ultimo_dia_contado": dia, "ultima_ok": None}}
    estado = gef.calcular_novo_estado(estado, [], [tfs.ABONO], hoje=dia)
    assert estado[tfs.ABONO] == {"estado": "OK", "dias_consecutivos_bloqueado": 0, "ultima_ok": dia}
    estado = gef.calcular_novo_estado(estado, [tfs.ABONO], [tfs.ABONO], hoje=dia)
    assert estado[tfs.ABONO]["dias_consecutivos_bloqueado"] == 1


def test_feeds_segunda_corrida_no_mesmo_dia_nao_soma(tmp_path):
    (tmp_path / "data").mkdir()
    contagens = []
    for dia in ["2026-03-01", "2026-03-01", "2026-03-02", "2026-03-02", "2026-03-03"]:
        (tmp_path / "data" / "feeds_saude_hoje.json").write_text(
            json.dumps([{"nome": "rsi", "estado": "MORTO", "data": dia}]), encoding="utf-8")
        contagens.append(geff.main(raiz=tmp_path, hoje=dia)["rsi"]["dias_consecutivos_morto"])
    assert contagens == [1, 1, 2, 2, 3]


# ── 2. Slug exacto nos títulos das Issues ───────────────────────────────────

def _estado(nome, contador, dias):
    return {"estado": nome, contador: dias, "ultima_ok": None}


@pytest.mark.parametrize("titulo, label", [
    ("⚠️ Scraper BLOQUEADO em {}_regulamentacao (2026-03-01)", "fonte-bloqueada"),
    ("🧭 Fonte sem o conteúdo esperado: {}_regulamentacao (2026-03-01)", "fonte-mudou"),
    ("🔔 Mudança detectada: {}_regulamentacao (2026-03-01)", "fonte-alterada"),
    ("📡 Feed morto: {}_regulamentacao (2026-03-01)", "feed-morto"),
])
def test_issue_de_um_slug_mais_comprido_nao_conta_como_a_deste(raiz, titulo, label):  # noqa: F811
    slug = "dre_psu"
    if label == "fonte-bloqueada":
        tfs._gravar_estado(raiz, **{slug: _estado("BLOQUEADO", "dias_consecutivos_bloqueado", 3)})
    elif label == "fonte-mudou":
        tfs._gravar_estado(raiz, **{slug: _estado("MUDOU", "dias_consecutivos_mudou", 3)})
    elif label == "fonte-alterada":
        (raiz.dados / "mudancas.json").write_text(json.dumps([{"slug": slug, "url": "u"}]), encoding="utf-8")
    else:
        (raiz.dados / "estado_feeds.json").write_text(
            json.dumps({slug: _estado("MORTO", "dias_consecutivos_morto", 3)}), encoding="utf-8")

    outra = {"number": 8, "title": titulo.format(slug), "labels": [label]}
    [(tipo, issue)] = tfs._passo_das_issues(raiz, [outra])
    assert tipo == "create" and issue["labels"][0] == label

    # Com a Issue certa já aberta (depois da outra), comenta nela.
    sua = {"number": 9, "title": issue["title"], "labels": [label]}
    [(tipo, comentario)] = tfs._passo_das_issues(raiz, [outra, sua])
    assert (tipo, comentario["issue_number"]) == ("comment", 9)


def test_nenhum_titulo_por_slug_e_comparado_com_includes():
    guiao = next(p for p in tfs.PASSOS if p.get("name") == "Abrir Issues se mudanças detectadas")["with"]["script"]
    assert re.findall(r"title\.includes\(`[^`]*\$\{", guiao) == []


# ── Browser e relógio falsos ────────────────────────────────────────────────

class _Falso:
    """`resposta(n)` decide a n-ésima navegação ao DRE (1, 2, …): "rede",
    "503", "vazia" (abre, mas a pesquisa nunca responde), "outra" (página real
    sem a pesquisa) ou "ok"."""

    def __init__(self, resposta):
        self.resposta = resposta
        self.relogio = 0.0
        self.gotos_dre = 0
        self.esperas = []
        self.paginas = []
        self.erros_content = 0
        self.erros_interaccao = 0

    def dormir(self, s):
        self.esperas.append(s)
        self.relogio += s


class _Pagina:
    def __init__(self, falso, contexto):
        self.f, self.context, self.url, self.modo, self.fechada = falso, contexto, "about:blank", "ok", False
        self.caida = False
        falso.paginas.append(self)
        contexto.pages.append(self)

    def _esgotar(self, timeout, falha=True):
        from playwright.sync_api import TimeoutError as PWTimeout
        if falha:
            self.f.relogio += timeout / 1000
            raise PWTimeout(f"Timeout {timeout}ms exceeded.")

    def goto(self, url, timeout=None, wait_until=None):
        if url == "about:blank":
            return None
        if self.caida:
            raise RuntimeError("Page.goto: Page crashed")
        self.url, self.modo = url, "ok"
        if "diariodarepublica.pt" in url:
            self.f.gotos_dre += 1
            self.modo = self.f.resposta(self.f.gotos_dre)
        self._esgotar(timeout, self.modo == "rede")
        return SimpleNamespace(status=503 if self.modo == "503" else 200)

    def content(self):
        if self.f.erros_content and "diariodarepublica.pt" in self.url:
            self.f.erros_content -= 1
            self.caida = True
            raise RuntimeError("Page.content: Unable to retrieve content because the page is navigating")
        if self.modo == "vazia":
            return "<html><title>DR</title><body><p>A carregar</p></body></html>"
        if self.modo == "outra":
            return tfs.PAGINA_SEM_ANCORA
        ancoras = " ".join(a for c in sp._FONTE_CONFIGS.values() for a in c.ancora_conteudo)
        return (f"<html><title>Página</title><body><h1>{ancoras}</h1><p>{tfs.TEXTO}</p>"
                "<a href='/dr/detalhe/x'>Portaria n.º 1/2020 - Diário da República</a></body></html>")

    def wait_for_load_state(self, estado, timeout=None):
        self._esgotar(timeout, self.modo == "vazia")

    def wait_for_function(self, js, arg=None, timeout=None):
        self._esgotar(timeout, self.modo != "ok")

    def locator(self, selector):
        def _accao(*a, **k):
            if self.f.erros_interaccao:
                self.f.erros_interaccao -= 1
                raise RuntimeError("Locator.click: Target crashed")
        return SimpleNamespace(first=SimpleNamespace(
            wait_for=lambda state, timeout: self._esgotar(timeout, self.modo == "vazia"),
            click=_accao, fill=_accao, press=_accao))

    def evaluate(self, js):
        return ""

    def is_closed(self):
        return self.fechada

    def close(self):
        self.fechada = True
        self.context.pages.remove(self)


@pytest.fixture
def correr(raiz, monkeypatch):  # noqa: F811
    """Corre sp.main() com o DRE a responder como `resposta` manda."""
    import playwright.sync_api as api

    def _correr(resposta, erros_content=0, erros_interaccao=0):
        falso = _Falso(resposta)
        falso.erros_content, falso.erros_interaccao = erros_content, erros_interaccao

        def _contexto(browser, perfil):
            ctx = SimpleNamespace(pages=[], close=lambda: None)
            ctx.new_page = lambda: _Pagina(falso, ctx)
            return ctx

        browser = SimpleNamespace(close=lambda: None)
        pw = SimpleNamespace(chromium=SimpleNamespace(launch=lambda **k: browser))
        monkeypatch.setattr(api, "sync_playwright", lambda: _Gestor(pw))
        monkeypatch.setattr(sp, "_criar_context", _contexto)
        monkeypatch.setattr(sp.time, "sleep", falso.dormir)
        monkeypatch.setattr(sp.random, "uniform", lambda a, b: b)
        monkeypatch.setattr(sp, "scrape_http", lambda fonte: {"status": "ok"})
        sp.main()
        falso.motivos = {b["slug"]: b["motivos"] for b in tfs._bloqueios(raiz)}
        return falso

    class _Gestor:
        def __init__(self, pw):
            self.pw = pw

        def __enter__(self):
            return self.pw

        def __exit__(self, *a):
            return False

    return _correr


# ── 3. Site em baixo ────────────────────────────────────────────────────────

@pytest.mark.parametrize("modo, gotos_por_fonte, causa", [
    ("rede", 3, "falha de rede em todas as tentativas"),
    ("503", 9, "status_http=503"),
    ("vazia", 3, "texto_util="),
])
def test_ao_fim_de_duas_fontes_as_restantes_fazem_uma_so_tentativa(correr, modo, gotos_por_fonte, causa):
    f = correr(lambda n: modo)
    assert f.gotos_dre == 2 * gotos_por_fonte + 4
    assert sorted(f.motivos) == sorted(PESQUISA)
    for i, slug in enumerate(PESQUISA):
        motivos = f.motivos[slug]
        assert (motivos[0] == "site em baixo") == (i >= 2), (slug, motivos)
        assert motivos[-1].startswith(causa)
    # Só as duas primeiras esperam entre tentativas.
    esperas_longas = [s for s in f.esperas if s >= sp.ESPERA_MIN_S]
    assert len(esperas_longas) == (0 if modo == "rede" else 4)
    assert f.relogio < 22 * 60


def test_site_que_volta_a_responder_repoe_as_tentativas_normais(correr):
    # Fontes 1 e 2 em baixo (6 navegações), a 3.ª lida, a 4.ª e a 5.ª em baixo.
    f = correr(lambda n: "ok" if n == 7 else "rede")
    assert PESQUISA[2] not in f.motivos
    for slug in (PESQUISA[3], PESQUISA[4]):
        assert f.motivos[slug] == ["falha de rede em todas as tentativas"]
    assert f.motivos[PESQUISA[5]][0] == "site em baixo"
    assert f.gotos_dre == 6 + 1 + 6 + 1


def test_pagina_que_mudou_nunca_e_site_em_baixo(correr, raiz):  # noqa: F811
    """O site respondeu com conteúdo: continua a ser MUDOU em todas, com as
    três tentativas."""
    f = correr(lambda n: "outra")
    assert f.motivos == {}
    mudou = json.loads((raiz.dados / "fontes_mudou.json").read_text(encoding="utf-8"))
    assert [r["slug"] for r in mudou] == PESQUISA
    assert f.gotos_dre == 3 * len(PESQUISA)


# ── 4. Excepção passageira ──────────────────────────────────────────────────

@pytest.mark.parametrize("erros_interaccao", [0, 1], ids=["content", "interaccao-e-content"])
def test_erro_passageiro_gasta_so_uma_tentativa(correr, raiz, erros_interaccao):  # noqa: F811
    f = correr(lambda n: "ok", erros_content=1, erros_interaccao=erros_interaccao)
    assert f.motivos == {}
    assert f.gotos_dre == len(PESQUISA) + 1
    for slug in PESQUISA:
        assert (raiz.scraped / f"{slug}_latest.json").exists(), slug
    # Uma página por contexto (2), mais a nova depois do erro; nenhuma fica aberta.
    assert len(f.paginas) == 3
    assert all(p.fechada for p in f.paginas)


def test_erro_so_na_interaccao_tambem_troca_de_pagina(correr):
    f = correr(lambda n: "ok" if n > 1 else "outra", erros_interaccao=1)
    assert f.motivos == {} and len(f.paginas) == 3


def test_tres_erros_seguidos_registam_bloqueio_e_a_fonte_seguinte_abre_outra_pagina(correr):
    f = correr(lambda n: "ok", erros_content=3)
    assert list(f.motivos) == [PESQUISA[0]]
    [motivo] = f.motivos[PESQUISA[0]]
    assert motivo.startswith("erro inesperado: RuntimeError: Page.content")
    assert f.gotos_dre == 3 + len(PESQUISA) - 1
    assert len([s for s in f.esperas if s >= sp.ESPERA_MIN_S]) == 2


# ── 5. Limite da lista de actos ─────────────────────────────────────────────

def _html_dre(titulo, paragrafos, itens):
    return (f"<html><body><h1>{titulo}</h1>"
            + "".join(f"<span data-expression>{p}</span>" for p in paragrafos)
            + "".join(f'<a href="/dr/detalhe/x">{i}</a>' for i in itens) + "</body></html>")


def _pagina_ias(n, ultimo=None):
    itens = [f"Portaria n.º {i}/2019 - Diário da República n.º 1/2019, Série I de 2019-01-02" for i in range(1, n + 1)]
    return _html_dre('Resultados de pesquisa: "indexante dos apoios sociais"', [], itens + ([ultimo] if ultimo else []))


def test_acto_novo_no_fim_da_lista_e_lido(raiz, monkeypatch):  # noqa: F811
    nova = "Portaria n.º 999/2026/1 - Diário da República n.º 251/2026, Série I de 2026-12-30"
    resultado, _ = tfs._ler_playwright(monkeypatch, "dre_ias", _pagina_ias(39, nova))
    assert resultado["conteudo_extraido"]["itens_lista"][-1] == nova
    avisos = (raiz.scraped / "avisos.log").read_text(encoding="utf-8")
    assert f"dre_ias_portaria_detectada:- {nova}" in avisos
    assert "limite_itens_lista_atingido" not in avisos


def test_limite_atingido_da_aviso(raiz, monkeypatch):  # noqa: F811
    resultado, _ = tfs._ler_playwright(monkeypatch, "dre_ias", _pagina_ias(130))
    assert len(resultado["conteudo_extraido"]["itens_lista"]) == 100
    assert "limite_itens_lista_atingido:100" in (raiz.scraped / "avisos.log").read_text(encoding="utf-8")


def test_limite_das_outras_fontes_nao_muda(raiz, monkeypatch):  # noqa: F811
    html = tfs.PAGINA_ABONO.replace("</body>", "<ul>" + "".join(
        f"<li>Ligação do menu número {i}</li>" for i in range(60)) + "</ul></body>")
    resultado, _ = tfs._ler_playwright(monkeypatch, tfs.ABONO, html)
    assert len(resultado["conteudo_extraido"]["itens_lista"]) == 30
    assert not (raiz.scraped / "avisos.log").exists()


def test_primeiro_dia_nao_abre_issues_de_mudanca(raiz, monkeypatch):  # noqa: F811
    """As leituras reais de 2026-12-22 (a última com o limite de 30) repetidas
    com o limite novo dão o mesmo hash, e o passo real do workflow não regista
    nenhuma mudança. Nenhuma lista estava cortada: a maior tem 28 actos."""
    if shutil.which("node") is None:
        pytest.skip("node não disponível")
    monkeypatch.setenv("PIPELINE_HOJE", "2026-12-23")
    for slug in PESQUISA:
        nome = f"{slug}_2026-12-22.json"
        shutil.copy(RAIZ / "data" / "scraped" / nome, raiz.scraped / nome)
        ontem = json.loads((raiz.scraped / nome).read_text(encoding="utf-8"))
        c = ontem["conteudo_extraido"]
        assert len(c["itens_lista"]) < 30
        hoje, _ = tfs._ler_playwright(
            monkeypatch, slug, _html_dre(c["titulo"], c["paragrafos"], c["itens_lista"])
            .replace("</body>", f"<div>{tfs.TEXTO}</div></body>"))
        assert hoje["hash_conteudo"] == ontem["hash_conteudo"], slug

    guiao = next(p for p in tfs.PASSOS if p.get("name") == "Detectar mudanças e registar")["with"]["script"]
    res = subprocess.run(["node", "-e", f"(async () => {{\n{guiao}\n}})()"], cwd=raiz.dir, timeout=30,
                         capture_output=True, text=True, env={**os.environ, "PIPELINE_HOJE": "2026-12-23"})
    assert res.returncode == 0, res.stderr
    assert res.stdout.count("sem alterações") == len(PESQUISA)
    assert json.loads((raiz.dados / "mudancas.json").read_text(encoding="utf-8")) == []


# ── 6. --mode=detect ────────────────────────────────────────────────────────

def test_modo_detect_removido():
    assert not inspect.signature(sp.main).parameters
    assert "--mode" not in (RAIZ / "scripts" / "scraper_playwright.py").read_text(encoding="utf-8")
