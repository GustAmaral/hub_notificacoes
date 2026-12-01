#!/usr/bin/env bash
# Cria uma issue por God Class encontrada, sem duplicar issues já abertas.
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
  titulo=$(jq -r ".[$i].titulo" "$arquivo")
  existente=$(gh issue list --state open --label code-smell \
    --search "\"$titulo\" in:title" --json title --jq \
    "[.[] | select(.title == \"$titulo\")] | length")
  if [ "$existente" -gt 0 ]; then
    echo "Já existe issue aberta: $titulo"
    continue
  fi
  corpo=$(jq -r ".[$i] | \"**Smell:** God Class\n**Arquivo:** \`\(.arquivo)\` (linha \(.linha))\n**Classe:** \`\(.classe)\`\n\n**Motivos:**\n\" + ([.motivos[] | \"- \" + .] | join(\"\n\")) + \"\n\n**Métricas:** \(.metodos) métodos, \(.linhas) linhas, \(.atributos) atributos.\n\nDetectado automaticamente no commit \`$sha\`.\n\nSugestão: aplicar Extract Class (SRP) e fechar esta issue com um commit contendo \`Closes #<id>\`.\"" "$arquivo")
  gh issue create --title "$titulo" --label code-smell --body "$corpo"
done
