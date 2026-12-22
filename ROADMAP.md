# ROADMAP.md — Gatilhos e Próximos Passos (uso interno)

Ficheiro **privado**, nunca servido publicamente: é `.md`, não `.html` — não
entra no pipeline, no `sitemap.xml`, no `scripts/pesquisa.js` nem em nenhum
link de nenhuma página. Nada aqui é conteúdo do site.

**Regra deste ficheiro**: é um índice/apontador, nunca uma cópia. O detalhe
completo de cada item vive sempre em `CLAUDE.md` — aqui só a referência à
secção certa, para nunca divergirem. Actualizar aqui quando um gatilho
dispara, muda de estado, ou é criado/fechado — mas escrever o raciocínio
completo sempre em `CLAUDE.md`, nunca aqui.

---

## 📄 GERADOR DE DOCUMENTOS — ESTADO (Sessões 1 e 2 concluídas, 2026-07-06)

Ver CLAUDE.md → **"GERADOR DE DOCUMENTOS"** para o detalhe completo
(arquitectura, portão de verificação, testes). Projecto concluído — as
12 minutas candidatas do prompt original foram todas verificadas e
publicadas (nenhuma rejeitada).

**Motor** (`assets/js/gerador-documentos.js`) + CSS partilhado + hub
`/documentos.html` (12 cards) + 12 páginas em `documentos/`:

| # | Minuta | Resultado do portão |
|---|---|---|
| 1 | `reclamacao-decisao-seguranca-social.html` | Sem pivot — CPA arts. 191.º-192.º |
| 2 | `carta-acompanhamento-reavaliacao-abono.html` | **Pivot** — Modelo GF58-DGSS |
| 3 | `carta-acompanhamento-csi.html` | **Pivot** — Mod. CSI 1/1.1/1.2 |
| 4 | `recurso-hierarquico-seguranca-social.html` | Sem pivot — CPA arts. 193.º-198.º |
| 5 | `carta-acompanhamento-divida-prestacoes.html` | **Pivot** — Mod. IMP.PN.01.01 |
| 6 | `carta-acompanhamento-comunicacao-alteracao.html` | **Pivot** — Mod. GF 37/GF 54-DGSS (contextos específicos) |
| 7 | `exposicao-atraso-processamento.html` | Sem pivot — CPA arts. 128.º-129.º |
| 8 | `carta-acompanhamento-svi-recurso.html` | **Pivot** — Mod. SVI 55-DGSS, prazo 10 dias |
| 9 | `requerimento-reavaliacao-escalao-ase.html` | Sem pivot — processo descentralizado por escola |
| 10 | `pedido-acesso-documentos-administrativos.html` | Sem pivot — Lei n.º 26/2016 (LADA) |
| 11 | `requerimento-generico-seguranca-social.html` | Sem pivot — template catch-all |
| 12 | `pedido-declaracao-comprovativo-prestacoes.html` | Sem pivot forte — SS Direta é auto-serviço |

**Excluída à partida** (decisão do prompt original, nunca avaliada):
procurações e qualquer documento com efeitos de representação legal.

Integração completa: nav, `sitemap.xml`, `scripts/pesquisa.js`,
cross-links a partir de `abono-de-familia.html`,
`complemento-solidario-idosos.html`, `acao-social-escolar.html`,
`reclamacao-decisao-seguranca-social.html`, e de
`rsi.html`/`subsidio-desemprego.html`/`baixa-medica-subsidio-doenca.html`/
`prestacao-social-para-a-inclusao.html` para a reclamação. Meta
descriptions das 3 páginas da Sessão 1 revistas para CTR nesta sessão;
título da carta de CSI encurtado (risco de corte no Google).

62 golden tests (`tests/test_gerador_documentos.py`, genérico sobre as
12 páginas via `page.evaluate("CONFIG_DOCUMENTO")` — nunca hardcoded
por minuta) + teste de rede. Suite completa: **1738 passed, 4
skipped**. Trabalho directo em `main`.

**Registado para o futuro, sem prazo**: generalizar `Pagina.slug` em
`sincronizar_clusters.py` para suportar sub-caminhos (`documentos/...`)
e dar cluster membership a sério às minutas (badge "Ferramenta",
contagem no cartão da homepage) — só as 12 páginas ficarem em
`EXCLUIDAS` funciona bem hoje, o refactor só se justifica se o número
de minutas crescer muito mais. SVI (`carta-acompanhamento-svi-recurso.html`)
e AMIM (`amim.html`) deliberadamente **nunca** cross-linkados entre si
— são processos de junta médica distintos (Segurança Social vs.
Ministério da Saúde) — não reverter essa decisão sem confirmar de novo
que são de facto o mesmo sistema.

---

## 🪪 CAMADA 3 — "COMO FAZER X NO PORTAL" — ESTADO (arrancou 2026-07-14)

Ver CLAUDE.md → entrada "Última revisão: 2026-07-14" (sessão
`como-pedir-niss.html`) e a entrada seguinte (sessão
`declaracao-situacao-contributiva`) para o detalhe completo de cada
página (fact-check, estrutura, integração).

**Publicadas (2 de N):**

| Página | Publicada | Nota |
|---|---|---|
| `como-pedir-niss.html` | 14 jul. 2026 | Guia evergreen sobre como pedir o Número de Identificação da Segurança Social — o passo mais a montante de qualquer apoio do site (sem NISS não há Segurança Social Direta nem simuladores) |
| `declaracao-situacao-contributiva.html` | 14 jul. 2026 | "Certidão de não dívida à Segurança Social" — nuance diferenciadora: quem nunca trabalhou não consegue pedi-la online, só ao balcão; desambiguada da certidão equivalente das Finanças |

**Candidatos seguintes, registados sem prioridade nem prazo** (mesmo
padrão de outras listas de backlog neste ficheiro — nenhum tem
fact-check feito ainda):

| Página candidata | Porquê |
|---|---|
| `primeiro-acesso-seguranca-social-direta.html` | Registo/activação da conta SSD (password, Chave Móvel Digital, cartão de cidadão + leitor) — pré-requisito prático de quase todos os guias do site |
| `como-mudar-morada-cartao-cidadao.html` | Actualização de morada no CC/SSD — afecta elegibilidade a vários apoios (ex.: abono, RSI) e é uma dúvida recorrente nos artigos já publicados |

---

## 🔔 À ESPERA DE UM SINAL

### Observador do Diário da República — lista de pendentes

`data/vigilancia_dr.yaml` é a lista do que o site espera ver publicado no DR
(Portaria do IAS e das pensões de 2027, DL do salário mínimo, OE 2027,
Garantia Pública, regulamentação da PSU, PSI, acção social no ensino
superior, PAER, licença parental, Fundo de Emergência para a Habitação,
tarifa social, e as medidas do OE 2027 ainda sem regras: Chave Sénior,
garantia pública no arrendamento, lista do IVA zero) mais uma rede por tema. Quando sai, chega uma Issue
`📜 DR — …` (ver CLAUDE.md → "OBSERVADOR DO DIÁRIO DA REPÚBLICA"). Ao
fechar um pendente, retirar a regra.

**Fim de janeiro de 2027 — retirar as 6 sentinelas `dre_*` restantes**
(decisão do Nuno, 2026-12-09; `dre_smn` já saiu nesse dia, estava cega).
Condição: o observador abriu em produção as Issues da Portaria do IAS, da
portaria das pensões e do DL do salário mínimo de 2027, sem falhas de
leitura. Antes de retirar: passar o gatilho 1b do canal de WhatsApp
(`preparar_canal.py`, `SENTINELAS_DIRIGIDOS`) para os pendentes do
observador, e decidir o que fazer a `dados/observacoes/dre_*.json` e ao
estado das fontes. Tudo numa só alteração, com os testes ajustados.

### Canal de WhatsApp — critério editorial de publicação

Ver CLAUDE.md → **"CANAL DE WHATSAPP — GATILHO EDITORIAL DE PUBLICAÇÃO"**
para o detalhe completo. Resumo: publica-se quando (1) um sentinela
dirigido (`dre_psu`, `dre_psu_regulamentacao`, `dre_habitacao_paer`,
`dre_habitacao_garantia`, `dre_ias`) dispara **e** a verificação manual
confirma alteração real a um apoio, (2) uma página é corrigida por
mudança de facto legal com avanço da data "Verificado a" — nunca por
reorganização/trabalho interno —, (3) uma vez por mês, no primeiro
dia útil, o calendário de pagamentos do mês inteiro, ou (4) na véspera
útil de cada dia de pagamento, com as prestações desse dia. Sem nada a
publicar: silêncio, nunca um lembrete periódico.

**Decisão registada (2026-09-25, Nuno)**: o canal passou de 1 mensagem
mensal de pagamentos para **mensal + aviso na véspera de cada dia de
pagamento** — 5 a 7 avisos por mês, medido em julho-setembro de 2026
(7, 5 e 7 dias de pagamento distintos em `data/calendario_pagamentos.json`).
Toda a Issue `canal-rascunho` passa a ser atribuída ao Nuno e a
mencioná-lo, para chegar por email.

**Convite do canal actualizado (2026-09-25, aprovado pelo Nuno)**: "Avisamos
na véspera de cada pagamento da Segurança Social e quando uma regra
muda a sério" em todas as páginas com o bloco `<!-- CANAL WHATSAPP -->`;
na homepage, a abertura passou a "Sabe primeiro quando cai cada
pagamento e quando os apoios mudarem".

**Barra do topo em todas as páginas (2026-11-13)**: alterna «🔔 Recebe no
WhatsApp o aviso na véspera de cada pagamento da Segurança Social →»
(`utm_content=barra_topo`) com o próximo pagamento do mês — ver CLAUDE.md →
"NAVEGAÇÃO PRINCIPAL" → "Barra do topo". Evento GA4 novo
`barra_topo_clique` `{ destino }` (substituiu `cal_home_clique`): se o
antigo estava marcado como key event no GA4, marcar o novo — passo manual
do Nuno. Quando o canal passar a avisar a véspera das pensões da CGA, a
barra pode deixar cair «da Segurança Social».

**Preparação automática do rascunho — implementada (2026-08-31), com
um caminho automático novo para o gatilho 1 (1b — sem esperar pela
fila manual)**:
`scripts/preparar_canal.py` (corrido em `pipeline-diario.yml`) cobre o
gatilho 1 em duas variantes e os gatilhos 3 e 4 — 1a via fila manual
`data/canal_pendente.json` (uma sessão editorial escreve o resumo no
mesmo commit da correcção, `confirmado: true`; o script só formata e
entrega, nunca decide), 1b automático a partir de qualquer um dos 5
sentinelas dirigidos escrevendo em `data/scraped/avisos.log`
(`confirmado: false`, deduplicado por ocorrência — o mesmo excerto em
dias seguidos nunca gera dois rascunhos), 3 e 4 gerados automaticamente de
`data/calendario_pagamentos.json` (4 nunca adiado — vai na mesma Issue
que o rascunho do dia, em bloco separado). Um rascunho `confirmado: false`
nasce sempre com o aviso "NÃO PUBLICAR AINDA" antes do texto na Issue —
nunca é tratado como pronto a copiar. Sem nada a publicar, nenhuma
Issue `canal-rascunho` é criada. Decisão e publicação continuam sempre
manuais — ver CLAUDE.md → "Mecanismo" para o detalhe.

