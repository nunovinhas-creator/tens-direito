"""IndexNow — ficheiro-chave, escolha das páginas e tratamento da resposta."""
import json
import sys
import urllib.error
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import enviar_indexnow as ix  # noqa: E402


def test_ficheiro_chave_unico_e_valido_na_raiz():
    chave = ix.ler_chave(RAIZ)
    assert ix.RE_CHAVE.match(chave)
    assert (RAIZ / f"{chave}.txt").read_text(encoding="utf-8").strip() == chave


def test_chave_nunca_escrita_no_script():
    chave = ix.ler_chave(RAIZ)
    assert chave not in (RAIZ / "scripts" / "enviar_indexnow.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("caminho,esperado", [
    ("abono-de-familia.html", True),
    ("p/familia.html", True),
    ("documentos/recurso-hierarquico-seguranca-social.html", True),
    ("tests/fixtures/x.html", False),
    ("assets/img/og/x.jpg", False),
    ("data/noticias.json", False),
])
def test_so_paginas_das_pastas_publicadas(caminho, esperado):
    assert ix.e_pagina_publicada(caminho) is esperado


def test_url_vem_da_canonica_real():
    assert ix.urls_dos_ficheiros(["index.html", "subsidio-natal.html"], RAIZ) == [
        "https://tensdireito.com/",
        "https://tensdireito.com/subsidio-natal.html",
    ]


def test_pagina_noindex_nunca_e_enviada():
    assert ix.urls_dos_ficheiros(["404.html"], RAIZ) == []


def test_pagina_apagada_ou_sem_canonica_nunca_e_enviada(tmp_path):
    (tmp_path / "sem.html").write_text("<html><head></head></html>", encoding="utf-8")
    assert ix.urls_dos_ficheiros(["sem.html", "nao-existe.html"], tmp_path) == []


def test_canonica_de_outro_dominio_nunca_e_enviada(tmp_path):
    (tmp_path / "x.html").write_text(
        '<link rel="canonical" href="https://outro.pt/x.html">', encoding="utf-8")
    assert ix.urls_dos_ficheiros(["x.html"], tmp_path) == []


def _post_fixo(estado, texto=""):
    enviados = []

    def post(url, corpo):
        enviados.append((url, json.loads(corpo)))
        return estado, texto
    return post, enviados


@pytest.mark.parametrize("estado", [200, 202])
def test_200_e_202_contam_como_enviado(estado):
    post, enviados = _post_fixo(estado)
    assert ix.enviar(["https://tensdireito.com/x.html"], "a" * 32, post) == 0
    url, corpo = enviados[0]
    assert url == ix.ENDPOINT
    assert corpo == {
        "host": "tensdireito.com",
        "key": "a" * 32,
        "keyLocation": f"https://tensdireito.com/{'a' * 32}.txt",
        "urlList": ["https://tensdireito.com/x.html"],
    }


@pytest.mark.parametrize("estado", [400, 403, 422, 429, 500])
def test_recusa_nunca_parece_sucesso(estado):
    post, _ = _post_fixo(estado, "erro")
    assert ix.enviar(["https://tensdireito.com/x.html"], "a" * 32, post) == 1


def test_falha_de_rede_nunca_parece_sucesso():
    def post(url, corpo):
        raise urllib.error.URLError("sem rede")
    assert ix.enviar(["https://tensdireito.com/x.html"], "a" * 32, post) == 1


def test_urls_manuais_de_outro_dominio_sao_recusadas():
    assert ix.main(["--urls", "https://outro.pt/x.html", "--dry-run"]) == 1


def test_workflow_so_le_e_nunca_faz_push():
    wf = yaml.safe_load((RAIZ / ".github/workflows/indexnow.yml").read_text(encoding="utf-8"))
    assert wf["permissions"] == {"contents": "read"}
    texto = (RAIZ / ".github/workflows/indexnow.yml").read_text(encoding="utf-8")
    assert "git push" not in texto
    gatilhos = wf[True] if True in wf else wf["on"]
    assert gatilhos["push"]["branches"] == ["main"]
