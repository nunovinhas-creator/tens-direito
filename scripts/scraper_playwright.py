#!/usr/bin/env python3
"""
Scraper para fontes oficiais portuguesas.
- Fontes Playwright (Chromium headless): portais .pt com browser real
- Fontes DRE: RSS público da Série I (https://dre.pt/rss/dr1s.rss)

Guarda resultados em data/scraped/[slug]_[YYYY-MM-DD].json
e data/scraped/[slug]_latest.json.

Modo de uso:
  python scripts/scraper_playwright.py
"""

import hashlib
import json
import logging
import random
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).parent))
from classificador_resposta import (  # noqa: E402
    STATUS_DESAPARECIDO, Classificacao, Estado, FonteConfig, classificar_resposta, texto_util,
)
from corrida_pipeline import (  # noqa: E402
    RegistosIlegiveis, dia_do_registo, escrever_json_atomico, hoje_corrida, ler_registos,
)
from wayback_fallback import decidir_estado_apos_bloqueio  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
SCRAPED_DIR = BASE_DIR / "data" / "scraped"
LOG_DIR = Path(__file__).resolve().parent / "logs"

SCRAPED_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

BLOQUEIOS_PATH = BASE_DIR / "data" / "bloqueios.json"


def _mudou_path() -> Path:
    """Registo das fontes MUDOU — ao lado de bloqueios.json, nunca dentro
    dele: são estados diferentes, com contagem e Issue próprias."""
    return BLOQUEIOS_PATH.with_name("fontes_mudou.json")


def _hoje() -> str:
    """Dia da corrida (PIPELINE_HOJE no pipeline; a data actual fora dele)."""
    return hoje_corrida(datetime.now(timezone.utc))


# FonteConfig por slug — calibrado com dados reais (2026-06-30)
# seg_social reais esperados >>500 chars; login page = 23 chars (título apenas)
# dge/mega reais: 1731–2534 chars; iefp real: 4280 chars
_FONTE_CONFIGS: dict[str, FonteConfig] = {
    # As URLs planas (antigas e novas) redireccionam sempre para o portal
    # de autenticação /ptss/pssd/home — confirmado num runner real, com e
    # sem Playwright. "app.seg-social.pt" continua para compatibilidade
    # com dados antigos; "seg-social.pt/ptss/pssd/home" apanha o gateway
    # sem apanhar os deep-links /ptss/pssd/menu/... usados abaixo (ver
    # CLAUDE.md "SEG-SOCIAL — ESTRATÉGIA DE FETCH").
    "seg_social_abono": FonteConfig(
        nome="Segurança Social — Abono de Família",
        min_chars_uteis=500,
        dominios_login=("app.seg-social.pt", "seg-social.pt/ptss/pssd/home"),
        ancora_conteudo=("abono de família",),
        metodo="playwright",
    ),
    "seg_social_rsi": FonteConfig(
        nome="Segurança Social — RSI",
        min_chars_uteis=500,
        dominios_login=("app.seg-social.pt", "seg-social.pt/ptss/pssd/home"),
        ancora_conteudo=("rendimento social de inserção",),
        metodo="playwright",
    ),
    "iefp_desemprego": FonteConfig(
        nome="IEFP — Subsídio de Desemprego",
        min_chars_uteis=500,
        ancora_conteudo=("subsídio de desemprego",),
        metodo="http",
    ),
    # IGeFE, I.P. é a entidade que emite de facto os vouchers MEGA aos
    # encarregados de educação — única fonte MEGA desde a issue #367
    # (dge.mec.pt deixou de responder; dge_ase/dge_manuais/mega_datas
    # retirados). Calibrado com dados reais
    # de um runner (2026-07-06): conteúdo útil real (título + parágrafo
    # ".ig-publicsite-paragraph") ~1000 chars — 300 dá margem sem deixar
    # passar um "conteúdo suspeito" como OK. "voucher" só aparece no
    # parágrafo de conteúdo real, nunca na navegação/menu/rodapé.
    "igefe_mega": FonteConfig(
        nome="IGeFE — Vouchers MEGA",
        min_chars_uteis=300,
        ancora_conteudo=("voucher",),
        metodo="http",
    ),
    # Pesquisa de frase exacta no diariodarepublica.pt via interacção real
    # com a caixa de pesquisa (ver "pesquisa_interactiva" em
    # FONTES_PLAYWRIGHT). A âncora é o eco do termo COM aspas na página de
    # resultados ('Resultados de: "prestação social única"') — só aparece
    # quando o filtro foi de facto aplicado; a navegação directa por URL
    # devolve o índice inteiro da legislação (2,2M resultados) SEM esse
    # eco, por isso nunca fica OK por engano. min_chars calibrado com
    # dados reais de um runner (2026-07-07): página filtrada (2 resultados)
    # ~2400 chars de texto útil; página de erro do DRE ~800.
    #
    # `dre_psu_regulamentacao` (mais abaixo) pesquisa desde 2026-09-01
    # este MESMO termo, deliberadamente — ver o comentário completo
    # junto a essa entrada para o motivo (Issue #148) e a garantia de
    # que não é redundância: os dois filtram tipos de acto opostos.
    "dre_psu": FonteConfig(
        nome="DRE — Pesquisa PSU decreto-lei",
        min_chars_uteis=1500,
        ancora_conteudo=('"prestação social única"',),
    ),
    # Watchlist do cluster Habitação (Sessão 3, 2026-07-20) — mesmo
    # mecanismo de pesquisa de frase exacta do dre_psu, nunca calibrado
    # contra um runner real nesta sessão (WebFetch/curl bloqueados para
    # domínios externos, mesma limitação documentada em várias sessões
    # anteriores) — a 1.ª corrida real do pipeline é que confirma os
    # min_chars_uteis; um valor de 1500 (igual ao dre_psu, mesmo tipo de
    # pesquisa de frase exacta no mesmo site) é o ponto de partida honesto,
    # não um número calibrado. Cobre os gatilhos 1+2 da watchlist (revogação
    # do PAER e a eventual reforma "produto único" que o funda com outros
    # apoios — qualquer diploma que reforme ou revogue o PAER tem de
    # referir o seu nome oficial na ementa para ser juridicamente válido).
    "dre_habitacao_paer": FonteConfig(
        nome="DRE — Pesquisa Apoio Extraordinário à Renda / reforma do arrendamento",
        min_chars_uteis=1500,
        ancora_conteudo=('"apoio extraordinário à renda"',),
    ),
    # Gatilho 3 da watchlist — prorrogação ou alteração da Garantia
    # Pública (DL 44/2024), crítico perto do prazo de 31/12/2026 já
    # registado em dados/parametros/habitacao.yaml.
    #
    # CORRIGIDO 2026-09-01 (Issue #147): a pesquisa original — a citação
    # exacta do diploma, `'"Decreto-Lei n.º 44/2024"'` — nunca devolveu
    # UM ÚNICO resultado em 44 dias consecutivos (2026-07-20 a
    # 2026-08-31, confirmado por `data/scraped/dre_habitacao_garantia_*.json`
    # real — 44/44 dias com `itens_lista: []`), incluindo dias em que a
    # fonte já era classificada `Estado.OK` (a âncora com aspas era
    # ecoada — a pesquisa corria — só nunca encontrava nada). A hipótese
    # original ("mais robusto do que o nome popular, porque qualquer
    # diploma que o altere tem de o citar na ementa") estava errada: a
    # pesquisa de frase exacta do DRE não parece corresponder a citações
    # de outro diploma por número — só ao mesmo tipo de frase temática
    # que já funciona nos outros 4 sentinelas (`dre_psu`,
    # `dre_habitacao_paer`, `dre_ias`, e agora `dre_psu_regulamentacao`,
    # ver esse comentário mais abaixo para a prova directa). Trocado
    # (2026-09-01, ainda na Issue #147) para "Garantia Pública no
    # crédito habitação" — mas essa correcção nunca foi confirmada
    # contra o motor real (rede bloqueada nessa sessão) e continuou
    # cega mais 4 dias seguidos (Issue #151, 2026-08-29 a 2026-09-01,
    # também `itens_lista: []` sempre).
    #
    # CORRIGIDO DE VEZ 2026-09-02 (Issue #151), desta vez calibrado
    # contra o motor real (4 corridas num runner via `workflow_dispatch`
    # temporário, apagado no fim): "Garantia Pública no crédito
    # habitação" confirmado a devolver 0 itens (2 tentativas, contexto/
    # cookies limpos); "garantia pública" sozinho devolve 29 itens mas
    # NENHUM relacionado com o DL 44/2024 (são Resoluções da AR/CM sobre
    # garantias públicas de outros temas — termo genérico demais);
    # "garantia do Estado", "crédito à habitação de jovens" e a citação
    # do H1 ("Decreto-Lei n.º 44/2024, de 10 de julho") devolvem todos 0.
    # Em vez de continuar a adivinhar, foi lido o texto completo da
    # própria página de detalhe do DL 44/2024 em dre.pt (URL de
    # `dados/parametros/habitacao.yaml`) — a ementa e o corpo do diploma
    # usam sempre, repetidamente, a expressão exacta **"garantia pessoal
    # do Estado"** (nunca "garantia pública"): "Estabelece as condições
    # em que o Estado pode prestar garantia pessoal a instituições de
    # crédito...", "A garantia pessoal do Estado, referida no artigo
    # anterior, pode ser concedida...", "A garantia pessoal do Estado
    # não ultrapasse 15% do valor da transação...". Testado contra o
    # motor real: `'"garantia pessoal do Estado"'` devolve 24 itens à
    # 1.ª tentativa, incluindo a **Portaria n.º 236-A/2024/1** — a que
    # regulamenta exactamente este DL 44/2024 (confirmada em
    # `dados/parametros/habitacao.yaml`) — prova directa de que a frase
    # está correcta e apanha texto legal genuinamente relacionado com
    # este regime, não só um genérico. O DL 44/2024 original não
    # aparece nos 24 itens (é de 2024, mesma razão por que a Portaria
    # 236-A/2024/1 será suprimida pelo corte de recência abaixo — ambos
    # anteriores a "2026-07-20" — o sentinela existe para apanhar uma
    # ALTERAÇÃO futura, não para redescobrir o diploma já conhecido).
    "dre_habitacao_garantia": FonteConfig(
        nome="DRE — Pesquisa alteração/prorrogação da Garantia Pública (DL 44/2024)",
        min_chars_uteis=1500,
        ancora_conteudo=('"garantia pessoal do Estado"',),
    ),
    # Sentinela de SINAL para a Portaria anual que fixa o IAS (Indexante
    # dos Apoios Sociais) — 2026-07-28. Mesmo mecanismo de pesquisa de
    # frase exacta do dre_psu/dre_habitacao_* (pesquisa_interactiva,
    # frase entre aspas — o DRE guarda o termo de pesquisa num cookie de
    # sessão, nenhum parâmetro de URL filtra em navegação directa). O
    # termo é a frase que a própria Portaria usa para se identificar
    # ("fixa o valor do indexante dos apoios sociais para..."). Nunca
    # extrai nem escreve nenhum valor de IAS — é só sinal para revisão
    # MANUAL, nunca um provider de valor (ver source_adapter.py, peça
    # morta, e a decisão de não a usar). Nunca calibrado contra um
    # runner real nesta sessão (WebFetch/curl bloqueados para domínios
    # externos) — a 1.ª corrida real do pipeline confirma o
    # min_chars_uteis; 1500 (igual ao dre_psu/dre_habitacao_*, mesmo
    # tipo de pesquisa de frase exacta no mesmo site) é o ponto de
    # partida honesto, não um número calibrado.
    "dre_ias": FonteConfig(
        nome="DRE — Pesquisa Portaria do IAS",
        min_chars_uteis=1500,
        ancora_conteudo=('"indexante dos apoios sociais"',),
    ),
    # Sentinela irmão do dre_psu, criado a 2026-08-16 (Fase 2, Commit
    # 5/5 — fecho do sentinela dre_psu original): vigia as Portarias de
    # regulamentação do Decreto-Lei n.º 166/2026 (a PSU) que o próprio
    # diploma deixa por publicar — confirmado directamente pelo Nuno na
    # leitura do texto real (dre.pt continua bloqueado nesta sessão):
    # artigo 17.º (fórmula de apoios à habitação com carácter de
    # regularidade, dependente de uma estatística do INE actualizada por
    # portaria — já documentado como "único ponto ainda sem valor
    # concreto" em psu-quando-entra-em-vigor.html/simulador-psu.html) e
    # artigos 32.º/59.º (procedimentos e meios de prova da candidatura).
    # Mesmo mecanismo de pesquisa de frase exacta do dre_psu/dre_ias,
    # filtrando só resultados do tipo Portaria (nunca Decreto-Lei — esse
    # já existe, é trabalho do dre_psu).
    #
    # CORRIGIDO 2026-09-01 (Issue #148): o termo original — a citação
    # exacta do diploma, `'"Decreto-Lei n.º 166/2026"'` — nunca devolveu
    # UM ÚNICO resultado em 16 dias consecutivos (2026-08-16 a
    # 2026-08-31, `itens_lista: []` em todos os `data/scraped/
    # dre_psu_regulamentacao_*.json` reais), incluindo o próprio dia em
    # que a Portaria n.º 394/2026/1 (que regulamenta exactamente este
    # decreto-lei, publicada 27/08/2026 — ver CLAUDE.md "IMPACTO DA PSU")
    # saiu e todos os dias seguintes. Prova directa de que a expressão,
    # não a fonte, estava errada: `dre_psu` — que pesquisa
    # `'"prestação social única"'`, mesmo dia, mesmo motor — TEM essa
    # Portaria no seu `itens_lista` de 2026-09-01
    # ("Portaria n.º 394/2026/1 - Diário da República n.º 166/2026,
    # Série I de 2026-08-27"). Corrigido trocando o termo para o mesmo
    # de `dre_psu` — a pesquisa de frase exacta do DRE parece corresponder
    # por tema/classificação do acto, não por citação literal de outro
    # diploma pelo número. **Isto faz este sentinela pesquisar
    # literalmente o mesmo termo que `dre_psu` — deliberado, nunca
    # redundante**: os FILTROS são opostos e mutuamente exclusivos
    # (`detectar_decreto_lei_psu` só conta Decreto-Lei; `detectar_portaria`
    # abaixo só conta Portaria) — cada sentinela vê os mesmos resultados
    # brutos e reage só ao tipo de acto que lhe compete. Nunca apagar um
    # dos dois por parecer duplicado — ver o mesmo aviso em
    # `FONTES_PLAYWRIGHT` junto às duas entradas, e em CLAUDE.md
    # "IMPACTO DA PSU".
    "dre_psu_regulamentacao": FonteConfig(
        nome="DRE — Pesquisa Portaria(s) de regulamentação da PSU",
        min_chars_uteis=1500,
        ancora_conteudo=('"prestação social única"',),
    ),
    # Sentinela irmão do dre_habitacao_garantia (2026-09-15, levantamento
    # da caducidade da Garantia Pública, ponto 5) — mesmo padrão do par
    # dre_psu/dre_psu_regulamentacao: MESMO termo de pesquisa, filtros
    # opostos. Motivo de existir: fontes.html já documenta que o
    # protocolo do Estado (Portaria n.º 236-A/2024/1) se mantém vigente
    # "até 31 de dezembro de 2026, ou outra data que posteriormente
    # corresponder ao termo de uma eventual prorrogação" — ou seja, o
    # mecanismo legal mais plausível para prorrogar este prazo é uma
    # PORTARIA que altera o protocolo, não necessariamente um novo
    # Decreto-Lei que altere o DL 44/2024. `dre_habitacao_garantia` só
    # tem `detectar_decreto_lei` — nunca dispararia para essa via.
    #
    # Termo herdado sem alteração do `dre_habitacao_garantia` já
    # calibrado (Issue #151): `'"garantia pessoal do Estado"'` —
    # confirmado contra dados reais (`data/scraped/
    # dre_habitacao_garantia_2026-09-03.json`) a devolver 24 itens,
    # incluindo as duas Portarias já conhecidas do regime (n.º
    # 236-A/2024/1, sem data completa; n.º 187/2025/1, de 2025-04-15) —
    # ambas de anos anteriores ao corte de recência abaixo, por isso
    # nunca disparam por si só (ver `FONTES_PLAYWRIGHT`, "desde").
    "dre_habitacao_garantia_portaria": FonteConfig(
        nome="DRE — Pesquisa Portaria de alteração/prorrogação da Garantia Pública (DL 44/2024)",
        min_chars_uteis=1500,
        ancora_conteudo=('"garantia pessoal do Estado"',),
    ),
}