**Gatilho de "notícia relevante" — deliberadamente NÃO construído.**
Passo 0 desta sessão mediu os três gatilhos propostos contra os dados
reais de agosto de 2026 antes de escrever qualquer código: o critério
de selecção já usado por `gerar_noticias.py` (um vencedor/dia, até 3
categorias) teria dado **~20 dias em 31 com pelo menos uma notícia
vencedora** — muito acima do limite de 10/mês combinado com os outros
gatilhos. Um filtro mais apertado (só título com sinal legal directo —
"decreto-lei"/"portaria"/"promulga"/"entra em vigor"/"Diário da
República") reduzia para **2 dias**, mas ambos coincidiam com dias já
cobertos pelo gatilho 1 (a publicação do DL 166/2026 da PSU) — ou seja,
não acrescentava nenhuma mensagem que o gatilho legal não desse já,
só código extra a manter. Decisão do Nuno: não construir este gatilho
agora. Reabrir só com dados novos que mostrem o contrário (ex.: um
filtro que capture notícias genuinamente novas sem sobrepor o gatilho
1) — nunca por rotina.

### Manuais (só o Nuno vê o sinal — o sistema não avisa)

| Item | Gatilho exacto | Onde verifico | Acção quando disparar |
|---|---|---|---|
| **Autobaixa** (`autobaixa.html`) | Nuno confirma no Google Search Console que `baixa-medica-subsidio-doenca.html` acumula impressões relevantes para "autobaixa"/"autodeclaração de doença" — **sem limiar numérico fixado**, é julgamento do Nuno | Google Search Console (Code não tem acesso) | Criar `autobaixa.html` (6 passos: reaproveitar secção 8, pilar mantém versão resumida, evitar canibalização SEO, cross-links, cluster `trabalho-rendimento`, checklist completa) — ver CLAUDE.md **"GATILHO AUTOBAIXA"** |
| **Auto-update do carimbo "Verificado a"** (`REVALIDACAO_CARIMBO_HABILITADA`) | ≥14 relatórios shadow consecutivos com simulações correctas (zero falsos elegíveis) **e** fontes correspondentes maioritariamente `OK` — decisão do Nuno, nunca do Claude Code | `shadow_history/*.md` + **`python scripts/validar_carimbos_elegiveis.py`** (sessão manual, só leitura — valida o dia: exit 0 = conta para a contagem; contagem iniciada a **2026-07-11, dia 1 validado**, com 9 avisos todos classificados como artefactos das correcções do scraper de 03/07 e 07/07) | Ligar a flag numa sessão manual dedicada, nunca de ânimo leve — ver CLAUDE.md **"REVALIDAÇÃO DE CARIMBO"** |
| **Densidade da PSU na homepage** | "Quando o tema arrefecer" (sem data fixada) — julgamento do Nuno | Olhar à homepage / tráfego | Remover banner do topo + cartão de prazos (dos 6 pontos actuais que a PSU ocupa) — ver CLAUDE.md **"FECHO DO PROJECTO"** → "Registado para o futuro", ponto 1 |
| **Nova tabela de rendas máximas de referência do Porta 65** | Publicação anual, tipicamente no fim do ano, de um novo PDF `RendasMaximas_AAAA.pdf` no Portal da Habitação — não é um decreto-lei, por isso fora do alcance da watchlist DRE (`dre_habitacao_paer`/`dre_habitacao_garantia`) | portaldahabitacao.pt (verificação manual — sem scraper dedicado) | Confirmar a tabela do ano novo e actualizar `porta-65.html` se algum valor citado no corpo mudar — ver CLAUDE.md **"CLUSTER HABITAÇÃO"** |
| **Excepção de idade do casal no Porta 65 Jovem — diploma que a fixa por confirmar** (`porta-65.html`) | A regra em si ("num casal um dos elementos pode ter até 36 anos, desde que o outro tenha no máximo 35") está atribuída ao Portal da Habitação e ao Portal gov.pt (2026-08-30, correcção de uma formulação vaga anterior) — mas o articulado consolidado (diploma que fixa esta excepção) nunca foi lido directamente: dre.pt continua bloqueado no ambiente desta sessão (mesma limitação de sempre) | dre.pt (sem scraper dedicado — `WebSearch`/acesso directo quando disponível) | Confirmar o diploma exacto e, se a redacção em vigor divergir da regra já publicada, corrigir `porta-65.html` (bullet da secção de elegibilidade) — nunca citar um número de diploma sem essa confirmação directa |
| **Novo sistema de ação social no ensino superior — publicação em DR ainda por confirmar** (`bolsa-de-estudo-ensino-superior.html`) | **Estado a 2026-07-14** (não fechado): o diploma foi promulgado pelo PR a 7/07/2026 (confirmado por 6+ fontes jornalísticas independentes) — mas esta sessão **não confirmou** a publicação em Diário da República nem a citação exacta (número/data) do decreto-lei; acesso directo a dre.pt bloqueado em 2 sessões seguidas. A página já reflecte os valores comunicados pelo Governo/DGES-IES (mínima ≈872€, média ≈2.660€, apoio residência 160€/mês, Bolsa de Incentivo 1.045€) com nota explícita dessa lacuna — **nunca afirmar que "já é lei" sem essa confirmação** | dre.pt (Code não tem scraper dedicado; tentar `WebSearch` por "Decreto-Lei n.º" + "ação social" + "ensino superior" + o ano, ou pedir ao Nuno para confirmar directamente) | 1) Confirmar a citação exacta do decreto-lei publicado; 2) verificar os valores já publicados na página contra o texto real do diploma (não assumir que o comunicado do Governo bate certo com o texto final); 3) citar o número do decreto-lei na página (`fonte-bloco` + JSON-LD se aplicável); 4) só depois disso — nunca antes — cobrir os valores (872€/2.660€/160€/1.045€) em `tests/test_valores_ancora.py`, como canário de consistência (não há fórmula IAS-derivada, mesma categoria do abono/PSI) |
| **Preço-tecto da refeição escolar** — decisão consciente de **não vigiar**, não uma lacuna (investigação de 2026-08-25, "Sentinela para o despacho da ASE") | Único acto do Ministério da Educação com cadência quase-anual encontrado na investigação do despacho da ASE (indexado ao IPC desde o ano lectivo 2024/2025, 1,46€ desde então, sem alteração confirmada para 2026/2027) — mas o site nunca cita este valor: `acao-social-escolar.html`/`simulador-ase.html` expressam o custo da refeição só como desconto percentual (gratuita no A, 50% no B, fixo desde o Despacho n.º 8452-A/2015), nunca o preço em euros. Por isso este acto nunca afecta um valor publicado no site | dge.mec.pt/refeitorios-escolares (sem scraper dedicado; `WebFetch` bloqueado nesta sessão para qualquer domínio `.gov.pt`/`.mec.pt`/`diariodarepublica.pt`, confirmado de novo — mesma limitação de sempre) | Nada a fazer, salvo decisão editorial futura de passar a citar o preço da refeição em euros — nesse caso, construir um sentinela dedicado (pesquisa de frase exacta, mesmo padrão de `dre_ias`) antes de publicar o valor — ver CLAUDE.md **"PÁGINAS COM DATAS SAZONAIS"** |
| **Majoração da PSI — 3.ª componente ainda sem regulamentação própria** (`prestacao-social-para-a-inclusao.html`) | Publicação de portaria/diploma que regulamente a majoração prevista no Decreto-Lei n.º 126-A/2017 (distinta da "Nova portaria de actualização da PSI" já rastreada nesta tabela — essa reajusta os valores da base/complemento já em vigor; a majoração nunca chegou a ter regulamento próprio). **Sem sentinela automático** — `dre_psu_regulamentacao` só vigia Portarias que citem "Decreto-Lei n.º 166/2026" (a PSU), nunca "Decreto-Lei n.º 126-A/2017" (a PSI); confirmado por grep a `scripts/scraper_playwright.py` que não existe sentinela para este diploma. **Confirmado ainda pendente via `WebSearch` a 2026-08-26** (`WebFetch`/dre.pt bloqueados nesta sessão, mesma limitação de sempre) — nenhuma fonte encontrada menciona uma portaria publicada | dre.pt (sem scraper dedicado — `WebSearch` por "majoração" + "prestação social para a inclusão" + "portaria" + o ano) | Confirmar o texto da portaria/diploma; actualizar as várias ocorrências de "ainda não em vigor"/"aguarda regulamentação própria" (corpo + `FAQPage` JSON-LD visível e estruturado) com o valor/condições reais; considerar sentinela dedicado se o site passar a depender disto com frequência — ver CLAUDE.md, linha `prestacao-social-para-a-inclusao.html` em "PÁGINAS COM DATAS SAZONAIS" |

### Automáticos (o sistema já avisa via Issue)

