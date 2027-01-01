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
        e os valores actualizados.
- `B` — o ano é só "o ano corrente" (regras sem valores anuais). Troca-se no
        fim de dezembro.
- `C` — o ano anterior é o assunto da página (citação, data, ano lectivo em
        curso, rendimentos do ano anterior).
- `M` — revisão manual (PSU — Fase 2 do plano 2027 —, prazos que terminam a
        31/12, páginas geradas por workflow).

A 1/1, as páginas dos grupos A, C e M continuam com o ano anterior sem parar
o pipeline: `pode_manter_ano()` diz ao teste que a decisão está tomada, até à
data de `MANTEM_ANO_ATE` (plano B, aprovado pelo Nuno a 2026-12-01). Uma
página do grupo B, ou sem grupo, falha.

`--write` só troca ocorrências `solto` de páginas do grupo pedido, e só nas
zonas de metadados + H1, mais o título e a descrição dessas páginas no índice
de `scripts/pesquisa.js`. Nunca toca no corpo do artigo. Depois de escrever:
`python scripts/gerar_og_images.py --write` (o og:title mudou) e a suite.

Plano completo: documento do projecto `claude/plano-2027-psu.md`.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from datetime import date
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
    "howto": re.compile(r'"@type":\s*"HowTo",\s*"name":\s*"([^"]*)"'),
    "breadcrumb": re.compile(r'"position":\s*3,\s*"name":\s*"([^"]*)",\s*"item"'),
    "etiqueta": re.compile(r'<span class="badge">([^<]* · \d{4})</span>'),
    "h1": re.compile(r"<h1[^>]*>(.*?)</h1>", re.S),
}
ZONAS_DO_TESTE = ("title", "description")

# A viragem decidida em GRUPOS: ANO_A_VIRAR passa a ano antigo a 1/1 do ano
# seguinte. Na viragem seguinte, rever GRUPOS e MANTEM_ANO_ATE e subir este ano.
ANO_A_VIRAR = 2026

# Até quando cada grupo pode manter ANO_A_VIRAR no title/description. Passada
# a data, tests/test_virar_ano.py falha (na suite, nunca no pipeline diário).
MANTEM_ANO_ATE = {
    "A": date(2027, 3, 31),  # a portaria da PSI de 2026 saiu em fevereiro
    "C": date(2027, 9, 30),  # fim do ano lectivo e da entrega do IRS
    "M": date(2027, 3, 31),  # Fase 2 da PSU
}

