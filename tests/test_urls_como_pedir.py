"""
Testes do canário de URLs oficiais do cluster "Como Pedir"
(SPEC-CLUSTER-COMO-PEDIR.md, secção 6.1).

Dois níveis, deliberadamente separados:
1. Estrutural/determinístico (corre sempre, sandbox e CI): a configuração
   `data/urls_como_pedir.json` cobre todos os guias do cluster "como-pedir",
   cada URL é https:// e não está vazio. Nunca depende de rede.
2. Unitário da lógica de retry (`verificar_url`), com `fetch` falso
   injectado — nunca toca em rede real, mesmo padrão de
   `tests/test_scraper_fallback.py` para `wayback_fallback.py`.

A verificação real contra a rede (HEAD/GET a seg-social.pt, autenticacao.gov.pt)
corre só em CI, via `scripts/verificar_urls_como_pedir.py` — ver
`.github/workflows/canario-urls.yml` (diário, fora do push a main desde
2026-09-30).
Não faz sentido embutir pedidos de rede reais na suite pytest determinística
(mesma razão por que `smoke_producao.sh`/`verificar_calendario_mensal.py`
também vivem fora do pytest — só um runner real do GitHub Actions tem
acesso à internet completo, ver CLAUDE.md).
"""
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

from sincronizar_clusters import carregar_clusters  # noqa: E402
from verificar_urls_como_pedir import (  # noqa: E402
    CONFIG_URLS,
    ESPERAS_S,
    DIAS_INCONCLUSIVO_ATE_FALHA,
    FetchResposta,
    ResultadoUrl,
    carregar_config,
    carregar_estado,
    classificar,
    SEM_ACESSO_DO_RUNNER,
    sem_acesso_do_runner,
    corpo_da_issue,
    main,
    verificar_url,
)
import verificar_urls_como_pedir as canario  # noqa: E402

CLUSTERS = carregar_clusters()
CLUSTER_COMO_PEDIR = next(c for c in CLUSTERS if c.id == "como-pedir")


def test_config_e_json_valido():
    assert CONFIG_URLS.exists(), f"{CONFIG_URLS} não existe"
    dados = json.loads(CONFIG_URLS.read_text(encoding="utf-8"))
    assert isinstance(dados, dict)
    assert dados, "configuração de URLs vazia"


@pytest.mark.parametrize(
    "pagina", [p.slug for p in CLUSTER_COMO_PEDIR.paginas if p.tipo == "artigo"],
)
def test_cada_guia_do_cluster_tem_pelo_menos_um_url_configurado(pagina):
    config = carregar_config()
    assert pagina in config, f"{pagina} não tem entrada em {CONFIG_URLS.name}"
    assert len(config[pagina]) >= 1, f"{pagina} não tem nenhum URL configurado"


def test_todas_as_entradas_da_config_correspondem_a_paginas_reais_do_cluster():
    config = carregar_config()
    slugs_cluster = {p.slug for p in CLUSTER_COMO_PEDIR.paginas}
    for guia in config:
        assert guia in slugs_cluster, (
            f"'{guia}' em {CONFIG_URLS.name} não é uma página do cluster 'como-pedir'"
        )


def test_todos_os_urls_sao_https_e_nao_vazios():
    config = carregar_config()
    for guia, entradas in config.items():
        for entrada in entradas:
            assert entrada["url"].startswith("https://"), f"{guia}: URL não-https: {entrada['url']}"
            assert entrada.get("descricao"), f"{guia}: URL sem descrição — {entrada['url']}"


# --- Lógica de retry, sem rede real ---------------------------------------

def _sem_dormir(_):
    pass


def test_verificar_url_sucesso_na_primeira_tentativa():
    chamadas = []

    def fetch(url):
        chamadas.append(url)
        return FetchResposta(200, 200, None, url)

    resultado = verificar_url("https://exemplo.pt", fetch, dormir=_sem_dormir)
    assert resultado.ok is True
    assert resultado.status == 200
    assert resultado.tentativas == 1
    assert len(chamadas) == 1


