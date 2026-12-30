#!/usr/bin/env python3
"""
scripts/observador_dr.py

Observador do Diário da República: lê, todos os dias, o sumário completo
da 1.ª e da 2.ª Série (suplementos incluídos) e compara cada acto com a
lista de vigilância `data/vigilancia_dr.yaml`. Nunca escreve valores nem
páginas — só regista o que observou e prepara as correspondências para o
passo de Issues do `pipeline-diario.yml`.

Como lê (confirmado num runner real, 2026-12-09 — ver CLAUDE.md,
"OBSERVADOR DO DIÁRIO DA REPÚBLICA"): o diariodarepublica.pt é uma SPA
OutSystems. A página inicial faz pedidos POST a `screenservices` com a data
em `DataSelecionada`; o script abre a página uma vez num browser real
(Playwright), captura esses pedidos e repete-os com outras datas, na mesma
sessão (cookies e x-csrftoken do próprio browser). O sumário de cada diário
da 2.ª Série vem do pedido da página do diário, repetido com `MaxRecords`
alto — devolve o diário inteiro numa resposta e a contagem do servidor
(`Count`) tem de bater com o número de actos recebidos.

Nenhum estado de erro parece sucesso:
- um dia lido mas com resposta fora do formato, um diário da 1.ª Série sem
  actos, uma data trocada ou `Count` diferente dos actos recebidos é FALHA,
  nunca "dia sem publicações";
- um dia sem diário (fim de semana, feriado) só conta como tal quando o
  servidor respondeu no formato esperado com a lista vazia;
- falhas consecutivas ficam em `data/dr_observador/estado.json`; ao 3.º dia
  seguido o pipeline abre Issue;
- só as falhas passageiras (timeout, rede, 408/429/5xx, "exception" do
  servidor) se repetem, e cada repetição fica no log; uma resposta fora do
  formato nunca se repete.

Janela: lê desde o dia a seguir à última data lida por inteiro até hoje
(Lisboa), no máximo `JANELA_MAX_DIAS` dias. O dia de hoje nunca conta como
lido por inteiro — o diário ou um suplemento podem sair depois da corrida —,
por isso a corrida seguinte relê-o sempre, mesmo que uma falhe ou não exista
pelo meio. Um acto já reportado (`reportados`, por id do DR) nunca volta a
ser reportado.

Tempo: `ORCAMENTO_S` para a leitura toda, verificado antes de cada
tentativa. Esgotado, as datas que faltam ficam falhadas ("sem tempo") e o
estado é gravado na mesma, em vez de o limite do passo deitar tudo fora.

Uso:
    python scripts/observador_dr.py                    # corrida normal
    python scripts/observador_dr.py --datas 2025-12-30 2026-08-13 --sem-estado
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import random
import re
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

import yaml

RAIZ = Path(__file__).resolve().parent.parent
REGRAS_PATH = RAIZ / "data" / "vigilancia_dr.yaml"
DIR_OBS = RAIZ / "data" / "dr_observador"
ESTADO_PATH = DIR_OBS / "estado.json"
SAIDA_ISSUE = Path("/tmp/dr_correspondencias.json")

BASE = "https://diariodarepublica.pt"
HOME = f"{BASE}/dr/home"
SERV_SERIE1 = "WB_Serie1_List/DataActionGetDataAndApplicationSettings"
SERV_SERIE2 = "WB_Serie2_List/DataActionObterDiarioDoDiaSerie2"
SERV_DETALHE = "Conteudo_Det_Diario/DataActionGetDadosAndApplicationSettings"

JANELA_MAX_DIAS = 10
RELER_DIAS_ANTERIORES = 1
MAX_RECORDS = 5000
DIAS_GUARDAR_REPORTADOS = 45
LIMIAR_DIAS_PARA_ISSUE = 3
TENTATIVAS = 3
# Espera antes da 2.ª e da 3.ª tentativa, sorteada dentro do intervalo.
ESPERAS_S = ((5, 10), (20, 40))
# Folga para o limite de 30 min do passo no pipeline-diario.yml: a última
# tentativa pode começar mesmo no fim do orçamento e levar uns 3 min.
ORCAMENTO_S = 20 * 60
LISBOA = ZoneInfo("Europe/Lisbon")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


class FalhaLeitura(Exception):
    """A resposta do DR não permite dizer com segurança o que saiu nesse dia."""


class FalhaPassageira(FalhaLeitura):
    """Falha do servidor que pode passar sozinha — a única que se repete."""

    def __init__(self, mensagem: str, retry_after: float = 0):
        super().__init__(mensagem)
        self.retry_after = retry_after


class SemTempo(FalhaLeitura):
    """O orçamento de tempo da leitura esgotou-se."""


# ─── Novas tentativas e orçamento de tempo ──────────────────────────────────

_ERRO_REDE = re.compile(
    r"net::ERR_|ECONN|ETIMEDOUT|EAI_AGAIN|ENOTFOUND|EPIPE|ENETUNREACH|EHOSTUNREACH|"
    r"socket hang up|timed out", re.I)


def e_passageira(exc: Exception) -> bool:
    """Timeout, falha de rede, 408/429/5xx ou "exception" do servidor."""
    if isinstance(exc, FalhaLeitura):
        return isinstance(exc, FalhaPassageira)
    # O TimeoutError do Playwright não herda do TimeoutError do Python; pelo
    # nome, não é preciso importar o Playwright para classificar.
    if any(c.__name__ == "TimeoutError" for c in type(exc).__mro__):
        return True
    return isinstance(exc, ConnectionError) or bool(_ERRO_REDE.search(str(exc)))


def ler_retry_after(cabecalhos: dict) -> float:
    """Segundos pedidos em Retry-After (número ou data HTTP); 0 sem cabeçalho útil."""
    valor = next((v for k, v in cabecalhos.items() if k.lower() == "retry-after"), "").strip()
    if valor.isdigit():
        return float(valor)
    try:
        quando = parsedate_to_datetime(valor)
    except (TypeError, ValueError):
        return 0
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return max(0.0, (quando - datetime.now(timezone.utc)).total_seconds())


def falha_http(onde: str, resposta) -> FalhaLeitura:
    estado = resposta.status
    if estado in (408, 429) or estado >= 500:
        return FalhaPassageira(f"{onde}: HTTP {estado}", ler_retry_after(resposta.headers))
    return FalhaLeitura(f"{onde}: HTTP {estado}")


class Orcamento:
    """Tempo total da leitura e hora a partir da qual se pode tentar de novo.

    A espera fica guardada aqui, e não em cada operação, para um Retry-After
    valer também para a data seguinte."""

    def __init__(self, segundos: float = ORCAMENTO_S):
        self.minutos = round(segundos / 60)
        self.limite = time.monotonic() + segundos
        self.nao_antes = 0.0

    def adiar(self, segundos: float) -> None:
        self.nao_antes = max(self.nao_antes, time.monotonic() + segundos)

    def antes_de_tentar(self) -> None:
        agora = time.monotonic()
        if max(agora, self.nao_antes) >= self.limite:
            raise SemTempo(f"sem tempo (orçamento de {self.minutos} min)")
        if self.nao_antes > agora:
            time.sleep(self.nao_antes - agora)


def com_repeticao(onde: str, operacao, orcamento: Orcamento):
    """Corre `operacao` até `TENTATIVAS` vezes; só repete falhas passageiras."""
    anterior = ""
    for n in range(1, TENTATIVAS + 1):
        try:
            orcamento.antes_de_tentar()
        except SemTempo as exc:
            raise SemTempo(f"{exc}; última falha: {anterior}" if anterior else str(exc)) from None
        try:
            return operacao()
        except Exception as exc:  # noqa: BLE001
            if not e_passageira(exc):
                raise
            pedido = getattr(exc, "retry_after", 0)
            if n == TENTATIVAS:
                orcamento.adiar(pedido)
                raise
            espera = max(random.uniform(*ESPERAS_S[n - 1]), pedido)
            orcamento.adiar(espera)
            anterior = (str(exc).strip() or type(exc).__name__).splitlines()[0][:200]
            print(f"  {onde}: tentativa {n} de {TENTATIVAS} falhou ({anterior}); "
                  f"repetir daqui a {espera:.0f} s")


# ─── Normalização e correspondência ─────────────────────────────────────────

def normalizar(texto: str) -> str:
    """Minúsculas, sem acentos, sem HTML, espaços simples."""
    texto = re.sub(r"<[^>]+>", " ", texto or "")
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.replace("º", "o").replace("ª", "a")
    return re.sub(r"\s+", " ", texto).strip().lower()


def _padrao_termo(termo: str) -> re.Pattern:
    # Fronteira de palavra só à esquerda (mesma regra de gerar_noticias.py,
    # issue #192): o sufixo é flexão normal ("pensão" → "pensões" não,
    # mas "pensao" → "pensaos" não importa; "abono" → "abonos" sim).
    return re.compile(r"(?<![a-z0-9])" + re.escape(normalizar(termo)))


@dataclass
class Regra:
    id: str
    titulo: str
    tipo: str                    # "pendente" | "tema"
    termos: list[str]
    paginas: list[str]
    series: tuple[str, ...] = ("I", "II")
    tipos_acto: list[str] = field(default_factory=list)
    todos: list[str] = field(default_factory=list)
    excluir: list[str] = field(default_factory=list)
    nota: str = ""
    _p_termos: list[re.Pattern] = field(default_factory=list, repr=False)
    _p_todos: list[re.Pattern] = field(default_factory=list, repr=False)
    _p_excluir: list[re.Pattern] = field(default_factory=list, repr=False)

    def compilar(self) -> "Regra":
        self._p_termos = [_padrao_termo(t) for t in self.termos]
        self._p_todos = [_padrao_termo(t) for t in self.todos]
        self._p_excluir = [_padrao_termo(t) for t in self.excluir]
        return self

    def aplica(self, acto: dict) -> bool:
        if acto["serie"] not in self.series:
            return False
        if self.tipos_acto:
            tipo = normalizar(acto.get("tipo", ""))
            if not any(tipo.startswith(normalizar(t)) for t in self.tipos_acto):
                return False
        texto = acto["_texto"]
        if not any(p.search(texto) for p in self._p_termos):
            return False
        if not all(p.search(texto) for p in self._p_todos):
            return False
        return not any(p.search(texto) for p in self._p_excluir)


@dataclass
class Regras:
    regras: list[Regra]
    excluir_serie2_tipos: list[str]
    excluir_serie2_inicio: list[str]
    excluir_serie2_emissores: list[str] = field(default_factory=list)

    def ruido_serie2(self, acto: dict) -> bool:
        """Actos de pessoal, de contratação e das autarquias da 2.ª Série —
        nunca mudam um direito nacional, e o volume (centenas por dia)
        afogaria a Issue."""
        if acto["serie"] != "II":
            return False
        tipo = normalizar(acto.get("tipo", "")) or normalizar(acto.get("titulo", ""))
        if any(tipo.startswith(normalizar(t)) for t in self.excluir_serie2_tipos):
            return True
        emissor = normalizar(acto.get("emissor", ""))
        if any(emissor.startswith(normalizar(e)) for e in self.excluir_serie2_emissores):
            return True
        sumario = normalizar(acto.get("sumario", ""))
        return any(sumario.startswith(normalizar(s)) for s in self.excluir_serie2_inicio)


def carregar_regras(caminho: Path = REGRAS_PATH) -> Regras:
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    vistos: set[str] = set()
    regras: list[Regra] = []
    for bruto in dados.get("regras", []):
        for obrig in ("id", "titulo", "tipo", "termos", "paginas"):
            if not bruto.get(obrig):
                raise ValueError(f"regra sem '{obrig}': {bruto}")
        if bruto["tipo"] not in ("pendente", "tema"):
            raise ValueError(f"{bruto['id']}: tipo tem de ser pendente ou tema")
        if bruto["id"] in vistos:
            raise ValueError(f"id repetido: {bruto['id']}")
        vistos.add(bruto["id"])
        series = tuple(bruto.get("series", ["I", "II"]))
        if not set(series) <= {"I", "II"}:
            raise ValueError(f"{bruto['id']}: séries só podem ser I e II")
        regras.append(Regra(
            id=bruto["id"], titulo=bruto["titulo"], tipo=bruto["tipo"],
            termos=list(bruto["termos"]), paginas=list(bruto["paginas"]),
            series=series, tipos_acto=list(bruto.get("tipos_acto", [])),
            todos=list(bruto.get("todos", [])), excluir=list(bruto.get("excluir", [])),
            nota=bruto.get("nota", ""),
        ).compilar())
    ruido = dados.get("ruido_serie2", {})
    return Regras(regras, list(ruido.get("tipos", [])), list(ruido.get("sumario_comeca_por", [])),
                  list(ruido.get("emissor_comeca_por", [])))


def classificar(actos: Iterable[dict], regras: Regras) -> list[dict]:
    """Devolve só os actos com pelo menos uma regra, com os ids das regras."""
    saida = []
    for acto in actos:
        acto = dict(acto)
        acto["_texto"] = normalizar(f"{acto.get('titulo', '')} {acto.get('sumario', '')}")
        if regras.ruido_serie2(acto):
            continue
        ids = [r.id for r in regras.regras if r.aplica(acto)]
        if ids:
            acto.pop("_texto")
            acto["regras"] = ids
            saida.append(acto)
    return saida


# ─── Interpretação das respostas do DR (puras, testadas sem rede) ───────────

def _data_de(dia: dict) -> str:
    return str(dia.get("DataPublicacao", ""))[:10]


def _acto(serie: str, data_d: str, diario: str, bruto: dict, *, campo_titulo: str,
          campo_tipo: str, campo_id: str) -> dict:
    titulo = re.sub(r"\s+", " ", str(bruto.get(campo_titulo, ""))).strip()
    sumario = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(bruto.get("Sumario", "")))).strip()
    link = str(bruto.get("LinkSitemap", "")).strip()
    return {
        "id": str(bruto.get(campo_id, "")).strip(),
        "serie": serie,
        "data": data_d,
        "diario": diario,
        "tipo": str(bruto.get(campo_tipo, "")).strip(),
        "titulo": titulo,
        "sumario": sumario,
        "emissor": str(bruto.get("Emissor", "")).strip(),
        "link": (BASE + link) if link.startswith("/") else link,
    }


def interpretar_serie1(resposta: dict, data_pedida: str) -> list[dict]:
    """Resposta de WB_Serie1_List → lista de actos da 1.ª Série do dia."""
    try:
        diarios = resposta["data"]["DiarioByDiaList"]["List"]
    except (KeyError, TypeError) as exc:
        raise FalhaLeitura(f"1.ª Série {data_pedida}: resposta sem DiarioByDiaList ({exc})") from exc
    if resposta["data"].get("ErrorMessage"):
        raise FalhaLeitura(f"1.ª Série {data_pedida}: {resposta['data']['ErrorMessage']}")
    actos: list[dict] = []
    for d in diarios:
        if _data_de(d) != data_pedida:
            raise FalhaLeitura(f"1.ª Série {data_pedida}: diário de outra data ({_data_de(d)})")
        lista = (d.get("DiplomaLegiList") or {}).get("List")
        if not lista:
            raise FalhaLeitura(f"1.ª Série {data_pedida}: '{d.get('Title')}' sem actos")
        for a in lista:
            acto = _acto("I", data_pedida, d.get("Title", ""), a,
                         campo_titulo="ConteudoTitle", campo_tipo="Tipo", campo_id="DbId")
            if not acto["id"] or not acto["titulo"]:
                raise FalhaLeitura(f"1.ª Série {data_pedida}: acto sem id ou título")
            actos.append(acto)
    return actos


def interpretar_lista_serie2(resposta: dict, data_pedida: str) -> list[dict]:
    """Resposta de WB_Serie2_List → diários da 2.ª Série do dia."""
    try:
        diarios = resposta["data"]["DiarioByDiaList"]["List"]
    except (KeyError, TypeError) as exc:
        raise FalhaLeitura(f"2.ª Série {data_pedida}: resposta sem DiarioByDiaList ({exc})") from exc
    if resposta["data"].get("ErrorMessage"):
        raise FalhaLeitura(f"2.ª Série {data_pedida}: {resposta['data']['ErrorMessage']}")
    saida = []
    for d in diarios:
        if _data_de(d) != data_pedida:
            raise FalhaLeitura(f"2.ª Série {data_pedida}: diário de outra data ({_data_de(d)})")
        if not d.get("DiarioRepublicaId") or not d.get("Numero"):
            raise FalhaLeitura(f"2.ª Série {data_pedida}: diário sem id/número")
        saida.append({"id": str(d["DiarioRepublicaId"]), "numero": str(d["Numero"]),
                      "titulo": d.get("Title", "")})
    return saida


def interpretar_detalhe(resposta: dict, serie: str, data_d: str, diario: str) -> list[dict]:
    """Resposta da página do diário (MaxRecords alto) → todos os actos."""
    try:
        dados = resposta["data"]
        lista = dados["DetalheConteudo"]["List"]
        total = int(dados["Count"])
    except (KeyError, TypeError, ValueError) as exc:
        raise FalhaLeitura(f"{diario}: resposta do diário fora do formato ({exc})") from exc
    if total != len(lista):
        raise FalhaLeitura(f"{diario}: servidor diz {total} actos, vieram {len(lista)}")
    if total == 0:
        raise FalhaLeitura(f"{diario}: diário sem actos")
    actos = [_acto(serie, data_d, diario, a, campo_titulo="Titulo", campo_tipo="TipoDiploma",
                   campo_id="DiplomaLegisId") for a in lista]
    # Sem id, o acto colide com os outros sem id em `reportados` e deixa de
    # ser reportado a partir do segundo — perda silenciosa.
    if any(not a["id"] or not a["titulo"] for a in actos):
        raise FalhaLeitura(f"{diario}: acto sem id ou título")
    return actos


# ─── Janela de datas e estado ──────────────────────────────────────────────

def hoje_lisboa() -> date:
    return datetime.now(LISBOA).date()


def datas_a_ler(estado: dict, hoje: date) -> list[str]:
    ultima = estado.get("ultima_data_completa")
    inicio = hoje - timedelta(days=RELER_DIAS_ANTERIORES)
    if ultima:
        seguinte = date.fromisoformat(ultima) + timedelta(days=1)
        inicio = min(inicio, seguinte)
    inicio = max(inicio, hoje - timedelta(days=JANELA_MAX_DIAS - 1))
    n = (hoje - inicio).days
    return [(inicio + timedelta(days=i)).isoformat() for i in range(n + 1)]


def dias_nao_lidos(estado: dict, datas: list[str]) -> list[str]:
    """Dias entre a última leitura completa e o início da janela — a janela
    de `JANELA_MAX_DIAS` deixa-os para trás e nunca mais são lidos, por isso
    têm de ir para a Issue em vez de desaparecerem sem rasto."""
    ultima = estado.get("ultima_data_completa")
    if not ultima or not datas:
        return []
    d = date.fromisoformat(ultima) + timedelta(days=1)
    fim = date.fromisoformat(datas[0])
    saida = []
    while d < fim:
        saida.append(d.isoformat())
        d += timedelta(days=1)
    return saida


def carregar_estado(caminho: Path | None = None) -> dict:
    caminho = caminho or ESTADO_PATH
    if not caminho.exists():
        return {}
    return json.loads(caminho.read_text(encoding="utf-8"))


def actualizar_estado(estado: dict, resultados: dict[str, dict], novos: list[dict],
                      hoje: date, agora_iso: str, avancar: bool = True) -> dict:
    """`resultados`: data → {"ok": bool, ...}. Avança `ultima_data_completa`
    só por dias lidos sem falha e contíguos — um dia falhado fica para a
    corrida seguinte, nunca é saltado — e nunca além de ontem: hoje ainda
    pode ter publicações depois desta corrida. `avancar=False` (corrida com
    `--datas`) não lhe toca: datas soltas não provam que o resto foi lido."""
    estado = copy.deepcopy(estado)
    if avancar:
        ultima = estado.get("ultima_data_completa")
        for d in sorted(resultados):
            if not resultados[d]["ok"]:
                break
            if ultima is None or d > ultima:
                ultima = d
        if ultima:
            ontem = (hoje - timedelta(days=1)).isoformat()
            estado["ultima_data_completa"] = min(ultima, ontem)
    falhas = [d for d, r in resultados.items() if not r["ok"]]
    if falhas:
        # Conta dias, não corridas: há várias leituras por dia.
        anteriores = estado.get("falhas_consecutivas", 0)
        if not anteriores or estado.get("ultimo_dia_falha") != hoje.isoformat():
            estado["falhas_consecutivas"] = anteriores + 1
        estado["ultimo_dia_falha"] = hoje.isoformat()
        estado["ultima_falha"] = {"em": agora_iso, "datas": falhas,
                                  "motivos": [resultados[d]["erro"] for d in falhas][:5]}
    else:
        estado["falhas_consecutivas"] = 0
        estado["ultimo_ok"] = agora_iso
    rep = dict(estado.get("reportados", {}))
    for a in novos:
        rep[a["id"]] = hoje.isoformat()
    limite = (hoje - timedelta(days=DIAS_GUARDAR_REPORTADOS)).isoformat()
    estado["reportados"] = {k: v for k, v in sorted(rep.items()) if v >= limite}
    estado["estado"] = "BLOQUEADO" if falhas else "OK"
    return estado


def registo_do_dia(d: str, actos: list[dict], correspondencias: list[dict]) -> dict:
    """Registo auditável de um dia: contagens, a 1.ª Série inteira e as
    correspondências. A 2.ª Série só por contagem e hash — centenas de actos
    por dia encheriam o repositório sem ganho."""
    s1 = [a for a in actos if a["serie"] == "I"]
    s2 = [a for a in actos if a["serie"] == "II"]
    ids2 = ",".join(sorted(a["id"] for a in s2))
    return {
        "data": d,
        "serie_I": {"actos": len(s1), "diarios": sorted({a["diario"] for a in s1}),
                    "lista": [{k: a[k] for k in ("tipo", "titulo", "sumario", "link")} for a in s1]},
        "serie_II": {"actos": len(s2), "diarios": sorted({a["diario"] for a in s2}),
                     "sha256_ids": hashlib.sha256(ids2.encode()).hexdigest() if s2 else ""},
        "correspondencias": [{"titulo": c["titulo"], "serie": c["serie"], "regras": c["regras"],
                              "link": c["link"]} for c in correspondencias],
    }


def gravar_registo(registos: list[dict], dir_obs: Path | None = None) -> None:
    """Um ficheiro por mês, um registo por dia (substituído se o dia for relido)."""
    dir_obs = dir_obs or DIR_OBS
    por_mes: dict[str, list[dict]] = {}
    for r in registos:
        por_mes.setdefault(r["data"][:7], []).append(r)
    dir_obs.mkdir(parents=True, exist_ok=True)
    for mes, novos in por_mes.items():
        caminho = dir_obs / f"registo-{mes}.json"
        actuais = json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else []
        mapa = {r["data"]: r for r in actuais}
        for r in novos:
            mapa[r["data"]] = r
        caminho.write_text(json.dumps([mapa[k] for k in sorted(mapa)], ensure_ascii=False, indent=1)
                           + "\n", encoding="utf-8")


# ─── Leitura real (Playwright) ─────────────────────────────────────────────

class LeitorDR:
    """Uma sessão de browser; repete os pedidos da própria página com outras datas."""

    def __init__(self, page, orcamento: Orcamento | None = None):
        self.page = page
        self.orcamento = orcamento or Orcamento()
        self.modelos: dict[str, tuple[str, dict, dict]] = {}

    @staticmethod
    def _cabecalhos(req) -> dict:
        return {k: v for k, v in req.headers.items()
                if k.lower() in ("x-csrftoken", "content-type", "outsystems-locale", "accept")}

    def _capturar(self, nome: str, alvo: str, accao) -> None:
        with self.page.expect_request(lambda r: alvo in r.url, timeout=60_000) as info:
            accao()
        req = info.value
        self.modelos[nome] = (req.url, json.loads(req.post_data), self._cabecalhos(req))

    def _abrir(self, url: str) -> None:
        r = self.page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        # Só as falhas passageiras: com outro código a página ainda pode
        # fazer o pedido que interessa, e é esse que conta.
        if r is not None and r.status != 200:
            falha = falha_http("página", r)
            if e_passageira(falha):
                raise falha

    def preparar(self) -> None:
        com_repeticao("página inicial", self._preparar, self.orcamento)

    def _preparar(self) -> None:
        self._capturar("serie1", SERV_SERIE1, lambda: self._abrir(HOME))
        # Espera pelo separador em vez de `networkidle`, que numa SPA com
        # pedidos periódicos pode nunca chegar e bloquear todas as datas.
        separador = self.page.get_by_text("2.ª Série", exact=True).first
        separador.wait_for(state="visible", timeout=30_000)
        self._capturar("serie2", SERV_SERIE2, separador.click)

    def _post(self, nome: str, ajustar, onde: str) -> dict:
        url, base, cab = self.modelos[nome]
        corpo = copy.deepcopy(base)
        ajustar(corpo)

        def pedir() -> dict:
            r = self.page.request.post(url, headers=cab, data=json.dumps(corpo), timeout=60_000)
            if r.status != 200:
                raise falha_http(nome, r)
            try:
                dados = r.json()
            except Exception as exc:  # noqa: BLE001
                raise FalhaLeitura(f"{nome}: resposta não é JSON ({exc})") from exc
            if dados.get("exception"):
                raise FalhaPassageira(f"{nome}: excepção do servidor {str(dados['exception'])[:200]}")
            return dados
        return com_repeticao(onde, pedir, self.orcamento)

    def _com_data(self, d: str):
        def ajustar(corpo):
            corpo["screenData"]["variables"]["DataSelecionada"] = d
            corpo["clientVariables"]["Data"] = d
        return ajustar

    def ler_dia(self, d: str) -> list[dict]:
        actos = interpretar_serie1(self._post("serie1", self._com_data(d), f"1.ª Série {d}"), d)
        lista = self._post("serie2", self._com_data(d), f"2.ª Série {d}")
        for diario in interpretar_lista_serie2(lista, d):
            actos.extend(self._ler_diario_serie2(diario, d))
        return actos

    def _ler_diario_serie2(self, diario: dict, d: str) -> list[dict]:
        ano = d[:4]
        url = f"{BASE}/dr/detalhe/diario-republica/{diario['numero']}-{ano}-{diario['id']}"
        onde = f"diário {diario['numero']}/{ano}, 2.ª Série"
        com_repeticao(f"{onde} (abrir)",
                      lambda: self._capturar("detalhe", SERV_DETALHE, lambda: self._abrir(url)),
                      self.orcamento)

        def ajustar(corpo):
            v = corpo["screenData"]["variables"]
            if str(v.get("DiarioId")) != diario["id"]:
                raise FalhaLeitura(f"{diario['titulo']}: a página abriu outro diário")
            v["MaxRecords"] = MAX_RECORDS
            v["StartIndex"] = 0
        return interpretar_detalhe(self._post("detalhe", ajustar, onde), "II", d, diario["titulo"])


def ler_datas(datas: list[str]) -> dict[str, dict]:
    """data → {"ok": True, "actos": [...]} ou {"ok": False, "erro": "..."}."""
    from playwright.sync_api import sync_playwright

    resultados: dict[str, dict] = {}
    orcamento = Orcamento()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            ctx = browser.new_context(user_agent=UA, locale="pt-PT", timezone_id="Europe/Lisbon",
                                      viewport={"width": 1280, "height": 900})
            leitor = None
            for d in datas:
                try:
                    orcamento.antes_de_tentar()
                    if leitor is None:
                        # Primeira data, ou a anterior falhou: página nova e
                        # sessão nova — a antiga pode ter ficado estragada.
                        novo = LeitorDR(ctx.new_page(), orcamento)
                        try:
                            novo.preparar()
                        except Exception as exc:
                            raise FalhaLeitura(f"página inicial do DR ilegível: {exc}") from exc
                        leitor = novo
                    resultados[d] = {"ok": True, "actos": leitor.ler_dia(d)}
                except Exception as exc:  # noqa: BLE001
                    resultados[d] = {"ok": False, "erro": f"{d}: {exc}"[:400]}
                    leitor = None
        finally:
            browser.close()
    return resultados


# ─── Orquestração ──────────────────────────────────────────────────────────

def processar(resultados: dict[str, dict], regras: Regras, estado: dict, hoje: date,
              agora_iso: str, avancar: bool = True) -> tuple[dict, list[dict], list[dict]]:
    """Puro: devolve (estado novo, registos por dia, correspondências novas)."""
    reportados = set(estado.get("reportados", {}))
    registos, novas = [], []
    for d in sorted(resultados):
        r = resultados[d]
        if not r["ok"]:
            continue
        corr = classificar(r["actos"], regras)
        registos.append(registo_do_dia(d, r["actos"], corr))
        for c in corr:
            if c["id"] not in reportados:
                novas.append(c)
                reportados.add(c["id"])
    return actualizar_estado(estado, resultados, novas, hoje, agora_iso, avancar), registos, novas


def saida_para_issue(novas: list[dict], regras: Regras, estado: dict,
                     resultados: dict[str, dict], nao_lidos: list[str] | None = None) -> dict:
    por_id = {r.id: r for r in regras.regras}
    return {
        "correspondencias": [
            {**c, "regras_detalhe": [{"id": i, "titulo": por_id[i].titulo, "tipo": por_id[i].tipo,
                                      "paginas": por_id[i].paginas, "nota": por_id[i].nota}
                                     for i in c["regras"]]}
            for c in novas],
        "estado": estado.get("estado"),
        "falhas_consecutivas": estado.get("falhas_consecutivas", 0),
        "ultima_falha": estado.get("ultima_falha"),
        "limiar_issue": LIMIAR_DIAS_PARA_ISSUE,
        "datas_lidas": sorted(d for d, r in resultados.items() if r["ok"]),
        "datas_falhadas": sorted(d for d, r in resultados.items() if not r["ok"]),
        "dias_nao_lidos": list(nao_lidos or []),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--datas", nargs="+", help="lê só estas datas (AAAA-MM-DD)")
    ap.add_argument("--sem-estado", action="store_true",
                    help="não lê nem grava estado/registo (diagnóstico)")
    args = ap.parse_args(argv)

    regras = carregar_regras()
    estado = {} if args.sem_estado else carregar_estado()
    hoje = hoje_lisboa()
    datas = args.datas or datas_a_ler(estado, hoje)
    nao_lidos = [] if args.datas else dias_nao_lidos(estado, datas)
    print(f"Observador do DR: a ler {', '.join(datas)}")
    if nao_lidos:
        print(f"  AVISO: {len(nao_lidos)} dia(s) fora da janela de {JANELA_MAX_DIAS} dias, "
              f"nunca lidos: {nao_lidos[0]} a {nao_lidos[-1]}")

    resultados = ler_datas(datas)
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    novo_estado, registos, novas = processar(resultados, regras, estado, hoje, agora,
                                            avancar=not args.datas)

    for d in sorted(resultados):
        r = resultados[d]
        if r["ok"]:
            s1 = sum(a["serie"] == "I" for a in r["actos"])
            print(f"  {d}: 1.ª Série {s1} actos, 2.ª Série {len(r['actos']) - s1} actos")
        else:
            print(f"  {d}: FALHA — {r['erro']}")
    print(f"Correspondências novas: {len(novas)}")
    for c in novas:
        print(f"  [{c['serie']}] {c['titulo']} → {', '.join(c['regras'])}")
        print(f"      {c['sumario'][:200]}")

    if not args.sem_estado:
        gravar_registo(registos)
        DIR_OBS.mkdir(parents=True, exist_ok=True)
        # O estado é o último a ser gravado: se algo falhar antes, os actos não
        # ficam em `reportados` sem terem chegado ao passo das Issues.
        SAIDA_ISSUE.write_text(json.dumps(saida_para_issue(novas, regras, novo_estado, resultados, nao_lidos),
                                          ensure_ascii=False, indent=1), encoding="utf-8")
        ESTADO_PATH.write_text(json.dumps(novo_estado, ensure_ascii=False, indent=1) + "\n",
                               encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
