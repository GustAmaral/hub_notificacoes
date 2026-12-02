# Deploy no Render

O Hub roda como um **Web Service** Docker (`hub_notificacoes`, URL `https://hub-notificacoes.onrender.com`)
ligado a um **PostgreSQL** do Render. O pipeline (`.github/workflows/ci.yml`) dispara o deploy pelo hook
`RENDER_DEPLOY_HOOK_URL` quando os testes passam na `main`.

## Banco de dados (#64)

| Item | Valor |
|---|---|
| Nome | `hub-notificacoes-db` |
| Versão | PostgreSQL 17 |
| Plano | Free |
| Região | Ohio (a mesma do serviço, exigência para usar a URL interna) |
| Banco e usuário | `hub` |
| Criado em | 02/12/2026 |
| **Expira em** | **01/01/2027** |

O serviço guarda no banco o histórico de tentativas, as aplicações, as API Keys e os administradores (#113).
Ele lê o banco pela variável `DATABASE_URL`, preenchida com a **Internal Database URL** (o tráfego
fica na rede interna do Render). A aplicação converte `postgres://` para o driver `psycopg` e usa
`pool_pre_ping`, porque o plano gratuito derruba conexões ociosas. Sem `DATABASE_URL`, a aplicação usa um
SQLite no disco do contêiner, que o Render apaga a cada deploy.

A URL contém a senha do banco: fica só nas variáveis do serviço no Render, nunca em commit, issue, print
ou slide.

### Recriar o banco (quando expirar ou for perdido)

1. No painel do Render: **New → PostgreSQL**, plano Free, região **Ohio**, nome `hub-notificacoes-db`.
2. Quando o status ficar **Available**, abra o banco e copie a **Internal Database URL**.
3. No serviço `hub_notificacoes`: **Environment → DATABASE_URL** com o valor copiado → **Save Changes**.
4. Faça um deploy. As tabelas são criadas na subida e nada é migrado do banco antigo: o administrador é
   recriado por `ADMIN_EMAIL` e `ADMIN_PASSWORD`, mas as aplicações e as API Keys precisam ser cadastradas de
   novo, e os clientes recebem chaves novas.
5. Atualize a data de expiração nesta página e no `docs/DEMO_CHECKLIST.md`.

## Variáveis do serviço

As variáveis e o que cada uma faz estão em `docs/API.md`. Em produção:

| Variável | Obrigatória | Observação |
|---|---|---|
| `DATABASE_URL` | Sim | Internal Database URL do `hub-notificacoes-db` |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Sim, na primeira subida | Criam o primeiro administrador se o banco não tiver nenhum. Depois disso, mudar as variáveis não troca a senha |
| `SECRET_KEY` | Sim | Segredo; assina o cookie de sessão. Sem ela, as sessões caem a cada deploy |
| `DISCORD_WEBHOOK_URL` | Não | Segredo; webhook padrão do canal Discord |
| `SMTP_*` | Não | Sem `SMTP_HOST`, o e-mail é simulado |
| `PORT`, `RENDER_GIT_COMMIT` | — | Definidas pelo Render |

## Imagem Docker

O `Dockerfile` não precisou mudar para o PostgreSQL: o `pip install .` instala as dependências do
`pyproject.toml`, e o `psycopg[binary]` já traz a `libpq` compilada, então a imagem `python:3.12-slim`
não precisa de pacotes do sistema.
