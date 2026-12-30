"""Leitura do Observador do DR com falhas passageiras e tempo limitado.

Corre `observador_dr.ler_datas` por inteiro contra um DR falso: um módulo
`playwright.sync_api` de substituição com as poucas chamadas que o script usa,
e um relógio falso (`time.monotonic`/`time.sleep`) para nenhum teste esperar a
sério. Os pedidos chegam com a forma real; cada falha é programada por pedido.
"""
from __future__ import annotations

import json
import sys
import time
import types
from collections import defaultdict
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import observador_dr as o  # noqa: E402

D1, D2, D3 = "2026-12-09", "2026-12-10", "2026-12-11"
# Caso real de 2026-12-12 (data/dr_observador/estado.json).
ORA_12154 = {"exception": {"name": "DataBaseException",
                           "message": "ORA-12154: Cannot connect to database."}}


class ErroPlaywright(Exception):
    pass


class TempoEsgotado(ErroPlaywright):
    pass


# O Playwright tem o seu próprio TimeoutError, que não herda do do Python.
TempoEsgotado.__name__ = "TimeoutError"


class Resposta:
    def __init__(self, status=200, corpo=None, headers=None):
        self.status, self.headers = status, headers or {}
        self._corpo = corpo

    def json(self):
        if self._corpo is None:
            raise ValueError("não é JSON")
        return self._corpo


class DRFalso:
    """`falhas[chave]`: lista consumida pela ordem dos pedidos dessa chave —
    uma Resposta, uma excepção a lançar, ou None para responder bem.
    Chaves: "home", "abrir <data>", "serie1 <data>", "serie2 <data>",
    "detalhe <data>"."""

    def __init__(self):
        self.falhas: dict[str, list] = defaultdict(list)
        self.sempre: dict[str, object] = {}
        self.pedidos: list[str] = []
        self.paginas = 0
        self.agora = 1000.0
        self.esperas: list[float] = []
        self.custo = 0.0          # segundos que cada pedido demora

    def sleep(self, s):
        self.esperas.append(s)
        self.agora += s

    def responder(self, chave, normal):
        self.pedidos.append(chave)
        self.agora += self.custo
        r = self.falhas[chave].pop(0) if self.falhas[chave] else self.sempre.get(chave)
        if isinstance(r, Exception):
            raise r
        return normal if r is None else r

    def vezes(self, chave):
        return self.pedidos.count(chave)


def _diario(d, serie):
    return {"Title": f"DR {serie} {d}", "DataPublicacao": d, "Numero": "237",
            "DiarioRepublicaId": d.replace("-", ""),
            "DiplomaLegiList": {"List": [{"DbId": f"1{d}", "ConteudoTitle": f"Portaria de {d}",
                                          "Tipo": "Portaria", "Sumario": "x"}]}}


class Pagina:
    def __init__(self, dr: DRFalso):
        self.dr, self.request, self.first = dr, self, self
        self._ouvir = None
        dr.paginas += 1

    @contextmanager
    def expect_request(self, predicado, timeout=0):
        info = types.SimpleNamespace(value=None)
        self._ouvir = (predicado, info)
        yield info
        self._ouvir = None
        if info.value is None:
            raise TempoEsgotado(f"Timeout {timeout}ms exceeded.")

    def _emitir(self, servico, corpo):
        req = types.SimpleNamespace(url=f"https://dr/{servico}", post_data=json.dumps(corpo),
                                    headers={"x-csrftoken": "t"})
        if self._ouvir and self._ouvir[0](req):
            self._ouvir[1].value = req

    def goto(self, url, **_):
        if url == o.HOME:
            r = self.dr.responder("home", Resposta())
            if r.status == 200:
                self._emitir(o.SERV_SERIE1, {"screenData": {"variables": {}}, "clientVariables": {}})
            return r
        ident = url.rsplit("-", 1)[1]
        r = self.dr.responder(f"abrir {ident[:4]}-{ident[4:6]}-{ident[6:]}", Resposta())
        if r.status == 200:
            self._emitir(o.SERV_DETALHE, {"screenData": {"variables": {"DiarioId": ident}}})
        return r

    def get_by_text(self, *_, **__):
        return self

    def wait_for(self, **_):
        pass

    def click(self):
        self._emitir(o.SERV_SERIE2, {"screenData": {"variables": {}}, "clientVariables": {}})

    def post(self, url, headers=None, data=None, timeout=None):
        v = json.loads(data)["screenData"]["variables"]
        if o.SERV_DETALHE in url:
            i = v["DiarioId"]
            d = f"{i[:4]}-{i[4:6]}-{i[6:]}"
            return self.dr.responder(f"detalhe {d}", Resposta(corpo={"data": {
                "Count": 1, "DetalheConteudo": {"List": [
                    {"DiplomaLegisId": f"2{d}", "Titulo": f"Despacho de {d}", "TipoDiploma": "Despacho",
                     "Sumario": "x"}]}}}))
        serie = "serie1" if o.SERV_SERIE1 in url else "serie2"
        d = v["DataSelecionada"]
        return self.dr.responder(f"{serie} {d}", Resposta(corpo={"data": {
            "DiarioByDiaList": {"List": [_diario(d, serie)]}}}))


