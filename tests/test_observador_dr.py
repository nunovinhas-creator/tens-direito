"""Observador do Diário da República (scripts/observador_dr.py).

Sem rede: as respostas do DR são reproduzidas com a forma real dos pedidos
`screenservices` observados num runner (2026-12-09). Cobre sobretudo os
caminhos de falha — nenhuma resposta estranha pode passar por "dia sem
publicações" — e a lista de vigilância real contra actos reais.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import observador_dr as o  # noqa: E402

WORKFLOW = RAIZ / ".github" / "workflows" / "pipeline-diario.yml"


# ─── Respostas com a forma real ────────────────────────────────────────────

def _diploma(dbid, titulo, tipo, sumario, data="2026-12-09", link=None):
    return {"DbId": dbid, "ConteudoTitle": titulo + " ", "Tipo": tipo, "Sumario": f"<p>{sumario}</p>",
            "Emissor": "Presidência do Conselho de Ministros", "DataPublicacao": data,
            "LinkSitemap": link or f"/dr/detalhe/x/{dbid}"}


def resposta_serie1(diarios):
    return {"versionInfo": {}, "data": {"DiarioByDiaList": {"List": diarios}}}


def diario_s1(titulo, data, diplomas):
    return {"Title": titulo, "DiarioRepublicaId": "1", "Numero": "237", "DataPublicacao": data,
            "DiplomaLegiList": {"List": diplomas}}


def resposta_detalhe(itens, count=None):
    return {"versionInfo": {}, "data": {"DetalheConteudo": {"List": itens},
                                        "Count": len(itens) if count is None else count}}


def item_detalhe(i, titulo, tipo, sumario, emissor="Trabalho, Solidariedade e Segurança Social"):
    return {"Titulo": titulo, "Emissor": emissor, "Sumario": sumario, "DiplomaLegisId": str(i),
            "TipoDiploma": tipo, "Numero": "", "LinkSitemap": f"/dr/detalhe/x/{i}"}


# ─── Interpretação das respostas ──────────────────────────────────────────

def test_serie1_real_do_dia_9_de_dezembro():
    r = resposta_serie1([diario_s1("Diário da República n.º 237/2026, de 9 de dezembro de 2026", "2026-12-09", [
        _diploma("1202922852", "Decreto-Lei n.º 222/2026", "Decreto-Lei", "Estabelece o recurso obrigatório ao leilão eletrónico"),
        _diploma("1202922853", "Resolução do Conselho de Ministros n.º 238/2026", "Resolução do Conselho de Ministros", "Altera a RCM"),
    ])])
    actos = o.interpretar_serie1(r, "2026-12-09")
    assert [a["titulo"] for a in actos] == ["Decreto-Lei n.º 222/2026",
                                            "Resolução do Conselho de Ministros n.º 238/2026"]
    assert actos[0]["sumario"] == "Estabelece o recurso obrigatório ao leilão eletrónico"
    assert actos[0]["link"] == "https://diariodarepublica.pt/dr/detalhe/x/1202922852"
    assert all(a["serie"] == "I" and a["data"] == "2026-12-09" for a in actos)


def test_serie1_dia_sem_diario_e_lista_vazia_nao_falha():
    assert o.interpretar_serie1(resposta_serie1([]), "2026-12-06") == []


@pytest.mark.parametrize("resposta,motivo", [
    ({"data": {}}, "sem DiarioByDiaList"),
    ({"data": None}, "sem DiarioByDiaList"),
    (resposta_serie1([diario_s1("DR", "2026-12-08", [_diploma("1", "Portaria n.º 1/2026", "Portaria", "x")])]),
     "outra data"),
    (resposta_serie1([diario_s1("DR", "2026-12-09", [])]), "sem actos"),
    (resposta_serie1([diario_s1("DR", "2026-12-09", [_diploma("", "Portaria", "Portaria", "x")])]),
     "sem id"),
])
def test_serie1_resposta_estranha_e_falha_nunca_dia_vazio(resposta, motivo):
    with pytest.raises(o.FalhaLeitura, match=motivo):
        o.interpretar_serie1(resposta, "2026-12-09")


def test_lista_serie2_e_falhas():
    ok = {"data": {"ErrorMessage": "", "DiarioByDiaList": {"List": [
        {"Title": "Diário da República n.º 237/2026, Série II de 2026-12-09", "DiarioRepublicaId": "1202801139",
         "Numero": "237", "DataPublicacao": "2026-12-09"}]}}}
    assert o.interpretar_lista_serie2(ok, "2026-12-09") == [
        {"id": "1202801139", "numero": "237", "titulo": "Diário da República n.º 237/2026, Série II de 2026-12-09"}]
    erro = {"data": {"ErrorMessage": "timeout elastic", "DiarioByDiaList": {"List": []}}}
    with pytest.raises(o.FalhaLeitura, match="timeout elastic"):
        o.interpretar_lista_serie2(erro, "2026-12-09")
    outra = {"data": {"ErrorMessage": "", "DiarioByDiaList": {"List": [
        {"Title": "x", "DiarioRepublicaId": "1", "Numero": "1", "DataPublicacao": "2026-12-01"}]}}}
    with pytest.raises(o.FalhaLeitura, match="outra data"):
        o.interpretar_lista_serie2(outra, "2026-12-09")


def test_detalhe_contagem_tem_de_bater():
    itens = [item_detalhe(i, f"Despacho n.º {i}/2026", "Despacho", "Fixa x") for i in range(3)]
    assert len(o.interpretar_detalhe(resposta_detalhe(itens), "II", "2026-12-09", "DR 237")) == 3
    # Paginação cortada: o servidor diz 308, vieram 25 — nunca aceitar.
    with pytest.raises(o.FalhaLeitura, match="servidor diz 308"):
        o.interpretar_detalhe(resposta_detalhe(itens, count=308), "II", "2026-12-09", "DR 237")
    with pytest.raises(o.FalhaLeitura, match="sem actos"):
        o.interpretar_detalhe(resposta_detalhe([]), "II", "2026-12-09", "DR 237")
    with pytest.raises(o.FalhaLeitura, match="fora do formato"):
        o.interpretar_detalhe({"data": {"Count": "x"}}, "II", "2026-12-09", "DR 237")


# ─── Lista de vigilância real ─────────────────────────────────────────────

@pytest.fixture(scope="module")
def regras():
    return o.carregar_regras()


def acto(titulo, sumario, serie="I", tipo=None, emissor="", i=None):
    return {"id": i or titulo, "serie": serie, "tipo": tipo or titulo.split(" n.")[0],
            "titulo": titulo, "sumario": sumario, "emissor": emissor, "data": "2026-12-09",
            "diario": "DR", "link": "https://diariodarepublica.pt/x"}


# Actos reais lidos pelo observador num runner (2026-12-09), por data de publicação.
ACTOS_QUE_TEM_DE_APANHAR = [
    (acto("Portaria n.º 480-A/2025/1", "Procede à atualização anual do valor do indexante dos apoios sociais (IAS)."),
     "ias-anual"),
    (acto("Portaria n.º 480-B/2025/1", "Procede à atualização anual das pensões e de outras prestações sociais "
          "atribuídas pelo sistema de segurança social."), "pensoes-anual"),
    (acto("Portaria n.º 480-D/2025/1", "Procede à atualização do valor de referência do complemento solidário "
          "para idosos e do montante do complemento solidário para idosos que se encontra a ser atribuído."),
     "tema-idosos-incapacidade"),
    (acto("Decreto-Lei n.º 139/2025", "Atualiza o valor da retribuição mínima mensal garantida para 2026."),
     "salario-minimo-anual"),
    (acto("Lei n.º 36/2026", "Autoriza o Governo a criar a prestação social única no âmbito do subsistema de "
          "solidariedade da segurança social."), "psu-regulamentacao"),
    (acto("Decreto-Lei n.º 166/2026", "No uso da autorização legislativa concedida pela Lei n.º 36/2026, de 27 de "
          "julho, cria a prestação social única no âmbito do subsistema de solidariedade."), "psu-regulamentacao"),
    (acto("Portaria n.º 394/2026/1", "Estabelece as normas de execução do Decreto-Lei n.º 166/2026, de 13 de agosto, "
          "que institui a prestação social única."), "psu-regulamentacao"),
    # Sumário de data/dr_observador/registo-2026-12.json (dia 14).
    (acto("Portaria n.º 564/2026/1", "Procede à segunda alteração à Portaria n.º 236-A/2024/1 , de 27 de setembro, "
          "que regulamenta as condições da concessão de garantia pessoal pelo Estado para assegurar a realização de "
          "operações de crédito com vista à aquisição da primeira habitação própria permanente, prorrogando o prazo "
          "para a celebração dos contratos de crédito abrangidos pela referida garantia."), "tema-garantia-publica"),
    (acto("Lei n.º 71-C/2026", "Alarga a licença parental inicial, alterando o Código do Trabalho e os "
          "Decretos-Leis n.os 89/2009, de 9 de abril, e 91/2009, de 9 de abril."), "tema-familia"),
]

# Ruído real da mesma corrida — nunca pode chegar à Issue.
ACTOS_QUE_NAO_PODE_APANHAR = [
    acto("Despacho n.º 15529-CX/2025", "Autoriza a concessão de garantia pessoal do Estado à Região Autónoma da "
         "Madeira até ao montante de 60 000 000 €, no âmbito das operações de refinanciamento da dívida para 2026.",
         serie="II", tipo="Despacho", emissor="Finanças - Gabinete do Ministro"),
    acto("Regulamento n.º 1633/2026", "Regulamento Municipal de Atribuição de Bolsas de Estudo a Estudantes do "
         "Ensino Superior.", serie="II", tipo="Regulamento", emissor="Município de Nisa"),
    acto("Aviso n.º 20172/2026/2", "Discussão pública do projeto do Regulamento das Creches Municipais.",
         serie="II", tipo="Aviso", emissor="Município de Sintra"),
    acto("Regulamento n.º 1657/2026", "Publica o Regulamento para Atribuição de Bolsas de Estudo na Freguesia de "
         "Foros de Arrão.", serie="II", tipo="Regulamento", emissor="Freguesia de Foros de Arrão"),
    # Regulamentos internos de instituições de ensino superior (issue #504).
    acto("Regulamento n.º 1759/2026", "Regulamento de Atribuição de Bolsas a Estudantes do 3.º Ciclo.",
         serie="II", tipo="Regulamento", emissor="ISCTE - Instituto Universitário de Lisboa"),
    acto("Regulamento n.º 1760/2026", "Aprova o Regulamento Orgânico dos Serviços de Ação Social Escolar da "
         "Universidade de Leiria e Oeste.", serie="II", tipo="Regulamento", emissor="Universidade de Leiria e Oeste"),
    acto("Diretiva n.º 12-A/2025", "Aprova a repartição do financiamento dos custos com a tarifa social, "
         "respeitantes ao ano de 2026.", serie="II", tipo="Diretiva",
         emissor="Entidade Reguladora dos Serviços Energéticos"),
    acto("Portaria n.º 480-C/2025/1", "Procede à atualização anual das pensões de acidentes de trabalho para o ano "
         "de 2026."),
    acto("Despacho (extrato) n.º 14829/2026", "Designação em regime de substituição e delegação de poderes na "
         "técnica superior X do Instituto da Segurança Social.", serie="II", tipo="Despacho (extrato)"),
    acto("Anúncio de procedimento n.º 28887/2026", "Aquisição de serviços de apoio a pessoas com deficiência",
         serie="II", tipo=""),
    acto("Decreto-Lei n.º 222/2026", "Estabelece o recurso obrigatório ao leilão eletrónico no âmbito da venda "
         "judicial."),
]


@pytest.mark.parametrize("a,regra", ACTOS_QUE_TEM_DE_APANHAR, ids=[a["titulo"] for a, _ in ACTOS_QUE_TEM_DE_APANHAR])
def test_lista_real_apanha_os_actos_de_referencia(regras, a, regra):
    res = o.classificar([a], regras)
    assert res and regra in res[0]["regras"], res


@pytest.mark.parametrize("a", ACTOS_QUE_NAO_PODE_APANHAR, ids=[a["titulo"] for a in ACTOS_QUE_NAO_PODE_APANHAR])
def test_lista_real_ignora_ruido_conhecido(regras, a):
    assert o.classificar([a], regras) == []


def test_regras_nacionais_do_ensino_superior_continuam_vigiadas(regras):
    # O corte é pelo emitente: um despacho do Governo ou da DGES na 2.ª Série
    # sobre bolsas de estudo tem de continuar a chegar à Issue (sintético).
    for emissor in ("Educação, Ciência e Inovação - Gabinete do Ministro",
                    "Educação, Ciência e Inovação - Direção-Geral do Ensino Superior"):
        a = acto("Despacho n.º 2/2027", "Altera o Regulamento de Atribuição de Bolsas de Estudo a Estudantes do "
                 "Ensino Superior.", serie="II", tipo="Despacho", emissor=emissor)
        res = o.classificar([a], regras)
        assert res and "acao-social-ensino-superior" in res[0]["regras"], emissor


# Pendentes do OE 2027 sem acto real ainda: sumários sintéticos, no estilo
# do DR, para fixar o que cada regra apanha e o que deixa passar.
ACTOS_SINTETICOS_OE2027 = [
    (acto("Portaria n.º 1/2027", "Regulamenta o Programa Chave Sénior, apoio mensal à renda de pensionistas."),
     "chave-senior"),
    (acto("Decreto-Lei n.º 1/2027", "Cria a garantia pública de segurança no arrendamento habitacional."),
     "garantia-publica-arrendamento"),
    (acto("Portaria n.º 2/2027", "Aprova a lista de bens alimentares essenciais sujeitos à taxa de 0 % de "
          "imposto sobre o valor acrescentado."), "iva-zero-alimentos"),
]


@pytest.mark.parametrize("a,regra", ACTOS_SINTETICOS_OE2027,
                         ids=[r for _, r in ACTOS_SINTETICOS_OE2027])
def test_pendentes_oe2027_apanham_o_acto_esperado(regras, a, regra):
    res = o.classificar([a], regras)
    assert res and regra in res[0]["regras"], res


# IAS, pensões e salário mínimo de 2027 (pedido do Nuno, 2026-12-31): sumários
# sintéticos, com o tipo de acto e a redacção que podem variar de ano para ano.
@pytest.mark.parametrize("a,regra", [
    (acto("Portaria n.º 5/2027", "Procede à atualização anual do valor do indexante dos apoios sociais."), "ias-anual"),
    (acto("Decreto-Lei n.º 5/2027", "Atualiza o valor da retribuição mínima mensal garantida para 2027."),
     "salario-minimo-anual"),
    (acto("Decreto-Lei n.º 6/2027", "Procede à atualização das pensões para 2027."), "pensoes-anual"),
    (acto("Portaria n.º 6/2027", "Atualiza as pensões de invalidez e de velhice para 2027."), "pensoes-anual"),
], ids=["ias", "salario-minimo", "pensoes-por-decreto-lei", "pensoes-outra-redaccao"])
def test_valores_de_2027_chegam_como_pendentes(regras, a, regra):
    res = o.classificar([a], regras)
    assert res and regra in res[0]["regras"], res


def test_garantia_do_credito_nao_e_a_do_arrendamento(regras):
    # A garantia pública do crédito à habitação (DL 44/2024) é outra medida.
    a = acto("Portaria n.º 3/2027", "Prorroga a garantia pública no crédito à habitação, incluindo imóveis "
             "antes em arrendamento.")
    res = o.classificar([a], regras)
    assert not res or "garantia-publica-arrendamento" not in res[0]["regras"]


def test_iva_sem_alimentos_nao_e_o_iva_zero(regras):
    a = acto("Portaria n.º 4/2027", "Aprova os modelos de declaração periódica do imposto sobre o valor acrescentado.")
    res = o.classificar([a], regras)
    assert not res or "iva-zero-alimentos" not in res[0]["regras"]


def test_tipo_de_acto_restringe_pendente(regras):
    # Um despacho que fale do IAS não é a Portaria do IAS — fica só no tema.
    a = acto("Despacho n.º 1/2026", "Esclarece a aplicação do indexante dos apoios sociais.", serie="II",
             tipo="Despacho", emissor="Trabalho")
    res = o.classificar([a], regras)
    assert res and "ias-anual" not in res[0]["regras"] and "tema-trabalho-rendimento" in res[0]["regras"]


def test_fronteira_de_palavra_a_esquerda(regras):
    # "creche" não pode apanhar uma palavra que só o contenha a meio.
    a = acto("Portaria n.º 9/2026", "Regula a xcreche de teste.")
    assert o.classificar([a], regras) == []


def test_regras_reais_bem_formadas_e_paginas_existem(regras):
    assert len({r.id for r in regras.regras}) == len(regras.regras)
    assert any(r.tipo == "pendente" for r in regras.regras)
    for r in regras.regras:
        for p in r.paginas:
            assert (RAIZ / p).is_file(), f"{r.id}: página inexistente {p}"


def test_temas_cobrem_todos_os_grupos_do_site(regras):
    """«Apanhar tudo»: cada grupo de data/clusters.json tem uma regra de tema
    que aponta para a sua página principal."""
    clusters = json.loads((RAIZ / "data" / "clusters.json").read_text(encoding="utf-8"))
    clusters = clusters["clusters"] if isinstance(clusters, dict) else clusters
    paginas_tema = {p for r in regras.regras if r.tipo == "tema" for p in r.paginas}
    for c in clusters:
        pillar = c["pillar"].lstrip("/")
        assert pillar in paginas_tema, f"grupo {c['id']} sem tema na vigilância do DR ({pillar})"


# ─── Cobertura das sentinelas dre_* ───────────────────────────────────────

def _acto_ref(titulo):
    return next(a for a, _ in ACTOS_QUE_TEM_DE_APANHAR if a["titulo"] == titulo)


# Por sentinela dre_*: um acto do tipo que ela procura e as páginas do tema.
# Os dois com sumário sintético estão marcados; os outros são actos reais.
# Quando as sentinelas saírem (fim de janeiro de 2027, ver ROADMAP.md), esta
# tabela FICA: passa a ser a única garantia de que o tema continua vigiado.
COBERTURA_DRE = {
    "dre_psu": (_acto_ref("Decreto-Lei n.º 166/2026"), ["prestacao-social-unica.html"]),
    "dre_psu_regulamentacao": (_acto_ref("Portaria n.º 394/2026/1"), ["prestacao-social-unica.html"]),
    "dre_ias": (_acto_ref("Portaria n.º 480-A/2025/1"), ["ias-2027.html", "p/trabalho-rendimento.html"]),
    "dre_habitacao_paer": (  # sintético
        acto("Decreto-Lei n.º 2/2027", "Revoga o apoio extraordinário à renda, criado pelo Decreto-Lei n.º "
             "20-B/2023, de 22 de março."), ["apoio-extraordinario-renda.html"]),
    "dre_habitacao_garantia": (  # sintético
        acto("Decreto-Lei n.º 3/2027", "Altera o Decreto-Lei n.º 44/2024, de 10 de julho, que estabelece as condições "
             "em que o Estado pode prestar garantia pessoal no crédito à habitação própria e permanente."),
        ["garantia-publica-credito-habitacao.html"]),
    "dre_habitacao_garantia_portaria": (_acto_ref("Portaria n.º 564/2026/1"),
                                        ["garantia-publica-credito-habitacao.html"]),
}


def _temas_sem_cobertura(regras, raiz=RAIZ):
    """Sentinelas cujo acto não é apanhado por nenhuma regra que aponte para
    uma página do tema. Um tema sem nenhuma página publicada não conta."""
    falhas = []
    for slug, (a, paginas) in COBERTURA_DRE.items():
        existentes = {p for p in paginas if (raiz / p).is_file()}
        ids = {i for c in o.classificar([a], regras) for i in c["regras"]}
        if existentes and not any(existentes & set(r.paginas) for r in regras.regras if r.id in ids):
            falhas.append(slug)
    return falhas


def test_cobertura_das_sentinelas_dre(regras):
    import scraper_playwright
    fontes = {f["slug"] for f in scraper_playwright.FONTES_PLAYWRIGHT
              if f["slug"].startswith("dre_") and "pesquisa_interactiva" in f}
    assert fontes <= set(COBERTURA_DRE), f"sentinelas sem acto de referência: {fontes - set(COBERTURA_DRE)}"
    assert _temas_sem_cobertura(regras) == [], (
        "tema sem regra em data/vigilancia_dr.yaml com a página ainda publicada — um pendente cumprido passa a tema")


@pytest.mark.parametrize("retiradas,sem_cobertura", [
    ({"tema-garantia-publica"}, ["dre_habitacao_garantia", "dre_habitacao_garantia_portaria"]),
    ({"paer-revogacao"}, ["dre_habitacao_paer"]),
    ({"psu-regulamentacao", "tema-psu"}, ["dre_psu", "dre_psu_regulamentacao"]),
    ({"ias-anual", "tema-trabalho-rendimento"}, ["dre_ias"]),
])
def test_cobertura_falha_se_a_regra_sair_com_a_pagina_publicada(regras, tmp_path, retiradas, sem_cobertura):
    sem = o.Regras([r for r in regras.regras if r.id not in retiradas], regras.excluir_serie2_tipos,
                   regras.excluir_serie2_inicio, regras.excluir_serie2_emissores)
    assert len(sem.regras) == len(regras.regras) - len(retiradas)
    assert _temas_sem_cobertura(sem) == sem_cobertura
    assert _temas_sem_cobertura(sem, raiz=tmp_path) == []  # sem páginas publicadas, nada a exigir


def test_regra_invalida_e_recusada(tmp_path):
    p = tmp_path / "v.yaml"
    p.write_text(yaml.safe_dump({"regras": [{"id": "x", "titulo": "x", "tipo": "outro", "termos": ["a"],
                                             "paginas": ["a.html"]}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="pendente ou tema"):
        o.carregar_regras(p)
    p.write_text(yaml.safe_dump({"regras": [{"id": "x", "titulo": "x", "tipo": "tema", "termos": ["a"],
                                             "paginas": ["a.html"]}] * 2}), encoding="utf-8")
    with pytest.raises(ValueError, match="repetido"):
        o.carregar_regras(p)


def test_sentinela_dre_smn_retirada_e_coberta_pelo_observador():
    """dre_smn saiu (cega: 8 resultados por relevância, o mais recente de
    2021). O decreto-lei do salário mínimo fica só com o observador — esta
    regra não pode desaparecer sem outra cobertura."""
    import gerir_estado_fontes
    fontes = (RAIZ / "scripts" / "scraper_playwright.py").read_text(encoding="utf-8")
    assert '"slug": "dre_smn"' not in fontes and '"dre_smn": FonteConfig' not in fontes
    assert "dre_smn" not in gerir_estado_fontes.SLUGS_MONITORIZADOS
    assert "dre_smn" not in WORKFLOW.read_text(encoding="utf-8")
    regra = next(r for r in o.carregar_regras().regras if r.id == "salario-minimo-anual")
    assert regra.tipo == "pendente" and "salario-minimo-2027.html" in regra.paginas


# ─── Janela, estado e registo ─────────────────────────────────────────────

def test_datas_a_ler():
    hoje = date(2026, 12, 9)
    assert o.datas_a_ler({}, hoje) == ["2026-12-08", "2026-12-09"]
    # Recupera os dias desde a última leitura completa.
    assert o.datas_a_ler({"ultima_data_completa": "2026-12-05"}, hoje) == [
        "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"]
    # Já lido hoje: relê ontem (suplementos tardios) e hoje.
    assert o.datas_a_ler({"ultima_data_completa": "2026-12-09"}, hoje) == ["2026-12-08", "2026-12-09"]
    # Nunca mais de JANELA_MAX_DIAS para trás.
    longe = o.datas_a_ler({"ultima_data_completa": "2026-09-01"}, hoje)
    assert len(longe) == o.JANELA_MAX_DIAS and longe[-1] == "2026-12-09"


def test_dia_falhado_trava_o_avanco_e_conta_falha():
    res = {"2026-12-07": {"ok": True, "actos": []}, "2026-12-08": {"ok": False, "erro": "x"},
           "2026-12-09": {"ok": True, "actos": []}}
    e = o.actualizar_estado({"ultima_data_completa": "2026-12-06", "falhas_consecutivas": 2},
                            res, [], date(2026, 12, 9), "agora")
    assert e["ultima_data_completa"] == "2026-12-07"   # o 8 fica para a corrida seguinte
    assert e["falhas_consecutivas"] == 3 and e["estado"] == "BLOQUEADO"
    assert e["ultima_falha"]["datas"] == ["2026-12-08"]
    ok = o.actualizar_estado(e, {"2026-12-08": {"ok": True, "actos": []},
                                 "2026-12-09": {"ok": True, "actos": []}}, [], date(2026, 12, 9), "depois")
    assert ok["falhas_consecutivas"] == 0 and ok["estado"] == "OK"
    assert ok["ultima_data_completa"] == "2026-12-08"   # hoje nunca conta como lido por inteiro


def _corridas(regras, dias, publicacao, falham=()):
    """Corridas em `dias` (AAAA-MM-DD), uma por dia. Um acto do DIA_D só
    aparece no DR a partir da corrida de `publicacao`."""
    estado, reportados = {"ultima_data_completa": "2026-12-08"}, []
    a = acto("Portaria n.º 600/2026/1", "Atualização anual do valor do indexante dos apoios sociais.", i="42")
    for dia in dias:
        hoje = date.fromisoformat(dia)
        res = {d: {"ok": False, "erro": "HTTP 503"} if dia in falham else
                  {"ok": True, "actos": [a] if d == DIA_D and dia >= publicacao else []}
               for d in o.datas_a_ler(estado, hoje)}
        estado, _, novas = o.processar(res, regras, estado, hoje, dia)
        reportados += [(dia, c["id"]) for c in novas]
        if dia not in falham:
            assert estado["ultima_data_completa"] == (hoje - timedelta(days=1)).isoformat()
    return reportados


DIA_D = "2026-12-10"


def test_dia_lido_vazio_e_corrida_seguinte_falhada_nao_perde_o_acto(regras):
    assert _corridas(regras, ["2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13"], "2026-12-11",
                     falham=["2026-12-11"]) == [("2026-12-12", "42")]


def test_dia_lido_vazio_e_sem_corrida_no_dia_seguinte_nao_perde_o_acto(regras):
    assert _corridas(regras, ["2026-12-10", "2026-12-12", "2026-12-13"], "2026-12-11") == [("2026-12-12", "42")]


@pytest.mark.parametrize("publicacao", ["2026-12-10", "2026-12-11"])
def test_corridas_normais_reportam_uma_so_vez(regras, publicacao):
    dias = ["2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13"]
    assert _corridas(regras, dias, publicacao) == [(publicacao, "42")]


def test_reportados_nao_repetem_e_expiram(regras):
    a = acto("Portaria n.º 480-A/2025/1", "Atualização anual do valor do indexante dos apoios sociais.", i="999")
    res = {"2026-12-09": {"ok": True, "actos": [a]}}
    e1, _, novas1 = o.processar(res, regras, {}, date(2026, 12, 9), "t1")
    assert [c["id"] for c in novas1] == ["999"]
    e2, _, novas2 = o.processar(res, regras, e1, date(2026, 12, 10), "t2")
    assert novas2 == []                                  # relido no dia seguinte: não repete
    e3 = o.actualizar_estado(e2, {}, [], date(2027, 3, 1), "t3")
    assert "999" not in e3["reportados"]                 # limpo ao fim de DIAS_GUARDAR_REPORTADOS


def test_dia_falhado_nao_gera_registo(regras):
    _, registos, _ = o.processar({"2026-12-09": {"ok": False, "erro": "x"}}, regras, {}, date(2026, 12, 9), "t")
    assert registos == []


def test_registo_mensal_substitui_dia_relido(tmp_path, regras):
    a1 = acto("Portaria n.º 1/2026", "Altera x")
    _, reg1, _ = o.processar({"2026-11-30": {"ok": True, "actos": [a1]},
                              "2026-12-01": {"ok": True, "actos": []}}, regras, {}, date(2026, 12, 1), "t")
    o.gravar_registo(reg1, tmp_path)
    _, reg2, _ = o.processar({"2026-12-01": {"ok": True, "actos": [a1 | {"data": "2026-12-01"}]}},
                             regras, {}, date(2026, 12, 2), "t")
    o.gravar_registo(reg2, tmp_path)
    nov = json.loads((tmp_path / "registo-2026-11.json").read_text())
    dez = json.loads((tmp_path / "registo-2026-12.json").read_text())
    assert [r["data"] for r in nov] == ["2026-11-30"]
    assert [r["data"] for r in dez] == ["2026-12-01"] and dez[0]["serie_I"]["actos"] == 1


def test_main_com_leitura_falhada_nao_avanca_e_marca_bloqueado(tmp_path, monkeypatch):
    monkeypatch.setattr(o, "DIR_OBS", tmp_path)
    monkeypatch.setattr(o, "ESTADO_PATH", tmp_path / "estado.json")
    monkeypatch.setattr(o, "SAIDA_ISSUE", tmp_path / "saida.json")
    monkeypatch.setattr(o, "hoje_lisboa", lambda: date(2026, 12, 9))
    monkeypatch.setattr(o, "ler_datas", lambda datas: {d: {"ok": False, "erro": "página inicial do DR ilegível"}
                                                       for d in datas})
    (tmp_path / "estado.json").write_text(json.dumps({"ultima_data_completa": "2026-12-07",
                                                      "falhas_consecutivas": 2}))
    assert o.main([]) == 0
    estado = json.loads((tmp_path / "estado.json").read_text())
    saida = json.loads((tmp_path / "saida.json").read_text())
    assert estado["ultima_data_completa"] == "2026-12-07"
    assert estado["falhas_consecutivas"] == 3 and saida["falhas_consecutivas"] == 3
    assert saida["datas_falhadas"] == ["2026-12-08", "2026-12-09"] and saida["correspondencias"] == []


def test_main_com_sucesso_grava_estado_registo_e_correspondencias(tmp_path, monkeypatch):
    monkeypatch.setattr(o, "DIR_OBS", tmp_path)
    monkeypatch.setattr(o, "ESTADO_PATH", tmp_path / "estado.json")
    monkeypatch.setattr(o, "SAIDA_ISSUE", tmp_path / "saida.json")
    monkeypatch.setattr(o, "hoje_lisboa", lambda: date(2026, 12, 9))
    ias = acto("Portaria n.º 600/2026/1", "Procede à atualização anual do valor do indexante dos apoios sociais.",
               i="42")
    monkeypatch.setattr(o, "ler_datas", lambda datas: {d: {"ok": True, "actos": [ias] if d == "2026-12-09" else []}
                                                       for d in datas})
    assert o.main([]) == 0
    saida = json.loads((tmp_path / "saida.json").read_text())
    c = saida["correspondencias"][0]
    assert c["titulo"] == "Portaria n.º 600/2026/1" and "ias-anual" in c["regras"]
    assert any(r["tipo"] == "pendente" and "ias-2027.html" in r["paginas"] for r in c["regras_detalhe"])
    assert json.loads((tmp_path / "estado.json").read_text())["estado"] == "OK"
    assert (tmp_path / "registo-2026-12.json").exists()


def test_main_com_datas_nunca_mexe_na_ultima_data_completa(tmp_path, monkeypatch):
    monkeypatch.setattr(o, "DIR_OBS", tmp_path)
    monkeypatch.setattr(o, "ESTADO_PATH", tmp_path / "estado.json")
    monkeypatch.setattr(o, "SAIDA_ISSUE", tmp_path / "saida.json")
    monkeypatch.setattr(o, "hoje_lisboa", lambda: date(2026, 12, 9))
    monkeypatch.setattr(o, "ler_datas", lambda datas: {d: {"ok": True, "actos": []} for d in datas})
    # Ler só o dia 8 não prova que 2 a 7 foram lidos.
    (tmp_path / "estado.json").write_text(json.dumps({"ultima_data_completa": "2026-12-01"}))
    assert o.main(["--datas", "2026-12-08"]) == 0
    assert json.loads((tmp_path / "estado.json").read_text())["ultima_data_completa"] == "2026-12-01"
    (tmp_path / "estado.json").unlink()
    assert o.main(["--datas", "2026-12-08"]) == 0
    assert "ultima_data_completa" not in json.loads((tmp_path / "estado.json").read_text())


def test_estado_so_e_gravado_depois_da_saida_para_as_issues(tmp_path, monkeypatch):
    """Se a saída não chegar a ser escrita, o acto não pode ficar em
    `reportados`: o passo das Issues não o publicaria e nunca mais voltava."""
    monkeypatch.setattr(o, "DIR_OBS", tmp_path)
    monkeypatch.setattr(o, "ESTADO_PATH", tmp_path / "estado.json")
    monkeypatch.setattr(o, "SAIDA_ISSUE", tmp_path / "nao-existe" / "saida.json")
    monkeypatch.setattr(o, "ler_datas", lambda datas: {d: {"ok": True, "actos": []} for d in datas})
    with pytest.raises(OSError):
        o.main([])
    assert not (tmp_path / "estado.json").exists()


# ─── Ligação ao pipeline ──────────────────────────────────────────────────

def test_pipeline_corre_o_observador_e_nunca_esconde_um_erro():
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    passos = wf["jobs"]["pipeline"]["steps"]
    nomes = [p.get("name") for p in passos]
    obs = next(p for p in passos if p.get("id") == "observador")
    assert obs["run"].strip() == "python3 scripts/observador_dr.py"
    assert obs.get("continue-on-error") is True and obs.get("timeout-minutes")
    iss = next(p for p in passos if p.get("name") == "Issues do Observador do DR")
    assert "steps.observador.outcome == 'success'" in iss["env"]["OBSERVADOR_CORREU"]
    assert "issue_observador_dr.js" in iss["with"]["script"]
    # As Issues vêm logo a seguir ao observador e ANTES do commit. Até
    # 2026-12-22 era ao contrário, de propósito ("o estado já está gravado"),
    # mas o estado marca os actos como reportados: com o commit primeiro, uma
    # falha a criar a Issue perdia-os para sempre. Assim, se as Issues
    # falharem, o job pára sem commit e a corrida seguinte repete; os
    # marcadores dr-id (issue_observador_dr.js) evitam publicar duas vezes.
    assert nomes.index("Issues do Observador do DR") == nomes.index("Observador do Diário da República") + 1
    assert nomes.index("Issues do Observador do DR") < nomes.index("Commit e push (único por dia)")
    assert "continue-on-error" not in iss and iss["with"]["retries"] == 3
    # Correm mesmo que o scrape falhe; o commit não (continua sem `if`).
    assert obs["if"] == iss["if"] == "${{ !cancelled() }}"
    commit = next(p for p in passos if p.get("name") == "Commit e push (único por dia)")
    assert "git add data/" in commit["run"] and "if" not in commit


def test_varias_falhas_no_mesmo_dia_contam_um_dia():
    """Com várias leituras por dia, um dia mau não abre a Issue dos 3 dias."""
    falha = {"2026-12-30": {"ok": False, "erro": "HTTP 503"}}
    e = {}
    for _ in range(3):
        e = o.actualizar_estado(e, falha, [], date(2026, 12, 30), "2026-12-30T20:00:00+00:00")
    assert e["falhas_consecutivas"] == 1
    e = o.actualizar_estado(e, falha, [], date(2026, 12, 31), "2026-12-31T10:00:00+00:00")
    assert e["falhas_consecutivas"] == 2
    bom = {"2026-12-31": {"ok": True, "actos": []}}
    e = o.actualizar_estado(e, bom, [], date(2026, 12, 31), "2026-12-31T16:00:00+00:00")
    assert e["falhas_consecutivas"] == 0
    e = o.actualizar_estado(e, falha, [], date(2026, 12, 31), "2026-12-31T19:00:00+00:00")
    assert e["falhas_consecutivas"] == 1


def test_leituras_da_tarde_partilham_estado_e_fila_com_o_pipeline():
    pasta = WORKFLOW.parent
    diario = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    tarde = yaml.safe_load((pasta / "observador-dr.yml").read_text(encoding="utf-8"))
    assert tarde["concurrency"] == diario["concurrency"]
    for wf, job in ((diario, "pipeline"), (tarde, "observador")):
        checkout = next(p for p in wf["jobs"][job]["steps"] if p.get("name") == "Checkout")
        assert checkout["with"]["ref"] == "${{ github.ref }}"    # nunca o estado de quando foi pedida
    nomes = [p["name"] for p in tarde["jobs"]["observador"]["steps"]]
    ordem = ["Observador do Diário da República", "Issues do Observador do DR",
             "Guardrail — só data/dr_observador/", "Commit e push do estado"]
    assert [n for n in nomes if n in ordem] == ordem