def test_405_seguido_de_200_recupera_com_esperas_crescentes():
    """Caso real: 405 intermitente em www.sns24.gov.pt (set. 2026)."""
    respostas = iter([FetchResposta(405, 405, 405, "https://www.sns24.gov.pt/"),
                      FetchResposta(200, 200, None, "https://www.sns24.gov.pt/")])
    esperas = []
    resultado = verificar_url("https://www.sns24.gov.pt", lambda u: next(respostas), dormir=esperas.append)
    assert resultado.ok is True
    assert resultado.tentativas == 2
    assert esperas == [ESPERAS_S[0]]


def test_404_falha_logo_sem_retry():
    chamadas = []

    def fetch(url):
        chamadas.append(url)
        return FetchResposta(404, 404, 404, url)

    resultado = verificar_url("https://exemplo.pt/pagina-inexistente", fetch, dormir=_sem_dormir)
    assert resultado.ok is False
    assert resultado.status == 404
    assert len(chamadas) == 1
    assert "definitiva" in resultado.motivo


def test_dominio_inexistente_falha_logo_sem_retry():
    chamadas = []

    def fetch(url):
        chamadas.append(url)
        raise ConnectionError("HTTPSConnectionPool: NameResolutionError: Failed to resolve")

    resultado = verificar_url("https://nao-existe.gov.pt", fetch, dormir=_sem_dormir)
    assert resultado.ok is False
    assert len(chamadas) == 1


def test_405_persistente_falha_a_4a_tentativa_com_as_tres_esperas():
    esperas = []
    resultado = verificar_url(
        "https://www.sns24.gov.pt", lambda u: FetchResposta(405, 405, 405, u), dormir=esperas.append
    )
    assert resultado.ok is False
    assert resultado.tentativas == 4
    assert esperas == list(ESPERAS_S) == [15, 45, 90]
    assert "4/4" in resultado.motivo
    assert (resultado.status_head, resultado.status_get) == (405, 405)


def test_timeout_e_transitorio_e_tem_retry():
    chamadas = []

    def fetch(url):
        chamadas.append(url)
        raise TimeoutError("Connection to www.autenticacao.gov.pt timed out. (connect timeout=15)")

    resultado = verificar_url("https://www.autenticacao.gov.pt", fetch, dormir=_sem_dormir)
    assert resultado.ok is False
    assert len(chamadas) == 4
    assert "timed out" in resultado.motivo


def test_corpo_da_issue_tem_mencao_e_status_head_get_de_cada_url():
    resultados = [
        {"url": "https://www.sns24.gov.pt", "ok": False, "status": 405, "motivo": "falhou 4/4 tentativas — HTTP 405",
         "status_head": 405, "status_get": 405, "url_final": "https://www.sns24.gov.pt/", "tentativas": 4},
        {"url": "https://www.gov.pt", "ok": True, "status": 200, "motivo": "OK",
         "status_head": 200, "status_get": None, "url_final": "https://www.gov.pt/", "tentativas": 1},
    ]
    corpo = corpo_da_issue(resultados, "2026-10-01 07:23", "https://github.com/x/y/actions/runs/1")
    assert corpo.startswith("@nunovinhas-creator")
    assert "| ❌ https://www.sns24.gov.pt | 405 | 405 | https://www.sns24.gov.pt/ | 4 |" in corpo
    assert "| ✅ https://www.gov.pt | 200 | — | https://www.gov.pt/ | 1 |" in corpo
    assert "**1 URL(s) a falhar**, de 2 verificados" in corpo


# --- Inconclusivo vs falha (dez. 2026: connect timeouts em justica.gov.pt) ---

def test_404_e_definitiva_e_timeout_nao():
    assert verificar_url("https://x.gov.pt", lambda u: FetchResposta(404, 404, 404, u),
                         dormir=_sem_dormir).definitiva is True

    def timeout(url):
        raise TimeoutError("Connection to justica.gov.pt timed out. (connect timeout=15)")

    assert verificar_url("https://justica.gov.pt", timeout, dormir=_sem_dormir).definitiva is False


