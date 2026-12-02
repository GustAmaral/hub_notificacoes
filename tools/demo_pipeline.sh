#!/usr/bin/env bash
# Demonstração ao vivo do pipeline de CI/CD (seminário INF323, slide 16).
#
# Cada passo grava o código da demo, faz o commit na main e dá push:
#   1          commit que passa nos testes        -> deploy no Render
#   2          commit que quebra um teste         -> deploy pulado
#   2-desfazer reverte o passo 2                  -> volta a passar
#   3          commit com dois smells             -> duas issues abertas
#   4          refatora o smell 1 + "Closes #N"   -> issue fechada, nenhuma nova
#   5          refatoração incompleta do smell 2  -> issue fechada e reaberta como nova
#   limpar     remove o código da demo
#
# Uso (a partir da main atualizada; ver docs/DEMO_PIPELINE.md):
#   bash tools/demo_pipeline.sh <passo> [--sem-push] [--issue N]
# Requer: git, python com as dependências do projeto (pytest), gh autenticado e jq.
set -euo pipefail

MODULO="src/application/demo_pipeline.py"
TESTE="tests/unit/test_demo_pipeline.py"
TITULO_PARAMETROS="Muitos Parâmetros: montar_aviso ($MODULO)"
TITULO_LONGO="Método Longo: resumo_do_dia ($MODULO)"

passo="${1:-}"
shift || true
push=1
issue=""
while [ $# -gt 0 ]; do
  case "$1" in
    --sem-push) push=0 ;;
    --issue) issue="${2:?informe o número da issue}"; shift ;;
    *) echo "Opção desconhecida: $1" >&2; exit 2 ;;
  esac
  shift
done

erro() { echo "ERRO: $*" >&2; exit 1; }

# Python do projeto: $PYTHON, senão o .venv, senão o do sistema.
if [ -n "${PYTHON:-}" ]; then PY="$PYTHON"
elif [ -x .venv/bin/python ]; then PY=.venv/bin/python
else PY=$(command -v python3 || command -v python || true)
fi

preparar() {
  [ -f pyproject.toml ] && [ -d src ] || erro "rode na raiz do repositório hub_notificacoes"
  [ "$(git branch --show-current)" = "main" ] || erro "troque para a main: git switch main"
  [ -z "$(git status --porcelain --untracked-files=no)" ] || erro "há mudanças não commitadas; guarde-as antes (git stash)"
  git pull --ff-only --quiet
}

# ---------- partes do módulo ----------
cabecalho() {
  cat <<'PY'
"""Código da demonstração ao vivo do pipeline (seminário INF323).

Não faz parte do produto: sai com `bash tools/demo_pipeline.sh limpar` depois da apresentação.
"""
PY
  if [ "${1:-}" = "com-dataclass" ]; then
    printf '\nfrom dataclasses import dataclass\n'
  fi
  cat <<'PY'

ROTULOS = {"Entregue": "entregue", "Falhou": "falhou", "Reagendada": "reagendada"}
PY
}

rotulo_ok() {
  cat <<'PY'


def rotulo_do_status(status: str) -> str:
    """Texto curto mostrado no painel para um status de entrega."""
    return ROTULOS.get(status, "desconhecido")
PY
}

rotulo_quebrado() {
  cat <<'PY'


def rotulo_do_status(status: str) -> str:
    """Texto curto mostrado no painel para um status de entrega."""
    return ROTULOS.get(status, "desconhecido").upper()
PY
}

aviso_com_cinco_parametros() {
  cat <<'PY'


def montar_aviso(titulo, corpo, canal, destino, prioridade):
    """Monta o texto de um aviso para um canal."""
    marca = "[!] " if prioridade == "alta" else ""
    return f"{marca}{titulo}: {corpo} ({canal} -> {destino})"
PY
}

aviso_com_objeto() {
  cat <<'PY'


@dataclass(frozen=True)
class Aviso:
    """Dados de um aviso agrupados num objeto (Introduce Parameter Object)."""

    titulo: str
    corpo: str
    canal: str
    destino: str
    prioridade: str = "normal"


def montar_aviso(aviso: Aviso) -> str:
    """Monta o texto de um aviso para um canal."""
    marca = "[!] " if aviso.prioridade == "alta" else ""
    return f"{marca}{aviso.titulo}: {aviso.corpo} ({aviso.canal} -> {aviso.destino})"
PY
}

