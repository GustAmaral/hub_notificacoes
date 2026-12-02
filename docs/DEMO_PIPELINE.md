# Demonstração ao vivo do pipeline de CI/CD

Roteiro dos cinco commits pedidos no seminário (slide 16). O script `tools/demo_pipeline.sh` faz cada
commit **na `main`** e dá push, porque o deploy e o `Closes #N` só valem na branch padrão. Ele só mexe
em dois arquivos da demo: `src/application/demo_pipeline.py` e `tests/unit/test_demo_pipeline.py`.

## Antes da apresentação

1. Clone ou atualize o repositório e instale as dependências (`pip install -e ".[dev]"`).
2. Confira `gh auth status` (o script usa o `gh` e o `jq` para achar o número das issues).
3. Atualize a `main` local:

```bash
git switch main && git pull --ff-only
```

   Se o PR do script ainda não tiver entrado na `main`, copie-o da branch e use `bash /tmp/demo_pipeline.sh`
   no lugar de `bash tools/demo_pipeline.sh` nos comandos abaixo:

```bash
git fetch origin && git show origin/demo/pipeline-ao-vivo:tools/demo_pipeline.sh > /tmp/demo_pipeline.sh
```

4. Confira que **não há issue da demo aberta** (`gh issue list --label code-smell`). O pipeline não cria
   issue com o mesmo título de uma que já está aberta, então sobras de um ensaio fariam o passo 3 parecer
   não funcionar. O passo 3 se recusa a rodar nesse caso; `bash tools/demo_pipeline.sh limpar` fecha as sobras.
5. Deixe abertas a aba **Actions**, a lista de **Issues** (filtro `label:code-smell`) e o painel em
   produção (o rodapé mostra o commit no ar).

## Na hora

Rode cada passo na raiz do repositório, na `main`, e espere o pipeline terminar antes do próximo.

| Passo | Comando | O que mostrar |
|---|---|---|
| 1 | `bash tools/demo_pipeline.sh 1` | Testes verdes, job de deploy rodando, commit novo no rodapé do painel |
| 2 | `bash tools/demo_pipeline.sh 2` | Testes vermelhos e deploy **pulado**; produção continua no commit do passo 1 |
| — | `bash tools/demo_pipeline.sh 2-desfazer` | Reverte o passo 2 (pode rodar enquanto fala do próximo slide) |
| 3 | `bash tools/demo_pipeline.sh 3` | Job de smells abre **duas** issues: `Muitos Parâmetros: montar_aviso` e `Método Longo: resumo_do_dia` |
| 4 | `bash tools/demo_pipeline.sh 4` | Commit com `Closes #N` fecha a issue de parâmetros; nenhuma issue nova |
| 5 | `bash tools/demo_pipeline.sh 5` | Commit com `Closes #N` fecha a issue do método longo, que cai de 23 para 21 linhas e continua acima do limite de 20; o pipeline abre outra issue com o mesmo título |
| fim | `bash tools/demo_pipeline.sh limpar` | Remove o código da demo e fecha, pelo commit, a issue que sobrou do passo 5 (depois da apresentação) |

Os passos 4 e 5 acham sozinhos o número da issue pelo título. Se a busca falhar, passe o número:
`bash tools/demo_pipeline.sh 4 --issue 120`.

Antes de cada commit o script roda os testes da demo e o detector localmente e mostra o resultado, para
antecipar o que o pipeline vai fazer. Com `--sem-push` ele só faz o commit local.

## Tempo

Cada run leva cerca de 40 s de testes e 6 s de detector; depois do job de deploy, o Render ainda leva alguns
minutos para publicar. Para caber no tempo do seminário:

- Rode o passo 1 quando começar a demonstração do sistema (slide 12): no slide 16 o commit novo já está no
  rodapé do painel.
- Rode o `2-desfazer` logo depois de mostrar o deploy pulado, sem esperar o CI dele.
- Entre os passos 3, 4 e 5, espere só o job **Detectar code smells**, que é rápido; não precisa esperar o deploy.
- Abra o painel alguns minutos antes: o plano gratuito do Render suspende a app ociosa.

## Se algo der errado

- **"sem conexão com o GitHub (api.github.com)":** o `gh` não conseguiu falar com o GitHub nem depois de três
  tentativas. Nada foi commitado; espere alguns segundos e rode o mesmo passo de novo.
- **"já há issues da demo abertas":** sobras de um ensaio anterior. Rode o `limpar` e recomece pelo passo 3.
- **Não apague runs nem issues entre os passos 3 e 5:** os passos 4 e 5 procuram as issues abertas no passo 3.
  Para limpar o histórico, apague só depois do `limpar`.

- **"há mudanças não commitadas":** `git stash` e rode de novo.
- **O push foi recusado** porque alguém mexeu na `main`: o script já faz `git pull --ff-only` antes de
  cada passo; rode o passo de novo.
- **GitHub lento:** tenha prints ou um vídeo curto de cada execução como plano B.
- **Passo 5 não abriu a issue nova:** o job de smells pode ter rodado antes de o GitHub fechar a issue
  antiga. Rode de novo o job de smells desse commit na aba Actions (Re-run jobs).
