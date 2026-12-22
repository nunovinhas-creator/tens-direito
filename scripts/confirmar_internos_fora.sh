#!/usr/bin/env bash
# scripts/confirmar_internos_fora.sh
#
# Depois de publicar, confirma que os ficheiros internos do repositório dão 404
# em tensdireito.com (um por cada pasta ou tipo que antes abria). O contrário
# do smoke_producao.sh: aqui um 200 é a falha.
#
# DOMINIO, TENTATIVAS e ESPERA_S só se mudam nos testes.
set -uo pipefail

DOMINIO="${DOMINIO:-https://tensdireito.com}"
TENTATIVAS="${TENTATIVAS:-10}"
ESPERA_S="${ESPERA_S:-15}"
VERSAO="${GITHUB_SHA:-$$}"

INTERNOS=(
  "/CLAUDE.md"
  "/HISTORICO.md"
  "/ROADMAP.md"
  "/README.md"
  "/.claude/rules/security.md"
  "/tests/fixtures/seg_social_abono_portal.html"
  "/tests/fixtures/seg_social_abono_portal.html.txt"
  "/data/noticias.json"
  "/dados/parametros/abono.yaml"
  "/scripts/montar_site.py"
)

falhas=0
for caminho in "${INTERNOS[@]}"; do
  codigo=""
  for tentativa in $(seq 1 "$TENTATIVAS"); do
    codigo=$(curl -sS -o /dev/null -w "%{http_code}" -H "Cache-Control: no-cache" \
      -A "TensDireito-SmokeTest/1.0 (+https://tensdireito.com/sobre.html)" \
      "${DOMINIO}${caminho}?v=${VERSAO}-${tentativa}" 2>/dev/null) || codigo="erro de rede"
    [ "$codigo" = "404" ] && break
    [ "$tentativa" -lt "$TENTATIVAS" ] && sleep "$ESPERA_S"
  done
  if [ "$codigo" = "404" ]; then
    echo "OK  ${caminho} não abre (404)"
  else
    echo "::error::${DOMINIO}${caminho} devia dar 404 e deu ${codigo}"
    falhas=$((falhas + 1))
  fi
done

[ "$falhas" -eq 0 ] || exit 1
echo "Nenhum ficheiro interno abre no site."