def _sem_resposta(url):
    return ResultadoUrl(url, False, None, "falhou 4/4 tentativas — erro de rede: timed out", tentativas=4)


def _definitiva(url):
    return ResultadoUrl(url, False, 404, "falha definitiva à tentativa 1 — HTTP 404", tentativas=1, definitiva=True)


def _ok(url):
    return ResultadoUrl(url, True, 200, "OK", 200, None, url, 1)


def test_limiar_e_tres_corridas():
    assert DIAS_INCONCLUSIVO_ATE_FALHA == 3


def test_sem_resposta_pela_primeira_vez_nao_e_falha():
    u = "https://www.sns24.gov.pt"
    falhas, inconclusivos, estado, _ = classificar({u: _sem_resposta(u)}, {})
    assert falhas == []
    assert inconclusivos == {u: 1}
    assert estado == {u: 1}


def test_sem_resposta_tres_corridas_seguidas_passa_a_falha():
    u = "https://www.sns24.gov.pt"
    falhas, inconclusivos, estado, _ = classificar({u: _sem_resposta(u)}, {u: 2})
    assert falhas == [u]
    assert inconclusivos == {}
    assert estado == {u: 3}
    # e continua a falhar enquanto não responder
    assert classificar({u: _sem_resposta(u)}, estado)[0] == [u]


def test_resposta_ok_zera_a_contagem():
    u = "https://www.sns24.gov.pt"
    assert classificar({u: _ok(u)}, {u: 2}) == ([], {}, {}, [])


def test_falha_definitiva_conta_logo_e_nao_entra_no_estado():
    u = "https://x.gov.pt/pagina-que-saiu"
    falhas, inconclusivos, estado, _ = classificar({u: _definitiva(u)}, {})
    assert falhas == [u]
    assert inconclusivos == {} and estado == {}


@pytest.mark.parametrize("conteudo", [None, "nao e json", "[1, 2]", '{"https://a.gov.pt": "x", "https://b.gov.pt": 2}'])
def test_estado_em_falta_ou_estragado_conta_de_zero(tmp_path, conteudo):
    caminho = tmp_path / "estado.json"
    if conteudo is not None:
        caminho.write_text(conteudo, encoding="utf-8")
    esperado = {"https://b.gov.pt": 2} if conteudo and conteudo.startswith("{") else {}
    assert carregar_estado(caminho) == esperado


def test_main_le_e_reescreve_o_estado_e_so_falha_no_limiar(tmp_path, monkeypatch):
    """Um URL fora de SEM_ACESSO_DO_RUNNER sem resposta 3 corridas seguidas
    falha; os da Justiça (caso real de dez. 2026) nunca, e o resto OK."""
    justica = ["https://justica.gov.pt", "https://irn.justica.gov.pt", "https://registocriminal.justica.gov.pt"]
    outro = "https://www.sns24.gov.pt"
    monkeypatch.setattr(canario, "carregar_config", lambda: {
        "p.html": [{"url": u} for u in justica + [outro, "https://www.gov.pt"]]})
    monkeypatch.setattr(canario, "verificar_url",
                        lambda url, fetch: _ok(url) if url == "https://www.gov.pt" else _sem_resposta(url))
    estado, relatorio = tmp_path / "e" / "estado.json", tmp_path / "r.json"
    argv = ["--estado", str(estado), "--relatorio", str(relatorio)]

    for corrida in (1, 2):
        assert main(argv) == 0
        assert json.loads(estado.read_text()) == {outro: corrida}
        rel = json.loads(relatorio.read_text())
        assert rel["falhas"] == [] and rel["corpo"] == ""
        assert rel["inconclusivos"] == {outro: corrida}
        assert rel["sem_acesso_do_runner"] == sorted(justica)

    assert main(argv) == 1
    rel = json.loads(relatorio.read_text())
    assert rel["falhas"] == [outro]
    assert "**1 URL(s) a falhar**, de 5 verificados" in rel["corpo"]
    assert "| ✅ https://www.gov.pt |" in rel["corpo"]
    for _ in range(5):
        main(argv)
        assert json.loads(relatorio.read_text())["sem_acesso_do_runner"] == sorted(justica)


