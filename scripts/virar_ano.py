#!/usr/bin/env python3
"""Viragem de ano dos metadados (title, description, og/twitter, headline, H1).

A 1 de janeiro, `tests/test_anos_metadados.py` passa a falhar em qualquer
página com o ano anterior no `<title>`/description — e esse teste corre no
Step 4c do `pipeline-diario.yml`, sem `continue-on-error`. Este script
prepara a viragem antes dessa data:

    python scripts/virar_ano.py --para 2027              # relatório (só leitura)
    python scripts/virar_ano.py --para 2027 --grupo B    # mostra o que mudaria
    python scripts/virar_ano.py --para 2027 --grupo B --write

Cada ocorrência do ano antigo no title/description é classificada:

- `citacao`   — faz parte do número de um diploma ("DL 166/2026", "n.º 71/2026/1")
- `data`      — faz parte de uma data ("31/12/2026", "dezembro de 2026")
- `ano_letivo`— "2026/2027"
- `solto`     — ano corrente ("Abono de Família 2026") — o único que se troca

Cada página fica num grupo (ver `GRUPOS`, decisão editorial curada à mão):

- `A` — o ano acompanha valores que dependem de um diploma de 2027 (IAS,
        portarias, OE). Só se troca depois de esse diploma estar confirmado
        e os valores actualizados. Sem ele, a 1/1 vai para excepção temporária
        (plano B, aprovado pelo Nuno a 2026-12-01).
- `B` — o ano é só "o ano corrente" (regras sem valores anuais). Troca-se no
        fim de dezembro.
- `C` — excepção deliberada em EXCECOES_ANOS_HISTORICOS (citação, data, ano
        lectivo em curso, rendimentos do ano anterior). Só se acrescenta a
        1/1 — antes disso o braço "já resolvida" do teste falha.
- `M` — revisão manual (PSU — Fase 2 do plano 2027 —, prazos que terminam a
        31/12, páginas geradas por workflow).

`--write` só troca ocorrências `solto` de páginas do grupo pedido, e só nas
zonas de metadados + H1. Nunca toca no corpo do artigo. Depois de escrever:
`python scripts/gerar_og_images.py --write` (o og:title mudou) e a suite.

Plano completo: documento do projecto `claude/plano-2027-psu.md`.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
from sincronizar_clusters import encontrar_paginas  # noqa: E402

REGEX_ANO = re.compile(r"\b(19|20)\d{2}\b")

MESES = (
    "janeiro|fevereiro|março|marco|abril|maio|junho|julho|agosto|"
    "setembro|outubro|novembro|dezembro"
)

# Zonas onde o ano é trocado. Cada regex tem um único grupo: o texto onde
# se faz a substituição. Title e description são as zonas que o teste vê;
# as outras acompanham-nas para não ficarem a divergir.
ZONAS = {
    "title": re.compile(r"<title>(.*?)</title>", re.S),
    "description": re.compile(r'<meta name="description" content="([^"]*)"'),
    "og:title": re.compile(r'<meta property="og:title" content="([^"]*)"'),
    "og:description": re.compile(r'<meta property="og:description" content="([^"]*)"'),
    "twitter:title": re.compile(r'<meta name="twitter:title" content="([^"]*)"'),
    "twitter:description": re.compile(r'<meta name="twitter:description" content="([^"]*)"'),
    "headline": re.compile(r'"headline":\s*"([^"]*)"'),
    "h1": re.compile(r"<h1[^>]*>(.*?)</h1>", re.S),
}
ZONAS_DO_TESTE = ("title", "description")

# ---------------------------------------------------------------------------
# Grupos — decisão editorial (2026-12-01). Página com ano antigo e sem
# entrada aqui cai em "B" por omissão, mas o relatório marca-a "(omissão)"
# para nunca passar despercebida.
# ---------------------------------------------------------------------------
GRUPOS: dict[str, tuple[str, str]] = {
    # A — valores de 2027 dependem de diploma ainda por publicar
    "abono-de-familia.html": ("A", "valores do abono (Portaria anual + IAS)"),
    "abono-pre-natal.html": ("A", "valores do abono pré-natal (Portaria anual)"),
    "bonificacao-deficiencia-abono.html": ("A", "valores da bonificação (Portaria anual)"),
    "complemento-dependencia.html": ("A", "valores em % do IAS de 2027"),
    "complemento-solidario-idosos.html": ("A", "valor de referência do CSI 2027"),
    "cuidador-informal.html": ("A", "subsídio = 1,1 × IAS"),
    "garantia-para-a-infancia.html": ("A", "valor mensal ligado ao abono/IAS"),
    "prestacao-social-para-a-inclusao.html": ("A", "Portaria de actualização da PSI"),
    "subsidio-desemprego.html": ("A", "piso e tecto em IAS (title com €)"),
    "subsidio-parental.html": ("A", "valores mínimos em IAS + lei da licença parental (#331)"),
    "baixa-medica-subsidio-doenca.html": ("A", "pisos do subsídio de doença"),
    "assistencia-familia-filhos.html": ("A", "valores dos subsídios por assistência"),
    "amim.html": ("A", "limites de IRS em IAS"),
    "amim-beneficios-fiscais.html": ("A", "deduções de IRS do OE 2027"),
    "imt-jovem.html": ("A", "limiares do IMT de 2027 (OE 2027)"),
    "simulador-imt-jovem.html": ("A", "limiares do IMT de 2027 (OE 2027)"),
    "garantia-publica-credito-habitacao.html": ("A", "prorrogada até 31/12/2027 (Portaria n.º 564/2026/1); limite de rendimento = 8.º escalão de IRS do OE 2027"),
    "tarifa-social-energia.html": ("B", "desconto da luz de 2027 já publicado (Despacho n.º 12419/2026, 33,8%) — o corpo e o cartão de p/habitacao.html passam «em 2026» → «em 2027» à mão a 1/1"),
    "simulador-abono.html": ("A", "parâmetros do abono 2027"),
    "simulador-csi.html": ("A", "parâmetros do CSI 2027"),
    "simulador-subsidio-desemprego.html": ("A", "parâmetros IAS 2027"),
    "simulador-subsidio-doenca.html": ("A", "parâmetros IAS 2027"),
    "simulador-universal.html": ("A", "condições em IAS 2027"),
    "decimo-quarto-mes-pensoes.html": ("A", "datas de pagamento de 2027"),
    "pensao-minima.html": ("A", "valores mínimos de 2027 (portaria de actualização das pensões)"),
    "subsidio-natal.html": ("A", "datas de pagamento de 2027"),
    "registo-criminal-online.html": ("A", "preço — confirmar emolumentos de 2027"),
    "renovar-cartao-cidadao.html": ("A", "preço — confirmar emolumentos de 2027"),
    # B — ano corrente, sem valores anuais (revistas a 2026-12-01)
    "apoio-extraordinario-renda.html": ("B", "estado do PAER — sem valores anuais"),
    "cartao-europeu-estacionamento.html": ("B", "regras sem valores anuais"),
    "certidao-situacao-tributaria.html": ("B", "procedimento"),
    "como-pedir-niss.html": ("B", "procedimento"),
    "creche-gratuita.html": ("B", "regras sem valores anuais"),
    "declaracao-situacao-contributiva.html": ("B", "procedimento"),
    "marcar-atendimento-seguranca-social.html": ("B", "procedimento"),
    "numero-utente-sns.html": ("B", "procedimento"),
    "passe-sub23.html": ("B", "regras sem valores anuais"),
    "porta-65.html": ("B", "candidaturas contínuas — confirmar regras de 2027 do OE"),
    "primeiro-direito.html": ("B", "limites em IAS só no corpo, nunca no title"),
    "p/familia.html": ("B", "pilar — ano corrente"),
    "p/habitacao.html": ("B", "pilar — ano corrente"),
    "p/idosos-incapacidade-cuidadores.html": ("B", "pilar — ano corrente"),
    "p/reformas.html": ("B", "pilar — ano corrente"),
    # C — excepção deliberada a 1/1
    "irs-jovem.html": ("C", "rendimentos de 2026, declarados em 2027 (ROADMAP)"),
    "deducao-rendas-irs.html": ("C", "rendas de 2026, declaradas em 2027 — ou reescrever para 1.000 €"),
    "noticias-2026.html": ("C", "arquivo das notícias de 2026 — o ano é o assunto da página"),
    "acao-social-escolar.html": ("C", "ano lectivo 2026/2027 em curso até ao verão"),
    "bolsa-de-estudo-ensino-superior.html": ("C", "ano lectivo 2026/2027 em curso"),
    "complemento-alojamento-estudantes-deslocados.html": ("C", "ano lectivo 2026/2027 em curso"),
    "bolsa-de-merito.html": ("C", "ano lectivo 2026/2027 em curso (title com € — IAS)"),
    "bolsa-de-merito-ensino-superior.html": ("C", "o ano da mudança (2026) é o assunto da página"),
    "bolsas-secundario-ao-superior.html": ("C", "ano lectivo 2026/2027 em curso"),
    "calendario-escolar-apoios.html": ("C", "ano lectivo 2026/2027 em curso"),
    "manuais-escolares-mega.html": ("C", "ano lectivo 2026/2027 em curso"),
    "p/apoios-escolares.html": ("C", "ano lectivo 2026/2027 em curso"),
    "simulador-ase.html": ("C", "ano lectivo 2026/2027 em curso"),
    # M — revisão manual
    "rsi.html": ("M", "reescrever como 'RSI passou para a PSU' (decisão 1)"),
    "simulador-rsi.html": ("M", "transformar em comparador RSI vs PSU (decisão 2)"),
    "prestacao-social-unica.html": ("M", "Fase 2: pilar da PSU em vigor"),
    "psu-quando-entra-em-vigor.html": ("M", "juntar à página principal da PSU (decisão 3)"),
    "psu-quem-tem-direito.html": ("M", "Fase 2 PSU"),
    "psu-lista-13-apoios.html": ("M", "Fase 2 PSU"),
    "psu-trabalho-social.html": ("M", "Fase 2 PSU"),
    "psu-vs-abono-familia.html": ("M", "Fase 2 PSU"),
    "como-pedir-psu.html": ("M", "Fase 2 PSU"),
    "calendario-pagamentos-psu.html": ("M", "Fase 2 PSU"),
    "simulador-psu.html": ("M", "Fase 2 PSU (#293)"),
    "majoracao-subsidio-desemprego.html": ("M", "art. 49.º do DL 166/2026 muda o n.º 5 do art. 28.º-A a 31/12/2026"),
    "calendario-pagamentos-seguranca-social.html": ("M", "title gerado pelo calendario-mensal.yml — vira sozinho a 1/1 às 05:30"),
    "p/trabalho-rendimento.html": ("M", "recebe o cluster PSU (decisão 4)"),
}


@dataclass
class Ocorrencia:
    zona: str
    ano: int
    tipo: str
    contexto: str


def classificar(texto: str, inicio: int, fim: int) -> str:
    antes = texto[max(0, inicio - 30):inicio]
    depois = texto[fim:fim + 6]
    if re.match(r"/\s*(19|20)\d{2}\b", depois):
        return "ano_letivo"
    if re.search(r"\b(19|20)\d{2}/$", antes):
        return "ano_letivo"
    if re.search(r"\d{1,2}/\d{1,2}/$", antes):
        return "data"
    if re.search(r"\d[\dA-Z\-]*/$", antes):
        return "citacao"
    if re.search(rf"(?:{MESES})\s+(?:de\s+)?$", antes, re.I):
        return "data"
    return "solto"


def ocorrencias(html: str, ano_antigo: int, zonas=ZONAS) -> list[Ocorrencia]:
    res = []
    for nome, rx in zonas.items():
        for zm in rx.finditer(html):
            texto = zm.group(1)
            for m in REGEX_ANO.finditer(texto):
                if int(m.group(0)) != ano_antigo:
                    continue
                ctx = re.sub(r"\s+", " ", texto[max(0, m.start() - 30):m.end() + 30]).strip()
                res.append(Ocorrencia(nome, ano_antigo, classificar(texto, m.start(), m.end()), ctx))
    return res


def precisa_de_viragem(html: str, ano_antigo: int) -> bool:
    """Mesmo critério do teste: o ano antigo aparece no title/description."""
    return any(o.zona in ZONAS_DO_TESTE for o in ocorrencias(html, ano_antigo))


def trocar(html: str, ano_antigo: int, ano_novo: int) -> tuple[str, int]:
    """Troca só as ocorrências `solto` dentro das ZONAS. Devolve (html, n)."""
    total = 0

    def _na_zona(zm: re.Match) -> str:
        nonlocal total
        texto = zm.group(1)
        partes, ultimo = [], 0
        for m in REGEX_ANO.finditer(texto):
            if int(m.group(0)) == ano_antigo and classificar(texto, m.start(), m.end()) == "solto":
                partes.append(texto[ultimo:m.start()])
                partes.append(str(ano_novo))
                ultimo = m.end()
                total += 1
        partes.append(texto[ultimo:])
        novo = "".join(partes)
        a, b = zm.span(1)
        return zm.group(0)[: a - zm.start()] + novo + zm.group(0)[b - zm.start():]

    for rx in ZONAS.values():
        html = rx.sub(_na_zona, html)
    return html, total


def relatorio(raiz: Path, ano_antigo: int) -> list[dict]:
    linhas = []
    for p in encontrar_paginas(raiz):
        html = p.read_text(encoding="utf-8")
        if not precisa_de_viragem(html, ano_antigo):
            continue
        rel = str(p.relative_to(raiz))
        grupo, motivo = GRUPOS.get(rel, ("B", "(omissão) ano corrente, sem valores anuais"))
        occ = [o for o in ocorrencias(html, ano_antigo) if o.zona in ZONAS_DO_TESTE]
        linhas.append({
            "pagina": rel,
            "grupo": grupo,
            "motivo": motivo,
            "tipos": sorted({o.tipo for o in occ}),
            "omissao": rel not in GRUPOS,
        })
    return linhas


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--para", type=int, required=True, help="ano novo (ex.: 2027)")
    ap.add_argument("--grupo", choices=["A", "B"], help="grupo a trocar")
    ap.add_argument("--write", action="store_true", help="escrever (sem isto, só mostra)")
    ap.add_argument("--raiz", type=Path, default=RAIZ)
    args = ap.parse_args(argv)
    antigo = args.para - 1

    linhas = relatorio(args.raiz, antigo)
    if not args.grupo:
        print(f"Páginas com {antigo} no title/description: {len(linhas)}\n")
        for g in "ABCM":
            sel = [linha for linha in linhas if linha["grupo"] == g]
            print(f"## Grupo {g} — {len(sel)}")
            for linha in sel:
                marca = " ⚠️" if linha["omissao"] else ""
                print(f"- {linha['pagina']} [{', '.join(linha['tipos'])}] — {linha['motivo']}{marca}")
            print()
        orfas = [p for p in GRUPOS if not (args.raiz / p).exists()]
        if orfas:
            print("Entradas de GRUPOS sem ficheiro:", ", ".join(orfas))
            return 1
        return 0

    alvo = [linha["pagina"] for linha in linhas if linha["grupo"] == args.grupo]
    total = 0
    for rel in alvo:
        caminho = args.raiz / rel
        html = caminho.read_text(encoding="utf-8")
        novo, n = trocar(html, antigo, args.para)
        if n == 0:
            continue
        total += n
        print(f"{rel}: {n} troca(s)")
        for o in ocorrencias(html, antigo):
            if o.tipo == "solto":
                print(f"    {o.zona}: …{o.contexto}…")
        if args.write:
            caminho.write_text(novo, encoding="utf-8")
    print(f"\n{total} troca(s) em {len(alvo)} página(s) do grupo {args.grupo}"
          + ("" if args.write else " — nada escrito (falta --write)"))
    if args.write and total:
        print("A seguir: python scripts/gerar_og_images.py --write  e a suite completa.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
