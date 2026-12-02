# Demonstração ao vivo do pipeline de CI/CD

Roteiro dos cinco commits pedidos no seminário (slide 16). O script `tools/demo_pipeline.sh` faz cada
commit **na `main`** e dá push, porque o deploy e o `Closes #N` só valem na branch padrão. Ele só mexe
em dois arquivos da demo: `src/application/demo_pipeline.py` e `tests/unit/test_demo_pipeline.py`.

## Antes da apresentação

1. Clone ou atualize o repositório e instale as dependências (`pip install -e ".[dev]"`).
2. Confira `gh auth status` (o script usa o `gh` e o `jq` para achar o número das issues).
3. Copie o script desta branch para fora do repositório, para ele não entrar nos commits:

```bash
git fetch origin
git switch main && git pull --ff-only
git show origin/demo/pipeline-ao-vivo:tools/demo_pipeline.sh > /tmp/demo_pipeline.sh
```

4. Deixe abertas a aba **Actions**, a lista de **Issues** (filtro `label:code-smell`) e o painel em
   produção (o rodapé mostra o commit no ar).

## Na hora

Rode cada passo na raiz do repositório, na `main`, e espere o pipeline terminar antes do próximo.

| Passo | Comando | O que mostrar |
|---|---|---|
| 1 | `bash /tmp/demo_pipeline.sh 1` | Testes verdes, job de deploy rodando, commit novo no rodapé do painel |
| 2 | `bash /tmp/demo_pipeline.sh 2` | Testes vermelhos e deploy **pulado**; produção continua no commit do passo 1 |
| — | `bash /tmp/demo_pipeline.sh 2-desfazer` | Reverte o passo 2 (pode rodar enquanto fala do próximo slide) |
| 3 | `bash /tmp/demo_pipeline.sh 3` | Job de smells abre **duas** issues: `Muitos Parâmetros: montar_aviso` e `Método Longo: resumo_do_dia` |
| 4 | `bash /tmp/demo_pipeline.sh 4` | Commit com `Closes #N` fecha a issue de parâmetros; nenhuma issue nova |
| 5 | `bash /tmp/demo_pipeline.sh 5` | Commit com `Closes #N` fecha a issue do método longo, que cai de 23 para 21 linhas e continua acima do limite de 20; o pipeline abre outra issue com o mesmo título |
| fim | `bash /tmp/demo_pipeline.sh limpar` | Remove o código da demo (depois da apresentação) |

Os passos 4 e 5 acham sozinhos o número da issue pelo título. Se a busca falhar, passe o número:
`bash /tmp/demo_pipeline.sh 4 --issue 120`.

Antes de cada commit o script roda os testes da demo e o detector localmente e mostra o resultado, para
antecipar o que o pipeline vai fazer. Com `--sem-push` ele só faz o commit local.

## Se algo der errado

- **"há mudanças não commitadas":** `git stash` e rode de novo.
- **O push foi recusado** porque alguém mexeu na `main`: o script já faz `git pull --ff-only` antes de
  cada passo; rode o passo de novo.
- **GitHub lento:** tenha prints ou um vídeo curto de cada execução como plano B.
- **Passo 5 não abriu a issue nova:** o job de smells pode ter rodado antes de o GitHub fechar a issue
  antiga. Rode de novo o job de smells desse commit na aba Actions (Re-run jobs).