# ---------------------------------------------------------------------------
# Grupos — decisão editorial (2026-12-01). Página com ano antigo e sem
# entrada aqui cai em "B" por omissão, mas o relatório marca-a "(omissão)"
# para nunca passar despercebida.
# ---------------------------------------------------------------------------
GRUPOS: dict[str, tuple[str, str]] = {
    # A — valores de 2027 dependem de diploma ainda por publicar
    "abono-de-familia.html": ("B", "valores de 2027 publicados (Portaria n.º 620-F/2026/1)"),
    "abono-pre-natal.html": ("B", "valores de 2027 publicados (Portaria n.º 620-F/2026/1)"),
    "bonificacao-deficiencia-abono.html": ("B", "valores de 2027 publicados (Portaria n.º 620-F/2026/1)"),
    "complemento-dependencia.html": ("B", "valores de 2027 publicados (Portaria n.º 620-C/2026/1, art. 22.º)"),
    "complemento-solidario-idosos.html": ("B", "valor de 2027 publicado (Portaria n.º 620-B/2026/1)"),
    "cuidador-informal.html": ("B", "IAS de 2027 publicado (Portaria n.º 620-E/2026/1)"),
    "garantia-para-a-infancia.html": ("B", "valores de 2027 publicados (Portaria n.º 620-F/2026/1)"),
    "prestacao-social-para-a-inclusao.html": ("A", "Portaria de actualização da PSI"),
    "subsidio-desemprego.html": ("B", "IAS de 2027 publicado (Portaria n.º 620-E/2026/1)"),
    "subsidio-parental.html": ("C", "título em 2027; a descrição fala também das licenças iniciadas em 2026"),
    "baixa-medica-subsidio-doenca.html": ("B", "salário mínimo de 2027 publicado (Decreto-Lei n.º 236-B/2026)"),
    "assistencia-familia-filhos.html": ("B", "IAS de 2027 publicado (Portaria n.º 620-E/2026/1)"),
    "amim.html": ("A", "limites de IRS em IAS"),
    "amim-beneficios-fiscais.html": ("A", "deduções de IRS do OE 2027"),
    "imt-jovem.html": ("B", "limiares de 2027 já publicados (Lei n.º 71-D/2026, art. 110.º)"),
    "simulador-imt-jovem.html": ("B", "limiares de 2027 já publicados (Lei n.º 71-D/2026, art. 110.º)"),
    "garantia-publica-credito-habitacao.html": ("B", "prorrogada até 31/12/2027 (Portaria n.º 564/2026/1); 8.º escalão de IRS de 2027 já publicado (Lei n.º 71-D/2026, art. 92.º)"),
    "tarifa-social-energia.html": ("B", "desconto da luz de 2027 já publicado (Despacho n.º 12419/2026, 33,8%, igual ao de 2026)"),
    "simulador-abono.html": ("B", "valores de 2027 publicados (Portaria n.º 620-F/2026/1)"),
    "simulador-csi.html": ("B", "valor de 2027 publicado (Portaria n.º 620-B/2026/1)"),
    "simulador-subsidio-desemprego.html": ("B", "IAS de 2027 publicado (Portaria n.º 620-E/2026/1)"),
    "simulador-subsidio-doenca.html": ("B", "salário mínimo de 2027 publicado (Decreto-Lei n.º 236-B/2026)"),
    "simulador-universal.html": ("B", "condições lidas de dados/condicoes.json, já com os valores de 2027"),
    "decimo-quarto-mes-pensoes.html": ("A", "datas de pagamento de 2027"),
    "pensao-minima.html": ("B", "valores de 2027 publicados (Portaria n.º 620-C/2026/1)"),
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
    # C — o ano anterior é o assunto da página
    "irs-jovem.html": ("C", "rendimentos de 2026, declarados em 2027 (ROADMAP)"),
    "deducao-rendas-irs.html": ("C", "limite das rendas de 2026 (declaradas em 2027) ao lado do das rendas de 2027"),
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
    "aumento-pensoes-2027.html": ("C", "o ano é o assunto da página"),
    "escaloes-irs-2027.html": ("C", "o ano é o assunto da página"),
    "ias-2027.html": ("C", "o ano é o assunto da página"),
    "o-que-muda-em-2027.html": ("C", "o ano é o assunto da página"),
    "idade-normal.html": ("C", "o título diz a idade de anos concretos: muda com a portaria, nunca por troca de ano"),
    "salario-minimo-2027.html": ("C", "o ano é o assunto da página"),
    # M — revisão manual
    "rsi.html": ("M", "reescrever como 'RSI passou para a PSU' (decisão 1)"),
    "simulador-rsi.html": ("M", "transformar em comparador RSI vs PSU (decisão 2)"),
    "prestacao-social-unica.html": ("C", "título já em 2027; o 2026 é o do Decreto-Lei n.º 166/2026 e das datas da PSU"),
    "psu-quando-entra-em-vigor.html": ("C", "título já em 2027; o 2026 é o do Decreto-Lei n.º 166/2026 e das datas da PSU"),
    "psu-quem-tem-direito.html": ("C", "título já em 2027; o 2026 é o do Decreto-Lei n.º 166/2026 e das datas da PSU"),
    "psu-lista-13-apoios.html": ("C", "título já em 2027; o 2026 é o do Decreto-Lei n.º 166/2026 e das datas da PSU"),
    "psu-trabalho-social.html": ("C", "título já em 2027; o 2026 é o do Decreto-Lei n.º 166/2026 e das datas da PSU"),
    "psu-vs-abono-familia.html": ("C", "título já em 2027; o 2026 é o do Decreto-Lei n.º 166/2026 e das datas da PSU"),
    "como-pedir-psu.html": ("C", "título já em 2027; o 2026 é o do Decreto-Lei n.º 166/2026 e das datas da PSU"),
    "calendario-pagamentos-psu.html": ("C", "título já em 2027; o 2026 é o do Decreto-Lei n.º 166/2026 e das datas da PSU"),
    "simulador-psu.html": ("C", "título já em 2027; o 2026 é o do Decreto-Lei n.º 166/2026 e das datas da PSU"),
    "majoracao-subsidio-desemprego.html": ("B", "IAS de 2027 publicado; art. 28.º-A, n.º 5, com as duas redações na página"),
    "calendario-pagamentos-seguranca-social.html": ("M", "title gerado pelo calendario-mensal.yml, que chega a correr horas depois do pipeline (a 1/12/2026 correu no dia 2) — a frescura é de tests/test_calendario_frescura.py"),
    "p/trabalho-rendimento.html": ("B", "valores de 2027 publicados; recebe o cluster PSU (decisão 4)"),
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


def pode_manter_ano(pagina: str, ano: int) -> bool:
    """A página pode manter `ano` no title/description depois da viragem?
    Só o ano da viragem decidida, e só nos grupos A, C e M."""
    return ano == ANO_A_VIRAR and GRUPOS.get(pagina, ("",))[0] in MANTEM_ANO_ATE


def fora_de_prazo(raiz: Path, hoje: date) -> list[str]:
    """Páginas que ainda mantêm ANO_A_VIRAR depois da data do seu grupo.
    As de arquivo e as que têm o ano no endereço ficam sempre de fora."""
    return [
        linha["pagina"] for linha in relatorio(raiz, ANO_A_VIRAR)
        if hoje > MANTEM_ANO_ATE.get(linha["grupo"], date(ANO_A_VIRAR, 12, 31))
        and str(ANO_A_VIRAR) not in linha["pagina"]
    ]


_ENTRADA_PESQUISA = re.compile(r"\{url: '/([^']+)',\s*titulo: '[^']*',\s*descricao: '[^']*',")


def trocar_pesquisa(js: str, paginas: set[str], ano_antigo: int, ano_novo: int) -> tuple[str, int]:
    """Troca o ano `solto` no título e na descrição das `paginas` no índice
    da pesquisa do site. Devolve (js, n)."""
    total = 0

    def _entrada(m: re.Match) -> str:
        nonlocal total
        texto = m.group(0)
        if m.group(1) not in paginas:
            return texto
        partes, ultimo = [], 0
        for a in REGEX_ANO.finditer(texto):
            if int(a.group(0)) == ano_antigo and classificar(texto, a.start(), a.end()) == "solto":
                partes += [texto[ultimo:a.start()], str(ano_novo)]
                ultimo = a.end()
                total += 1
        return "".join(partes) + texto[ultimo:]

    return _ENTRADA_PESQUISA.sub(_entrada, js), total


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
    pesquisa = args.raiz / "scripts" / "pesquisa.js"
    if pesquisa.exists():
        do_grupo = {p for p, (g, _) in GRUPOS.items() if g == args.grupo}
        js, n = trocar_pesquisa(pesquisa.read_text(encoding="utf-8"), do_grupo, antigo, args.para)
        total += n
        print(f"scripts/pesquisa.js: {n} troca(s)")
        if args.write and n:
            pesquisa.write_text(js, encoding="utf-8")
    print(f"\n{total} troca(s) em {len(alvo)} página(s) do grupo {args.grupo}"
          + ("" if args.write else " — nada escrito (falta --write)"))
    if args.write and total:
        print("A seguir: python scripts/gerar_og_images.py --write  e a suite completa.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