@pytest.fixture
def dr(monkeypatch):
    falso = DRFalso()

    @contextmanager
    def sync_playwright():
        contexto = types.SimpleNamespace(new_page=lambda: Pagina(falso))
        browser = types.SimpleNamespace(new_context=lambda **_: contexto, close=lambda: None)
        yield types.SimpleNamespace(chromium=types.SimpleNamespace(launch=lambda: browser))

    modulo = types.ModuleType("playwright.sync_api")
    modulo.sync_playwright = sync_playwright
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", modulo)
    monkeypatch.setattr(time, "monotonic", lambda: falso.agora)
    monkeypatch.setattr(time, "sleep", falso.sleep)
    return falso


def ok(resultados):
    return {d: r["ok"] for d, r in resultados.items()}


# ─── Novas tentativas ─────────────────────────────────────────────────────

FALHAS_PASSAGEIRAS = {
    "http-503": lambda: Resposta(503),
    "http-500": lambda: Resposta(500),
    "http-429": lambda: Resposta(429),
    "http-408": lambda: Resposta(408),
    "ora-12154": lambda: Resposta(corpo=ORA_12154),
    "timeout": lambda: TempoEsgotado("Request timed out after 60000ms"),
    "rede": lambda: ErroPlaywright("APIRequestContext.post: connect ECONNREFUSED 1.2.3.4:443"),
}


@pytest.mark.parametrize("onde", ["serie1", "serie2", "detalhe"])
@pytest.mark.parametrize("falha", FALHAS_PASSAGEIRAS)
def test_falha_passageira_num_pedido_nao_perde_a_data(dr, capsys, onde, falha):
    dr.falhas[f"{onde} {D1}"] = [FALHAS_PASSAGEIRAS[falha](), FALHAS_PASSAGEIRAS[falha]()]
    res = o.ler_datas([D1])
    assert ok(res) == {D1: True}, res
    assert len(res[D1]["actos"]) == 2 and dr.vezes(f"{onde} {D1}") == 3
    # Espera crescente, e cada repetição no log.
    assert len(dr.esperas) == 2 and 0 < dr.esperas[0] < dr.esperas[1]
    assert capsys.readouterr().out.count("repetir daqui a") == 2


@pytest.mark.parametrize("onde", ["home", f"abrir {D1}"])
@pytest.mark.parametrize("falha", [
    lambda: Resposta(503), lambda: TempoEsgotado("Timeout 60000ms exceeded."),
    lambda: ErroPlaywright("Page.goto: net::ERR_CONNECTION_RESET at https://x")], ids=["503", "timeout", "rede"])
def test_falha_passageira_a_abrir_pagina_repete(dr, onde, falha):
    dr.falhas[onde] = [falha(), falha()]
    assert ok(o.ler_datas([D1])) == {D1: True}
    assert dr.vezes(onde) == 3 and len(dr.esperas) == 2


def test_a_espera_e_aleatoria(dr):
    for _ in range(4):
        dr.falhas[f"serie1 {D1}"] = [Resposta(503)]
        o.ler_datas([D1])
    assert len(set(dr.esperas)) > 1


def test_so_as_falhas_passageiras_se_repetem(dr):
    """Três tentativas e desiste; o que não é passageiro só se pede uma vez."""
    dr.sempre[f"serie1 {D1}"] = Resposta(503)
    dr.sempre[f"serie1 {D2}"] = Resposta(corpo={"data": {}})      # fora do formato
    dr.sempre[f"serie2 {D2}"] = Resposta(503)                     # nunca chega a ser pedido
    dr.sempre[f"serie1 {D3}"] = Resposta(403)
    res = o.ler_datas([D1, D2, D3, "2026-12-14", "2026-12-15"])
    assert [dr.vezes(f"serie1 {d}") for d in (D1, D2, D3)] == [3, 1, 1]
    assert dr.vezes(f"serie2 {D2}") == 0
    assert "HTTP 503" in res[D1]["erro"] and "sem DiarioByDiaList" in res[D2]["erro"]
    assert "HTTP 403" in res[D3]["erro"]
    # Resposta que não é JSON e contagem errada também são formato.
    dr.sempre["serie1 2026-12-14"] = Resposta()
    dr.sempre["detalhe 2026-12-15"] = Resposta(corpo={"data": {"Count": 9, "DetalheConteudo": {"List": []}}})
    dr.pedidos.clear()
    res = o.ler_datas(["2026-12-14", "2026-12-15"])
    assert ok(res) == {"2026-12-14": False, "2026-12-15": False}
    assert dr.vezes("serie1 2026-12-14") == 1 and dr.vezes("detalhe 2026-12-15") == 1