@pytest.mark.parametrize("url", [
    "https://justica.gov.pt", "https://irn.justica.gov.pt",
    "https://registocriminal.justica.gov.pt", "https://www.autenticacao.gov.pt",
    "https://www.portaldasfinancas.gov.pt", "https://www.gov.pt",
])
def test_sem_acesso_do_runner_sem_resposta_nunca_falha(url):
    falhas, inconclusivos, estado, sem_acesso = classificar({url: _sem_resposta(url)}, {url: 99})
    assert (falhas, inconclusivos, estado, sem_acesso) == ([], {}, {}, [url])


@pytest.mark.parametrize("url", [
    "https://justicagov.pt", "https://justica.gov.pt.exemplo.com", "https://www.sns24.gov.pt",
    "https://www.sns.gov.pt", "https://www.gov.pt.exemplo.com",
])
def test_so_os_dominios_da_lista_e_subdominios_ficam_isentos(url):
    assert not sem_acesso_do_runner(url)


def test_sem_acesso_do_runner_com_resposta_http_de_erro_conta_como_os_outros():
    """A isenção é só para «sem resposta nenhuma»: um 503 repetido falha no limiar,
    um 404 falha logo."""
    u = "https://justica.gov.pt"
    erro_503 = ResultadoUrl(u, False, 503, "falhou 4/4 tentativas — HTTP 503", 503, 503, u, 4)
    assert classificar({u: erro_503}, {u: 2})[0] == [u]
    assert classificar({u: _definitiva(u)}, {})[0] == [u]


# --- Ligação recusada pela firewall do site (issue #494) --------------------

# Início real da resposta de justica.gov.pt e seg-social.pt a um runner, 25/12/2026.
PAGINA_DE_BLOQUEIO = (
    '<html><head><meta charset="UTF-8"> <meta http-equiv="X-UA-Compatible" content="IE=edge">'
    '<link rel="icon" type="image/x-icon" href="https://cdn.diamwall.com/cdn-cgi/static/img/favicon/favicon.ico">'
    '<title>Access Denied | DiamWall</title></head><body style="margin:0px;padding:0px"></body></html>'
)


class _Resposta:
    def __init__(self, status_code, text="", url="https://justica.gov.pt/"):
        self.status_code, self.text, self.url = status_code, text, url


def _falso_requests(monkeypatch, head, get):
    import types
    pedidos = []

    def _pedir(metodo, resposta):
        def f(url, **_):
            pedidos.append(metodo)
            return resposta
        return f

    monkeypatch.setitem(sys.modules, "requests",
                        types.SimpleNamespace(head=_pedir("HEAD", head), get=_pedir("GET", get)))
    return pedidos


@pytest.mark.parametrize("url", ["https://justica.gov.pt", "https://www.seg-social.pt"])
def test_ligacao_recusada_nunca_conta_como_falha_em_qualquer_dominio(monkeypatch, url):
    pedidos = _falso_requests(monkeypatch, _Resposta(513), _Resposta(517, PAGINA_DE_BLOQUEIO))
    r = verificar_url(url, canario._fetch_real, dormir=_sem_dormir)
    assert (r.ok, r.recusada, r.definitiva, r.status_head, r.status_get) == (False, True, False, 513, 517)
    assert pedidos == ["HEAD", "GET"], "uma recusa explícita não se repete"
    assert classificar({url: r}, {url: 99}) == ([], {}, {}, [url])


