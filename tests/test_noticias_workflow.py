"""Notícias diárias no pipeline-diario.yml: uma falha de gerar_noticias.py não
pára o resto do pipeline, mas deixa o job vermelho. Até 2026-12-22 o passo
usava «|| echo» e o job ficava verde."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import yaml

import test_fontes_sem_leitura as tfs
from test_fontes_sem_leitura import raiz  # noqa: F401  (fixture)

RAIZ = Path(__file__).resolve().parent.parent
PASSOS = yaml.safe_load(
    (RAIZ / ".github" / "workflows" / "pipeline-diario.yml").read_text(encoding="utf-8")
)["jobs"]["pipeline"]["steps"]


def _indice(texto):
    return next(i for i, p in enumerate(PASSOS) if texto in str(p.get("run", "")))


def test_passo_das_noticias_nao_esconde_o_erro():
    passo = PASSOS[_indice("gerar_noticias.py")]
    # Comando sozinho: nada que troque o código de saída (|| echo, || true, ;).
    assert passo["run"].strip() == "python scripts/gerar_noticias.py"
    assert passo["continue-on-error"] is True
    ids = [p["id"] for p in PASSOS if "id" in p]
    assert ids.count(passo["id"]) == 1


def test_passo_final_falha_depois_do_smoke_se_as_noticias_falharam():
    id_noticias = PASSOS[_indice("gerar_noticias.py")]["id"]
    final = PASSOS[-1]
    assert _indice("smoke_producao.sh") < len(PASSOS) - 1
    # `outcome`, nunca `conclusion`: com continue-on-error essa é «success».
    # !cancelled(): corre também quando o smoke ou uma Issue falharam.
    assert final["if"] == f"${{{{ !cancelled() && steps.{id_noticias}.outcome == 'failure' }}}}"
    assert not final.get("continue-on-error")
    r = subprocess.run(["bash", "-e", "-c", final["run"]], capture_output=True, text=True)
    assert r.returncode != 0 and r.stdout.startswith("::error::")


def test_nenhum_passo_seguinte_depende_do_sucesso_das_noticias():
    i = _indice("gerar_noticias.py")
    dependentes = [p.get("name") for p in PASSOS[i + 1:-1] if f"steps.{PASSOS[i]['id']}." in str(p)]
    assert dependentes == []


def test_issue_de_feed_morto_nao_diz_confirmado_sem_leitura_de_hoje(raiz):  # noqa: F811
    """Sem leitura de hoje o estado fica MORTO; o comentário não pode dizer
    que foi confirmado hoje, nem a Issue fechar."""
    (raiz.dados / "estado_feeds.json").write_text(
        json.dumps({"rsi": {"estado": "MORTO", "dias_consecutivos_morto": 4, "ultima_ok": None}}), encoding="utf-8")
    aberta = {"number": 9, "title": "📡 Feed morto: rsi (2026-03-01)", "labels": ["feed-morto"]}
    for dia, texto in [("2026-03-03", "sem leitura dos feeds em 2026-03-04"), ("2026-03-04", "confirmado em 2026-03-04")]:
        (raiz.dados / "feeds_saude_hoje.json").write_text(
            json.dumps([{"nome": "rsi", "estado": "MORTO", "data": dia}]), encoding="utf-8")
        [(tipo, c)] = tfs._passo_das_issues(raiz, [aberta])
        assert tipo == "comment" and c["body"].endswith(f"{texto}.")