# Slugs que vigiam a mesma transição real (datas de emissão dos vales MEGA
# para o novo ano lectivo) e por isso partilham a mesma lógica rica de
# detecção (_detectar_datas_mega) e a mesma chave de aviso — para que o
# pipeline dispare a MESMA Issue independentemente de qual fonte a detectar
# primeiro (ver CLAUDE.md "PÁGINAS COM DATAS SAZONAIS").
MEGA_SLUGS_DATAS_RICAS = ("igefe_mega",)


def _fonte_config(slug: str) -> FonteConfig:
    return _FONTE_CONFIGS.get(slug, FonteConfig(nome=slug))


# Perfil de browser por fonte — omissão = comportamento de produção
# inalterado (stealth + headers custom + viewport fixo, como sempre foi).
# Só fontes com uma entrada em _PERFIL_POR_SLUG abrem um browser context
# à parte, com um perfil diferente — usado para isolar qual componente
# do contexto Playwright está a despoletar um redirect/bloqueio numa
# fonte específica (ver CLAUDE.md "SEG-SOCIAL — ESTRATÉGIA DE FETCH").
@dataclass(frozen=True)
class PerfilBrowser:
    stealth: bool = True
    headers_custom: bool = True
    viewport_fixo: bool = True


# seg_social_abono/rsi: diagnóstico num runner real (2026-07-03, 4 perfis
# x 2 deep-links) isolou extra_http_headers como o único componente que
# faz o deep-link cair — não num simples redirect de login, mas num erro
# 500 real do backend (/ptss/fraw/errors/500?dswid=...). stealth e
# viewport fixo passaram isoladamente sem problema, tal como "nu" — só
# headers_custom=True falhou nos 2 alvos. Ver CLAUDE.md "SEG-SOCIAL —
# ESTRATÉGIA DE FETCH".
_PERFIL_POR_SLUG: dict[str, PerfilBrowser] = {
    "seg_social_abono": PerfilBrowser(headers_custom=False),
    "seg_social_rsi": PerfilBrowser(headers_custom=False),
    # dre_psu: perfil idêntico ao do diagnóstico real que provou a pesquisa
    # interactiva a funcionar (2026-07-07, runner com contexto UA/locale/
    # timezone/viewport, SEM stealth e SEM extra_http_headers) — mesma
    # lição do seg-social: nunca acrescentar componentes de contexto não
    # provados contra o backend real (extra_http_headers chegou a provocar
    # um erro 500 genuíno no portal da Segurança Social).
    "dre_psu": PerfilBrowser(stealth=False, headers_custom=False),
    # Mesmo perfil do dre_psu — mesmo site (diariodarepublica.pt), mesma
    # precaução contra o erro 500 real já confirmado com extra_http_headers
    # noutro domínio da Segurança Social (ver "SEG-SOCIAL — ESTRATÉGIA DE
    # FETCH" no CLAUDE.md) — nunca acrescentar um componente de contexto
    # não provado contra um backend que já se sabe sensível a headers.
    "dre_habitacao_paer": PerfilBrowser(stealth=False, headers_custom=False),
    "dre_habitacao_garantia": PerfilBrowser(stealth=False, headers_custom=False),
    # dre_ias: mesmo site (diariodarepublica.pt), mesmo mecanismo de
    # pesquisa interactiva — herda a calibração provada do dre_psu sem
    # qualquer alteração (extra_http_headers já provocou um erro 500
    # real no backend da Segurança Social noutro domínio; nunca
    # acrescentar esse componente a uma fonte nova sem prova própria).
    "dre_ias": PerfilBrowser(stealth=False, headers_custom=False),
    # dre_psu_regulamentacao: mesmo site, mesma precaução — sem prova
    # própria de que extra_http_headers/stealth funcionam contra este
    # backend, herda a calibração já provada para dre_psu/dre_ias.
    "dre_psu_regulamentacao": PerfilBrowser(stealth=False, headers_custom=False),
    # dre_habitacao_garantia_portaria: mesmo site, mesmo termo de
    # pesquisa do dre_habitacao_garantia já calibrado — herda o mesmo
    # perfil, sem prova própria em separado (seria a mesma prova).
    "dre_habitacao_garantia_portaria": PerfilBrowser(stealth=False, headers_custom=False),
}


def _perfil_fonte(slug: str) -> PerfilBrowser:
    return _PERFIL_POR_SLUG.get(slug, PerfilBrowser())


def _fechar_pagina(page) -> None:
    """Fecha a página sem ficar pendurado numa navegação que ficou a meio.

    Caso real (2026-11-02, Playwright 1.64): depois de três `goto` falhados
    contra o dge.mec.pt (timeout + ERR_CONNECTION_RESET), o passo do scrape
    ficou parado sem limite entre o fim de uma fonte e o início do grupo
    seguinte — ou seja, no fecho da página/contexto. Num teste local o
    `page.close()` pendurou de forma intermitente nas mesmas condições.
    Navegar primeiro para about:blank termina qualquer navegação pendente;
    se até isso falhar, o `close()` segue na mesma.
    """
    try:
        page.goto("about:blank", timeout=10_000)
    except Exception as exc:
        log.warning("about:blank antes de fechar a página falhou: %s", exc)
    page.close()


def _fechar_sem_falhar(page) -> None:
    """Um fecho que falha nunca gasta a tentativa nem interrompe os grupos seguintes."""
    try:
        if not page.is_closed():
            _fechar_pagina(page)
    except Exception as exc:
        log.warning("Fecho da página falhou: %s", exc)


