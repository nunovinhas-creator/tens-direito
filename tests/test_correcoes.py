"""Página «Correções» (correcoes.html) e as promessas que o site deixou de
fazer sobre si próprio (2026-12-22). Corre sobre os ficheiros reais."""
import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

from sincronizar_clusters import encontrar_paginas  # noqa: E402
from verificar_datas import MESES, e_auto_gerado  # noqa: E402

HTML = (RAIZ / "correcoes.html").read_text(encoding="utf-8")
MAIN = re.search(r"<main[\s\S]*?</main>", HTML).group(0)
ENTRADAS = re.findall(r'<article class="card correcao">[\s\S]*?</article>', MAIN)


def _dias():
    dias = re.findall(r'<h2 class="correcoes-dia">(\d{1,2}) de (\w+) de (\d{4})</h2>', MAIN)
    return [date(int(a), MESES[m], int(d)) for d, m, a in dias]


def test_dias_do_mais_recente_para_o_mais_antigo():
    dias = _dias()
    assert dias and dias == sorted(set(dias), reverse=True)


def test_date_modified_e_o_dia_da_correcao_mais_recente():
    bloco = json.loads(re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>', HTML).group(1))
    assert bloco["dateModified"] == max(_dias()).isoformat()


@pytest.mark.parametrize("entrada", ENTRADAS, ids=lambda e: re.search(r"<h3>(.*?)</h3>", e).group(1))
def test_cada_entrada_diz_onde_o_que_estava_e_o_que_e_correto(entrada):
    rotulos = re.findall(r"<dt>(.*?)</dt><dd>(?=\S)", entrada)
    assert rotulos[:3] == ["Onde", "Estava", "Correto"]
    assert rotulos[3:] in ([], ["Fonte"])
    for destino in re.findall(r'href="/([^"#]+)"', entrada):
        assert (RAIZ / destino).is_file(), destino


def test_as_datas_do_registo_nao_abrem_alertas_de_data_antiga():
    assert e_auto_gerado("correcoes.html")


def test_sobre_liga_a_pagina_e_declara_a_nos_dados_estruturados():
    sobre = (RAIZ / "sobre.html").read_text(encoding="utf-8")
    assert '<a href="/correcoes.html">' in sobre
    assert '"correctionsPolicy": "https://tensdireito.com/correcoes.html"' in sobre


@pytest.mark.parametrize("promessa", [
    "sempre atualizado", "verificadas automaticamente", "com fonte verificada",
    "sem fins comerciais", "</strong> de fontes oficiais —",
])
def test_promessas_que_o_site_nao_cumpria_nao_voltam(promessa):
    com_promessa = [
        str(p.relative_to(RAIZ)) for p in encontrar_paginas(RAIZ)
        if promessa in p.read_text(encoding="utf-8").lower()
    ]
    assert com_promessa == []


def test_pipeline_nao_avanca_datas_da_pagina_inicial_sem_revisao():
    workflow = (RAIZ / ".github/workflows/pipeline-diario.yml").read_text(encoding="utf-8")
    assert "ultima-revisao-mes" not in workflow
    assert "dateModified" not in workflow
    assert "dateModified" not in (RAIZ / "index.html").read_text(encoding="utf-8")
