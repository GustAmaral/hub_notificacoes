#!/usr/bin/env bash
# Cria uma issue por smell encontrado, sem duplicar issues já abertas.
# Uso: criar_issues_smells.sh ocorrencias.json
# Requer: gh (autenticado via GH_TOKEN), jq. Roda no GitHub Actions.
set -euo pipefail

arquivo="${1:?informe o JSON de ocorrências}"
sha="${GITHUB_SHA:-local}"

gh label create "code-smell" --color D93F0B \
  --description "Code smell detectado automaticamente pelo pipeline" 2>/dev/null || true

total=$(jq length "$arquivo")
echo "Ocorrências: $total"

for i in $(seq 0 $((total - 1))); do
  titulo=$(jq -r --argjson i "$i" '.[$i].titulo' "$arquivo")
  label=$(jq -r --argjson i "$i" '"smell-" + (.[$i].smell | gsub("_"; "-"))' "$arquivo")
  gh label create "$label" --color FBCA04 \
    --description "Tipo de smell: $label" 2>/dev/null || true

  existente=$(gh issue list --state open --label code-smell \
    --search "\"$titulo\" in:title" --limit 100 --json title | jq --arg t "$titulo" '[.[] | select(.title == $t)] | length')
  if [ "$existente" -gt 0 ]; then
    echo "Já existe issue aberta: $titulo"
    continue
  fi

  corpo=$(jq -r --argjson i "$i" --arg sha "$sha" '.[$i] |
    "**Smell:** \(.nome)\n"
    + "**Local:** `\(.arquivo)` (linha \(.linha))\n"
    + "**Símbolo:** `\(.simbolo)`\n\n"
    + "**Motivos:**\n" + ([.motivos[] | "- " + .] | join("\n")) + "\n\n"
    + (if (.metricas | length) > 0 then "**Métricas:** " + ([.metricas | to_entries[] | "\(.key) = \(.value)"] | join(", ")) + "\n\n" else "" end)
    + "Detectado automaticamente no commit `\($sha)`.\n\n"
    + "**Sugestão:** \(.sugestao)\n\n"
    + "Feche esta issue com um commit contendo `Closes #<id>`."' "$arquivo")
  gh issue create --title "$titulo" --label code-smell --label "$label" --body "$corpo"
done