def test_517_sem_a_pagina_de_bloqueio_conta_como_os_outros(monkeypatch):
    """O código sozinho não chega: só a página que diz que recusa a ligação."""
    _falso_requests(monkeypatch, _Resposta(517), _Resposta(517, "<title>Erro interno</title>"))
    u = "https://justica.gov.pt"
    r = verificar_url(u, canario._fetch_real, dormir=_sem_dormir)
    assert r.recusada is False and r.tentativas == 4
    assert classificar({u: r}, {u: 2})[0] == [u]


def test_404_com_o_titulo_da_firewall_no_corpo_continua_definitivo(monkeypatch):
    _falso_requests(monkeypatch, _Resposta(404),
                    _Resposta(404, "<title>Não encontrada</title><p>Access Denied | DiamWall</p>"))
    r = verificar_url("https://justica.gov.pt/x", canario._fetch_real, dormir=_sem_dormir)
    assert r.definitiva is True and r.recusada is False


def test_main_com_a_corrida_real_de_25_de_dezembro_fica_verde(tmp_path, monkeypatch, capsys):
    """Corrida 51803052236: justica e irn a 517 pela 3.ª vez seguida abriram a #494;
    gov.pt e Finanças não responderam. O SNS 24 (que respondeu nesse dia) faz de site
    fora da lista: sem resposta, continua a contar."""
    recusados = ["https://irn.justica.gov.pt", "https://justica.gov.pt", "https://www.seg-social.pt"]
    mudos = ["https://www.gov.pt", "https://www.portaldasfinancas.gov.pt"]
    outro = "https://www.sns24.gov.pt"
    monkeypatch.setattr(canario, "carregar_config",
                        lambda: {"p.html": [{"url": u} for u in recusados + mudos + [outro]]})
    monkeypatch.setattr(canario, "verificar_url", lambda url, fetch: _sem_resposta(url) if url not in recusados else
                        ResultadoUrl(url, False, 517, "o site recusa a ligação do runner — HTTP 517",
                                     517, 517, url, 1, recusada=True))
    estado, relatorio = tmp_path / "estado.json", tmp_path / "r.json"
    estado.write_text(json.dumps({"https://irn.justica.gov.pt": 2, "https://justica.gov.pt": 2,
                                  "https://www.seg-social.pt": 1}), encoding="utf-8")
    assert main(["--estado", str(estado), "--relatorio", str(relatorio)]) == 0
    rel = json.loads(relatorio.read_text())
    assert rel["falhas"] == [] and rel["sem_acesso_do_runner"] == sorted(recusados + mudos)
    assert json.loads(estado.read_text()) == {outro: 1}
    saida = capsys.readouterr().out
    assert saida.count("página de bloqueio da firewall (HTTP 517)") == 3, "o bloqueio fica sempre à vista no log"


def test_dominios_sem_acesso_tem_urls_na_configuracao():
    """Entrada órfã (domínio que já não é citado) faz falhar: a isenção não
    pode sobreviver ao motivo."""
    urls = [e["url"] for entradas in carregar_config().values() for e in entradas]
    for dominio in SEM_ACESSO_DO_RUNNER:
        assert any(sem_acesso_do_runner(u, {dominio: ""}) for u in urls), dominio


def test_corpo_da_issue_distingue_falha_de_inconclusivo():
    resultados = [
        {"url": "https://a.gov.pt", "ok": False, "status": None, "motivo": "timed out",
         "status_head": None, "status_get": None, "url_final": None, "tentativas": 4},
        {"url": "https://b.gov.pt", "ok": False, "status": 404, "motivo": "HTTP 404",
         "status_head": 404, "status_get": 404, "url_final": None, "tentativas": 1},
    ]
    corpo = corpo_da_issue(resultados, "2026-12-14 07:23", "u", ["https://b.gov.pt"])
    assert "| ❌ https://b.gov.pt |" in corpo
    assert "| ⚠️ https://a.gov.pt |" in corpo
    assert "**1 URL(s) a falhar**, de 2 verificados" in corpo