def test_retry_after_e_respeitado_em_segundos_e_em_data(dr):
    quando = datetime.now(timezone.utc) + timedelta(seconds=200)
    dr.falhas[f"serie1 {D1}"] = [Resposta(429, headers={"retry-after": "90"}),
                                 Resposta(503, headers={"retry-after": format_datetime(quando, usegmt=True)})]
    assert ok(o.ler_datas([D1])) == {D1: True}
    assert dr.esperas[0] == 90 and 190 < dr.esperas[1] <= 200


def test_retry_after_da_ultima_tentativa_vale_para_a_data_seguinte(dr):
    dr.falhas[f"serie1 {D1}"] = [Resposta(503), Resposta(503), Resposta(429, headers={"retry-after": "120"})]
    assert ok(o.ler_datas([D1, D2])) == {D1: False, D2: True}
    assert dr.esperas[-1] == 120


def test_data_falhada_abre_pagina_nova_e_prepara_outra_vez(dr):
    dr.sempre[f"serie1 {D1}"] = Resposta(503)
    assert ok(o.ler_datas([D1, D2, D3])) == {D1: False, D2: True, D3: True}
    # Uma página para a 1.ª data, outra depois da falha; a 3.ª reaproveita-a.
    assert dr.paginas == 2 and dr.vezes("home") == 2
    assert dr.pedidos.index(f"serie1 {D2}") > len(dr.pedidos) - 1 - dr.pedidos[::-1].index("home")


def test_pagina_inicial_falhada_so_perde_essa_data(dr):
    dr.falhas["home"] = [Resposta(503)] * 3
    res = o.ler_datas([D1, D2])
    assert ok(res) == {D1: False, D2: True} and "página inicial do DR ilegível" in res[D1]["erro"]


# ─── Orçamento de tempo ───────────────────────────────────────────────────

def _janela(n=10):
    return [(date(2026, 12, 1) + timedelta(days=i)).isoformat() for i in range(n)]


def test_orcamento_esgotado_para_e_deixa_as_datas_falhadas(dr):
    """Servidor pendurado: cada pedido gasta 60 s e falha. Sem orçamento eram
    horas para 10 datas; o passo do pipeline tem 30 min."""
    datas = _janela()
    dr.custo = 60
    for d in datas[1:]:
        dr.sempre[f"serie1 {d}"] = TempoEsgotado("Request timed out after 60000ms")
    inicio = dr.agora
    res = o.ler_datas(datas)
    assert sorted(res) == datas and res[datas[0]]["ok"]
    assert dr.agora - inicio <= 20 * 60 + 60       # nenhum pedido começa depois dos 20 min
    assert not res[datas[-1]]["ok"] and "sem tempo" in res[datas[-1]]["erro"]
    assert dr.vezes(f"serie1 {datas[-1]}") == 0


def test_retry_after_maior_que_o_orcamento_nao_espera(dr):
    dr.falhas[f"serie1 {D1}"] = [Resposta(503, headers={"retry-after": "7200"})]
    res = o.ler_datas([D1, D2])
    assert ok(res) == {D1: False, D2: False} and dr.esperas == []
    # O motivo real não se perde atrás do "sem tempo".
    assert "sem tempo" in res[D1]["erro"] and "HTTP 503" in res[D1]["erro"]


def test_estado_e_gravado_normalmente_com_o_orcamento_esgotado(dr, tmp_path, monkeypatch):
    for nome, valor in (("DIR_OBS", tmp_path), ("ESTADO_PATH", tmp_path / "estado.json"),
                        ("SAIDA_ISSUE", tmp_path / "saida.json"), ("hoje_lisboa", lambda: date(2026, 12, 10))):
        monkeypatch.setattr(o, nome, valor)
    (tmp_path / "estado.json").write_text(json.dumps({"ultima_data_completa": "2026-11-30"}))
    dr.custo = 100
    assert o.main([]) == 0
    estado = json.loads((tmp_path / "estado.json").read_text())
    saida = json.loads((tmp_path / "saida.json").read_text())
    assert estado["estado"] == "BLOQUEADO" and estado["falhas_consecutivas"] == 1
    assert saida["datas_lidas"] and saida["datas_falhadas"]
    assert estado["ultima_data_completa"] == saida["datas_lidas"][-1]    # o que foi lido não se perde
    assert any("sem tempo" in m for m in estado["ultima_falha"]["motivos"])


def test_orcamento_cabe_no_limite_do_passo():
    """Se o passo for morto pelo GitHub, nada é gravado: o orçamento tem de
    acabar com folga para a última tentativa (abrir a página inicial: 150 s)."""
    import yaml
    assert o.ORCAMENTO_S == 20 * 60
    for nome, job in (("pipeline-diario.yml", "pipeline"), ("observador-dr.yml", "observador")):
        wf = yaml.safe_load((RAIZ / ".github" / "workflows" / nome).read_text(encoding="utf-8"))
        passo = next(p for p in wf["jobs"][job]["steps"] if p.get("id") == "observador")
        assert o.ORCAMENTO_S + 5 * 60 <= passo["timeout-minutes"] * 60, nome