resumo_longo() {
  cat <<'PY'


def resumo_do_dia(entregas):
    """Resumo em texto das entregas do dia (lista de pares canal, status)."""
    entregues = 0
    falhas = 0
    reagendadas = 0
    canais = set()
    for canal, status in entregas:
        canais.add(canal)
        if status == "Entregue":
            entregues += 1
        elif status == "Falhou":
            falhas += 1
        elif status == "Reagendada":
            reagendadas += 1
    total = entregues + falhas + reagendadas
    if total == 0:
        return "Nenhuma entrega hoje."
    taxa = round(100 * entregues / total)
    linhas = [f"Entregas do dia: {total}"]
    linhas.append(f"Entregues: {entregues} ({taxa}%)")
    linhas.append(f"Falhas: {falhas}")
    linhas.append(f"Reagendadas: {reagendadas}")
    linhas.append(f"Canais: {', '.join(sorted(canais))}")
    return "\n".join(linhas)
PY
}

# Extrai só os canais: o método continua acima de 20 linhas.
resumo_refatoracao_incompleta() {
  cat <<'PY'


def _canais(entregas):
    """Canais distintos das entregas, em ordem alfabética."""
    return sorted({canal for canal, _ in entregas})


def resumo_do_dia(entregas):
    """Resumo em texto das entregas do dia (lista de pares canal, status)."""
    entregues = 0
    falhas = 0
    reagendadas = 0
    for _, status in entregas:
        if status == "Entregue":
            entregues += 1
        elif status == "Falhou":
            falhas += 1
        elif status == "Reagendada":
            reagendadas += 1
    total = entregues + falhas + reagendadas
    if total == 0:
        return "Nenhuma entrega hoje."
    taxa = round(100 * entregues / total)
    linhas = [f"Entregas do dia: {total}"]
    linhas.append(f"Entregues: {entregues} ({taxa}%)")
    linhas.append(f"Falhas: {falhas}")
    linhas.append(f"Reagendadas: {reagendadas}")
    linhas.append(f"Canais: {', '.join(_canais(entregas))}")
    return "\n".join(linhas)
PY
}

# ---------- partes do teste ----------
teste_rotulo() {
  cat <<'PY'
"""Testes do código da demonstração do pipeline (seminário INF323)."""

from src.application import demo_pipeline as demo


def test_demo_rotulo_de_status_conhecido():
    assert demo.rotulo_do_status("Entregue") == "entregue"


def test_demo_rotulo_de_status_desconhecido():
    assert demo.rotulo_do_status("Xyz") == "desconhecido"
PY
}

teste_resumo() {
  cat <<'PY'


def test_demo_resumo_do_dia():
    resumo = demo.resumo_do_dia([("discord", "Entregue"), ("email", "Falhou"), ("discord", "Entregue")])
    assert resumo.splitlines() == [
        "Entregas do dia: 3", "Entregues: 2 (67%)", "Falhas: 1", "Reagendadas: 0", "Canais: discord, email",
    ]


def test_demo_resumo_do_dia_vazio():
    assert demo.resumo_do_dia([]) == "Nenhuma entrega hoje."
PY
}

teste_aviso_parametros() {
  cat <<'PY'


def test_demo_montar_aviso():
    texto = demo.montar_aviso("Deploy", "versão nova no ar", "discord", "#geral", "alta")
    assert texto == "[!] Deploy: versão nova no ar (discord -> #geral)"
PY
}

teste_aviso_objeto() {
  cat <<'PY'


def test_demo_montar_aviso():
    aviso = demo.Aviso("Deploy", "versão nova no ar", "discord", "#geral", "alta")
    assert demo.montar_aviso(aviso) == "[!] Deploy: versão nova no ar (discord -> #geral)"
PY
}

# ---------- ações ----------
gravar() {  # $1 = conteúdo do módulo, $2 = conteúdo do teste
  mkdir -p "$(dirname "$MODULO")" "$(dirname "$TESTE")"
  printf '%s\n' "$1" > "$MODULO"
  printf '%s\n' "$2" > "$TESTE"
}

conferir() {  # mostra localmente o que o pipeline vai ver
  echo "--- pytest (só os testes da demo) ---"
  "$PY" -m pytest -q "$TESTE" || true
  echo "--- detector de smells ---"
  "$PY" tools/detectar_smells.py src >/dev/null || true
}

commitar() {  # $1 = mensagem
  git add -A -- "$MODULO" "$TESTE"
  git commit --quiet -m "$1"
  git log --oneline -1
  if [ "$push" = 1 ]; then
    git push --quiet origin main
    echo "Push feito. Acompanhe em: gh run watch   (ou na aba Actions)"
  else
    echo "Commit local (--sem-push). Para enviar: git push origin main"
  fi
}

# Issues de smell abertas (JSON). Tenta 3 vezes: a API do GitHub às vezes falha por alguns segundos.
issues_abertas() {
  local tentativa saida
  for tentativa in 1 2 3; do
    if saida=$(gh issue list --state open --label code-smell --limit 100 --json number,title 2>/dev/null); then
      printf '%s' "$saida"
      return 0
    fi
    echo "Sem resposta do GitHub (tentativa $tentativa de 3)..." >&2
    [ "$tentativa" = 3 ] || sleep 5
  done
  erro "sem conexão com o GitHub (api.github.com). Confira a internet ou https://githubstatus.com e rode o passo de novo"
}

