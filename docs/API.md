# Contrato da API (v1)

Fonte da verdade para back-end e front-end. A documentação interativa (OpenAPI) fica em `/docs`.
`/docs` e `/openapi.json` são públicos no MVP, por decisão do grupo (D5 do plano de adequação ao protótipo);
nenhum segredo aparece neles. Os erros devolvem `{"detail": "..."}`, exceto o `422` de corpo malformado,
que devolve a lista de erros de validação do FastAPI.
Mudanças neste contrato exigem acordo entre as duas pessoas e atualização deste arquivo.

> **Estado atual (tarefas A1 a A6 e B8):** `/health`, `/versao` e `/painel` são definitivos. `POST /notificacoes`
> autentica pelo header `X-API-Key` (A2), entrega em segundo plano depois do `202` (A3), chama o Discord de
> verdade (A5) e só aceita webhooks do Discord, com destino padrão opcional (A6); o e-mail sai por SMTP quando `SMTP_HOST` existe (B8). `/historico` e
> `/estatisticas` leem as tentativas reais gravadas pelo envio (A4). As tentativas ficam no banco de
> `DATABASE_URL` (#62); sem ela, no SQLite local `hub.db`. No Render, o disco do contêiner é apagado a
> cada deploy: o histórico só sobrevive ao deploy com o PostgreSQL configurado (#64).

## Variáveis de ambiente

| Variável | Uso | Desenvolvimento local |
|---|---|---|
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | Primeiro administrador, criado na subida só se ainda não houver nenhum no banco (#65, #113). Senha com 8+ caracteres; guardada só como hash scrypt. **Mudar as variáveis depois não troca a senha**: o administrador já está gravado | `export ADMIN_EMAIL=admin@hub.local ADMIN_PASSWORD=troque-esta-senha` |
| `SECRET_KEY` | Chave que assina o cookie de sessão do painel (#66). Sem ela, uma chave aleatória por processo: as sessões caem a cada reinício | `export SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(32))")` |
| `DISCORD_WEBHOOK_URL` | Webhook usado quando um envio para o Discord não informa `destino` (A6). Também precisa ser `https://discord.com/api/webhooks/...`. É credencial: só no painel do Render, nunca em commit | opcional |
| `SMTP_HOST` | Servidor SMTP do canal e-mail (B8). **Sem ela, o e-mail é simulado** (sempre "entregue", nada sai) | opcional |
| `SMTP_PORT` | Porta do SMTP (padrão `587`; `465` liga SSL) | opcional |
| `SMTP_USER` / `SMTP_PASSWORD` | Login no SMTP; sem usuário, não faz login. A senha é credencial: só no painel do Render | opcional |
| `SMTP_FROM` | Remetente (padrão: `SMTP_USER`). Obrigatório se `SMTP_HOST` existir e não houver `SMTP_USER` | opcional |
| `SMTP_SECURITY` | `starttls` (padrão), `ssl` (padrão na porta 465) ou `nenhuma` | opcional |
| `DATABASE_URL` | Banco das tentativas. No Render, a Internal Database URL do PostgreSQL (`postgres://...` é aceita e convertida para o driver psycopg). Sem ela, SQLite local `hub.db` | — (usa `hub.db`) |
| `RENDER_GIT_COMMIT` | Definida pelo Render; aparece em `/versao` | — (mostra `local`) |

Rodar localmente: `ADMIN_EMAIL=admin@hub.local ADMIN_PASSWORD=troque-esta-senha uvicorn src.api.main:app --reload` e abrir
`http://localhost:8000/painel/`. As variáveis são lidas na inicialização; depois de mudá-las, reinicie o servidor.

## Endpoints

### `GET /health`
Sem autenticação. `200` `{"status": "ok"}`.

### `GET /versao`
Sem autenticação. `200` `{"versao": "0.1.0", "commit": "<sha ou local>"}`.

### Autenticação do painel (#66, RF15, UC10)
As rotas do painel exigem a **sessão do administrador**, um cookie `hub_sessao` `HttpOnly`, `Secure` e
`SameSite=Strict`, assinado com `SECRET_KEY` e válido por 8 h. Sem sessão, com cookie adulterado,
expirado ou encerrado: `401`. `/docs` e `/openapi.json` continuam públicos (D5).

- `POST /auth/login` com `{"email": "...", "senha": "..."}`: `200` `{"id": "...", "email": "..."}` e o
  cookie; `401` "Credenciais inválidas" (mesma resposta para e-mail desconhecido e senha errada);
  `429` com `Retry-After` depois de 5 senhas erradas seguidas para o mesmo e-mail (bloqueio de 5 min).
- `POST /auth/logout`: `204`; apaga o cookie e encerra a sessão.
- `GET /auth/me`: `200` `{"id": "...", "email": "..."}` ou `401`.

Com `curl`, guarde o cookie num arquivo:
```bash
curl -c sessao.txt -H "Content-Type: application/json" -d '{"email": "admin@hub.local", "senha": "troque-esta-senha"}' https://<host>/auth/login
curl -b sessao.txt "https://<host>/historico?canal=email"
```

### `GET /historico`
Sessão do administrador. Query opcional: `canal`, `status` (`entregue` ou `falhou`), `limite` (1 a 500, padrão 50).
Mais recentes primeiro. `200`:
```json
[
  {"id": "a1", "canal": "discord", "destino_mascarado": "discord.com/…/a1b2",
   "status": "entregue", "latencia_ms": 182.4, "erro": null,
   "timestamp": "2026-12-07T14:02:11+00:00"}
]
```
`401` sem sessão válida; `422` se `status` ou `limite` forem inválidos.
O destino completo nunca é devolvido. `destino_mascarado` mostra só o host e os 4 últimos caracteres de
uma URL (`discord.com/…/a1b2`), a primeira letra e o domínio de um e-mail (`c***@exemplo.com`) e os 4
últimos caracteres de outros destinos (`…a1b2`).

### `GET /estatisticas`
Sessão do administrador. `200`:
```json
{"total": 4, "taxa_sucesso": 0.75, "latencia_media_ms": 1086.4,
 "latencia_maxima_ms": 5012.0, "canal_mais_usado": "discord",
 "total_por_canal": {"discord": 2, "email": 2}}
```
`taxa_sucesso` vai de 0 a 1 (4 casas); as latências têm 1 casa decimal. Com histórico vazio,
`canal_mais_usado` é `null`, `total_por_canal` é `{}` e os números são 0.

### `POST /notificacoes`
Header `X-API-Key` com uma API Key gerada pelo administrador (#72); o Hub guarda só o hash e o prefixo. O corpo não leva a chave.
Checagens, nesta ordem (#73): chave inexistente, revogada, expirada ou de aplicação desativada → `401`; canal fora dos
permitidos da chave → `403` (RN02); acima do limite por minuto da chave → `429` com header `Retry-After` (#74).
Corpo: `{"canal": "discord|email", "conteudo": "...", "tipo": "...", "destino": "..."}`
`destino` é opcional no Discord: sem ele, vale `DISCORD_WEBHOOK_URL`. No e-mail é obrigatório e precisa ser
um endereço válido (`nome@dominio.com`); caso contrário, `422`.
`202` `{"status": "aceito", "mensagem": "...", "notificacao_id": "<uuid>"}`;
`400` canal não suportado; `401` header ausente ou chave inválida (verificado antes do corpo);
`422` payload incompleto, sem destino (nem padrão) ou com destino recusado.

**Destino do Discord (A6):** só `https://discord.com` ou `https://discordapp.com`, porta padrão, caminho
`/api/webhooks/<id>/<token>` (ou `/api/v<n>/webhooks/...`). `http`, `localhost`, IPs e outros hosts
recebem `422`, o que impede usar o Hub para chamar outros servidores (SSRF). A mensagem de erro não
repete a URL, porque ela é credencial.

O `202` só confirma o aceite (chave, payload e canal válidos). A chamada ao provedor roda depois da
resposta, em segundo plano (A3), e o resultado (`entregue` ou `falhou`) aparece em `/historico`.
Uma falha do provedor não muda o `202`.

### Aplicações: `/aplicacoes` (#69, RF10, UC02)
Todas exigem a sessão do administrador (cookie `hub_sessao`); sem ela, `401`.
Os dados ficam no banco de `DATABASE_URL` e sobrevivem a reinícios e deploys (#113).

| Método e caminho | Corpo | Resposta |
|---|---|---|
| `GET /aplicacoes?busca=&status=ativa\|inativa&pagina=1&por_pagina=20` | — | `200` página (abaixo) |
| `GET /aplicacoes/{id}` | — | `200` aplicação; `404` |
| `POST /aplicacoes` | `{"nome", "descricao"?, "ativa"?}` | `201` aplicação; `409` nome já existe; `422` |
| `PUT /aplicacoes/{id}` | `{"nome", "descricao"?, "ativa"?}` | `200` aplicação; `404`; `409`; `422` |
| `POST /aplicacoes/{id}/ativar` | — | `200` aplicação; `404` |
| `POST /aplicacoes/{id}/desativar` | — | `200` aplicação; `404` |

Aplicação: `{"id", "nome", "descricao", "ativa", "criada_em", "chaves_ativas"}`.
Página: `{"itens": [aplicação...], "total", "pagina", "por_pagina"}`, em ordem alfabética.

- `busca` procura um trecho do nome sem diferenciar maiúsculas; `por_pagina` vai de 1 a 100.
- O nome é obrigatório (até 80 caracteres, espaços extras removidos) e único sem diferenciar
  maiúsculas; a descrição tem até 500 caracteres. `ativa` vale `true` se for omitido.
- `chaves_ativas` conta as chaves não revogadas e dentro da validade.
- Desativar a aplicação faz todas as suas chaves deixarem de autenticar, sem revogá-las: reativar
  a aplicação as libera de novo. Revogar uma chave é definitivo (RN06).

### API Keys: `/api-keys` (#72, RF11, UC03, RN06)
Todas exigem a sessão do administrador; sem ela, `401`. As chaves ficam no banco, só como prefixo e hash (#113).

| Método e caminho | Corpo | Resposta |
|---|---|---|
| `POST /api-keys` | `{"aplicacao_id", "canais": ["discord", "email"], "limite_por_minuto"?, "expira_em"?}` | `201` chave gerada; `404` aplicação inexistente; `409` aplicação inativa; `422` |
| `GET /api-keys?aplicacao_id=&status=ativa\|expirada\|revogada` | — | `200` lista de chaves, das mais novas para as mais antigas |
| `POST /api-keys/{id}/revogar` | — | `200` chave; `404` |

Chave: `{"id", "prefixo", "aplicacao_id", "aplicacao_nome", "status", "canais", "limite_por_minuto",
"expira_em", "ultimo_uso", "criada_em", "revogada_em"}`. A chave gerada traz também `"chave"`.

- **A chave em claro (`hub_live_...`) aparece só na resposta do `POST`**, que vem com
  `Cache-Control: no-store`. Depois disso a API mostra apenas o `prefixo`; o hash nunca é devolvido (RN06, RNF03).
- `canais` precisa de ao menos um canal suportado; `limite_por_minuto` é inteiro maior que zero (padrão 60).
- `expira_em` é uma data (`AAAA-MM-DD`) no futuro; a chave vale até 23:59:59 UTC desse dia. Sem ela, não expira.
- `status` é `revogada`, `expirada` ou `ativa`, nessa prioridade.
- Revogar é definitivo e revogar de novo mantém a data da primeira revogação.

### Consulta de notificações: `GET /notificacoes` e `GET /notificacoes/{id}` (#80, #81, RF13, UC07)
Exigem a sessão do administrador; sem ela, `401`. (O `POST /notificacoes` das aplicações usa a API Key.)

**Lista (Q01):** `GET /notificacoes?aplicacao_id=&canal=&status=&de=AAAA-MM-DD&ate=AAAA-MM-DD&pagina=1&por_pagina=20`

- Das mais novas para as mais antigas; `por_pagina` vai de 1 a 100.
- `canal` e `status` valem por entrega: a notificação aparece se **alguma** entrega dela tiver aquele
  canal e aquele estado. `status` é um estado da máquina do F1 (`entregue`, `falhou`, `reagendada`,
  `falha_definitiva`, `enfileirada`, `em_envio`, `cancelada`...).
- `de` e `ate` são dias em UTC, inclusivos; `de` depois de `ate` responde `422`.

Resposta `200`: `{"itens": [notificação...], "total", "pagina", "por_pagina"}`, com a notificação:
```json
{"id": "…", "aplicacao_id": "…", "aplicacao_nome": "Loja Online", "chave_prefixo": "hub_live_8f2a91c4",
 "tipo": "alerta", "conteudo": "Pedido 8841 enviado", "estado": "falhou", "tentativas": 2,
 "criada_em": "2026-12-07T14:02:11+00:00",
 "entregas": [{"id": "…", "canal": "discord", "destino_mascarado": "discord.com/…/a1b2", "estado": "entregue",
               "tentativas": 1, "ultimo_erro": null, "proxima_tentativa_em": null, "atualizada_em": "…"}]}
```
`estado` resume as entregas: pendente de reenvio (falha definitiva, falhou, reagendada) pesa mais que em
andamento, que pesa mais que entregue, que pesa mais que cancelada ou rejeitada. `tentativas` soma as
tentativas das entregas. Notificações de antes do #77 têm `aplicacao_nome` igual a `(sem aplicação)`.

**Detalhe (Q02):** `GET /notificacoes/{id}` devolve a mesma notificação, e cada entrega traz também
`historico`: as tentativas da primeira para a última, com `status`, `latencia_ms`, `erro` e `timestamp`.
Id inexistente: `404`. O destino só sai mascarado e a chave só pelo prefixo (RNF03).

### `/painel/`
Painel web estático (`src/web/static`), de responsabilidade do front-end.