def _criar_context(browser, perfil: PerfilBrowser):
    kwargs = dict(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        locale="pt-PT",
        timezone_id="Europe/Lisbon",
    )
    if perfil.headers_custom:
        kwargs["extra_http_headers"] = {
            "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
    if perfil.viewport_fixo:
        kwargs["viewport"] = {"width": 1280, "height": 900}

    context = browser.new_context(**kwargs)
    if perfil.stealth:
        from playwright_stealth import Stealth
        Stealth().apply_stealth_sync(context)
    return context

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "scraper_playwright.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# ── Fontes Playwright ──────────────────────────────────────────────────────────
FONTES_PLAYWRIGHT = [
    {
        # URL plana redirecciona sempre para o gateway de autenticação
        # (confirmado num runner real, com e sem Playwright) — usa-se o
        # deep-link do portal novo, que serve o conteúdo real sem sessão
        # desde que se espere pela âncora renderizada (ver _obter_html).
        "slug": "seg_social_abono",
        "url": "https://www.seg-social.pt/ptss/pssd/menu/familia/desenvolvimento-criancas-jovens/abono-familia-criancas-jovens",
        "titulo_js": True,
        "seletores": {
            "titulo": "h1",
            "paragrafos": "p",
            "listas": "ul li, ol li",
            "tabelas": "table",
        },
    },
    {
        "slug": "seg_social_rsi",
        "url": "https://www.seg-social.pt/ptss/pssd/menu/acao-social/apoios-respostas-sociais/rendimento-social-insercao",
        "titulo_js": True,
        "seletores": {
            "titulo": "h1",
            "paragrafos": "p",
            "listas": "ul li, ol li",
        },
    },
    # IEFP só recebe o pedido; decisão e pagamento são da Seg. Social.
    # URL correcto: /subsidio-desemprego (sem /en/ e sem hífen duplo).
    # metodo="http" (ver _FONTE_CONFIGS) — página real acessível via
    # pedido simples, confirmado num runner real; sem url_fallback porque
    # scrape_http() não tem lógica de fallback própria.
    {
        "slug": "iefp_desemprego",
        "url": "https://www.iefp.pt/subsidio-desemprego",
        "nota": "IEFP recebe pedido; decisão e pagamento são da Segurança Social",
        # Só o artigo (`.journal-content-article`), nunca a página inteira:
        # com "ul li" os 30 itens de lista eram todos do menu e do rodapé
        # do site do IEFP (Issue #371 — uma mudança no menu deu "mudança
        # detectada") e os passos reais do guia nunca entravam, por causa
        # do limite de 30. Se o IEFP mudar o nome do contentor, fica só o
        # título (22 caracteres) e o scraper marca "conteúdo suspeito" —
        # nunca um OK silencioso.
        "seletores": {
            "titulo": "h1",
            "paragrafos": ".journal-content-article p",
            "listas": ".journal-content-article li",
        },
    },
    {
        # metodo="http" (ver _FONTE_CONFIGS) — página real acessível via
        # pedido simples, confirmado num runner real (2026-07-06). O
        # conteúdo real (secção "Emissão de Vouchers", hoje ainda para o
        # ano letivo 2025/2026) vive num <div class="ig-publicsite-paragraph">,
        # nunca dentro de <p> — confirmado por inspecção directa da
        # estrutura HTML, não assumido a partir de um selector genérico.
        "slug": "igefe_mega",
        "url": "https://www.igefe.mec.pt/Page/Index/199",
        "nota": (
            "IGeFE, I.P. — entidade que emite os vouchers MEGA aos encarregados "
            "de educação (ver CLAUDE.md 'PÁGINAS COM DATAS SAZONAIS')"
        ),
        "seletores": {
            "titulo": "h1",
            "paragrafos": ".ig-publicsite-paragraph",
            "listas": "ul li, ol li",
        },
        "detectar_ano": "2026/2027",
    },
    {
        "slug": "dre_psu",
        # Detectar a publicação do DECRETO-LEI da PSU (prazo PRR: 31 ago 2026).
        # Mecanismo confirmado num runner real com browser interactivo
        # (2026-07-07, Issue #54): a pesquisa do diariodarepublica.pt é uma
        # SPA OutSystems que guarda o termo num cookie — NENHUM parâmetro de
        # URL (?q=, ?termo=, caminho antigo/novo) filtra em navegação
        # directa (devolve sempre o índice inteiro: 2,2M resultados). A URL
        # antiga (dre.pt/pesquisa?q=...) devolve hoje um soft-404. Por isso
        # esta fonte usa "pesquisa_interactiva": navegar à home, escrever o
        # termo na caixa (input[type='search']) e premir Enter — com ASPAS,
        # que forçam frase exacta no Elasticsearch por trás (confirmado:
        # 2 resultados vs 12.651 sem aspas). Selectores calibrados com o
        # markup real: cada resultado é um <a href="/dr/detalhe/..."> com o
        # título do acto; títulos/designações vivem em span[data-expression],
        # nunca em <p>.
        "url": "https://diariodarepublica.pt/dr/home",
        "nota": "DRE — vigiar publicação do decreto-lei da PSU (prazo PRR: 31 ago 2026)",
        "pesquisa_interactiva": {
            "campo": "input[type='search']",
            "termo": '"prestação social única"',
        },
        "seletores": {
            "titulo": "h1",
            "paragrafos": "span[data-expression]",
            "listas": "a[href*='/dr/detalhe/']",
        },
        "detectar_decreto_lei_psu": True,
    },
    {
        "slug": "dre_habitacao_paer",
        # Watchlist do cluster Habitação (Sessão 3, 2026-07-20) — vigiar a
        # revogação/reestruturação do Apoio Extraordinário à Renda (PAER)
        # e uma eventual reforma "produto único" que o funda com Porta 65/
        # Porta 65+/Arrendar para Subarrendar (o Governo manifestou essa
        # intenção sem projecto de lei publicado à data de verificação —
        # ver primeiro-direito.html/porta-65.html). Mesmo mecanismo do
        # dre_psu (pesquisa_interactiva, frase exacta entre aspas) — nunca
        # calibrado contra um runner real nesta sessão (WebFetch/curl
        # bloqueados para domínios externos); a 1.ª corrida do pipeline
        # confirma o min_chars_uteis real.
        "url": "https://diariodarepublica.pt/dr/home",
        "nota": "DRE — vigiar revogação do PAER ou reforma dos apoios ao arrendamento",
        "pesquisa_interactiva": {
            "campo": "input[type='search']",
            "termo": '"apoio extraordinário à renda"',
        },
        "seletores": {
            "titulo": "h1",
            "paragrafos": "span[data-expression]",
            "listas": "a[href*='/dr/detalhe/']",
        },
        "detectar_decreto_lei": {
            "chave_aviso": "dre_habitacao_paer_decreto_detectado",
            "mensagem_log": "%s: DECRETO-LEI sobre o Apoio Extraordinário à Renda detectado em "
                             "DRE — confirmar se revoga/substitui o PAER!\n%s",
            # Corte de recência (achado real na 1.ª corrida do pipeline,
            # 2026-07-20): a pesquisa devolve sempre o diploma fundador do
            # PAER (DL n.º 20-B/2023) e as suas alterações já conhecidas —
            # sem isto, dispararia todos os dias. Só conta "novo" um item
            # datado a partir da activação desta watchlist.
            "desde": "2026-07-20",
        },
    },
    {
        "slug": "dre_habitacao_garantia",
        # Watchlist do cluster Habitação (Sessão 3, 2026-07-20) — vigiar
        # prorrogação ou alteração da Garantia Pública no crédito
        # habitação (DL 44/2024), crítico perto do prazo actual de
        # 31/12/2026 (dados/parametros/habitacao.yaml).
        #
        # CORRIGIDO 2026-09-01 (Issue #147, diagnóstico completo em
        # _FONTE_CONFIGS["dre_habitacao_garantia"] acima): o termo
        # original pesquisava a citação do diploma
        # (`'"Decreto-Lei n.º 44/2024"'`) na suposição de que "qualquer
        # decreto-lei que o altere tem de o citar na ementa" — nunca
        # devolveu resultado nenhum em 44 dias seguidos, prova de que a
        # pesquisa de frase exacta do DRE não corresponde a citações de
        # outro diploma por número. Trocado nesse dia para "Garantia
        # Pública no crédito habitação" — mas sem confirmação real, e
        # continuou cega mais 4 dias (Issue #151).
        #
        # CORRIGIDO DE VEZ 2026-09-02 (Issue #151, calibrado num runner
        # real): "Garantia Pública no crédito habitação" confirmado a
        # devolver 0 resultados; a designação genérica "garantia
        # pública" devolve 29 resultados mas nenhum relacionado com este
        # DL. Trocado para **"garantia pessoal do Estado"** — a
        # expressão exacta que o próprio DL 44/2024 usa, repetidamente,
        # no seu texto legal (lido directamente da página de detalhe em
        # dre.pt, não inferido) — ver o comentário completo em
        # `_FONTE_CONFIGS["dre_habitacao_garantia"]` para a prova (24
        # resultados reais, incluindo a Portaria n.º 236-A/2024/1 que
        # regulamenta este mesmo DL).
        "url": "https://diariodarepublica.pt/dr/home",
        "nota": "DRE — vigiar alteração/prorrogação da Garantia Pública (DL 44/2024, prazo actual: 31 dez 2026)",
        "pesquisa_interactiva": {
            "campo": "input[type='search']",
            "termo": '"garantia pessoal do Estado"',
        },
        "seletores": {
            "titulo": "h1",
            "paragrafos": "span[data-expression]",
            "listas": "a[href*='/dr/detalhe/']",
        },
        "detectar_decreto_lei": {
            "chave_aviso": "dre_habitacao_garantia_decreto_detectado",
            "mensagem_log": "%s: DECRETO-LEI que cita o DL 44/2024 (Garantia Pública) detectado em "
                             "DRE — confirmar se altera/prorroga o prazo!\n%s",
            # Mesmo corte de recência do dre_habitacao_paer — mesma
            # precaução, mesmo que a 1.ª corrida real (2026-07-20) tenha
            # devolvido zero resultados para esta fonte (com o termo
            # antigo, agora corrigido acima).
            #
            # PASSO PENDENTE para a 1.ª corrida real depois desta
            # correcção (nunca confirmado nesta sessão — rede bloqueada):
            # se a pesquisa temática nova devolver o próprio DL 44/2024
            # (ou uma alteração já conhecida e tratada) com data completa
            # posterior a 2026-07-20, este corte NÃO o exclui — mesmo
            # padrão do achado feito para dre_psu_regulamentacao (ver
            # esse comentário, "desde": "2026-08-28"). Confirmar nos
            # resultados reais e, se necessário, subir este "desde" para
            # o dia seguinte à data desse diploma já conhecido — nunca
            # deixar um decreto-lei já tratado re-disparar todos os dias.
            "desde": "2026-07-20",
        },
    },
    {
        "slug": "dre_ias",
        # Sentinela de SINAL (2026-07-28) — vigiar a publicação de uma
        # nova Portaria que fixa o IAS (Indexante dos Apoios Sociais),
        # base de cálculo de várias prestações (abono, subsídio de
        # doença, CSI, IMT Jovem/Garantia Pública em Habitação, ASE por
        # derivação 50%/100% do IAS). Nunca extrai nem escreve nenhum
        # valor — só avisa para revisão MANUAL dos YAML de parâmetros
        # (ver "detectar_portaria" abaixo e o bloco de Issue em
        # pipeline-diario.yml). Mesmo mecanismo do dre_psu/dre_habitacao_*
        # (pesquisa_interactiva, frase exacta entre aspas — o DRE guarda
        # o termo de pesquisa num cookie de sessão, nenhum parâmetro de
        # URL filtra em navegação directa).
        "url": "https://diariodarepublica.pt/dr/home",
        "nota": "DRE — vigiar nova Portaria do IAS (revisão MANUAL de dados/parametros/*.yaml)",
        "pesquisa_interactiva": {
            "campo": "input[type='search']",
            "termo": '"indexante dos apoios sociais"',
        },
        "seletores": {
            "titulo": "h1",
            "paragrafos": "span[data-expression]",
            "listas": "a[href*='/dr/detalhe/']",
        },
        "detectar_portaria": {
            "chave_aviso": "dre_ias_portaria_detectada",
            "mensagem_log": "%s: Nova PORTARIA do IAS detectada em DRE — rever valores MANUALMENTE!\n%s",
            # Corte de recência OBRIGATÓRIO desde o 1.º commit — a
            # Portaria do IAS existe todos os anos desde 2006 (nunca uma
            # "correcção a fazer depois": a mesma lição já custou uma
            # Issue falsa real em dre_habitacao_paer, Issue #73,
            # 2026-07-20 — sem isto, a pesquisa de frase exacta encontra
            # sempre as Portarias antigas do IAS e dispara todos os
            # dias). Só conta como "nova" uma Portaria datada a partir da
            # activação desta watchlist.
            "desde": "2026-07-28",
        },
    },
    # dre_smn (decreto-lei do salário mínimo, 2026-12-02) retirado a
    # 2026-12-09: a pesquisa de frase exacta devolve 8 resultados por
    # relevância e o mais recente era de 2021 — nem o DL 139/2025 via. O
    # Observador do DR cobre-o (regra salario-minimo-2027 em
    # data/vigilancia_dr.yaml). Ver CLAUDE.md → "OBSERVADOR DO DIÁRIO DA
    # REPÚBLICA".
    {
        "slug": "dre_psu_regulamentacao",
        # Sentinela irmão do dre_psu (2026-08-16, Fase 2, Commit 5/5) —
        # ver o comentário completo junto à entrada em _FONTE_CONFIGS.
        # Vigia Portaria(s) que regulamentem o DL 166/2026 (art. 17.º
        # renda de referência; arts. 32.º/59.º procedimentos e meios de
        # prova), filtrando só resultados do tipo Portaria.
        #
        # CORRIGIDO 2026-09-01 (Issue #148, diagnóstico completo em
        # _FONTE_CONFIGS["dre_psu_regulamentacao"] acima): pesquisar a
        # citação do decreto-lei por número (`'"Decreto-Lei n.º
        # 166/2026"'`) nunca devolveu resultado nenhum em 16 dias
        # seguidos — nem no próprio dia em que a Portaria n.º 394/2026/1
        # (que o regulamenta) foi publicada. `dre_psu` prova, no mesmo
        # dia e com o mesmo motor, que a pesquisa temática
        # `'"prestação social única"'` já encontra essa Portaria — por
        # isso o termo aqui passou a ser IDÊNTICO ao de `dre_psu`,
        # deliberadamente (ver o cross-reference nesse comentário). Os
        # dois sentinelas vêem os mesmos resultados brutos mas reagem a
        # metades opostas: `dre_psu` (`detectar_decreto_lei_psu`) só
        # dispara para Decreto-Lei; este (`detectar_portaria`) só para
        # Portaria — nunca apagar um por parecer redundante com o outro.
        "url": "https://diariodarepublica.pt/dr/home",
        "nota": ("DRE — vigiar Portaria(s) de regulamentação da PSU "
                 "(art. 17.º renda de referência; arts. 32.º/59.º "
                 "procedimentos e meios de prova)"),
        "pesquisa_interactiva": {
            "campo": "input[type='search']",
            "termo": '"prestação social única"',
        },
        "seletores": {
            "titulo": "h1",
            "paragrafos": "span[data-expression]",
            "listas": "a[href*='/dr/detalhe/']",
        },
        "detectar_portaria": {
            "chave_aviso": "dre_psu_regulamentacao_portaria_detectada",
            "mensagem_log": "%s: Portaria de regulamentação da PSU detectada em "
                             "DRE — confirmar se é o art. 17.º ou os arts. "
                             "32.º/59.º!\n%s",
            # Corte de recência subido de "2026-08-16" para "2026-08-28"
            # na correcção do termo (2026-09-01, Issue #148) — achado
            # real ao validar contra dados reais: a pesquisa temática
            # `"prestação social única"` já devolve HOJE a própria
            # Portaria n.º 394/2026/1 (data completa "Série I de
            # 2026-08-27" no item) — a mesma que o commit #136 já
            # confirmou e tratou (senha de participação, art. 22.º/59.º).
            # Nível 1 do corte (data completa) decide sozinho por
            # comparação de string — "2026-08-16" deixaria essa Portaria
            # passar como "nova" TODOS OS DIAS, para sempre (mesmo
            # pesadelo do PAER/Issue #73 e do dre_psu/Issue #132, agora
            # por citação já resolvida em vez de decreto-lei já
            # conhecido). "2026-08-28" (o dia seguinte à publicação)
            # exclui-a por data, sem precisar de `numero_conhecido` — que
            # `_detectar_portaria_generico` nem sequer aceita hoje (só
            # `_detectar_decreto_lei_generico` tem esse parâmetro). Uma
            # FUTURA Portaria de regulamentação (ex.: a que falta para o
            # art. 17.º, mediana do INE) continua a disparar normalmente,
            # por ter data posterior a este corte.
            #
            # Risco residual, aceite e registado (não fechado nesta
            # sessão): se o DRE alguma vez listar a Portaria n.º
            # 394/2026/1 sem a data completa (só "Portaria n.º
            # 394/2026/1", como já aconteceu para o Decreto-Lei n.º
            # 166/2026 na Issue #132), o nível 1 deixa de decidir e o
            # nível 2 (ano do número, sem `numero_conhecido` aqui) deixá-
            # la-ia passar de novo — ver CLAUDE.md "IMPACTO DA PSU" para
            # o mesmo aviso.
            "desde": "2026-08-28",
        },
    },
    {
        "slug": "dre_habitacao_garantia_portaria",
        # Sentinela irmão do dre_habitacao_garantia (2026-09-15) — ver o
        # comentário completo junto à entrada em _FONTE_CONFIGS. Vigia
        # uma Portaria que altere o protocolo da Garantia Pública (DL
        # 44/2024) — nomeadamente uma prorrogação do prazo de 31 de
        # dezembro de 2026 —, via legal explicitamente prevista pela
        # própria Portaria n.º 236-A/2024/1 ("ou outra data que
        # posteriormente corresponder ao termo de uma eventual
        # prorrogação"), que `dre_habitacao_garantia` (só
        # `detectar_decreto_lei`) nunca cobriria.
        #
        # MESMO termo de pesquisa do dre_habitacao_garantia,
        # deliberadamente — os dois sentinelas vêem os mesmos resultados
        # brutos do DRE, mas reagem a metades opostas
        # (`detectar_decreto_lei` só conta Decreto-Lei; `detectar_portaria`
        # abaixo só conta Portaria) — mesmo padrão do par
        # dre_psu/dre_psu_regulamentacao. Nunca apagar um dos dois por
        # parecer duplicado.
        "url": "https://diariodarepublica.pt/dr/home",
        "nota": ("DRE — vigiar Portaria de alteração/prorrogação da Garantia "
                 "Pública (DL 44/2024, prazo actual: 31 dez 2027)"),
        "pesquisa_interactiva": {
            "campo": "input[type='search']",
            "termo": '"garantia pessoal do Estado"',
        },
        "seletores": {
            "titulo": "h1",
            "paragrafos": "span[data-expression]",
            "listas": "a[href*='/dr/detalhe/']",
        },
        "detectar_portaria": {
            "chave_aviso": "dre_habitacao_garantia_portaria_detectada",
            "mensagem_log": "%s: Portaria que altera a Garantia Pública (DL 44/2024) detectada em "
                             "DRE — confirmar se altera o prazo de 31/12/2027!\n%s",
            # Corte de recência a partir da activação deste sentinela
            # (2026-09-15) — confirmado contra dados reais
            # (`data/scraped/dre_habitacao_garantia_2026-09-03.json`):
            # as duas Portarias já conhecidas do regime (n.º
            # 236-A/2024/1, sem data completa; n.º 187/2025/1, de
            # 2025-04-15) ficam ambas excluídas pelo corte — a 1.ª pelo
            # nível 2 (ano "2024" < "2026"), a 2.ª pelo nível 1 (data
            # completa "2025-04-15" < "2026-09-15") — sem precisar de
            # `numero_conhecido` (que `_detectar_portaria_generico` nem
            # sequer aceita hoje), ao contrário do caso do DL 166/2026
            # (Issue #132), onde o acto já conhecido era do MESMO ano do
            # corte. Uma Portaria genuinamente nova continua a disparar
            # normalmente.
            #
            # Subido para "2026-12-15" (Issue #436): a Portaria n.º
            # 564/2026/1 (DR n.º 240, Série I de 2026-12-14), que
            # prorrogou o prazo para 31/12/2027, já foi tratada (site
            # actualizado a 14/12, #425) — com o corte antigo voltava a
            # abrir uma Issue todos os dias (#424, #436). Mesmo padrão do
            # dre_psu_regulamentacao: o dia seguinte à publicação.
            "desde": "2026-12-15",
        },
    },
]

# O DRE não disponibiliza feed RSS acessível nos runners GitHub Actions.
# Verificação de nova legislação é feita manualmente em https://dre.pt
# quando o validador de conteúdo detecta mudanças nas fontes principais.
# Ver data/scraped/dre_status.json para o estado actual.


# ── Utilitários Playwright ─────────────────────────────────────────────────────

def _texto_limpo(el) -> str:
    return " ".join(el.get_text(separator=" ").split()) if el else ""


# Itens de lista guardados por fonte. Nas de `pesquisa_interactiva` cada item
# é um acto do DRE, por ordem de relevância e não de data: um acto novo pode
# vir no fim, por isso o limite é mais alto e atingi-lo dá aviso. Subi-lo nas
# outras mudava-lhes o hash (menus com mais de 30 itens) e abria Issues falsas.
LIMITE_ITENS_LISTA = 30
LIMITE_ITENS_PESQUISA = 100


def _extrair_conteudo(html: str, seletores: dict, limite_lista: int = LIMITE_ITENS_LISTA) -> dict:
    soup = BeautifulSoup(html, "lxml")
    conteudo: dict = {}

    if "titulo" in seletores:
        el = soup.select_one(seletores["titulo"])
        conteudo["titulo"] = _texto_limpo(el)

    if "paragrafos" in seletores:
        conteudo["paragrafos"] = [
            _texto_limpo(p)
            for p in soup.select(seletores["paragrafos"])
            if len(p.get_text(strip=True)) > 40
        ][:15]

    if "listas" in seletores:
        conteudo["itens_lista"] = [
            _texto_limpo(li)
            for li in soup.select(seletores["listas"])
            if len(li.get_text(strip=True)) > 10
        ][:limite_lista]

    if "tabelas" in seletores:
        tabelas = []
        for table in soup.select(seletores["tabelas"])[:3]:
            rows = []
            for tr in table.find_all("tr"):
                row = [_texto_limpo(td) for td in tr.find_all(["th", "td"])]
                if any(row):
                    rows.append(row)
            if rows:
                tabelas.append(rows)
        conteudo["tabelas"] = tabelas

    if "links" in seletores:
        conteudo["links_uteis"] = [
            {"texto": _texto_limpo(a), "href": a.get("href", "")}
            for a in soup.select(seletores["links"])
            if a.get("href", "").startswith("http") and len(a.get_text(strip=True)) > 5
        ][:20]

    return conteudo


# 4xx que não mudam com nova tentativa — 408 e 429 são transitórios.
_STATUS_PERMANENTES = frozenset(range(400, 500)) - {408, 429}


TENTATIVAS_GOTO = 3


def _tentar_goto(page, url: str, tentativas: int = TENTATIVAS_GOTO) -> tuple[bool, int | None]:
    """Devolve `(ok, status)`. `status` é o último código HTTP recebido, ou
    None se nenhuma tentativa chegou a ter resposta (falha de rede real).

    `domcontentloaded`, não `networkidle`: numa SPA com pedidos periódicos o
    `networkidle` pode nunca chegar, e uma página carregada ficava registada
    como falha de rede. A espera pelo conteúdo é feita a seguir (âncora)."""
    status = None
    for attempt in range(1, tentativas + 1):
        try:
            response = page.goto(url, timeout=30_000, wait_until="domcontentloaded")
            if response is not None:
                status = response.status
            if response is not None and 200 <= response.status < 400:
                return True, status
            log.warning("HTTP %s em %s (tentativa %d)", status if response else "N/A", url, attempt)
            if status in _STATUS_PERMANENTES:
                break
        except Exception as exc:
            log.warning("Erro tentativa %d para %s: %s", attempt, url, exc)
        if attempt < tentativas:
            time.sleep(2 ** attempt)
    return False, status


# Só se marca BLOQUEADO no dia se estas 3 tentativas (Camada 1: recepção +
# classificação, não apenas o goto de rede) falharem todas — bloqueios de
# gov.pt a runners do GitHub são frequentemente transitórios. Espera aleatória
# entre tentativas para não bater sempre no mesmo padrão temporal.
TENTATIVAS_BLOQUEIO = 3
ESPERA_MIN_S = 30
ESPERA_MAX_S = 120


class SitesEmBaixo:
    """Falhas seguidas por site, ao longo de uma corrida.

    As 6 fontes do diariodarepublica.pt insistiam cada uma por si com o site
    em baixo (até 47 dos 75 min do passo). Depois de LIMIAR fontes seguidas do
    mesmo site sem resposta, as restantes fazem uma só tentativa. Uma fonte
    a que o site responda volta a pôr a contagem a zero."""

    LIMIAR = 2

    def __init__(self) -> None:
        self._seguidas: dict[str, int] = {}

    def em_baixo(self, url: str) -> bool:
        return self._seguidas.get(urlsplit(url).netloc, 0) >= self.LIMIAR

    def registar(self, url: str, *, sem_resposta: bool) -> None:
        site = urlsplit(url).netloc
        self._seguidas[site] = self._seguidas.get(site, 0) + 1 if sem_resposta else 0


def _erro_de_rede_ou_timeout(exc: Exception) -> bool:
    """TimeoutError do Playwright ou erro de rede do Chromium (net::ERR_…)."""
    return type(exc).__name__ == "TimeoutError" or "net::ERR_" in str(exc)


def _resposta_de_site_em_baixo(classif, status: int | None, html: str, ancora: str | None) -> bool:
    """5xx, ou uma página quase vazia em que a espera pela âncora se esgotou
    (o portal abre, mas os dados não chegam). MUDOU, página de início de
    sessão ou desafio anti-robô nunca contam: aí o site respondeu."""
    if status is not None and status >= 500:
        return True
    return (
        classif.estado == Estado.BLOQUEADO
        and all(m.startswith("texto_util=") for m in classif.motivos)
        and ancora is not None
        and ancora.lower() not in texto_util(html).lower()
    )


def _obter_html(page, url: str, url_fallback: str | None, slug: str,
                 ancora: str | None = None,
                 tentativas_goto: int = TENTATIVAS_GOTO) -> tuple[str, str, int] | None:
    """Navega para `url` (com fallback opcional) e devolve `(url_usado,
    html, status)`. Devolve None só em falha de navegação sem resposta
    HTTP (rede/timeout) — distinto de "conteúdo bloqueado", decidido a
    jusante pela Camada 1. Uma resposta 4xx/5xx segue para a Camada 1 com
    o status real (403 → BLOQUEADO e fallback Wayback; 404 → MUDOU), em
    vez de ficar registada como falha de rede.

    Com `ancora` (fonte com verificação positiva configurada — ver
    ancora_conteudo em FonteConfig): espera explicitamente que a frase
    apareça no DOM em vez de confiar em `networkidle` + sleep fixo — o
    portal novo seg-social.pt/ptss/pssd é uma SPA que reporta "carregada"
    antes do conteúdo real renderizar."""
    url_usado = url
    ok, status = _tentar_goto(page, url, tentativas_goto)

    if not ok and url_fallback:
        log.warning("%s: URL principal falhou — a tentar fallback %s", slug, url_fallback)
        url_usado = url_fallback
        ok, status = _tentar_goto(page, url_fallback, tentativas_goto)

    if not ok:
        if status is not None:
            log.warning("%s: HTTP %s após as tentativas — a classificar a resposta", slug, status)
            return url_usado, page.content(), status
        log.error("Falhou após %d tentativa(s) (principal%s): %s", tentativas_goto,
                  " + fallback" if url_fallback else "", url)
        return None

    try:
        page.wait_for_load_state("networkidle", timeout=10_000)
    except Exception:
        pass

    if ancora:
        try:
            page.wait_for_function(
                "text => document.body && document.body.innerText.toLowerCase().includes(text)",
                arg=ancora.lower(),
                timeout=15_000,
            )
        except Exception as exc:
            log.warning("%s: âncora %r não apareceu no DOM em 15s: %s", slug, ancora, exc)
    else:
        time.sleep(5)

    return url_usado, page.content(), status


def _obter_html_pesquisa(page, url: str, pesquisa: dict, slug: str,
                         ancora: str | None,
                         tentativas_goto: int = TENTATIVAS_GOTO) -> tuple[str, str, int] | None:
    """Fluxo interactivo para SPAs cuja pesquisa não é accionável por URL.

    Caso real (dre_psu, confirmado num runner com browser real a
    2026-07-07): o diariodarepublica.pt guarda o termo de pesquisa num
    cookie de sessão — nenhuma query string filtra em navegação directa,
    que devolve sempre o índice inteiro com HTTP 200 (um falso sucesso
    perfeito). Este fluxo navega à página com a caixa de pesquisa,
    escreve o termo e prime Enter; a `ancora` (o eco do termo na página
    de resultados) é a prova de que o filtro foi de facto aplicado — sem
    ela o resultado classifica MUDOU/BLOQUEADO a jusante, nunca OK.

    Qualquer falha de interacção devolve a página no estado em que ficou,
    para a Camada 1 a classificar honestamente — nunca devolve None por
    falha de interacção (None é só para falha de navegação, como em
    _obter_html). Se nem a página se conseguir ler, a excepção sobe e
    scrape_playwright conta-a como uma tentativa falhada."""
    ok, status = _tentar_goto(page, url, tentativas_goto)
    if not ok:
        if status is not None:
            log.warning("%s: HTTP %s em %s — a classificar a resposta", slug, status, url)
            return page.url, page.content(), status
        log.error("%s: navegação para %s falhou após %d tentativa(s)", slug, url, tentativas_goto)
        return None
    try:
        page.wait_for_load_state("networkidle", timeout=10_000)
    except Exception:
        pass

    try:
        campo = page.locator(pesquisa["campo"]).first
        campo.wait_for(state="visible", timeout=15_000)
        campo.click()
        campo.fill(pesquisa["termo"])
        campo.press("Enter")
    except Exception as exc:
        log.warning("%s: interacção com a caixa de pesquisa falhou (%s) — "
                    "a devolver a página actual para classificação honesta", slug, exc)
        return page.url, page.content(), status

    if ancora:
        try:
            page.wait_for_function(
                "text => document.body && document.body.innerText.toLowerCase().includes(text)",
                arg=ancora.lower(),
                timeout=20_000,
            )
        except Exception as exc:
            log.warning("%s: âncora %r não apareceu após a pesquisa em 20s: %s",
                        slug, ancora, exc)
    # A âncora (eco do termo) aparece antes de a lista de resultados acabar
    # de renderizar — dar tempo à SPA de completar os pedidos e pintar os
    # resultados antes de capturar o HTML.
    try:
        page.wait_for_load_state("networkidle", timeout=10_000)
    except Exception:
        pass
    time.sleep(3)
    return page.url, page.content(), status


def scrape_playwright(page, fonte: dict, sites: SitesEmBaixo | None = None) -> dict | None:
    """Lê uma fonte com até TENTATIVAS_BLOQUEIO tentativas; a partir da 2.ª,
    sempre com página nova (a anterior pode ter caído ou ficado a meio de uma
    navegação). Quem chama encontra a página em uso em `context.pages`."""
    url = fonte["url"]
    slug = fonte["slug"]
    url_fallback = fonte.get("url_fallback")
    nota = fonte.get("nota", "")
    log.info("A scrape (Playwright): %s", url)

    config = _fonte_config(slug)
    ancora = config.ancora_conteudo[0] if config.ancora_conteudo else None
    pesquisa = fonte.get("pesquisa_interactiva")
    sites = sites if sites is not None else SitesEmBaixo()
    em_baixo = sites.em_baixo(url)
    tentativas = 1 if em_baixo else TENTATIVAS_BLOQUEIO
    tentativas_goto = 1 if em_baixo else TENTATIVAS_GOTO
    if em_baixo:
        log.warning("%s: site em baixo nas fontes anteriores — uma só tentativa", slug)
    url_usado, html, status, classif, erro = url, "", None, None, None

    for tentativa in range(1, tentativas + 1):
        classif = erro = None
        try:
            if tentativa > 1:
                _fechar_sem_falhar(page)
                page = page.context.new_page()
            if pesquisa:
                obtido = _obter_html_pesquisa(page, url, pesquisa, slug, ancora,
                                              tentativas_goto=tentativas_goto)
            else:
                obtido = _obter_html(page, url, url_fallback, slug, ancora=ancora,
                                     tentativas_goto=tentativas_goto)
            if obtido is None:
                # Falha de navegação (rede/timeout), não de conteúdo bloqueado —
                # já esgotou as suas próprias tentativas dentro de _tentar_goto,
                # sem sentido voltar a tentar aqui.
                sites.registar(url, sem_resposta=True)
                _registar_falha_rede(slug, url, site_em_baixo=em_baixo)
                return None
            url_usado, html, status = obtido
            classif = classificar_resposta(status_code=status, corpo=html, url_final=page.url, config=config)
        except Exception as exc:
            erro = exc
            log.warning("%s: tentativa %d/%d com erro: %s: %s",
                        slug, tentativa, tentativas, type(exc).__name__, exc)
        else:
            if classif.estado == Estado.OK:
                break
            log.warning("%s: tentativa %d/%d classificada como %s — motivos: %s",
                        slug, tentativa, tentativas, classif.estado.value, classif.motivos)
            if status in STATUS_DESAPARECIDO:
                break
        if tentativa < tentativas:
            espera = random.uniform(ESPERA_MIN_S, ESPERA_MAX_S)
            log.info("%s: a aguardar %.0fs antes da próxima tentativa", slug, espera)
            time.sleep(espera)

    if erro is not None:
        sem_resposta = _erro_de_rede_ou_timeout(erro)
        sites.registar(url, sem_resposta=sem_resposta)
        _registar_erro_inesperado(slug, url, erro, site_em_baixo=em_baixo and sem_resposta)
        return None

    sem_resposta = classif.estado != Estado.OK and _resposta_de_site_em_baixo(classif, status, html, ancora)
    sites.registar(url, sem_resposta=sem_resposta)
    if classif.estado != Estado.OK:
        if em_baixo and sem_resposta:
            classif = Classificacao(classif.estado, [MOTIVO_SITE_EM_BAIXO, *classif.motivos], classif.chars_uteis)
        return _tratar_nao_ok(slug, url_usado, fonte["seletores"], nota, classif,
                              usar_arquivo=not pesquisa)

    _limpar_bloqueio_hoje(slug)
    conteudo = _extrair_conteudo(html, fonte["seletores"],
                                 LIMITE_ITENS_PESQUISA if pesquisa else LIMITE_ITENS_LISTA)
    if pesquisa and len(conteudo.get("itens_lista", [])) >= LIMITE_ITENS_PESQUISA:
        _registar_aviso(slug, f"limite_itens_lista_atingido:{LIMITE_ITENS_PESQUISA} — "
                              "os actos seguintes não foram lidos")

    if fonte.get("titulo_js"):
        try:
            titulo_js = page.evaluate(
                "document.querySelector('h1')?.innerText || "
                "document.querySelector('.page-title')?.innerText || "
                "document.title || ''"
            )
            if titulo_js and titulo_js.strip():
                conteudo["titulo"] = titulo_js.strip()
                log.info("%s: título via JS: %s", slug, conteudo["titulo"][:80])
        except Exception as exc:
            log.warning("%s: page.evaluate título falhou: %s", slug, exc)

    resultado = {
        "url": url_usado,
        "url_original": url,
        "data_acesso": datetime.now(timezone.utc).isoformat(),
        "status": "ok",
        "conteudo_extraido": conteudo,
    }
    if nota:
        resultado["nota"] = nota

    hash_payload = json.dumps(conteudo, sort_keys=True, ensure_ascii=False)
    resultado["hash_conteudo"] = hashlib.sha256(hash_payload.encode()).hexdigest()

    _guardar_resultado(slug, resultado)

    # Detectar ano lectivo novo e datas MEGA (ex: MEGA 2026/2027)
    ano_detectar = fonte.get("detectar_ano")
    if ano_detectar and slug in MEGA_SLUGS_DATAS_RICAS:
        _detectar_datas_mega(slug, html, conteudo, ano_detectar)
    elif ano_detectar and ano_detectar in html:
        _registar_aviso(slug, f"ano_lectivo_detectado:{ano_detectar}")
        log.info("%s: ano lectivo %s detectado — pode haver novas datas", slug, ano_detectar)

    # Detecção do decreto-lei da PSU em DRE
    if fonte.get("detectar_decreto_lei_psu") and slug == "dre_psu":
        if not _detectar_decreto_psu(slug, conteudo):
            log.info("%s: decreto-lei PSU ainda não publicado em DRE "
                     "(pesquisa de frase exacta sem nenhum Decreto-Lei nos resultados)", slug)

    # Watchlist do cluster Habitação (Sessão 3, 2026-07-20) — mesmo
    # mecanismo genérico acima, config por fonte em "detectar_decreto_lei"
    # (dict com chave_aviso/mensagem_log), nunca hardcoded ao slug como
    # o bloco da PSU acima (histórico, mantido por compatibilidade com os
    # testes existentes).
    deteccao = fonte.get("detectar_decreto_lei")
    if deteccao:
        achou = _detectar_decreto_lei_generico(
            slug, conteudo, deteccao["chave_aviso"], deteccao["mensagem_log"],
            data_minima=deteccao.get("desde"),
        )
        if not achou:
            log.info("%s: nenhum Decreto-Lei novo detectado na pesquisa (%s)",
                      slug, deteccao["chave_aviso"])

    # Sentinela do IAS (2026-07-28) — mesmo mecanismo genérico acima
    # (config por fonte em "detectar_portaria"), só que procura uma
    # Portaria nova em vez de um Decreto-Lei. Nunca extrai nem escreve
    # nenhum valor de IAS — só regista o sinal para revisão MANUAL (ver
    # o bloco de Issue correspondente em pipeline-diario.yml).
    deteccao_portaria = fonte.get("detectar_portaria")
    if deteccao_portaria:
        achou = _detectar_portaria_generico(
            slug, conteudo, deteccao_portaria["chave_aviso"], deteccao_portaria["mensagem_log"],
            data_minima=deteccao_portaria.get("desde"),
        )
        if not achou:
            log.info("%s: nenhuma Portaria nova detectada na pesquisa (%s)",
                      slug, deteccao_portaria["chave_aviso"])

    return resultado


_PADRAO_DATA_FINAL_ITEM = re.compile(r"(\d{4}-\d{2}-\d{2})\s*$")


def _data_item(texto: str) -> str | None:
    """Extrai a data ISO (AAAA-MM-DD) do fim de uma entrada de resultado do
    DRE — ex.: "Decreto-Lei n.º 130/2023 - Diário da República n.º
    248/2023, Série I de 2023-12-27" → "2023-12-27". `None` se não houver
    data reconhecível (nunca assumido "recente" nem "antigo" por omissão —
    ver `_detectar_decreto_lei_generico`)."""
    m = _PADRAO_DATA_FINAL_ITEM.search(texto)
    return m.group(1) if m else None


# Ano embutido no próprio número do acto ("Portaria n.º 257/2012" → "2012")
# — fallback de nível 2 do corte de recência, achado real num runner
# (2026-07-28, calibração do sentinela dre_ias): a pesquisa por
# "indexante dos apoios sociais" devolve consistentemente actos antigos
# e genuínos (ex.: Portaria n.º 257/2012 — RSI, Portaria n.º 214/2019 —
# Programa Regressar, Portaria n.º 187/2023 — actualização IAS) cujo
# texto no DRE nunca inclui o sufixo "Diário da República n.º .../..., Série
# I de AAAA-MM-DD" — só o próprio número do acto. `_data_item` devolve
# sempre `None` para estes, e sem este fallback ficavam presos no nível
# 3 (salvaguarda "nunca descartar") para sempre, disparando a Issue todos
# os dias — o mesmo pesadelo do PAER (Issue #73), só que por ausência de
# data em vez de ausência de corte de recência. Confirmado via WebSearch
# que os 3 são actos reais, não lixo/duplicados — o ano do próprio número
# é a única informação temporal disponível para eles.
_PADRAO_ANO_NUMERO_ATO = re.compile(r"n\.?[ºo]\s*[\w\-]*\/(\d{4})", re.IGNORECASE)


def _ano_item(texto: str) -> str | None:
    """Extrai o ano embutido no número do próprio acto (ex.: "Portaria
    n.º 257/2012" → "2012"; "Portaria n.º 480-A/2025/1 - ..." → "2025",
    o primeiro ano a seguir ao número, antes de qualquer sufixo de
    suplemento/série). `None` se o próprio número não seguir o padrão
    "n.º .../AAAA" (formato totalmente inesperado — ver o nível 3 da
    hierarquia em `_detectar_item_juridico_generico`)."""
    m = _PADRAO_ANO_NUMERO_ATO.search(texto)
    return m.group(1) if m else None


# Número completo do acto (ex.: "166/2026", "480-A/2025") — achado real de
# 2026-08-30 (Issue #132): o nível 2 do corte de recência (`_ano_item`)
# só compara pelo ANO, o que deixa passar qualquer acto do ano de corte em
# diante — incluindo o próprio alvo já conhecido, quando aparece sem data
# completa (caso real: "Decreto-Lei n.º 166/2026", uma linha-referência
# sem sufixo "Série I de ..." que apareceu a 27/08/2026 ao lado de uma
# Portaria nova que o cita). `_numero_item` existe só para
# `numero_conhecido` em `_detectar_item_juridico_generico` poder excluir
# esse acto específico mesmo sem data — nunca substitui `_ano_item`.
_PADRAO_NUMERO_ATO = re.compile(r"n\.?[ºo]\s*([\w\-]*\/\d{4})", re.IGNORECASE)


def _numero_item(texto: str) -> str | None:
    """Extrai o número completo do próprio acto (ex.: "Decreto-Lei n.º
    166/2026" → "166/2026"). `None` se o número não seguir o padrão
    "n.º .../AAAA" — ver `numero_conhecido` em
    `_detectar_item_juridico_generico`."""
    m = _PADRAO_NUMERO_ATO.search(texto)
    return m.group(1) if m else None


_PADRAO_DECRETO_LEI = re.compile(r"\bdecreto[\s-]?lei\s+n", re.IGNORECASE)
_PADRAO_PORTARIA = re.compile(r"\bportaria\s+n", re.IGNORECASE)


def _detectar_item_juridico_generico(slug: str, conteudo: dict, chave_aviso: str,
                                      mensagem_log: str, padrao: re.Pattern,
                                      data_minima: str | None = None,
                                      numero_conhecido: str | None = None) -> bool:
    """Núcleo partilhado de detecção entre os resultados de uma pesquisa de
    frase exacta no DRE (mecanismo `pesquisa_interactiva`, ver
    `_obter_html_pesquisa`). `padrao` decide QUE tipo de acto conta como
    sinal (Decreto-Lei para `_detectar_decreto_lei_generico`, Portaria
    para `_detectar_portaria_generico` — sentinela do IAS, 2026-07-28) —
    o resto da lógica (verificação por item, corte de recência) é
    idêntico e reutilizado sem duplicação.

    Generalização (Sessão 3, 2026-07-20 — watchlist do cluster Habitação;
    estendida em 2026-07-28 para o sentinela do IAS) da lógica original
    de `_detectar_decreto_psu` — mesmo princípio, reutilizável por
    qualquer fonte que use pesquisa de frase exacta: como a pesquisa usa
    aspas (frase exacta no Elasticsearch do DRE — confirmado num runner
    real para dre_psu: 2 resultados vs 12.651 sem aspas), TODOS os
    resultados extraídos dizem já respeito à frase — basta o título de
    um resultado (itens_lista: um <a href="/dr/detalhe/..."> por acto)
    bater com `padrao` para haver sinal real.

    Verificação por item, deliberadamente — nunca sobre todo o texto
    concatenado, que dispararia com um acto do tipo certo num resultado e
    o termo pesquisado noutro resultado sem relação (falso positivo
    latente já visto nas Issues #55/#56 do MEGA).

    `data_minima` (Issue real, 1.ª corrida do pipeline após a activação
    da watchlist do cluster Habitação, 2026-07-20 — Issue #73): a
    suposição original de que "qualquer acto do tipo certo nos resultados
    é sinal de novidade" só vale para algo que ainda não existe (dre_psu
    — a PSU literalmente não tem diploma nenhum antes do decreto-lei que
    a cria). Para uma watchlist sobre um acto que já existe todos os anos
    (PAER, Garantia Pública, e a Portaria do IAS — publicada anualmente
    desde 2006), a pesquisa de frase exacta encontra sempre o(s)
    diploma(s) anterior(es) — confirmado num runner real para
    dre_habitacao_paer: a pesquisa por "apoio extraordinário à renda"
    devolveu correctamente o DL n.º 20-B/2023 (o diploma fundador do
    PAER) e as suas alterações de 2023-2025, gerando uma Issue falsa que
    dispararia todos os dias sem excepção.

    Corte de recência com hierarquia de 3 níveis (nível 2 acrescentado em
    2026-07-28, calibração do sentinela dre_ias — ver `_ano_item`), nunca
    uma substituição do nível anterior, sempre uma cascata:

    1. Data completa (`_data_item` — "de AAAA-MM-DD" no fim da entrada).
       Se existir, decide sozinha: `>= data_minima` inclui, senão exclui.
       Ganha sempre que está presente — os outros níveis nem são
       tentados.
    2. Só se a data completa faltar: ano embutido no próprio número do
       acto (`_ano_item` — "n.º XXX/AAAA" → "AAAA"). Achado real: a
       pesquisa por "indexante dos apoios sociais" devolve
       consistentemente Portarias antigas e genuínas (2012, 2019, 2023)
       cujo texto no DRE nunca inclui o sufixo de data — sem este nível,
       ficavam presas no nível 3 para sempre, disparando a Issue todos
       os dias (mesmo pesadelo do PAER, só que por ausência de data em
       vez de ausência de corte). Regra: `ano_item < ano(data_minima)`
       exclui (é antigo); `>= ano(data_minima)` mantém como sinal —
       nunca esconde um acto do próprio ano de activação ou posterior,
       mesmo sem a data exacta.

       **Excepção ao nível 2, `numero_conhecido` (achado real de
       2026-08-30, Issue #132)**: comparar só o ano deixa passar
       QUALQUER acto do ano de corte em diante — incluindo o próprio
       alvo já conhecido, quando o DRE o lista sem data (caso real: uma
       linha "Decreto-Lei n.º 166/2026", sem sufixo "Série I de ...",
       apareceu a par de uma Portaria nova que o cita; `"2026" >=
       "2026"` deixou passar o mesmo decreto-lei que `data_minima` já
       tinha excluído com a data completa). Quando `numero_conhecido`
       está definido (`_numero_item` — "166/2026"), um item sem data cujo
       número bate exactamente com ele é **sempre excluído** no nível 2,
       mesmo que o ano por si só bastasse — nunca disfarça um acto
       genuinamente novo (outro número), só o mesmo acto já registado a
       reaparecer sem data.
    3. Salvaguarda final, só se NEM a data completa NEM o ano do número
       forem extraíveis (formato totalmente inesperado): mantém sempre
       como potencial sinal (mesmo invariante "nenhum estado de erro
       pode parecer sucesso") — nunca esconde um acto genuinamente novo
       só porque o DRE mudou o formato da entrada de uma forma que nem
       sequer o próprio número do acto é reconhecível.

    O corte de recência (níveis 2+3 dependem de `data_minima` estar
    presente) é OBRIGATÓRIO desde o primeiro commit de qualquer
    watchlist nova sobre um acto já existente — nunca uma correcção a
    aplicar depois de uma Issue falsa já ter sido criada."""
    candidatos = [conteudo.get("titulo", "")] + list(conteudo.get("itens_lista", []))
    achados_brutos = [t for t in candidatos if t and padrao.search(t)]
    if data_minima:
        achados = []
        ano_minimo = data_minima[:4]
        for t in achados_brutos:
            data_t = _data_item(t)
            if data_t is not None:
                # Nível 1 — data completa, decide sozinha.
                if data_t >= data_minima:
                    achados.append(t)
                continue
            if numero_conhecido and _numero_item(t) == numero_conhecido:
                # Excepção ao nível 2 — o próprio alvo já conhecido,
                # sem data completa desta vez: nunca dispara só pelo ano.
                continue
            ano_t = _ano_item(t)
            if ano_t is not None:
                # Nível 2 — ano do número do acto, só sem data completa.
                if ano_t >= ano_minimo:
                    achados.append(t)
                continue
            # Nível 3 — salvaguarda: nem data nem ano reconhecíveis,
            # nunca descartado em silêncio.
            achados.append(t)
    else:
        achados = achados_brutos
    if not achados:
        return False
    excertos_txt = "\n".join(f"- {t[:300]}" for t in achados[:5])
    _registar_aviso(slug, f"{chave_aviso}:{excertos_txt[:500]}")
    log.warning(mensagem_log, slug, excertos_txt)
    return True


def _detectar_decreto_lei_generico(slug: str, conteudo: dict, chave_aviso: str,
                                    mensagem_log: str,
                                    data_minima: str | None = None,
                                    numero_conhecido: str | None = None) -> bool:
    """Detecta um Decreto-Lei entre os resultados de uma pesquisa de frase
    exacta no DRE — thin wrapper de `_detectar_item_juridico_generico`
    com `padrao=_PADRAO_DECRETO_LEI`. Assinatura e comportamento 100%
    inalterados face à versão anterior a 2026-07-28 (a generalização foi
    só do núcleo interno, para o sentinela do IAS poder reutilizá-lo com
    um padrão diferente — ver `_detectar_portaria_generico`) — mantida
    por compatibilidade com `tests/test_dre_habitacao_watchlist.py` e
    `_detectar_decreto_psu`, que a chamam directamente por nome.
    `numero_conhecido` acrescentado em 2026-08-30 (Issue #132), por
    omissão `None` — só `_detectar_decreto_psu` o passa hoje."""
    return _detectar_item_juridico_generico(
        slug, conteudo, chave_aviso, mensagem_log, _PADRAO_DECRETO_LEI,
        data_minima=data_minima, numero_conhecido=numero_conhecido,
    )


def _detectar_portaria_generico(slug: str, conteudo: dict, chave_aviso: str,
                                 mensagem_log: str,
                                 data_minima: str | None = None) -> bool:
    """Detecta uma Portaria entre os resultados de uma pesquisa de frase
    exacta no DRE — mesmo mecanismo de `_detectar_decreto_lei_generico`,
    thin wrapper de `_detectar_item_juridico_generico` com
    `padrao=_PADRAO_PORTARIA`. Sentinela do IAS (2026-07-28): a Portaria
    anual que fixa o Indexante dos Apoios Sociais é o único acto que
    interessa aqui — nunca um Decreto-Lei nem um Despacho, que a pesquisa
    de frase exacta por "indexante dos apoios sociais" também pode
    devolver (ex.: um Despacho que actualiza um valor derivado do IAS
    sem ser a própria Portaria de fixação)."""
    return _detectar_item_juridico_generico(
        slug, conteudo, chave_aviso, mensagem_log, _PADRAO_PORTARIA,
        data_minima=data_minima,
    )


def _detectar_decreto_psu(slug: str, conteudo: dict) -> bool:
    """Detecta o decreto-lei da PSU — ver `_detectar_decreto_lei_generico`
    para o mecanismo completo. Mantido como função própria (em vez de só
    uma chamada inline) porque `tests/test_dre_psu_pesquisa.py` a importa
    directamente por nome; assinatura e fonte config (`_FONTE_CONFIGS`/
    `FONTES_PLAYWRIGHT`) 100% inalteradas desde a Issue #54.

    Corte de recência acrescentado a 2026-08-16 (Fase 2, Commit 5/5 —
    fecho do sentinela): o Decreto-Lei n.º 166/2026, de 13 de agosto, foi
    publicado — sem este corte, a pesquisa por '"prestação social única"'
    encontraria sempre o próprio DL n.º 166/2026 nos resultados e
    dispararia esta Issue todos os dias, para sempre (mesma classe de
    falso positivo já visto no PAER, Issue #73, só que desta vez sobre o
    seu próprio alvo já conhecido, não um alvo antigo). `data_minima`
    hardcoded aqui (nunca no dict de `FONTES_PLAYWRIGHT`, que
    `tests/test_dre_habitacao_watchlist.py::test_dre_psu_continua_a_usar_o_mecanismo_antigo_intocado`
    tranca à forma exacta de antes — `"detectar_decreto_lei" not in
    fonte`) — a fonte continua activa: um FUTURO Decreto-Lei que também
    mencione "prestação social única" (ex.: uma alteração ao regime já
    criado) ainda dispara; só o DL 166/2026 já conhecido deixa de
    re-disparar todos os dias. Sentinela irmão para o que falta
    regulamentar por Portaria (art. 17.º; arts. 32.º/59.º) —
    `dre_psu_regulamentacao`, mais abaixo neste ficheiro.

    `numero_conhecido="166/2026"` acrescentado a 2026-08-30 (Issue #132,
    regressão real do corte de recência acima): a 27/08/2026 apareceu uma
    Portaria nova (n.º 394/2026/1) que cita o DL 166/2026 — e o DRE listou
    ao lado uma linha-referência SEM data completa, só "Decreto-Lei n.º
    166/2026". Sem data, o corte cai no nível 2 de
    `_detectar_item_juridico_generico` (compara só o ano — "2026" >=
    "2026" da `data_minima` acima), que deixou passar o mesmo decreto-lei
    que a data completa já tinha excluído — reabrindo exactamente a Issue
    que este corte foi criado para fechar. `numero_conhecido` fecha essa
    excepção: um item sem data cujo número é "166/2026" nunca dispara,
    independentemente do ano."""
    return _detectar_decreto_lei_generico(
        slug, conteudo, "dre_psu_decreto_detectado",
        "%s: DECRETO-LEI PSU DETECTADO EM DRE — rever cluster e publicar valores!\n%s",
        data_minima="2026-08-16",
        numero_conhecido="166/2026",
    )


# ── Guardar resultado ──────────────────────────────────────────────────────────

AVISOS_LOG = SCRAPED_DIR / "avisos.log"
MIN_CHARS_CONTEUDO = 100

# Achado de 2026-08-30 (triagem das Issues #131/#132/#133/#134): o
# guardrail de "conteúdo suspeito" acima (MIN_CHARS_CONTEUDO, do achado
# de 2026-07-05) não apanha um caso real — dre_psu_regulamentacao devolveu
# a página de ZERO RESULTADOS do próprio DRE, todos os dias, desde
# 2026-08-17 até hoje (12 dias), sempre classificada Estado.OK e sempre
# "status": "ok" em disco, porque o texto de erro canónico do DRE
# ("Certifique-se de que nenhuma palavra contém erros ortográficos...")
# tem 141 caracteres — acima do limiar de 100, por isso nunca contava
# como "suspeito". O mesmo hash idêntico já aparecia em
# dre_habitacao_garantia desde 2026-07-20, documentado em CLAUDE.md como
# "causa por investigar sem prioridade" — sem nenhum destes dois casos
# jamais ter gerado sinal visível: um sentinela a devolver zero
# indefinidamente ficava indistinguível de um sentinela saudável sem
# novidades, contrariando o invariante "nenhum estado de erro pode
# parecer sucesso" (ver CLAUDE.md).
#
# Corrigido reconhecendo directamente o texto canónico do DRE para
# "pesquisa sem resultados" — mais preciso do que baixar o limiar de
# caracteres (que só empurraria o mesmo problema para a próxima frase de
# erro do DRE que calhe ser mais longa que o novo limiar). Nunca uma
# substring solta tipo "erros" ou "ortográficos" (vocabulário comum
# demais) — a frase inteira, específica ao DRE.
_MARCADOR_DRE_SEM_RESULTADOS = "certifique-se de que nenhuma palavra contém erros ortográficos"


def _conteudo_chars(conteudo: dict) -> int:
    """Conta caracteres totais do conteúdo extraído (títulos + parágrafos + listas)."""
    total = len(conteudo.get("titulo", ""))
    for p in conteudo.get("paragrafos", []):
        total += len(p)
    for li in conteudo.get("itens_lista", []):
        total += len(li)
    for r in conteudo.get("resultados", []):
        total += len(r.get("titulo", "")) + len(r.get("sumario", ""))
    return total


def _e_pagina_sem_resultados_dre(conteudo: dict) -> bool:
    """Detecta a página canónica de "zero resultados" do DRE — distinta de
    "conteúdo suspeito" por caracteres (essa página tem texto suficiente
    para passar MIN_CHARS_CONTEUDO), mas igualmente um sinal de que a
    pesquisa de frase exacta não encontrou nada, nunca disfarçável de
    sucesso silencioso. Verifica titulo + paragrafos (nunca itens_lista,
    que está sempre vazia neste caso por definição)."""
    texto = (conteudo.get("titulo", "") + " " + " ".join(conteudo.get("paragrafos", []))).lower()
    return _MARCADOR_DRE_SEM_RESULTADOS in texto


def _registar_aviso(slug: str, motivo: str) -> None:
    """A linha começa pelo dia da corrida e só depois traz a hora real: o
    workflow e preparar_canal.py filtram por `startsWith(hoje)`, e um aviso
    escrito já depois da meia-noite pertence à corrida que o escreveu — nem
    se perde nela, nem reaparece na seguinte."""
    ts = datetime.now(timezone.utc).isoformat()
    linha = f"{_hoje()} {ts} AVISO slug={slug} motivo={motivo}\n"
    with open(AVISOS_LOG, "a", encoding="utf-8") as f:
        f.write(linha)
    log.warning("AVISO registado em avisos.log: %s — %s", slug, motivo)


def _detectar_datas_mega(slug: str, html: str, conteudo: dict, ano_detectar: str) -> None:
    """Detecta o ano lectivo novo e datas de emissão dos vales MEGA
    (julho/agosto). Partilhada por scrape_playwright()/scrape_http() —
    qualquer fonte em MEGA_SLUGS_DATAS_RICAS usa a mesma lógica e a
    mesma chave de aviso (mega_2026_2027_publicadas), para que o
    pipeline dispare a MESMA Issue independentemente de qual fonte a
    detectar primeiro (igefe.mec.pt via igefe_mega — dge.mec.pt saiu na
    issue #367; ver CLAUDE.md 'PÁGINAS COM DATAS SAZONAIS')."""
    import re as _re
    html_lower = html.lower()
    ano_confirmado = ano_detectar in html
    # Bug real encontrado em produção 2× (2026-07-06, Issues #55 e #56 —
    # ver CLAUDE.md): tanto o padrão solto \d{1,2}\s+de\s+(julho|agosto)
    # (sem âncora ao ano) como uma janela de proximidade de 60 chars
    # (1.ª tentativa de correcção — ainda insuficiente, confirmado no
    # pipeline real: "2026" aparece a menos de 60 chars de "julho" no
    # HTML bruto do igefe_mega mesmo sem relação nenhuma, provavelmente
    # markup/atributos entre o texto visível) geravam falso positivo com
    # a data antiga "28 de julho de 2025" (ano letivo 2025/2026 ainda a
    # decorrer). Corrigido exigindo a frase completa e inequívoca — só
    # "julho de 2026"/"agosto de 2026" (com ou sem o dia à frente) conta,
    # nunca uma proximidade aproximada.
    datas_confirmadas = bool(
        _re.search(r"\b(?:\d{1,2}\s+de\s+)?(julho|agosto)\s+de\s+2026\b", html_lower)
    )
    if ano_confirmado:
        _registar_aviso(slug, f"ano_lectivo_detectado:{ano_detectar}")
        log.info("%s: ano lectivo %s detectado — pode haver novas datas", slug, ano_detectar)
    if datas_confirmadas:
        excertos = []
        for p in conteudo.get("paragrafos", []) + conteudo.get("itens_lista", []):
            if any(kw in p.lower() for kw in ["julho", "agosto", "voucher", "vale"]):
                excertos.append(p[:200])
        excertos_txt = "\n".join(f"- {e}" for e in excertos[:5]) or "(sem excertos — ver scrape JSON)"
        _registar_aviso(slug, f"mega_2026_2027_publicadas:{excertos_txt[:300]}")
        log.warning(
            "%s: DATAS MEGA 2026/2027 DETECTADAS — actualizar manuais-escolares-mega.html!\n%s",
            slug, excertos_txt
        )


def _registar_no_dia(caminho: Path, slug: str, url: str, classif) -> None:
    """Acrescenta o registo de hoje desta fonte a `caminho`, em vez do que
    já lá estivesse da mesma fonte no mesmo dia."""
    try:
        registos = ler_registos(caminho)
    except RegistosIlegiveis as exc:
        # Nunca perder registos de outras fontes/dias em silêncio: o ficheiro
        # recomeça do zero, mas fica escrito porquê.
        _registar_aviso(slug, f"{caminho.stem}_json_malformado_ao_registar:{exc}")
        registos = []
    hoje = _hoje()
    registos = [r for r in registos if not (r["slug"] == slug and dia_do_registo(r) == hoje)]
    registos.append({
        "slug": slug,
        "url": url,
        "dia": hoje,
        "data": datetime.now(timezone.utc).isoformat(),
        "motivos": classif.motivos,
        "chars_uteis": classif.chars_uteis,
    })
    escrever_json_atomico(caminho, registos)


def _retirar_do_dia(caminho: Path, slug: str) -> bool:
    """Retira o registo de hoje desta fonte. True se havia algum."""
    try:
        registos = ler_registos(caminho)
    except RegistosIlegiveis as exc:
        # Nunca deixar uma fonte presa num estado sem ninguém saber que foi
        # por causa de um ficheiro ilegível (gerir_estado_fontes.py pára).
        _registar_aviso(slug, f"{caminho.stem}_json_malformado_ao_limpar:{exc}")
        return False
    hoje = _hoje()
    novo = [r for r in registos if not (r["slug"] == slug and dia_do_registo(r) == hoje)]
    if len(novo) == len(registos):
        return False
    escrever_json_atomico(caminho, novo)
    return True


def _registar_bloqueio(slug: str, url: str, classif) -> None:
    """Regista o bloqueio de hoje em data/bloqueios.json (lido por
    gerir_estado_fontes.py e pelo passo das Issues)."""
    _registar_no_dia(BLOQUEIOS_PATH, slug, url, classif)
    _retirar_do_dia(_mudou_path(), slug)  # vale a última leitura do dia
    log.info("Bloqueio registado: %s → %s", slug, BLOQUEIOS_PATH)


# 1.º motivo do registo quando a fonte só teve uma tentativa (SitesEmBaixo);
# a causa dessa tentativa vem a seguir.
MOTIVO_SITE_EM_BAIXO = "site em baixo"


def _registar_falha_rede(slug: str, url: str, *, site_em_baixo: bool = False) -> None:
    """Falha de rede em todas as tentativas (timeout, ligação recusada)
    também é cegueira: sem esta entrada, a fonte não aparecia em
    bloqueios.json e gerir_estado_fontes.py marcava-a OK com `ultima_ok`
    de hoje. Caso real (issue #367, 2026-11-02): dge.mec.pt inacessível
    desde 23/10 — `dge_manuais` e `mega_datas` sem um único ficheiro
    diário e, ainda assim, OK."""
    motivos = [MOTIVO_SITE_EM_BAIXO] if site_em_baixo else []
    motivos.append("falha de rede em todas as tentativas")
    _registar_bloqueio(slug, url, SimpleNamespace(motivos=motivos, chars_uteis=0))


def _limpar_bloqueio_hoje(slug: str) -> None:
    """Retira os registos de hoje desta fonte (bloqueio ou MUDOU) quando ela
    recupera (OK). Sem isto, uma fonte bloqueada numa corrida e recuperada
    noutra do mesmo dia (ex.: workflow_dispatch repetido) ficava presa em
    BLOQUEADO até ao dia seguinte. Descoberto e corrigido em 2026-07-03 (ver
    CLAUDE.md "SEG-SOCIAL — ESTRATÉGIA DE FETCH")."""
    if _retirar_do_dia(BLOQUEIOS_PATH, slug):
        log.info("%s: bloqueio de hoje removido (fonte recuperou)", slug)
    if _retirar_do_dia(_mudou_path(), slug):
        log.info("%s: registo MUDOU de hoje removido (fonte recuperou)", slug)


def _registar_mudanca_estrutural(slug: str, url: str, classif) -> None:
    """MUDOU: a fonte respondeu (sem sinais reais de bloqueio) mas o
    conteúdo esperado desapareceu (âncora em falta, 404 ou 410) — revisão
    manual, nunca disfarçado de BLOQUEADO nem de OK. Fica em
    data/fontes_mudou.json, nunca em data/bloqueios.json: gerir_estado_fontes.py
    conta os dias à parte e o pipeline abre uma Issue própria ao 3.º."""
    _registar_aviso(slug, f"mudanca_estrutural:motivos={classif.motivos}:chars_uteis={classif.chars_uteis}")
    _registar_no_dia(_mudou_path(), slug, url, classif)
    _retirar_do_dia(BLOQUEIOS_PATH, slug)  # vale a última leitura do dia


def _tratar_nao_ok(slug: str, url_usado: str, seletores: dict, nota: str, classif,
                   *, usar_arquivo: bool = True) -> dict | None:
    """Ponto único chamado quando as tentativas acabam sem OK.
    MUDOU nunca tenta o fallback Wayback (a fonte respondeu — só o
    conteúdo esperado desapareceu) nem conta como bloqueio; BLOQUEADO
    segue o caminho já existente (Wayback, depois bloqueios.json).

    `usar_arquivo=False` nas fontes com `pesquisa_interactiva`: o termo vive
    num cookie de sessão, por isso o arquivo só tem a página sem pesquisa."""
    log.warning("%s: %s no fim das tentativas — motivos: %s", slug, classif.estado.value, classif.motivos)
    if classif.estado == Estado.MUDOU:
        _registar_mudanca_estrutural(slug, url_usado, classif)
        return None

    if usar_arquivo:
        resultado_arquivo = _tentar_fallback_wayback(slug, url_usado, seletores, nota)
        if resultado_arquivo is not None:
            return resultado_arquivo
    _registar_bloqueio(slug, url_usado, classif)
    return None


def _fetch_json_wayback(url_completo: str) -> dict:
    resp = requests.get(url_completo, timeout=10)
    resp.raise_for_status()
    return resp.json()


def _tentar_fallback_wayback(slug: str, url: str, seletores: dict, nota: str) -> dict | None:
    """Só chamado depois de TENTATIVAS_BLOQUEIO tentativas directas
    falharem. Devolve um resultado com `status: "ok_via_arquivo"` se
    existir snapshot Wayback recente (`wayback_fallback.decidir_estado_apos_bloqueio`)
    que o classificador aceite como OK, ou None se não houver — o chamador trata então como BLOQUEADO normal.
    Nunca escreve em `data/bloqueios.json`: modo arquivo não é a mesma
    coisa que bloqueado, e não deve contar como dia bloqueado na máquina
    de estados de fontes (`gerir_estado_fontes.py`)."""
    decisao = decidir_estado_apos_bloqueio(url, fetch_json=_fetch_json_wayback)
    if decisao["estado"] != "OK_VIA_ARQUIVO":
        # Sem isto, "sem snapshot recente" e "consulta ao Wayback nunca
        # sequer tentada" ficam indistinguíveis no log.
        log.info("%s: sem snapshot Wayback recente disponível — a manter BLOQUEADO", slug)
        return None

    snapshot = decisao["snapshot"]
    try:
        resp = requests.get(snapshot["url"], timeout=20)
        resp.raise_for_status()
    except Exception as exc:
        log.warning("%s: snapshot Wayback encontrado mas falhou a obter conteúdo: %s", slug, exc)
        return None

    # O arquivo guarda o que o robô dele recebeu — que pode ser a mesma
    # página de "Iniciar sessão" ou de erro que nos bloqueou a nós.
    classif = classificar_resposta(
        status_code=resp.status_code, corpo=resp.text, url_final=str(resp.url), config=_fonte_config(slug),
    )
    if classif.estado != Estado.OK:
        log.warning("%s: snapshot Wayback recusado (%s) — motivos: %s — a manter BLOQUEADO",
                    slug, classif.estado.value, classif.motivos)
        return None

    conteudo = _extrair_conteudo(resp.text, seletores)
    hash_payload = json.dumps(conteudo, sort_keys=True, ensure_ascii=False)
    resultado = {
        "url": url,
        "url_original": url,
        "data_acesso": datetime.now(timezone.utc).isoformat(),
        "status": "ok_via_arquivo",
        "modo": "arquivo",
        "data_snapshot": snapshot["timestamp"],
        "url_snapshot": snapshot["url"],
        "conteudo_extraido": conteudo,
        "hash_conteudo": hashlib.sha256(hash_payload.encode()).hexdigest(),
    }
    if nota:
        resultado["nota"] = nota

    log.warning(
        "%s: modo degradado OK_VIA_ARQUIVO — snapshot de %s (%s dia(s) atrás)",
        slug, snapshot["timestamp"], snapshot["dias_desde_snapshot"],
    )
    _registar_aviso(slug, f"modo_arquivo:snapshot={snapshot['timestamp']}:dias={snapshot['dias_desde_snapshot']}")
    _guardar_resultado(slug, resultado)
    return resultado


def _guardar_resultado(slug: str, resultado: dict) -> None:
    today = _hoje()
    daily_path = SCRAPED_DIR / f"{slug}_{today}.json"
    latest_path = SCRAPED_DIR / f"{slug}_latest.json"

    # Validação mínima de conteúdo
    conteudo = resultado.get("conteudo_extraido", {})
    chars = _conteudo_chars(conteudo)
    sem_resultados_dre = _e_pagina_sem_resultados_dre(conteudo)
    if chars < MIN_CHARS_CONTEUDO or sem_resultados_dre:
        if sem_resultados_dre:
            # Achado de 2026-08-30: distinto do ramo de caracteres abaixo —
            # esta página tem texto suficiente (141 chars, o próprio aviso
            # de erro do DRE) para nunca cair no limiar MIN_CHARS_CONTEUDO,
            # mas continua a ser zero conteúdo útil: a pesquisa de frase
            # exacta não encontrou nenhum acto. Ver comentário junto a
            # _MARCADOR_DRE_SEM_RESULTADOS.
            motivo = (f"pesquisa DRE sem resultados — página canónica de "
                      f"\"zero resultados\" do próprio DRE ({chars} caracteres)")
        else:
            motivo = f"conteúdo suspeito: apenas {chars} caracteres (mínimo {MIN_CHARS_CONTEUDO})"
        _registar_aviso(slug, motivo)
        # Achado de 2026-07-05: "conteúdo suspeito" (status "ok", sem sinal
        # de bloqueio, mas conteúdo extraído insuficiente — ex.: dre_psu,
        # 0 chars desde a criação da fonte, nunca detectado) ficava só
        # neste log, sem nunca contar para a máquina de estados de
        # gerir_estado_fontes.py nem gerar Issue — uma fonte podia ficar
        # "OK" e inútil indefinidamente. Reutiliza _registar_bloqueio (a
        # mesma infra-estrutura testada de fonte-bloqueada, 3 dias
        # consecutivos → Issue, fecho automático ao recuperar) em vez de
        # criar uma máquina de estados paralela.
        _registar_bloqueio(
            slug, resultado.get("url", ""),
            SimpleNamespace(motivos=[motivo], chars_uteis=chars),
        )
        # Guardar o ficheiro diário mesmo assim (para auditoria), mas NÃO actualizar latest
        resultado["aviso"] = motivo
        with open(daily_path, "w", encoding="utf-8") as f:
            json.dump(resultado, f, ensure_ascii=False, indent=2)
        log.warning("%s: latest NÃO actualizado — %s", slug, motivo)
        return

    with open(daily_path, "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=2)
    log.info("Guardado: %s", daily_path)

    if latest_path.exists():
        try:
            old = json.loads(latest_path.read_text(encoding="utf-8"))
            if old.get("hash_conteudo") == resultado["hash_conteudo"]:
                log.info("%s: conteúdo idêntico ao latest — sem atualização", slug)
                return
        except json.JSONDecodeError as exc:
            # Benigno por desenho: o write a seguir substitui sempre o
            # ficheiro por dados frescos e válidos -- nunca fica um estado
            # corrompido no disco. Mas continua a ser um sinal de que algo
            # escreveu lixo em latest_path, por isso fica registado.
            log.warning("%s: %s ilegível (%s) — a sobrescrever com dados novos.", slug, latest_path.name, exc)

    with open(latest_path, "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=2)
    log.info("Atualizado latest: %s", latest_path)


# ── Fontes via HTTP simples (sem browser) ───────────────────────────────────────
# Para fontes cuja página real é acessível com um pedido simples (ver
# CLAUDE.md "SEG-SOCIAL — ESTRATÉGIA DE FETCH": confirmado num runner real
# para iefp_desemprego) — mais rápido e sem depender do Chromium.
_HEADERS_HTTP = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def scrape_http(fonte: dict) -> dict | None:
    url = fonte["url"]
    slug = fonte["slug"]
    nota = fonte.get("nota", "")
    log.info("A scrape (http): %s", url)

    config = _fonte_config(slug)
    classif = None
    resp = None

    for tentativa in range(1, TENTATIVAS_BLOQUEIO + 1):
        try:
            resp = requests.get(url, headers=_HEADERS_HTTP, timeout=30)
        except Exception as exc:
            log.warning("%s: erro de rede na tentativa %d/%d: %s", slug, tentativa, TENTATIVAS_BLOQUEIO, exc)
            classif = None
            if tentativa < TENTATIVAS_BLOQUEIO:
                time.sleep(random.uniform(ESPERA_MIN_S, ESPERA_MAX_S))
            continue

        classif = classificar_resposta(
            status_code=resp.status_code, corpo=resp.text, url_final=str(resp.url), config=config,
        )
        if classif.estado == Estado.OK:
            break

        log.warning("%s: tentativa %d/%d classificada como %s — motivos: %s",
                    slug, tentativa, TENTATIVAS_BLOQUEIO, classif.estado.value, classif.motivos)
        if resp.status_code in STATUS_DESAPARECIDO:
            break
        if tentativa < TENTATIVAS_BLOQUEIO:
            espera = random.uniform(ESPERA_MIN_S, ESPERA_MAX_S)
            log.info("%s: a aguardar %.0fs antes da próxima tentativa", slug, espera)
            time.sleep(espera)

    if classif is None:
        log.error("%s: falhou todas as %d tentativas por erro de rede", slug, TENTATIVAS_BLOQUEIO)
        _registar_falha_rede(slug, url)
        return None

    if classif.estado != Estado.OK:
        return _tratar_nao_ok(slug, url, fonte["seletores"], nota, classif)

    _limpar_bloqueio_hoje(slug)
    conteudo = _extrair_conteudo(resp.text, fonte["seletores"])
    resultado = {
        "url": url,
        "url_original": url,
        "data_acesso": datetime.now(timezone.utc).isoformat(),
        "status": "ok",
        "conteudo_extraido": conteudo,
    }
    if nota:
        resultado["nota"] = nota

    hash_payload = json.dumps(conteudo, sort_keys=True, ensure_ascii=False)
    resultado["hash_conteudo"] = hashlib.sha256(hash_payload.encode()).hexdigest()

    _guardar_resultado(slug, resultado)

    ano_detectar = fonte.get("detectar_ano")
    if ano_detectar and slug in MEGA_SLUGS_DATAS_RICAS:
        _detectar_datas_mega(slug, resp.text, conteudo, ano_detectar)
    elif ano_detectar and ano_detectar in resp.text:
        _registar_aviso(slug, f"ano_lectivo_detectado:{ano_detectar}")
        log.info("%s: ano lectivo %s detectado — pode haver novas datas", slug, ano_detectar)

    return resultado


# ── Main ───────────────────────────────────────────────────────────────────────

def _reportar_resultado(resultados: dict, slug: str, r: dict | None) -> None:
    if r and r.get("aviso"):
        # Conteúdo suspeito: a página respondeu mas não trouxe nada útil. Já
        # está em bloqueios.json (_guardar_resultado) — não é uma leitura.
        resultados[slug] = "suspeito"
        print(f"⚠ Conteúdo suspeito — {r['aviso']}")
    elif r:
        resultados[slug] = r.get("status", "ok")
        c = r.get("conteudo_extraido", {})
        if r.get("status") == "ok_via_arquivo":
            print(f"⚠ OK_VIA_ARQUIVO — snapshot de {r.get('data_snapshot')}")
        else:
            print(f"✓ OK — título: {c.get('titulo', '')[:80]}")
        print(f"  hash: {r.get('hash_conteudo', '')[:16]}…")
    else:
        resultados[slug] = "falhou"
        print("✗ Falhou")


# Código de saída quando nenhuma fonte foi lida, mas cada uma ficou registada
# em data/bloqueios.json ou data/fontes_mudou.json. Distinto de 1 (excepção não apanhada, ex.: o browser
# não abriu), em que nada ficou registado: só com 2 o pipeline pode continuar
# a actualizar o estado das fontes sem as marcar OK por engano.
SAIDA_TODAS_FALHARAM = 2


def codigo_saida(resultados: dict) -> int:
    """0 se pelo menos uma fonte foi lida (ok ou via arquivo; conteúdo
    suspeito não conta); senão SAIDA_TODAS_FALHARAM. Falhas parciais ficam com a máquina de estados."""
    if not resultados:
        return 0
    if any(v in ("ok", "ok_via_arquivo") for v in resultados.values()):
        return 0
    return SAIDA_TODAS_FALHARAM


def _registar_erro_inesperado(slug: str, url: str, exc: Exception, *, site_em_baixo: bool = False) -> None:
    """Um erro não previsto também é cegueira: sem entrada em
    data/bloqueios.json, gerir_estado_fontes.py marcava a fonte OK com
    `ultima_ok` de hoje (mesma classe de erro da issue #367)."""
    motivos = [MOTIVO_SITE_EM_BAIXO] if site_em_baixo else []
    motivos.append(f"erro inesperado: {type(exc).__name__}: {exc}"[:300])
    try:
        _registar_bloqueio(slug, url, SimpleNamespace(motivos=motivos, chars_uteis=0))
    except Exception:
        log.exception("%s: não foi possível registar o erro em %s", slug, BLOQUEIOS_PATH)


def _fechar_paginas(context) -> None:
    for page in list(context.pages):
        _fechar_sem_falhar(page)


def _fechar_grupo(context, perfil) -> None:
    """Um fecho que falha nunca interrompe os grupos seguintes."""
    log.info("A fechar páginas e contexto (perfil=%s)", perfil)
    if context is not None:
        try:
            _fechar_paginas(context)
            context.close()
        except Exception as exc:
            log.warning("Fecho do contexto falhou (perfil=%s): %s", perfil, exc)
    log.info("Contexto fechado (perfil=%s)", perfil)


def main() -> int:
    from playwright.sync_api import sync_playwright

    resultados = {}

    fontes_http = [f for f in FONTES_PLAYWRIGHT if _fonte_config(f["slug"]).metodo == "http"]
    fontes_pw = [f for f in FONTES_PLAYWRIGHT if _fonte_config(f["slug"]).metodo != "http"]

    # ── HTTP simples (sem browser) ───────────────────────────────────────────
    for fonte in fontes_http:
        print(f"\n{'='*60}")
        print(f"[HTTP] {fonte['slug']} — {fonte['url']}")
        print("=" * 60)
        try:
            r = scrape_http(fonte)
            _reportar_resultado(resultados, fonte["slug"], r)
        except Exception as exc:
            resultados[fonte["slug"]] = f"erro: {exc}"
            log.exception("Erro inesperado em %s", fonte["slug"])
            print(f"✗ Erro: {exc}")
            _registar_erro_inesperado(fonte["slug"], fonte["url"], exc)

    # ── Playwright ────────────────────────────────────────────────────────────
    # Agrupadas por perfil de browser (_perfil_fonte) — por omissão todas
    # partilham o mesmo perfil de sempre (um único context, como antes
    # desta secção); só uma fonte com entrada em _PERFIL_POR_SLUG abre um
    # context à parte, com um perfil diferente.
    grupos: dict[PerfilBrowser, list[dict]] = {}
    for fonte in fontes_pw:
        perfil = _perfil_fonte(fonte["slug"])
        grupos.setdefault(perfil, []).append(fonte)
    sites = SitesEmBaixo()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
            ],
        )

        for perfil, fontes_grupo in grupos.items():
            log.info("A abrir contexto do browser (perfil=%s)", perfil)
            context = None
            try:
                context = _criar_context(browser, perfil)

                for fonte in fontes_grupo:
                    print(f"\n{'='*60}")
                    print(f"[Playwright] {fonte['slug']} — {fonte['url']} (perfil={perfil})")
                    print("=" * 60)
                    try:
                        # scrape_playwright pode ter trocado de página.
                        page = context.pages[-1] if context.pages else context.new_page()
                        r = scrape_playwright(page, fonte, sites)
                        _reportar_resultado(resultados, fonte["slug"], r)
                        if r is None:
                            _fechar_paginas(context)  # pode ter caído: a fonte seguinte abre outra
                    except Exception as exc:
                        resultados[fonte["slug"]] = f"erro: {exc}"
                        log.exception("Erro inesperado em %s", fonte["slug"])
                        print(f"✗ Erro: {exc}")
                        _registar_erro_inesperado(fonte["slug"], fonte["url"], exc)
                        _fechar_paginas(context)
            except Exception as exc:
                # O contexto nem abriu: nenhuma fonte do grupo correu.
                log.exception("Contexto do browser falhou (perfil=%s)", perfil)
                for fonte in fontes_grupo:
                    if fonte["slug"] not in resultados:
                        resultados[fonte["slug"]] = f"erro: {exc}"
                        _registar_erro_inesperado(fonte["slug"], fonte["url"], exc)
            finally:
                _fechar_grupo(context, perfil)

        try:
            browser.close()
        except Exception as exc:
            log.warning("Fecho do browser falhou: %s", exc)

    # ── DRE — estado manual ───────────────────────────────────────────────────
    dre_status = {
        "status": "manual",
        "nota": (
            "O DRE não tem feed público acessível nos runners GitHub Actions — "
            "verificação de nova legislação é feita manualmente em https://dre.pt "
            "quando o validador de conteúdo detecta mudanças nas fontes principais"
        ),
        "data": _hoje(),
    }
    dre_status_path = SCRAPED_DIR / "dre_status.json"
    dre_status_path.write_text(json.dumps(dre_status, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n[DRE] Estado manual registado em dre_status.json")

    print(f"\n{'='*60}")
    print("RESUMO")
    print("=" * 60)
    icones = {"ok": "✓", "ok_via_arquivo": "⚠", "suspeito": "⚠"}
    for slug, estado in resultados.items():
        icone = icones.get(estado, "✗")
        print(f"  {icone} {slug}: {estado}")

    ok = sum(1 for v in resultados.values() if v in ("ok", "ok_via_arquivo"))
    print(f"\n{ok}/{len(resultados)} fontes scraped com sucesso.")
    return codigo_saida(resultados)


if __name__ == "__main__":
    sys.exit(main())