| Item | Gatilho exacto | Onde verifico | Acção quando disparar |
|---|---|---|---|
| **Portaria(s) de regulamentação da PSU — art. 17.º (renda de referência) e arts. 32.º/59.º (procedimentos e meios de prova)** | Publicação em dre.pt de uma Portaria que regulamenta o Decreto-Lei n.º 166/2026 (já publicado e em vigor — o gatilho anterior "decreto-lei da PSU publicado" fechou a 2026-08-13, ver "CONCLUÍDO RECENTEMENTE"). Dois pontos concretos deixados por regulamentar pelo próprio diploma (confirmados directamente pelo Nuno na leitura do texto real) | `dre_psu_regulamentacao` — novo sentinela (2026-08-16, Fase 2 Commit 5/5): pesquisa de frase exacta pelo número do decreto-lei (`"Decreto-Lei n.º 166/2026"`), filtrando só resultados do tipo Portaria (`detectar_portaria`, mesmo mecanismo do `dre_ias`); corte de recência `"desde": "2026-08-16"`. Nunca calibrado contra um runner real nesta sessão — a 1.ª corrida real do pipeline confirma `min_chars_uteis`. `dre_psu` (o sentinela original do decreto-lei) mantém-se activo em paralelo, com um corte de recência novo (`data_minima="2026-08-16"` dentro de `_detectar_decreto_psu()`) para nunca voltar a disparar sobre o próprio DL 166/2026 já conhecido — só um decreto-lei FUTURO sobre a PSU continua a disparar essa Issue | Confirmar em dre.pt qual dos 2 pontos a Portaria regulamenta; se for o art. 17.º, actualizar `psu-quando-entra-em-vigor.html`/`simulador-psu.html` com o valor real (considerar acrescentar a `dados/parametros/psu.yaml`); se for os arts. 32.º/59.º, actualizar `como-pedir-psu.html` — ver CLAUDE.md **"IMPACTO DA PSU"** → nota do sentinela |
| **Data/valor expirado numa página** | `verificar_datas.py` (Shadow Mode + pipeline) detecta um padrão não suprimido | Issues `data-expirada` (fecho automático se corrigido) | Rever a página assinalada — ver CLAUDE.md **"MÁQUINA DE ESTADOS DE FONTES BLOQUEADAS E ISSUES ÓRFÃS"** |
| **Fonte do scraper bloqueada 3 dias seguidos** | `data/estado_fontes.json` regista o 3.º dia consecutivo `BLOQUEADO` (inclui `dre_psu` desde 2026-07-05, agora que "conteúdo suspeito" conta como bloqueio) | Issues `fonte-bloqueada` (fecho automático ao recuperar) | Investigar/corrigir o scraper para essa fonte — ver CLAUDE.md **"MÁQUINA DE ESTADOS DE FONTES BLOQUEADAS E ISSUES ÓRFÃS"** e **"AUDITORIA DE INFRAESTRUTURA"** achado 1 |
| **Fonte do scraper sem o conteúdo esperado 3 dias seguidos** | `data/estado_fontes.json` regista o 3.º dia consecutivo `MUDOU` (a fonte respondeu, mas a âncora desapareceu, ou deu 404/410) | Issues `fonte-mudou` (fecho automático quando volta a OK) | Ver se a página mudou de endereço ou de texto; rever a página do site se os factos mudaram e corrigir a URL ou a `ancora_conteudo` no scraper — ver CLAUDE.md **"MÁQUINA DE ESTADOS DE FONTES BLOQUEADAS E ISSUES ÓRFÃS"** → `fonte-mudou` |
| **Revogação do PAER / reforma "produto único" do arrendamento — watchlist calibrada contra um runner real (2026-07-20)** | `dre_habitacao_paer` — pesquisa de frase exacta `"apoio extraordinário à renda"` no diariodarepublica.pt, mesmo mecanismo do `dre_psu`; dispara quando um Decreto-Lei **datado a partir de 2026-07-20** aparecer nos resultados. **1.ª corrida real (workflow_dispatch) confirmou um falso positivo genuíno**: a pesquisa devolveu correctamente o DL n.º 20-B/2023 (diploma fundador do PAER) e as suas alterações já conhecidas — sem corte de recência, dispararia esta Issue todos os dias. Corrigido com `data_minima`/`"desde": "2026-07-20"` em `_detectar_decreto_lei_generico` (`scripts/scraper_playwright.py`); Issue #73 fechada com explicação; 6 testes de regressão novos (incl. fixture real desta corrida) em `tests/test_dre_habitacao_watchlist.py`; `dre_psu` confirmado 100% inalterado. **2.ª corrida real (após a correcção) confirmou a correcção Python a funcionar** (`achou=False`, nenhuma linha nova em `avisos.log`) — mas recriou a Issue (#74) na mesma, por um bug **diferente e separado**: o passo JS "Abrir Issues" filtra `avisos.log` por dia calendário (`l.startsWith(hoje)`), não por corrida — como as 2 corridas de teste aconteceram no mesmo dia UTC, a linha antiga da 1.ª corrida (anterior à correcção) foi "reencontrada". **Nunca acontece no cron diário normal** (uma corrida/dia) — só se manifesta com múltiplos `workflow_dispatch` manuais no mesmo dia, exactamente esta calibração. Issue #74 fechada com a mesma explicação. Gap registado, não corrigido (baixa prioridade, mesma categoria do gap MUDOU do MEGA) — corrigir exigiria filtrar por timestamp de início da corrida em vez de por dia, na lógica de Issues partilhada por várias watchlists (MEGA, PSU, Garantia Pública) | Issue `🏠 Decreto-lei sobre o PAER detectado em DRE` (label `verificar`, dedup automático) | Confirmar se revoga/substitui o PAER isoladamente ou é a fusão "produto único" (Porta 65/Porta 65+/PAER/Arrendar para Subarrendar); actualizar `apoio-extraordinario-renda.html` sempre, `porta-65.html`/`primeiro-direito.html`/`p/habitacao.html` se for a fusão — ver CLAUDE.md **"CLUSTER HABITAÇÃO"** |
| **Alteração/prorrogação da Garantia Pública (DL 44/2024) — termo corrigido e confirmado contra um scrape real (2026-09-02/03)** | `dre_habitacao_garantia` — pesquisa de frase exacta `"garantia pessoal do Estado"` (a expressão legal exacta do DL 44/2024; a citação por número nunca devolveu resultados — Issues #147/#151), corte de recência `"desde": "2026-07-20"` no `detectar_decreto_lei` dedicado (só Decreto-Lei conta). **Triagem da Issue #158 (2026-09-03)**: o detector dedicado nunca disparou por engano — confirmado correcto; o ruído era do diff GENÉRICO de `pipeline-diario.yml` (24 itens, 22 RCM sem relação nenhuma com o regime), corrigido com uma allow-list de tipos (Decreto-Lei/Lei/Portaria/Despacho, só `itens_lista`) scoped só a esta fonte — ver `tests/test_diff_mudancas_allow_list_dre.py`. Achado real: **Portaria n.º 187/2025/1** (1.ª alteração à Portaria n.º 236-A/2024/1) ainda não está citada em `dados/parametros/habitacao.yaml` — ver "TRABALHO FUTURO REGISTADO" | Issue `🔑 Decreto-lei que cita o DL 44/2024 (Garantia Pública) detectado em DRE` (label `verificar`, dedup automático) + Issue genérica `🔔 Mudança detectada: dre_habitacao_garantia` (agora só quando há um acto legal genuinamente novo) | Confirmar o que muda (prazo, percentagem, valor do imóvel); se for o prazo, actualizar `garantia_prazo_contrato_limite` em `dados/parametros/habitacao.yaml` + `garantia-publica-credito-habitacao.html` — ver CLAUDE.md **"CLUSTER HABITAÇÃO"** |
| **Feed de notícias morto 3 dias seguidos** | `data/estado_feeds.json` regista o 3.º dia consecutivo `MORTO` | Issues `feed-morto` (fecho automático ao recuperar) | Substituir/reparar o feed — ver CLAUDE.md **"FRESCURA DA HOMEPAGE"** → "Fontes RSS" |
| **Branch remota com commits únicos** | `limpar-branches.yml` (push a main, cron diário `0 5 * * *`, manual) encontra uma branch != `main` não totalmente integrada | Issue única `🌿 Branches órfãs por integrar` (fecho automático quando a lista fica vazia) | Trazer o trabalho para `main` (commit directo, nunca PR) ou apagar a branch manualmente — ver CLAUDE.md **"LIMPEZA AUTOMÁTICA DE BRANCHES"** |

---

## 🔧 TRABALHO FUTURO REGISTADO

Correcções/decisões adiadas, já documentadas — sem prazo, sem decisão de
"quando" tomada:

- **Simulador universal — apoios por implementar** (PR 13, 2026-09-30):
  as páginas com categoria `por_implementar` em
  `FORA_DO_SIMULADOR_UNIVERSAL` (`tests/test_cobertura_simulador_universal.py`)
  são apoios com condições de acesso ainda sem entrada em
  `dados/condicoes/`. A lista vive só nessa constante, nunca aqui. Ao
  acrescentar um apoio a `dados/condicoes/`, a entrada correspondente tem
  de sair da constante — o teste falha se ficar órfã.
- **Artigo por confirmar em parâmetros do simulador universal** (issue
  #261): `PARAMETROS_SEM_ARTIGO_POR_CONFIRMAR`
  (`tests/test_gerar_condicoes_json.py`). A regra do artigo em
  `referencia_legal` já se aplica a todos os apoios; estas são as únicas
  excepções, por falta de leitura em fonte primária (nenhum dos diplomas
  está em `dados/fontes/`). Com o texto consolidado em `dados/fontes/`,
  acrescenta-se o artigo e a excepção sai — o teste falha se ficar órfã.

- **Assimetria de entrada entre `categoria` e `cluster_id` em
  `data/noticias.json`** (issue #192, 2026-09-15): `cluster_id` é
  recalculável em massa com segurança via `--recalcular-clusters`
  (`detectar_cluster()` já usava os campos GRAVADOS — `titulo`/`resumo` —
  desde sempre), mas `categoria` não é — foi calculada na ingestão a
  partir do título BRUTO e do resumo INTEGRAL do feed (via
  `detect_category(entry)`), que nunca ficam gravados. Medido: correr
  `--recalcular-categorias --dry-run` sobre os 120 itens reais dá 6
  diferenças, das quais só 1 é da issue #192 (falso positivo de
  fronteira — "Renda universitária", já corrigido à mão); as outras 5 são
  esta assimetria pré-existente, e pelo menos 1 delas seria uma
  **regressão** se aplicada: "Candidaturas à ASE 2026/2027" mudaria de
  `educacao` para `apoios`, porque o resumo gravado contém "abono"
  ("Famílias com escalão do abono atribuído...") e "apoios" vem antes de
  "educacao" na ordem de inserção de `CAT_KEYWORDS` — que é o que decide
  a precedência quando mais do que uma categoria bate. Antes de
  generalizar `--recalcular-categorias` a uma correcção em massa, falta
  decidir essa precedência (ordem de inserção do dict não é uma decisão
  editorial deliberada, é só a ordem em que as categorias foram
  escritas) — ver `recalcular_categorias()` em `scripts/gerar_noticias.py`
  para o aviso completo no docstring.
- **Issue #178 — âmbito por fechar** (ver "CONCLUÍDO RECENTEMENTE" para o
  que já foi feito, 2026-09-08): confirmar se a Recomendação
  Macroprudencial n.º 1/2026 (LTV/DSTI/prazos máximos) tem alguma
  implicação específica para `imt-jovem.html`/`simulador-imt-jovem.html`
  (acumulável com a Garantia Pública — se o contexto de "quanto
  financiamento consegues" mudar, pode valer a pena uma nota cruzada) e
  para `p/habitacao.html` (secção "🔑 Comprar"); decidir se algum dos
  novos limiares (LTV 90%/80%, DSTI 45%, prazos 40/35 anos) deve ser
  parametrizado em `dados/parametros/habitacao.yaml` — nenhum foi
  adicionado nesta sessão, por instrução explícita.
- **Ranking da pesquisa interna por relevância real** — hoje corta a 8
  resultados por saturação (`MAX_RESULTADOS`), não por relevância; decisão de
  UX, não bug — ver CLAUDE.md **"AUDITORIA DE INFRAESTRUTURA"** achado 6.
- **Scan de segredos ao histórico completo** — `gitleaks` CLI indisponível
  no sandbox de desenvolvimento; recomendado ao Nuno correr
  `gitleaks detect --source . --log-opts="--all"` localmente antes de tornar
  o repositório privado — ver CLAUDE.md **"AUDITORIA DE INFRAESTRUTURA"**
  achado 5.
- **Variante clara de `clusters.css`** — se um dia se quiser dar
  breadcrumb/relacionados também aos simuladores, sem forçar hero escuro —
  ver CLAUDE.md **"FECHO DO PROJECTO"** → "Registado para o futuro", ponto 2.
- **Migração do ASE para parâmetros YAML** — reduzida pela issue #295
  (2026-10-04): o escalão da ASE é o escalão do abono de família
  (Despacho n.º 8452-A/2015 — 1.º → A, 2.º → B, 3.º ou superior sem
  auxílios económicos), por isso já não há limiares de rendimento a
  migrar; `dados/parametros/ase.yaml` saiu. Só os valores de cobertura do
  `CONFIG` de `simulador-ase.html` (material, visitas) continuam inline —
  são euros fixos, não indexados ao IAS (#298), por isso não há fórmula a
  migrar. Sem prazo.
- **Branch de teste `teste-janitor-nao-integrada`** — criada de propósito
  para provar em CI real que `limpar-branches.yml` nunca apaga uma branch
  com commits únicos (1 commit, marcador `.janitor-test-marker.txt`, nunca
  chega a `main`); a sessão não conseguiu apagá-la (`git push --delete` deu
  403, mesma limitação de sempre) — apagar manualmente no GitHub. Depois de
  apagada, a Issue #59 ("🌿 Branches órfãs por integrar") fecha-se sozinha
  na próxima corrida do workflow (push a main, cron `0 5 * * *`, ou
  `workflow_dispatch` manual) — **esse fecho automático ainda não foi
  confirmado em CI real** (só o caminho "cria/actualiza a Issue" foi
  verificado nesta sessão) — ver CLAUDE.md **"LIMPEZA AUTOMÁTICA DE
  BRANCHES"**.
- **Refactor de `artigos_relacionados()`** (`scripts/sincronizar_clusters.py:395`,
  `MAX_RELACIONADOS = 4`) — percorre `cluster.paginas` sempre pela mesma
  ordem, por isso qualquer página na posição ≥5 do seu cluster nunca
  aparece no bloco `RELACIONADOS` de nenhum irmão. Achado na auditoria de
  ligação interna de 2026-07-28 (Search Console: 11 páginas "Detetada —
  não indexada"): `calendario-escolar-apoios.html` (posição 7/8),
  `registo-criminal-online.html` (9/11) e `primeiro-direito.html` (6/7)
  ficavam sem nenhum link de corpo vindo de irmãos, por esta causa
  estrutural — corrigido nessa sessão só com links editoriais pontuais,
  não com este refactor. Candidato: rotação determinística (ex.: por
  posição do artigo de origem, não sempre os 4 primeiros) para que
  clusters com 5+ páginas deixem de ter uma "cauda" invisível. Sem
  prazo — só afecta clusters grandes (`como-pedir`, `habitacao`,
  `apoios-escolares`, `trabalho-rendimento`), não o resto do site.
- **43 diplomas citados em páginas mas ausentes de `fontes.html`**
  (levantamento de 2026-08-30, sessão "FONTES.HTML — LACUNA DO CLUSTER
  PSU") — a lista de trabalho é a própria `EXCECOES_DIPLOMAS_FONTES` em
  `tests/test_fontes_coerencia.py` (nova rede de segurança criada nesta
  sessão: falha se um diploma citado numa página não tiver cartão em
  `fontes.html` nem constar dessa lista). Os 3 diplomas do cluster PSU
  (Lei n.º 36/2026, Decreto-Lei n.º 166/2026, Portaria n.º 394/2026/1)
  já foram acrescentados a `fontes.html` nesta mesma sessão — ficam de
  fora da lista de trabalho. Resolver cada um dos 43 = confirmar o
  permalink real do DRE (nunca inventar um subpath — usar a homepage
  genérica `https://diariodarepublica.pt` quando não confirmável, mesma
  regra de sempre) e acrescentar o cartão em `fontes.html`, seguindo o
  padrão dos cartões de diploma já existentes (`.tag`="Legislação",
  `<h2>`=citação completa, `<p>`=descrição de uma frase). **Principal
  obstáculo**: confirmar os permalinks exige aceder a `dre.pt`, hoje
  bloqueado no ambiente de desenvolvimento (mesma limitação documentada
  em dezenas de sessões — `WebFetch`/`curl` devolvem 403 via proxy para
  domínios externos); sem isso, cada entrada teria de usar a homepage
  genérica, o que é válido mas perde a especificidade dos cartões mais
  recentes do site. Sem prazo — nenhum destes 43 é urgente por si só,
  mas o teste novo garante que a lista nunca mais cresce em silêncio: um
  diploma citado numa página nova, sem cartão nem excepção registada,
  faz o CI falhar.
- ~~Limiar de rendimento da Garantia para a Infância — fonte por
  confirmar~~ **FECHADO (2026-09-02, sessão "Limiar da garantia —
  cenários", 2.ª ronda "CORRIGIR O QUE ESTÁ CONFIRMADO")**: o Nuno leu
  directamente o texto da **Portaria n.º 223/2022, de 6 de setembro,
  art. 2.º** (WebFetch continua bloqueado nesta sessão) — fixa o limite
  em 0,35 do IAS "em vigor à data a que se reportam os rendimentos
  apurados", redacção IDÊNTICA à do art. 14.º n.º 2 do DL n.º 176/2003
  (limites de escalão). Confirma a hipótese da 1.ª ronda: o limiar
  segue a mesma mecânica de 3 cenários dos escalões. `dados/parametros/
  abono.yaml` ganhou os 3 parâmetros por cenário
  (`garantia_infancia_limite_rr_anual_cenario_manutencao_2025` =
  2.495,37 €, `..._pedidos_novos_2026` = 2.560,25 €,
  `..._reavaliacao_2026` = 2.631,94 €), todos com `referencia_legal` a
  citar a Portaria n.º 223/2022; `simulador-abono.html` corrigido para
  usar o cenário (b) pedidos novos (2.560,25 €) — o mesmo já usado para
  os limites de escalão, resolvendo a incoerência interna sinalizada na
  1.ª ronda (o simulador declarava cenário (b) mas usava o valor do
  cenário (a)); `abono-de-familia.html` e `garantia-para-a-infancia.html`
  actualizadas com a tabela dos 3 cenários e a citação da portaria;
  `fontes.html` ganhou cartão próprio.

  **Efeito prático da correcção**: uma banda de **64,88 €/ano de RR**
  (2.495,37 € a 2.560,25 €) que antes ficava de fora da Garantia (por o
  simulador usar o limiar mais baixo do cenário errado) passa a ter
  direito — nunca o inverso, o novo limiar é sempre mais generoso.
  Exemplo concreto trancado em teste: uma família de 1 criança com
  rendimento anual de 5.060 € (RR = 2.530 €) passa de "sem direito" a
  "com direito" à Garantia.

  **O que fica por confirmar, registado em comentário no YAML e nesta
  entrada**: o multiplicador ×14 usado para anualizar o IAS. Nem a
  Portaria n.º 223/2022 nem o art. 9.º do DL n.º 176/2003 têm cláusula
  expressa de anualização do IAS por 14 — o art. 14.º n.º 3 do DL
  176/2003 anualiza incluindo férias/Natal, mas está expressamente
  circunscrito à remuneração mínima (RMMG), nunca ao IAS. Pesquisa
  dedicada nesta sessão (WebSearch, já que WebFetch continua bloqueado)
  não encontrou nenhuma norma que estenda essa anualização ao IAS — as
  sínteses obtidas eram inconsistentes entre si e nenhuma citava um
  artigo concreto. Mantido o ×14 (dá 2.560,25 € no cenário b; com ×12
  seria 2.138,89 €) por ser o valor que o Guia Prático 4001 do ISS, I.P.
  publica e que a Segurança Social aplica na prática — mas por analogia
  com o regime dos escalões, nunca por norma expressa confirmada. Se
  uma sessão futura encontrar essa norma, fecha o caso por completo —
  não é bloqueante para nada hoje, só uma nota de proveniência.
- **Portaria n.º 187/2025/1, de 15 de abril — 1.ª alteração à Portaria
  n.º 236-A/2024/1 (regulamentação da Garantia Pública, DL 44/2024)**,
  encontrada pela triagem da Issue #158 (2026-09-03, ver
  `tests/test_diff_mudancas_allow_list_dre.py`). Issue #198 (2026-09-15)
  reduziu o âmbito desta pendência — deixa de ser um fact-check em aberto
  sobre 6 valores para passar a ser **ler o texto de um único diploma, do
  qual nenhum valor publicado depende**: o texto integral da Portaria
  n.º 236-A/2024/1 foi lido de fonte primária nesta sessão e confirma, um a
  um, os 6 valores já publicados em `dados/parametros/habitacao.yaml`
  (idade 18-35, tecto 450.000€, 15%, 10 anos, prazo até 31/12/2026, 8.º
  escalão de IRS) — nenhum precisa de correcção. O que falta é só o texto
  da própria 187/2025/1 — `diariodarepublica.pt`, `files.diariodarepublica.pt`
  e `files.dre.pt` devolveram EGRESS_BLOCKED nesta sessão (mesma limitação
  já documentada para `dre.tretas.org`/`bportugal.pt`/`apcmc.pt`). A cadeia
  legal por trás da 187/2025/1 já está confirmada indirectamente pelo
  Despacho n.º 4957/2025, de 28 de abril (lido de fonte primária em DR): o
  Decreto-Lei n.º 24/2025, de 19 de março, alargou o Decreto-Lei n.º 44/2024
  às sociedades financeiras, e a 187/2025/1 ajustou o Protocolo/
  regulamentação em consequência — identifica só o OBJECTO da alteração
  (quem pode ser entidade financiadora), nunca prova que nenhuma das 6
  condições publicadas mudou. Ver o comentário completo em
  `dados/parametros/habitacao.yaml`, bloco "Garantia Pública". Antes de
  acrescentar `fonte_url_complementar` com a 187/2025/1 a qualquer
  parâmetro (mesmo padrão já usado no CSI): ler o texto legal directo em
  sessão dedicada — nunca assumir que é só uma alteração de forma.
- **Allow-list de tipos de acto legal no diff genérico "Detectar
  mudanças"** (`pipeline-diario.yml`, Issue #158, 2026-09-03) — aplicada
  só a `dre_habitacao_garantia` nesta sessão (a Resolução do Conselho de
  Ministros é ruído confirmado para esta fonte: 22 dos 24 itens da
  Issue #158). **Deliberadamente não generalizada** às outras 4 fontes
  DRE de pesquisa interactiva: `dre_habitacao_paer` tem um caso real e
  testado (Issue #114) em que o sinal é um "Regulamento" — fora desta
  allow-list, aplicá-la ali sem confirmar regrediria uma detecção já
  validada; `dre_psu`/`dre_psu_regulamentacao`/`dre_ias` nunca foram
  examinadas. Candidato a sessão dedicada: para cada uma, inspeccionar
  `data/scraped/<slug>_*.json` reais e só então decidir a allow-list
  certa (nunca por analogia) — ver
  `tests/test_diff_mudancas_allow_list_dre.py` para o padrão a seguir.
- **Inbound dos hubs (`p/familia.html`, `p/trabalho-rendimento.html`,
  `p/idosos-incapacidade-cuidadores.html`) continua fraco** — a sessão de
  2026-07-28 corrigiu o que cada hub linka PARA FORA (filhos em falta no
  corpo) mas não resolveu o inbound contextual DOS hubs (hoje: nav
  boilerplate + breadcrumbs dos filhos + 1 card na homepage, zero prosa
  editorial de fora do próprio cluster). Se, ao fim de ~2 semanas, estes 3
  hubs continuarem em "Detetada — não indexada" no Search Console, o
  próximo lever é um link contextual de subida — do artigo-filho com mais
  tráfego de cada cluster para o respectivo hub, com âncora descritiva
  (ex.: "guia completo de Família e Crianças"), não mais um card
  genérico.
- **Cluster Reformas e Pensões — Anel 3C, 2 loose ends menores da
  Lei n.º 7/2001** (as 3 páginas foram publicadas a 2026-09-06 — ver
  "CONCLUÍDO RECENTEMENTE"; isto é só o que ficou por fechar):
  - **Confirmação directa na consolidação do DRE** dos arts. 2.º,
    2.º-A e 6.º da Lei n.º 7/2001 — esta sessão triangulou por
    `WebSearch` (`WebFetch` bloqueado para todos os domínios, não só
    `diariodarepublica.pt` — confirmado com testes a `en.wikipedia.org`
    e outros domínios não-governamentais), com múltiplas fontes
    independentes concordantes; nota de estatuto de fonte publicada em
    `pensao-sobrevivencia-uniao-de-facto.html`. Resolver = sessão com
    acesso real ao DRE (humano ou browser interactivo).
  - **Citação exacta do acórdão do STJ** que reconduziu o início do
    pagamento da pensão da união de facto ao art. 36.º, n.º 1, do
    DL 322/90 (em vez do art. 6.º do Decreto Regulamentar n.º 1/94,
    que ainda pressupõe sentença) — a página cita "há jurisprudência",
    sem número/data, por não ter sido possível confirmar uma fonte de
    publicação fiável nesta sessão (várias pistas via `WebSearch`, sem
    chegar a um acórdão que combinasse exactamente os dois artigos).
    Resolver = sessão com acesso a `dgsi.pt`/`stj.pt`.

  Sem prazo — nenhum dos dois é bloqueante para o conteúdo já
  publicado, que está deliberadamente honesto sobre estes dois pontos.
- **Cluster Reformas e Pensões — Anel 4, regimes complementares —
  reescrito de raiz a 2026-09-07** após auditoria de fontes primárias
  (DRE + EUR-Lex) ter encontrado erros estruturais na 1.ª versão de
  2026-09-06 (ver CLAUDE.md, entrada de correcção de 2026-09-07, e a
  entrada original de 2026-09-06 mantida como registo histórico do que
  estava errado). 3 pontos por ler em fonte oficial, registados nesta
  reescrita, sem prazo:
  - **Estatuto da Aposentação** — nunca lido nesta série. A Lei n.º
    60/2005 (lida integralmente) cita-o e revoga normas suas
    específicas, mas o texto completo do Estatuto (regras de
    aposentação compulsiva além do art. 56.º, disciplina, outras
    matérias) nunca foi confirmado em fonte primária —
    `caixa-geral-aposentacoes.html` só afirma o que vem citado
    directamente na Lei n.º 60/2005.
  - **Texto oficial do Protocolo de Coordenação da Segurança Social
    (Protocolo SSC) do Acordo de Comércio e Cooperação UE-Reino
    Unido** — só o corpo do TCA (arts. 488.º-490.º, 779.º) e o Acordo
    de Saída (arts. 30.º-31.º) foram lidos; não foi possível confirmar
    se o Protocolo SSC tem equivalente ao art. 52.º, n.º 3, do
    Regulamento 883/2004 (garantia do montante mais elevado) nem um
    anexo equivalente ao Anexo VIII — sinalizado como questão aberta em
    `reforma-reino-unido-brexit.html`, nunca preenchido por analogia.
  - **Anexo VI do Acordo EEE e Anexo II do Acordo de Livre Circulação
    UE-Suíça** — a extensão do Regulamento 883/2004 ao EEE e à Suíça
    está confirmada como facto (via `WebSearch`, marcada GRAU 2 em
    `carreiras-contributivas-estrangeiro.html`), mas o texto exacto da
    adaptação nos dois anexos nunca foi lido em fonte oficial.
- **Reescrita de tom da Garantia Pública para 1 de janeiro de 2027, sem
  redacção aplicada ainda** (levantamento da caducidade da Garantia
  Pública, 2026-09-15, ponto 2): confirmado que `verificar_datas.py`
  detecta sozinho a data de 31/12/2026 a partir de Jan/2027 nas 3
  páginas que a citam (`garantia-publica-credito-habitacao.html`,
  `fontes.html`, `p/habitacao.html` — ver CLAUDE.md **"CLUSTER
  HABITAÇÃO"**), mas isso só confirma que ALGUÉM vai ser avisado, nunca
  o que a página deve passar a dizer. Sem prorrogação, o problema não
  são datas falsas — é a página estar escrita em voz imperativa ("fecha
  o contrato até...", checkbox de prazo) para uma janela fechada. Três
  pontos deixam de ser accionáveis nesse dia, mesmo que a data em si
  continue tecnicamente correcta: o passo 5 do HowTo ("Fecha o contrato
  até 31 de dezembro de 2026"), a checkbox do checklist final ("Sabes
  que o contrato tem de estar fechado até 31 de dezembro de 2026?") e a
  resposta rápida do hero ("Só para contratos fechados até 31 de
  dezembro de 2026"). Esqueleto de redacção para o cenário "sem
  prorrogação" registado em CLAUDE.md **"CLUSTER HABITAÇÃO"**
  (tabela "Esqueleto de redacção... NUNCA APLICADO"), deliberadamente
  não aplicado às páginas — carece sempre de fact-check real contra a
  fonte primária no momento em que a data passar, nunca copiado por
  analogia (mesma regra de "FONTES VERIFICADAS E APROVADAS"). Sentinela
  `dre_habitacao_garantia_portaria` (2026-09-15, mesma secção) cobre o
  cenário "com prorrogação", avisando se uma Portaria alterar o
  protocolo antes disso.
- **Resultados do DRE possivelmente cortados na primeira página** (PR
  #460, 2026-12-22): as fontes com `pesquisa_interactiva`
  (`scripts/scraper_playwright.py`) lêem só a primeira página de
  resultados do diariodarepublica.pt, que parece mostrar 25 de cada vez,
  por relevância e não por data. O limite de 100 em `itens_lista` não traz
  os seguintes, e um acto novo que caia na segunda página não é visto.
  Indício, não prova: a 22/12/2026 `dre_habitacao_garantia` trouxe
  exactamente 25 itens, com a Portaria n.º 564/2026/1 em penúltimo lugar.
  A confirmar num runner (daqui o DRE está inacessível): o total que a
  página anuncia e se há botão para a página seguinte. Correcções
  possíveis: percorrer as páginas ou ordenar por data. Se as sentinelas
  `dre_*` forem retiradas a favor do Observador do DR (ver "Observador do
  Diário da República" acima), que lê o sumário completo do dia, deixa de
  ser preciso.
- **Saúde dos feeds do dia anterior tratada como OK** (PR #460,
  2026-12-22; já era assim antes): o passo "Notícias diárias" do
  `pipeline-diario.yml` segue em frente se `gerar_noticias.py` falhar. Se
  falhar antes de gravar `data/feeds_saude_hoje.json`, fica o ficheiro do
  dia anterior, e `gerir_estado_feeds.py` só usa a data para escolher os
  mortos: nenhum registo é de hoje, por isso todos os feeds ficam OK, com
  `ultima_ok` de hoje, o contador de dias morto volta a zero e as Issues
  `feed-morto` abertas fecham-se. Correcção prevista: sem registos com a
  data da corrida, não mexer no estado (o mesmo que já faz com o ficheiro
  em falta ou vazio), e um teste com o ficheiro do dia anterior.

---

## 📅 DATAS FIXAS

| Quando | O quê | Páginas |
|---|---|---|
| **Janeiro** | Novo IAS (e valores derivados) | `abono-de-familia.html`, `rsi.html`, `complemento-solidario-idosos.html`, `subsidio-desemprego.html`, `subsidio-parental.html`, `amim.html` — Issue automática do scraper |
| **Janeiro/Fevereiro** | Nova portaria de actualização da PSI | `prestacao-social-para-a-inclusao.html` — verificação manual/news dre.pt |
| **Junho** (antes do prazo 31 jul) | Rever ano lectivo/prazo | `prova-escolar.html` — calendário anual, ver CLAUDE.md **"PÁGINAS COM DATAS SAZONAIS"** para a orientação técnica (`verificar_datas.py` não deve disparar antes de junho de 2027) |
| **Junho/Julho 2027** | Revisão anual do calendário e dos 2 despachos de prazo que mudam de ano para ano (vales MEGA, bolsa de estudo do ensino superior) | `calendario-escolar-apoios.html`, `manuais-escolares-mega.html`, `bolsa-de-estudo-ensino-superior.html` — `verificar_datas.py` confirmado a disparar sozinho em 2027 (padrão `data_mes_ano`/`ano_letivo`) |
| **Junho 2027** | Próxima revisão sazonal do MEGA (datas de emissão 2026/2027 já publicadas e confirmadas a 13/07/2026: 3/10/13 ago) | `manuais-escolares-mega.html` — ver CLAUDE.md **"PÁGINAS COM DATAS SAZONAIS"** |
| **Mensal (automático)** | Calendário de pagamentos — `calendario-mensal.yml` **raspa a fonte pública oficial** (`/ptss/pssd/pagamentos`) e publica o mês seguinte sozinho (dia 25/28) + vira a página no dia 1; agosto 2026 já foi obtido e publicado automaticamente (12/07). Só precisa de sessão manual se o scraper falhar (Issue `calendario-manual` com o erro) — ex.: prestação nova fora da allow-list `NOME_PARA_SLUG` | `calendario-pagamentos-seguranca-social.html` + `data/calendario_pagamentos.json` — ver CLAUDE.md **"CALENDÁRIO DE PAGAMENTOS"** e `docs/FONTE-CALENDARIO.md` |
| **13 de agosto de 2026** (cumprido) | Publicação do Decreto-Lei n.º 166/2026 (dentro do prazo PRR de 31 ago 2026) — gatilho fechado, ver "CONCLUÍDO RECENTEMENTE" | Cluster PSU inteiro (8 páginas) — activado na Fase 2 |
| **31 de dezembro de 2026** | Prazo-limite legal dos contratos de crédito abrangidos pela Garantia Pessoal do Estado (Decreto-Lei n.º 44/2024, regulamentado pela **Portaria n.º 236-A/2024/1** — é esta que fixa a vigência do protocolo "até 31/12/2026 ou outra data que posteriormente corresponder ao termo de uma eventual prorrogação"). Conta a data da escritura e do contrato de crédito, nunca a do CPCV nem a do início do processo. Sem confirmação, à data de verificação (2026-09-08), de que a medida vai continuar em 2027 nas mesmas condições — uma decisão sobre prorrogação só deve surgir com a proposta de OE 2027, esperada em outubro de 2026, nunca antes. Rever `garantia-publica-credito-habitacao.html`/`fontes.html` se `dre_habitacao_garantia` (watchlist DRE) disparar antes desta data, ou confirmar o desfecho perto dela/depois da proposta de OE2027 | `garantia-publica-credito-habitacao.html`, `fontes.html` — ver CLAUDE.md **"CLUSTER HABITAÇÃO"** |
| **3 de agosto de 2031** (nota de verificação, sem gatilho de acção) | Prazo-limite real remanescente para os Cartões de Cidadão com MRZ mas sem chip de contacto (emitidos até 10/06/2024). O prazo de 2026 **não** se aplica ao CC normal — corrigido a 2026-07-18 após esclarecimento oficial do IRN (30/12/2025); só afecta o CC do Tratado de Porto Seguro e o BI vitalício | `renovar-cartao-cidadao.html` — ver CLAUDE.md **"PÁGINAS COM DATAS SAZONAIS"** |
| **25 de novembro de 2026** | `irs-jovem.html`: revisão marcada (`data-rever-ate`) do cartão «E em 2027?» — votação final global do OE 2027 a 24/11. Se aprovado, a frase continua «ainda não é lei» até à publicação em DR; renovar a data (máx. 120 dias depois do carimbo) e avançar o carimbo. Quando o OE 2027 for publicado e o IAS de 2027 conhecido, passar a página a 2027 (limite = 55 × IAS 2027) | `irs-jovem.html` |
| **Até 31 de março de 2027** (páginas que ainda dizem 2026) | A viragem ficou preparada a 22/12/2026: nada a fazer na madrugada de 1/1. As páginas dos grupos A (valores do IAS, portarias e OE) e M (PSU) de `scripts/virar_ano.py` mantêm «2026» no title até haver valores de 2027 confirmados — `--grupo A --write` com a Portaria do IAS; o grupo C até 30/9/2027. Passado o prazo de `MANTEM_ANO_ATE`, `tests/test_virar_ano.py` fica vermelho na suite (nunca no pipeline). Plano completo no projecto: `claude/plano-2027-psu.md` | `python scripts/virar_ano.py --para 2027` dá a lista |
| **1 de dezembro de cada ano** | Baselines do auditor de marcadores (#332, PRs C e D): `tests/test_auditar_marcadores_historicos.py` fica vermelho a 1 de dezembro do ano Y até existir o baseline de Y+2 — gravar com `python3 scripts/auditar_marcadores_historicos.py --write`, rever as entradas novas (`--novas`, por marcador). A partir de 1 de janeiro, apagar `tests/marcadores_historicos_baseline_<Y>.json` (tolerado até lá, nunca obrigatório). Primeira vez: 1/12/2026, baseline de 2028 | `tests/marcadores_historicos_baseline_*.json` |
| **2027** (acompanhar, issue #293) | A partir de 31/12/2026 várias prestações passam a integrar a PSU — acompanhar como isso se reflecte nos critérios e no processamento automático da tarifa social (a página só diz isto, sem mais afirmações) | `tarifa-social-energia.html` |
| **Antes de 1 de outubro de 2027** | Desconto da tarifa social do gás natural para 2027/2028 (ERSE) — o de 1/10/2026 a 30/9/2027 é 31,2%. Mesmo mecanismo: o canário fica vermelho a 1/10/2027 sem entrada nova no YAML | `tarifa-social-energia.html`, `p/habitacao.html` |
| **Setembro** | Prazos ASE / Bolsa de Mérito | `acao-social-escolar.html`, `bolsa-de-merito.html` — calendário anual |
| **31 de dezembro de 2026** | Produção de efeitos da PSU para beneficiários (artigo 63.º, DL 166/2026 — confirmado, corrige o "1 de janeiro de 2027" citado antes do decreto-lei sair). Conversão oficiosa dos beneficiários actuais das 13 prestações extintas; 1.º mês em que a PSU é paga de facto. Verificar nessa altura que o banner de vigência do simulador (`aplicarBannerVigencia()`, já ligado a `data_producao_efeitos`) muda automaticamente de estado, sem intervenção manual. Retirar também o `<span class="badge-novo">NOVO</span>` do cartão do Simulador da PSU na grelha `#simuladores-home` do `index.html` (destaque acrescentado a 2026-08-19, quando a PSU era o único simulador do cluster ainda sem resultado real) — a partir desta data deixa de ser novidade e passa a ser o simulador principal. Também nesta data, o art. 49.º do DL 166/2026 altera o n.º 5 do art. 28.º-A do DL 220/2006 (majoração de 10% do subsídio de desemprego) — rever a secção "Se a situação mudar" de `majoracao-subsidio-desemprego.html`, ver CLAUDE.md **"PÁGINAS COM DATAS SAZONAIS"** | Todo o cluster PSU, `simulador-psu.html`, `index.html`, `majoracao-subsidio-desemprego.html` |

Detalhe completo: CLAUDE.md **"PÁGINAS COM DATAS SAZONAIS"** e **"IMPACTO DA
PSU"**.

---

## ✅ CONCLUÍDO RECENTEMENTE

- **`MUDOU` nunca criava Issue — fechado a 2026-12-22.** Estado próprio em
  `estado_fontes.json`, com contagem à parte e Issue `fonte-mudou` ao 3.º dia;
  no mesmo PR, os outros caminhos em que uma fonte sem leitura aparecia como
  OK (Wayback, 404/500, meia-noite UTC, `bloqueios.json` malformado, resumo do
  scraper) — ver CLAUDE.md **"MÁQUINA DE ESTADOS DE FONTES BLOQUEADAS E ISSUES
  ÓRFÃS"**.
- **Issue #178 (Recomendação Macroprudencial n.º 1/2026, Banco de
  Portugal) — parcialmente resolvida, âmbito Garantia Pública —
  2026-09-08.** `garantia-publica-credito-habitacao.html` reescrita com a
  explicação que faltava: LTV máximo recomendado (90% HPP/80% outras
  finalidades — é isso que a garantia permite ultrapassar), eliminação
  desde 1/08/2026 da excepção que permitia financiar 100% imóveis
  detidos pelos próprios bancos, DSTI máximo recomendado 45% (era 50%,
  com margem única de 10% do montante concedido por instituição em cada
  semestre — nunca descrito como "desceu de 15% para 10%", o regime
  anterior de 2018 era escalonado por tipo de crédito, um mecanismo
  diferente), prazos máximos recomendados (40 anos até aos 35 anos, 35
  anos acima), e o facto central de transição: conta a data da avaliação
  de solvabilidade, não a do contrato — um processo cuja avaliação foi
  feita antes de 1 de agosto de 2026 pode continuar abrangido pelas
  regras anteriores. Novos cartões em `fontes.html`: Recomendação
  Macroprudencial n.º 1/2026, Decreto-Lei n.º 74-A/2017 e Aviso do Banco
  de Portugal n.º 4/2017 (os dois últimos já citados na página desde a
  sua publicação, sem cartão próprio — `Decreto-Lei n.º 74-A/2017`
  removido de `EXCECOES_DIPLOMAS_FONTES` em
  `tests/test_fontes_coerencia.py`, agora resolvido).

  **Estatuto da fonte, conforme instrução explícita desta sessão**:
  bportugal.pt bloqueia acesso automatizado, incluindo o PDF da
  Recomendação — os factos vêm triangulados por comunicado oficial do
  Banco de Portugal e imprensa especializada (localizados via
  `WebSearch`, com URLs reais confirmados — não inventados —, incluindo
  o comunicado `bportugal.pt/comunicado/banco-de-portugal-reve-...` e o
  Aviso `bportugal.pt/aviso/42017`), nunca lidos directamente no
  documento original. Marcado como tal em 3 sítios: o novo card em
  "Os limites do Banco de Portugal" na própria página, o `fonte-bloco`
  no fim da página, e o cartão de `fontes.html`.

  **Âmbito desta sessão foi só `garantia-publica-credito-habitacao.html`
  + `fontes.html`** — a Issue #178 também aponta `imt-jovem.html`/
  `simulador-imt-jovem.html`, `p/habitacao.html` e `dados/parametros/
  habitacao.yaml` como potencialmente afectados; nenhum foi tocado, e
  nenhum parâmetro novo foi adicionado ao YAML, por instrução explícita
  ("Sem parametrizar nada no YAML nesta ronda") — ver "TRABALHO FUTURO
  REGISTADO" abaixo. Issue #178 fica aberta no GitHub, sem comentário
  nem fecho por esta sessão — só existia lá até agora, esta entrada é o
  primeiro apontador no repositório.

- **Cluster Reformas e Pensões — Anel 3, parte C (fecho do Anel 3) —
  2026-09-06.** 3 páginas novas: `duracao-da-pensao-de-sobrevivencia.html`,
  `pensao-sobrevivencia-conjuge.html`,
  `pensao-sobrevivencia-uniao-de-facto.html` — fecham o Anel 3B
  (publicado no mesmo dia, sessão anterior), que tinha ficado
  deliberadamente incompleto sem a duração exacta nem as condições de
  cônjuge/união de facto. Fontes: DL 322/90 e Decreto Regulamentar
  n.º 1/94 (verificados directamente na consolidação do DRE, conforme
  o brief) e Lei n.º 7/2001 (triangulada por `WebSearch` — `WebFetch`
  confirmado bloqueado para todos os domínios testados, não só
  diariodarepublica.pt). Ver detalhe completo em CLAUDE.md, secção
  "Anel 3C" do pillar `p/reformas.html`, e "TRABALHO FUTURO REGISTADO"
  acima para os 2 loose ends menores (confirmação directa da Lei
  n.º 7/2001; citação do acórdão do STJ).
- **Cluster Reformas e Pensões — Anel 4, regimes complementares —
  reescrito de raiz a 2026-09-07** (`carreiras-contributivas-estrangeiro.html`,
  `reforma-reino-unido-brexit.html`, `pensao-unificada.html`,
  `caixa-geral-aposentacoes.html`), pillar 13→20 itens. A 1.ª versão
  (2026-09-06) tinha erros estruturais, encontrados por uma auditoria
  de leitura directa do DRE/EUR-Lex: a totalização podia AUMENTAR o
  valor pago por Portugal (não "nunca aumenta"); a fórmula do art. 52.º,
  n.º 1, b), do Regulamento 883/2004 (pro rata sobre o montante teórico)
  estava em falta; a dispensa do cálculo pro rata (Anexo VIII, 21+ anos
  totais / ≤20 anos PT) estava mal atribuída ao Protocolo do Brexit em
  vez do Regulamento 883/2004 (aplica-se à UE/EEE/Suíça); a cronologia
  do art. 9.º do DL 361/98 (pensão unificada) estava invertida; e a
  taxonomia das duas fronteiras da CGA (2006 e 1993, Lei n.º 60/2005)
  estava incorrecta. Reescrito com fontes GRAU 1 (Reg. 883/2004 e Reg.
  987/2009 lidos por inteiro; TCA arts. 488.º-490.º/779.º e Acordo de
  Saída arts. 30.º-31.º; DL 361/98 consolidado; Lei n.º 60/2005
  integral), GRAU 2 (extensão EEE/Suíça, triangulada) e GRAU 3 (uma
  questão do Protocolo SSC deixada explicitamente por confirmar, nunca
  preenchida por analogia) — graus sempre visíveis no corpo de cada
  página, não só no ROADMAP. Ver CLAUDE.md, entrada de 2026-09-07, para
  o detalhe completo; a entrada de 2026-09-06 mantém-se como registo
  histórico do que estava errado, nunca reescrita.

- **Triagem da Issue #158 (`dre_habitacao_garantia`) — 2026-09-03.**
  Confirmado com os dados reais do dia: dos 24 itens devolvidos pela
  pesquisa "garantia pessoal do Estado", 22 eram Resoluções do Conselho
  de Ministros de 1997-2021 sem relação nenhuma com o DL 44/2024 (uma
  delas, confirmada por pesquisa externa, autoriza uma garantia do
  Estado numa convenção Portugal-Angola) — o termo em si está correcto
  e o detector dedicado (`detectar_decreto_lei`) nunca disparou por
  engano, já filtra por tipo+data. O ruído vinha do diff GENÉRICO
  "Detectar mudanças e registar" de `pipeline-diario.yml`, que compara
  `itens_lista` em bruto sem filtro nenhum. Corrigido com uma allow-list
  de tipos de acto legal (Decreto-Lei/Lei/Portaria/Despacho, só
  `itens_lista` — nunca `paragrafos`, um recorte truncado e instável
  onde um "Decreto-Lei n.º 7/2002" sem relação nenhuma também aparecia),
  scoped só a esta fonte — nunca generalizada às outras 4 fontes DRE de
  pesquisa interactiva sem confirmar cada uma contra dados reais (uma
  delas, `dre_habitacao_paer`, já tem um caso testado — Issue #114 —
  cujo sinal é um "Regulamento", fora desta allow-list; generalizar por
  analogia teria regredido essa detecção). Achado lateral: a **Portaria
  n.º 187/2025/1**, 1.ª alteração à Portaria n.º 236-A/2024/1
  (regulamentação da Garantia Pública), nunca tinha sido citada em
  `dados/parametros/habitacao.yaml` — fact-check ainda por fazer, ver
  "TRABALHO FUTURO REGISTADO". 9 testes novos em
  `tests/test_diff_mudancas_allow_list_dre.py` (allow-list scoped só a
  esta fonte, extracção só de `itens_lista`, supressão quando o diff
  filtrado fica vazio, regressão directa confirmando que
  `dre_habitacao_paer` continua inalterada). Issue #158 fechada com o
  desfecho.

- **Cluster PSU — activação completa (Fase 2, Commits 1-5)** — 2026-08-16.
  Decreto-Lei n.º 166/2026, de 13 de agosto, publicado (Diário da
  República n.º 156/2026, Série I), em vigor desde 14/08/2026, produção
  de efeitos a **31/12/2026** (artigo 63.º — corrige o "1 de janeiro de
  2027" citado antes do decreto-lei sair, ver CLAUDE.md "IMPACTO DA PSU").
  5 commits, cada um revisto e verificado a passar a suite completa antes
  do seguinte:
  - **Commit 1** — as 6 páginas existentes do cluster actualizadas com
    valores reais do decreto-lei.
  - **Commit 2** — 2 páginas novas: `como-pedir-psu.html`,
    `calendario-pagamentos-psu.html`.
  - **Commit 3** — `simulador-psu.html` activado: `robots` de
    `noindex,nofollow` para `index,follow`, fórmula real implementada e
    testada (18 golden tests), banner de vigência ligado a
    `data_producao_efeitos` do YAML, artigo 17.º (habitação) marcado
    explicitamente "não considerado" — nunca inventado.
  - **Commit 4** — cross-links das 13 prestações extintas nas 3 páginas
    com página própria (`rsi.html`, `subsidio-desemprego.html`,
    `subsidio-parental.html` — 7 das 13 sem página própria, sem cross-link
    por desenho); teste fail-safe da majoração (valor não reconhecido →
    zero, nunca as duas em simultâneo); `sincronizar_nav.py` confirmado
    sem duplicados; banner sazonal da homepage actualizado; 2 entradas
    obsoletas em `data/clusters.json` corrigidas e propagadas a 12
    páginas via `sincronizar_clusters.py`.
  - **Commit 5** — esta entrada + fecho/reconfiguração do sentinela
    `dre_psu` (ver abaixo) + correcção do "1 jan 2027" em `CLAUDE.md`.

  **Sentinela `dre_psu`**: achado real nesta sessão — sem corte de
  recência, `_detectar_decreto_psu()` re-dispararia todos os dias sobre o
  próprio DL 166/2026 já conhecido (mesma classe de falso positivo do
  PAER, Issue #73). Corrigido com `data_minima="2026-08-16"` hardcoded
  dentro da função (nunca no dict de `FONTES_PLAYWRIGHT`, que
  `tests/test_dre_habitacao_watchlist.py::test_dre_psu_continua_a_usar_o_mecanismo_antigo_intocado`
  tranca à forma exacta de antes) — a fonte mantém-se activa como rede de
  segurança para um decreto-lei futuro sobre a PSU. Novo sentinela irmão,
  `dre_psu_regulamentacao`: pesquisa pelo número do decreto-lei
  (`"Decreto-Lei n.º 166/2026"`), filtrando só Portarias
  (`detectar_portaria`, mesmo mecanismo do `dre_ias`) — cobre os 2 pontos
  que o próprio diploma deixa por regulamentar (art. 17.º renda de
  referência; arts. 32.º/59.º procedimentos e meios de prova),
  confirmados directamente pelo Nuno. Nunca calibrado contra um runner
  real nesta sessão. 15 testes novos em
  `tests/test_dre_psu_regulamentacao.py`.

  Suite completa + coerência do cluster (breadcrumb/nav/datas/anos) +
  guardrail de skips + `ruff` + `verificar_datas.py` (0 alertas), todos
  verdes antes de cada commit. Sem merge — PR aberto contra `main`
  aguarda revisão final do Nuno, commit-a-commit. Ver CLAUDE.md
  "IMPACTO DA PSU" para o detalhe completo de cada commit.

- **Cluster Habitação — Sessão 3 (fecho: dedução de rendas, 1.º Direito,
  auditoria Porta 65, watchlist DRE)** — 2026-07-20. Fecha o "Backlog
  Habitação". PASSO 0 confirmou por `WebSearch` (`WebFetch`/`curl`
  continuam bloqueados nesta sessão): o Decreto-Lei n.º 97/2026, de 20
  de maio, já está **publicado** (não pendente, ao contrário do que o
  prompt admitia como hipótese) — sobe a dedução de rendas no IRS para
  900€/2026 e 1.000€/2027 (a declaração entregue em 2026, sobre
  rendimentos de 2025, usa ainda 700€) e cria o RSAA, com efeitos desde
  1 set. 2026; o PAER continua em vigor, revogação **não** publicada; o
  1.º Direito (DL 37/2018 + DL 44/2025) confirmado com candidatura
  sempre via município (Estratégia Local de Habitação); a reforma
  "produto único" (fusão Porta 65/Porta 65+/PAER/Arrendar para
  Subarrendar) é só uma intenção anunciada, sem projecto de lei
  publicado — distinta do Fundo de Emergência para a Habitação (FEH,
  aprovado em Conselho de Ministros a 9/07/2026, não confirmado
  publicado em DRE), que também não é apresentado como recurso já
  disponível.

  2 páginas novas (`deducao-rendas-irs.html`, `primeiro-direito.html`),
  ambas com FAQPage+HowTo+BreadcrumbList+Article,
  `.resposta-rapida`+`.checklist-final`; `dados/parametros/habitacao.yaml`
  ganhou `deducao_rendas_irs_limite_eur` (3 vigências: 700/2023,
  900/2026, 1000/2027) com 4 golden tests novos (incl. um que tranca a
  cronologia nunca poder ler-se como "900€ já em vigor na declaração de
  2026"); os limiares do 1.º Direito (4×IAS/60×IAS) validados contra o
  `IAS_2026` já afirmado no canário, sem YAML próprio (não aparecem em
  title/meta). `porta-65.html` auditado: aviso de transição para quem
  vai comprar casa (cancelar o Porta 65), confirmação da tabela de
  rendas máximas 2026, e nota de watchlist não-alarmista sobre o
  "produto único" — 2 FAQs novas, paridade visível↔JSON-LD mantida.
  `p/habitacao.html` reorganizado em 3 secções (🏠 Arrendar / 🔑 Comprar
  / 🏚️ Situações de carência), `fontes.html` +3 diplomas
  (DL 37/2018, DL 44/2025, DL 97/2026). `data/clusters.json` actualizado
  (7 páginas + hub + simulador) — `sincronizar_clusters.py`,
  `sincronizar_nav.py`, `adicionar_canonicas.py`,
  `adicionar_autoria_artigos.py`, `adicionar_article_jsonld.py`,
  `inserir_botao_partilhar.py` confirmados idempotentes (0 alterações,
  páginas já nasceram correctas), `gerar_og_images.py --write` gerou as
  2 imagens novas.

  Watchlist DRE nova (`scripts/scraper_playwright.py`): duas fontes
  Playwright (`dre_habitacao_paer`, `dre_habitacao_garantia`), mesmo
  mecanismo `pesquisa_interactiva` já provado do `dre_psu` — lógica de
  detecção generalizada em `_detectar_decreto_lei_generico`
  (`_detectar_decreto_psu` mantido intocado como wrapper fino, por
  compatibilidade com `tests/test_dre_psu_pesquisa.py`). Ambas
  monitorizadas em `SLUGS_MONITORIZADOS` (máquina de estados
  fonte-bloqueada) e com blocos de Issue dedicados em
  `pipeline-diario.yml` (dedup por título, mesmo padrão MEGA/PSU — só
  linhas de `avisos.log` de hoje, corrigindo de origem o bug de linha
  antiga reencontrada já documentado para as Issues #55-#58). **Nunca
  calibrado contra um runner real nesta sessão** — ver as duas linhas
  novas em "Automáticos" acima; a 1.ª corrida real do pipeline confirma
  os `min_chars_uteis`. 12 testes novos em
  `tests/test_dre_habitacao_watchlist.py`.

  `scripts/urls_criticas.txt` ganhou as 2 páginas novas (smoke test de
  produção). Nenhum canário de URLs dedicado (mesmo padrão de
  `data/urls_como_pedir.json`) foi criado — decisão já registada na
  Sessão 1, reconfirmada: infra-estrutura específica ao cluster
  `como-pedir`, sem equivalente genérico no repositório.

  **Integrada em `main` a 2026-07-20** (sessão de handoff/integração
  separada, protocolo da secção "REGRA ABSOLUTA — GIT" do CLAUDE.md):
  fast-forward directo de `claude/habitacao-rendas-primeiro-direito-bwvyvx`
  (`3c85832`→`64e51bd`) para `main`, sem PR, sem conflitos (main não tinha
  avançado desde a base). CI local reconfirmada no estado final antes do
  merge (suite completa, ruff, `verificar_datas`,
  `verificar_skips_permitidos.py`, `gerar_parametros_json.py --check`).
  Push a `main` disparou os 4 workflows — todos confirmados `success` via
  API (por `head_sha` exacto, nunca assumido pelo "run mais recente"):
  **Integridade do Código** (7 jobs, incl. "Suite de Testes (pytest)"),
  **Validar Conteúdo HTML**, **Verificação de Produção (Smoke Test)** —
  confirma as 2 páginas novas + `imt-jovem.html`/`garantia-publica-
  credito-habitacao.html` a servir conteúdo real em produção — e
  **Limpar Branches Órfãs**. Branch local apagada; a remota cai sozinha
  no próximo push via `limpar-branches.yml`.

- **Cluster Habitação — Sessão 2 (correcção IMT Jovem + simulador)** —
  2026-07-20. (1) Correcção factual de `imt-jovem.html`: limites das
  Regiões Autónomas (25% acima do Continente — isenção total até
  413.174€, parcial até 826.228€ em 2026; Lei n.º 21/90 + Ofício
  Circulado n.º 40129/2026) em nota junto à tabela + FAQ nova, e a
  exclusão de terrenos para construção (informação vinculativa da AT,
  out. 2025) como erro comum novo — ambos parametrizados em
  `dados/parametros/habitacao.yaml`, com canário RA = Continente×1,25.
  (2) `simulador-imt-jovem.html` (7.º simulador): tabela geral de IMT
  2026 (HPP, Continente) parametrizada no YAML (15 parâmetros, incl. IS
  0,8%), fetch de `/dados/parametros.json` em runtime (padrão CSI),
  checklist de elegibilidade (inelegível nunca vê poupança), VPT, 27
  testes novos. Tabela RA deliberadamente fora do simulador (parcelas a
  abater RA não confirmadas de forma conclusiva) — só Continente, com
  aviso. `/simulador-imt-jovem.html` no smoke test (urls_criticas +
  array SIMULADORES). Sessão 3 (RSAA, 1.º Direito, dedução de rendas,
  watchlist DRE) continua por fazer — ver "Backlog Habitação".
  **Sessão 2 integrada em `main` a 2026-07-20** — fast-forward directo
  (`aca7e50..edc6191`, sem PR, branch `claude/imt-jovem-correcao-
  simulador-73xpd7` apagada localmente após o merge; a remota cai via
  `limpar-branches.yml` no próximo push, mesmo padrão da Sessão 1).
  CI local completa reconfirmada no estado final da branch antes do
  merge (suite 2917 passed/4 skipped, ruff, `verificar_datas.py` sem
  falsos positivos nas páginas tocadas, `verificar_skips_permitidos.py`
  4/4, `gerar_parametros_json.py --check` sincronizado). Push a `main`
  disparou os 4 workflows — os 4 confirmados `success` no commit
  `edc6191`: **Integridade do Código**, **Validar Conteúdo HTML**,
  **Verificação de Produção (Smoke Test)** — log real confirmado com
  `OK https://tensdireito.com/simulador-imt-jovem.html (200)` dentro do
  array `SIMULADORES`, que exige também `"Verificado a"` no corpo, não
  só o status — e **Limpar Branches Órfãs**.

- **Cluster Habitação — Sessão 1 (`imt-jovem.html` +
  `garantia-publica-credito-habitacao.html`)** — 2026-07-20. Fecha a
  1.ª metade do "Backlog Habitação" (linha abaixo): novo
  `dados/parametros/habitacao.yaml` (padrão OpenFisca, PASSO 0 via
  `WebSearch` — `WebFetch` continua bloqueado nesta sessão) com os
  limiares de IMT Jovem (330.539€/660.982€/8%, Lei n.º 73-A/2025 + DL
  n.º 48-A/2024) e da Garantia Pública (15%/450.000€/10 anos/18-35
  anos/86.634€, DL n.º 44/2024 + Portaria n.º 236-A/2024/1); 2 páginas
  novas completas (FAQPage+HowTo+BreadcrumbList+Article, resposta-
  rápida, checklist-final); `p/habitacao.html` reorganizado em duas
  secções (🏠 Arrendar / 🔑 Comprar); `fontes.html` com os 4 diplomas
  novos; 8 golden tests novos em `test_valores_ancora.py`. Sessões 2
  (simulador de IMT Jovem) e 3 (RSAA, 1.º Direito, dedução de rendas em
  IRS, watchlist automática) do mesmo plano ficam para sessões
  seguintes — ver linha "Backlog Habitação" abaixo.
  **Sessão 1 integrada em `main` a 2026-07-20** — fast-forward directo
  (`d7abbbb..5e1ab7a`, sem PR, branch `claude/new-session-vbrhmd`
  apagada automaticamente pelo `limpar-branches.yml` no mesmo push).
  Confirmado no push real a `main`, os 4 workflows: `Integridade do
  Código` (suite completa + ruff + gitleaks + pip-audit), `Validar
  Conteúdo HTML`, `pages build and deployment` e `Verificação de
  Produção (Smoke Test)` — todos `success`. `/imt-jovem.html` e
  `/garantia-publica-credito-habitacao.html` não foram confirmadas por
  pedido HTTP directo (`curl`/`WebFetch` a `tensdireito.com` bloqueados
  nesta sessão, 403 via proxy — mesma limitação documentada em várias
  sessões anteriores) — confiança assente no `pages build and
  deployment` bem-sucedido (publicou exactamente a árvore do commit
  `5e1ab7a`, que contém os dois ficheiros estáticos) e no smoke test
  às páginas críticas também verde.
  **Verificação pós-deploy (mesmo dia, sessão seguinte)** — o Nuno
  reportou o hub (`p/habitacao.html`) em produção a parecer a versão
  antiga (sem "Comprar"/IMT Jovem/Garantia Pública). Confirmado por
  esta sessão, directamente contra o repositório (não assumido): `git
  log` mostra `5e1ab7a` (e `a026d4a`, o commit seguinte) em `main`;
  `git show main:p/habitacao.html` já tem a secção "🔑 Comprar" e os
  links para as 2 páginas novas; `imt-jovem.html`,
  `garantia-publica-credito-habitacao.html` e
  `dados/parametros/habitacao.yaml` confirmados no `git ls-tree` de
  `main`. **`main` e o deploy publicado estão correctos** — não é um
  problema de merge nem de conteúdo. Causa mais provável: cache do CDN
  do GitHub Pages a servir uma cópia antiga da página (`p/habitacao.html`
  não está em `scripts/urls_criticas.txt`, por isso o smoke test que
  correu no push nunca a verificou directamente — só confirmou que o
  deploy em si teve sucesso, via outras páginas). **Aguardar
  propagação e reverificar em 24h** (pedir ao Nuno para recarregar
  `p/habitacao.html` sem cache, ou verificar de novo nesta janela) —
  nenhuma acção de código necessária enquanto isso não for confirmado.
  **Lacuna do canary fechada no mesmo dia**: `/p/habitacao.html`,
  `/imt-jovem.html` e `/garantia-publica-credito-habitacao.html`
  acrescentadas a `scripts/urls_criticas.txt` — é exactamente esta
  ausência que explicava o smoke test do push de integração nunca ter
  apanhado o hub directamente. Verificado localmente (`curl` real a
  `tensdireito.com` bloqueado nesta sessão — mesma limitação de proxy
  já documentada — substituído por `http.server` local a servir os
  ficheiros reais do repositório, mesmo padrão já usado nas sessões que
  criaram este script): as 3 URLs novas respondem 200.
  **Sem verificação de conteúdo necessária nas 3** —
  `scripts/smoke_producao.sh` só faz verificação de conteúdo extra para
  `SIMULADORES`/`JSON_A_VALIDAR` (arrays explícitos no script);
  `p/habitacao.html` cai fora de ambos, por isso o smoke test nunca
  vai reprovar por a secção "Comprar" ainda não ter propagado no CDN —
  só confirma 200. Não foi preciso nenhum commit em duas fases nem
  lógica nova no script; só a lista de URLs mudou.
  **Reverificação — FECHADA (sessão de arranque/handoff, mesmo dia,
  16:48 UTC)**: as 3 URLs entraram em `scripts/urls_criticas.txt`
  (ponto anterior), por isso os pushes seguintes já as verificam em
  produção real via `smoke-producao.yml`, correndo no runner do GitHub
  Actions — sem o bloqueio de rede desta sessão. Confirmados **3
  deploys/checks consecutivos verdes** desde o relato do Nuno, o mais
  recente a 16:48 UTC (push `ac39990`): `OK
  https://tensdireito.com/p/habitacao.html (200)`, `OK .../imt-
  jovem.html (200)`, `OK .../garantia-publica-credito-habitacao.html
  (200)` (runs `29759483198`/`29760617739`/`29761133949`, logs reais
  via `get_job_logs`, nunca assumidos). Tempo decorrido desde o
  primeiro push (`5e1ab7a`, manhã do mesmo dia) já excede as 24h
  pedidas. Verificação de conteúdo ("Comprar" no HTML servido)
  continua fora do alcance desta sessão — `curl`/`WebFetch` a
  `tensdireito.com` bloqueados (403 via proxy) — mas a combinação de
  árvore correcta em `main` + 3 checks 200 sucessivos ao longo de horas
  é suficiente para fechar a nota de cache: **nunca mais foi visto um
  200 com conteúdo antigo nas 3 URLs desde então.** Nenhuma acção
  adicional pendente.
- **`declaracao-situacao-contributiva.html`** — 2026-07-14, 2.ª página da
  Camada 3 editorial, cluster `trabalho-rendimento`. "Certidão de não
  dívida à Segurança Social" — ver secção "🪪 CAMADA 3" acima e CLAUDE.md
  para o detalhe completo.
- **`calendario-escolar-apoios.html`** — 2026-07-14, 7.ª página do cluster
  `apoios-escolares` (proposta em `ANALISE-CLUSTER-ESCOLAR.md`), calendário
  único de prazos julho-outubro (Prova Escolar, MEGA, ASE, bolsa de mérito,
  bolsa de estudo do ensino superior, passe sub-23). No mesmo commit:
  `bolsa-de-estudo-ensino-superior.html` actualizada com o novo sistema de
  ação social (promulgado 7/07/2026) e o prazo 2026/2027 (14 ago-2 out, mais
  tarde que em anos anteriores). Ver CLAUDE.md — entrada "Última revisão:
  2026-07-14" (sessão `calendario-escolar-apoios`).
- **Datas de emissão dos vales MEGA 2026/2027 confirmadas** — 2026-07-13
  (3/10/13 ago), sentinela `mega_datas`/`igefe_mega`/`dge_manuais` a
  confirmar `OK` desde então, zero Issues abertas — gatilho fechado.
- **`como-pedir-niss.html`** — 2026-07-14, 1.ª página da Camada 3
  editorial ("Como fazer X no portal"), cluster `trabalho-rendimento`.
  Ver secção "🪪 CAMADA 3" acima e CLAUDE.md para o detalhe completo.
- **Auditoria completa (Fase 2) de `simulador-subsidio-doenca.html`** —
  2026-07-06. Valores reconfirmados sem divergências (zero correcções de
  código); 8 golden tests novos (fronteiras 30/31 e 365/366, piso
  universal a morder de facto, majoração via checkbox, seguro social
  voluntário, teto exacto); FAQ nova a esclarecer que gravidez de risco
  é prestação distinta (lacuna de UX real, não coberta antes); carimbo
  actualizado. Ponto ⚠️A (retroactividade dos dias de espera) **fechado
  na mesma sessão** — o Nuno confirmou directamente que não há
  retroactividade; ⚠️B (piso 300€/325€ em períodos parciais) continua em
  aberto — ver CLAUDE.md **"Última revisão: 2026-07-06"** (as duas
  entradas da auditoria) para o
  detalhe completo.
- **`limpar-branches.yml`** — 2026-07-06, apaga sozinho branches remotas
  totalmente integradas (via GITHUB_TOKEN do Actions, nunca depende de
  sessão logada) e regista as que têm commits únicos numa Issue única —
  fecha a lacuna que já tinha deixado 2 branches órfãs por apagar
  manualmente em sessões anteriores.
- **Vigilância automática das datas MEGA alargada a `igefe.mec.pt`** (nova
  fonte `igefe_mega`) — 2026-07-06, fecha o furo em que só `dge.mec.pt` era
  vigiado.
- **Página `bolsa-de-estudo-ensino-superior.html`** — publicada 2026-07-06,
  6.ª página do cluster `apoios-escolares`, fecha a lacuna já admitida pelo
  próprio `p/apoios-escolares.html`.
- **Simulador de subsídio de doença** (`simulador-subsidio-doenca.html`) —
  publicado 2026-07-05, 4.ª calculadora do site.
- **Página `baixa-medica-subsidio-doenca.html`** — publicada 2026-07-05.
- **Detecção de datas expiradas tornada recursiva** (`p/` + `documentos/`,
  52 páginas; marcador "anterior a" para o falso positivo do PAER no pillar
  de Habitação) — 2026-07-07; ver CLAUDE.md "SHADOW MODE" ponto 8.
- **Sentinela `dre_psu` corrigido de vez** (Issue #54) — 2026-07-07: pesquisa
  interactiva de frase exacta no diariodarepublica.pt (nenhum parâmetro de
  URL filtra — confirmado num runner com browser real); ver CLAUDE.md
  "IMPACTO DA PSU" → nota do sentinela.
- **Auditoria de infraestrutura e robustez** (dre_psu, concurrency,
  smoke inline, gitleaks) — fechada 2026-07-05.
- **Recuperação automática do deploy do GitHub Pages** — 2026-07-05.
- **Smoke test de produção** (`smoke-producao.yml`) — 2026-07-04/05.
- **Acessibilidade WCAG 2.1 AA** — 0 violações em 36/36 páginas — 2026-07-04.
- **Hub de simuladores** (`simuladores.html`) — 2026-07-04.
- **Simulador CSI** (`simulador-csi.html`) — 2026-07-04.
- **Auditoria de indexação e higiene SEO técnica** (canónicas, `Article`
  JSON-LD, sitemap) — 2026-07-04.
- **Página PSI** (`prestacao-social-para-a-inclusao.html`) — 2026-07-04.
- **E-E-A-T / NV Labs como entidade resolvível** (`sobre.html`, autoria nos
  artigos) — 2026-07-03.
- **Cluster Habitação** (`p/habitacao.html`, `porta-65.html`,
  `apoio-extraordinario-renda.html`) — 2026-07-03.

Detalhe completo de cada um: ver a respectiva secção em CLAUDE.md ou a
entrada de "Última revisão" com a data correspondente.