# Números das issues da demo abertas, um por linha.
issues_da_demo() {
  printf '%s' "$1" | jq -r --arg a "$TITULO_PARAMETROS" --arg b "$TITULO_LONGO" \
    '.[] | select(.title == $a or .title == $b) | .number'
}

issue_aberta() {  # $1 = título exato da issue de smell
  if [ -n "$issue" ]; then echo "$issue"; return; fi
  local abertas numero
  abertas=$(issues_abertas) || exit 1
  numero=$(printf '%s' "$abertas" | jq -r --arg t "$1" '[.[] | select(.title == $t)][0].number // empty')
  [ -n "$numero" ] || erro "não achei issue aberta \"$1\". O job de smells do passo 3 já terminou? Ou passe --issue N"
  echo "$numero"
}

# Com uma issue da demo ainda aberta, o pipeline não cria outra igual: o passo 3 pareceria não funcionar.
exigir_sem_issues_da_demo() {
  local abertas sobras
  abertas=$(issues_abertas) || exit 1
  sobras=$(issues_da_demo "$abertas" | sed 's/^/#/' | paste -sd' ' -)
  [ -z "$sobras" ] || erro "já há issues da demo abertas ($sobras). Com elas abertas o pipeline não cria issue nova. Rode 'bash tools/demo_pipeline.sh limpar' (que as fecha) e depois o passo 3"
}

case "$passo" in
  1)
    preparar
    gravar "$(cabecalho)$(rotulo_ok)" "$(teste_rotulo)"
    conferir
    commitar "feat(demo): rótulo legível do status da entrega"
    ;;
  2)
    preparar
    gravar "$(cabecalho)$(rotulo_quebrado)" "$(teste_rotulo)"
    conferir
    commitar "feat(demo): rótulo do status em maiúsculas (quebra um teste de propósito)"
    echo "Depois de mostrar o CI vermelho e o deploy pulado: bash tools/demo_pipeline.sh 2-desfazer"
    ;;
  2-desfazer)
    preparar
    git log -1 --format=%s | grep -q "quebra um teste" || erro "o último commit da main não é o do passo 2"
    git revert --no-edit HEAD >/dev/null
    git log --oneline -1
    [ "$push" = 1 ] && git push --quiet origin main && echo "Push feito."
    ;;
  3)
    preparar
    exigir_sem_issues_da_demo
    gravar "$(cabecalho)$(rotulo_ok)$(aviso_com_cinco_parametros)$(resumo_longo)" \
      "$(teste_rotulo)$(teste_aviso_parametros)$(teste_resumo)"
    conferir
    commitar "feat(demo): aviso por canal e resumo do dia"
    echo "Espere o job 'Detectar code smells' terminar e mostre as duas issues novas (gh issue list --label code-smell)."
    ;;
  4)
    preparar
    numero=$(issue_aberta "$TITULO_PARAMETROS")
    gravar "$(cabecalho com-dataclass)$(rotulo_ok)$(aviso_com_objeto)$(resumo_longo)" \
      "$(teste_rotulo)$(teste_aviso_objeto)$(teste_resumo)"
    conferir
    commitar "refactor(demo): agrupa os dados do aviso em um objeto

Closes #$numero"
    ;;
  5)
    preparar
    numero=$(issue_aberta "$TITULO_LONGO")
    gravar "$(cabecalho com-dataclass)$(rotulo_ok)$(aviso_com_objeto)$(resumo_refatoracao_incompleta)" \
      "$(teste_rotulo)$(teste_aviso_objeto)$(teste_resumo)"
    conferir
    commitar "refactor(demo): extrai os canais do resumo do dia

Closes #$numero"
    echo "A issue #$numero fecha pelo commit, e o pipeline abre outra com o mesmo título: o método continua longo."
    ;;
  limpar)
    preparar
    # Fecha pelo commit as issues da demo que ainda estiverem abertas (a do passo 5, no mínimo).
    abertas=$(issues_abertas) || exit 1
    sobras=$(issues_da_demo "$abertas" | sed 's/^/Closes #/')
    git rm --quiet -- "$MODULO" "$TESTE"
    git commit --quiet -m "chore(demo): remove o código da demonstração do pipeline${sobras:+

$sobras}"
    git log --format='%h %s%n%b' -1
    [ "$push" = 1 ] && git push --quiet origin main && echo "Push feito."
    ;;
  *)
    sed -n '2,/^set /p' "$0" | grep '^#' | sed 's/^# \{0,1\}//'
    exit 2
    ;;
esac
