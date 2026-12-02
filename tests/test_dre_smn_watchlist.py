"""Sentinela de SINAL para o decreto-lei do salário mínimo (2026-12-02).

Mesmo mecanismo do `dre_ias`: pesquisa de frase exacta no
diariodarepublica.pt, só que reage a Decreto-Lei (`detectar_decreto_lei`),
o instrumento que fixa a retribuição mínima mensal garantida todos os anos.
Nunca extrai nem escreve nenhum valor. Nunca calibrado contra o site real
nesta sessão (rede bloqueada) — testa só a lógica offline.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import scraper_playwright as sp  # noqa: E402
from gerir_estado_fontes import SLUGS_MONITORIZADOS  # noqa: E402
from preparar_canal import SENTINELAS_DIRIGIDOS  # noqa: E402

SLUG = "dre_smn"
TERMO = '"retribuição mínima mensal garantida"'
RAIZ = Path(__file__).parent.parent


def _fonte():
    return next(f for f in sp.FONTES_PLAYWRIGHT if f["slug"] == SLUG)


def _deteccao():
    return _fonte()["detectar_decreto_lei"]


def _avisos(monkeypatch):
    capturados = []
    monkeypatch.setattr(sp, "_registar_aviso", lambda slug, motivo: capturados.append((slug, motivo)))
    return capturados


def _detectar(conteudo):
    d = _deteccao()
    return sp._detectar_decreto_lei_generico(
        SLUG, conteudo, d["chave_aviso"], d["mensagem_log"], data_minima=d["desde"]
    )


def test_config_e_perfil():
    config = sp._fonte_config(SLUG)
    assert config.ancora_conteudo == (TERMO,)
    assert config.min_chars_uteis >= 1000
    perfil = sp._perfil_fonte(SLUG)
    assert perfil.stealth is False and perfil.headers_custom is False


def test_fonte_pesquisa_interactiva_e_so_decreto_lei():
    fonte = _fonte()
    assert fonte["url"] == "https://diariodarepublica.pt/dr/home"
    assert fonte["pesquisa_interactiva"]["termo"] == TERMO
    assert "detectar_portaria" not in fonte
    assert _deteccao()["chave_aviso"] == "dre_smn_decreto_detectado"
    assert _deteccao()["desde"] == "2026-12-02"


def test_registada_na_maquina_de_estados_no_canal_e_no_workflow():
    assert SLUG in SLUGS_MONITORIZADOS
    assert "dre_smn_decreto_detectado" in SENTINELAS_DIRIGIDOS
    wf = (RAIZ / ".github/workflows/pipeline-diario.yml").read_text(encoding="utf-8")
    assert "'dre_smn': 'https://diariodarepublica.pt/dr/home'" in wf
    assert "l.includes('dre_smn_decreto_detectado')" in wf
    assert "salario-minimo-2027.html" in wf


def test_decreto_lei_novo_dispara(monkeypatch):
    capturados = _avisos(monkeypatch)
    conteudo = {
        "titulo": "",
        "itens_lista": [
            "Decreto-Lei n.º 150/2026 - Diário da República n.º 250/2026, Série I de 2026-12-28",
        ],
        "paragrafos": ["Atualiza o valor da retribuição mínima mensal garantida para 2027."],
    }
    assert _detectar(conteudo) is True
    assert len(capturados) == 1
    assert capturados[0][1].startswith("dre_smn_decreto_detectado:")
    assert "Decreto-Lei n.º 150/2026" in capturados[0][1]


def test_decreto_lei_de_2026_ja_conhecido_nunca_dispara(monkeypatch):
    """O DL 139/2025 (salário mínimo de 2026) aparece sempre na pesquisa."""
    capturados = _avisos(monkeypatch)
    conteudo = {
        "titulo": "",
        "itens_lista": [
            "Decreto-Lei n.º 139/2025 - Diário da República n.º 249/2025, Série I de 2025-12-29",
            "Decreto-Lei n.º 112/2024 - Diário da República n.º 251/2024, Série I de 2024-12-27",
        ],
        "paragrafos": [],
    }
    assert _detectar(conteudo) is False
    assert capturados == []


def test_portaria_ou_despacho_nunca_disparam(monkeypatch):
    capturados = _avisos(monkeypatch)
    conteudo = {
        "titulo": "",
        "itens_lista": [
            "Portaria n.º 10/2027 - Diário da República n.º 5/2027, Série I de 2027-01-08",
            "Despacho n.º 300/2027 - Diário da República n.º 6/2027, Série II de 2027-01-09",
        ],
        "paragrafos": [],
    }
    assert _detectar(conteudo) is False
    assert capturados == []


def test_conteudo_vazio_nunca_dispara(monkeypatch):
    capturados = _avisos(monkeypatch)
    assert _detectar({}) is False
    assert capturados == []
