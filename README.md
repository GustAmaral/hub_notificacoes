# Hub Unificado de Webhooks e Notificações

API/Middleware que recebe uma requisição HTTP única contendo o payload da mensagem e se encarrega de formatá-la e entregá-la aos canais de destino configurados (Discord Webhooks, E-mail).

Este repositório implementa o **MVP do sistema Hub Unificado**: o núcleo de envio de notificação (caso de uso UC01), a consulta de histórico e estatísticas e um painel web para operar o Hub. Ele segue as fases de Concepção e F3 (Customização de Processo de Software) da disciplina Engenharia de Software 2.

## Objetivo

Reduzir acoplamento e duplicação de código nas integrações diretas com provedores externos, centralizando o envio de notificações em um único ponto com validação, roteamento, formatação por canal e registro de auditoria de cada tentativa.

## Escopo do MVP

- `POST /notificacoes`: recebe a notificação autenticada pelo header `X-API-Key` e responde `202 Accepted` logo após validar; a entrega roda em segundo plano
- Validação da API Key, do payload e do destino de cada canal (só webhooks do Discord; e-mail válido)
- Roteamento para o adaptador do canal (Strategy): **Discord** (envio real com `httpx`) e **E-mail** (SMTP real com `smtplib` quando configurado; simulado sem configuração)
- Registro de cada tentativa (status, latência e erro)
- `GET /historico` e `GET /estatisticas`, protegidos pela sessão do administrador (`POST /auth/login`), com o destino sempre mascarado
- Painel web em `/painel`: login com e-mail e senha (E01), envio, histórico com atualização automática e estatísticas
- `GET /health` e `GET /versao` (o commit em produção aparece no rodapé do painel)

Fora do escopo desta fase: reenvio automático (UC06), gestão de aplicações e API Keys (RF10–RF12), e fila persistente de envio (RNF02).

## Requisitos funcionais atendidos

| ID | Requisito | Onde |
|----|-----------|------|
| RF01 | Receber requisição HTTP unificada de notificação, autenticada por API Key | `POST /notificacoes`, header `X-API-Key` |
| RF02 | Validar a API Key (ativa) e o payload | `src/application/caso_uso.py` |
| RF03 | Rotear a notificação para o canal e o destino corretos | adaptadores + `DISCORD_WEBHOOK_URL` como destino padrão |
| RF04 | Formatar a mensagem conforme as exigências de cada canal | `DiscordAdapter.formatar`, `EmailAdapter.formatar` |
| RF05 | Enviar a mensagem ao provedor de cada canal | Discord via `httpx`; e-mail via `smtplib` |
| RF06 | Registrar log de cada tentativa (status, latência, erro) | `RepositorioTentativas` |
| RF13 | Consultar o histórico de entregas com filtros | `GET /historico`, aba Histórico |
| RF14 | Consultar estatísticas de uso e latência | `GET /estatisticas`, aba Estatísticas |
| RF15 | Autenticar o administrador | `POST /auth/login` com e-mail e senha; sessão em cookie assinado |

## Requisitos não funcionais atendidos

| ID | Categoria | Como |
|----|-----------|------|
| RNF01 | Desempenho | `202` em até 500 ms: a chamada ao provedor roda em `BackgroundTasks`, depois da resposta |
| RNF02 | Confiabilidade | Cada tentativa fica registrada com status e motivo do erro (fila persistente em fase posterior) |
| RNF03 | Segurança | Chaves e tokens só em variáveis de ambiente; falha fechada sem elas; destino mascarado nas consultas; webhook restrito ao Discord (contra SSRF) |
| RNF04 | Extensibilidade | Novo canal = novo adaptador com as próprias regras de destino, sem alterar o núcleo |
| RNF05 | Rastreabilidade | Tentativas imutáveis com id, horário, latência e erro |
| RNF06 | Usabilidade | OpenAPI em `/docs` e painel web em `/painel` |
| RNF07 | Implantação | Execução em contêiner (`Dockerfile`); o CI dispara o deploy no Render a cada push na `main` |

## Variáveis de ambiente

| Variável | Para quê |
|----------|----------|
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Primeiro administrador do painel, criado na subida se ainda não houver nenhum |
| `SECRET_KEY` | Chave que assina o cookie de sessão. Sem ela, as sessões caem a cada reinício |
| `DISCORD_WEBHOOK_URL` | Webhook usado quando o envio para o Discord não informa `destino` (opcional) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_SECURITY` | Envio real de e-mail (opcional). Sem `SMTP_HOST`, o e-mail é simulado |
| `DATABASE_URL` | Banco do histórico (PostgreSQL no Render). Sem ela, SQLite local `hub.db` |
| `RENDER_GIT_COMMIT` | Definida pelo Render; aparece em `/versao` e no rodapé do painel |

Detalhes e valores padrão em [`docs/API.md`](docs/API.md). A URL do webhook, a `ADMIN_PASSWORD`, a `SECRET_KEY`, as chaves e a senha do SMTP são credenciais: só no painel do Render, nunca em commit, print ou slide.

## Como executar

### Pré-requisitos
Python 3.10+

### Instalação
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### Executar a API e o painel
```bash
source .venv/bin/activate
export ADMIN_EMAIL=admin@hub.local ADMIN_PASSWORD=troque-esta-senha
uvicorn src.api.main:app --reload
```

- API: `http://localhost:8000`, com documentação interativa em `/docs` (OpenAPI/Swagger)
- Painel: `http://localhost:8000/painel`; entre com `ADMIN_EMAIL` e `ADMIN_PASSWORD`

As variáveis são lidas quando o servidor sobe; depois de mudá-las, reinicie o `uvicorn`.

### Executar com Docker
```bash
docker build -t hub-notificacoes .
docker run -p 8000:8000 -e ADMIN_EMAIL=admin@hub.local -e ADMIN_PASSWORD=troque-esta-senha hub-notificacoes
```

### Executar os testes
```bash
source .venv/bin/activate
pytest
python tools/detectar_smells.py src
```

Os testes não acessam a rede: o Discord é simulado com `httpx.MockTransport`, o SMTP com um servidor falso, e uma fixture do `tests/conftest.py` bloqueia o transporte HTTP real.

## Exemplo de requisição

A API Key vai no header `X-API-Key`. As chaves (`hub_live_...`) são geradas pelo administrador (`POST /api-keys`, #72) e guardadas só como hash; cada uma tem canais permitidos, limite por minuto e validade:

```http
POST /notificacoes
Content-Type: application/json
X-API-Key: hub_live_...

{
  "canal": "discord",
  "destino": "https://discord.com/api/webhooks/...",
  "conteudo": "Olá, esta é uma notificação de teste!",
  "tipo": "alerta"
}
```

Com `curl` (no Discord, `destino` pode ficar de fora quando `DISCORD_WEBHOOK_URL` está definida):
```bash
curl -X POST http://localhost:8000/notificacoes \
  -H "Content-Type: application/json" \
  -H "X-API-Key: chave-dev-1" \
  -d '{"canal": "email", "destino": "ana@exemplo.com", "conteudo": "Olá!", "tipo": "alerta"}'
```

Resposta de sucesso (`202 Accepted`):
```json
{
  "status": "aceito",
  "mensagem": "Notificação recebida e encaminhada para envio",
  "notificacao_id": "<uuid>"
}
```

O `202` confirma só o aceite: a entrega ao provedor roda em segundo plano e o resultado (entregue ou falhou, com o motivo) aparece no histórico:

```bash
curl -c sessao.txt -H "Content-Type: application/json" \
  -d '{"email": "admin@hub.local", "senha": "troque-esta-senha"}' http://localhost:8000/auth/login
curl -b sessao.txt "http://localhost:8000/historico?canal=email"
curl -b sessao.txt http://localhost:8000/estatisticas
```

| Resposta | Quando |
|----------|--------|
| `202` | Chave, payload, canal e destino válidos |
| `400` | Canal não suportado |
| `401` | Sem header `X-API-Key`, ou chave inexistente, revogada, expirada ou de aplicação desativada |
| `403` | Canal fora dos canais permitidos da chave (RN02) |
| `429` | Acima do limite por minuto da chave; o header `Retry-After` diz quantos segundos esperar |
| `422` | Payload incompleto, destino ausente sem padrão ou destino recusado (webhook fora do Discord, e-mail inválido) |

## Painel web

HTML, CSS e JavaScript puros em `src/web/static`, sem Node nem build, servidos pela própria API em `/painel`:

- **Login (E01):** e-mail e senha em `POST /auth/login`; a sessão fica num cookie `HttpOnly` que o JavaScript não lê. O cabeçalho mostra `e-mail | Sair`.
- **Enviar:** formulário de envio com o resultado (`202` com o id, ou o motivo de `400`, `401` e `422`).
- **Histórico:** tabela com filtros de canal e status, badge colorido e atualização automática a cada 5 s.
- **Estatísticas:** total, taxa de sucesso, latência média e máxima, e uma barra por canal.

Nenhuma tela quebra com a API fora do ar, e um `401` volta ao login. O roteiro de demonstração está em [`docs/DEMO_CHECKLIST.md`](docs/DEMO_CHECKLIST.md).

## Estrutura do projeto

```
hub_notificacoes/
├── src/
│   ├── api/              # FastAPI: main.py (montagem), autenticacao.py (X-API-Key),
│   │                     # rotas_notificacoes.py (POST /notificacoes), rotas_admin.py
│   │                     # (histórico/estatísticas), rotas_sistema.py (health/versão)
│   ├── application/      # Caso de uso EnviarNotificacao (aceitar/entregar), DTOs, histórico,
│   │                     # estatísticas, exportação e mascaramento do destino
│   ├── domain/           # Entidades (Notificacao, Tentativa), Value Objects e exceções
│   ├── adapters/         # CanalAdapter (Strategy), DiscordAdapter (httpx), EmailAdapter (smtplib)
│   ├── infrastructure/   # Banco (SQLAlchemy) e repositórios (SQL e em memória) de tentativas e cadastros
│   └── web/static/       # Painel: index.html, app.css, app.js e um .js por tela
├── tests/unit/           # Suíte pytest (sem rede)
├── tools/                # Detector de code smells e criação automática de issues
├── docs/                 # API.md (contrato), QUALIDADE.md, SMELLS.md, DEMO_CHECKLIST.md
├── .github/workflows/    # CI/CD: testes, detecção de smells e deploy no Render
├── Dockerfile
└── pyproject.toml
```

## Integração e entrega contínuas

O workflow `.github/workflows/ci.yml` roda a cada push:

1. **Testes** em Python 3.10, 3.11 e 3.12 (SQLite em memória), e os testes de repositório também num PostgreSQL 16 (service container).
2. **Detecção de code smells** (`tools/detectar_smells.py`): abre uma issue por ocorrência nova (ver [`docs/SMELLS.md`](docs/SMELLS.md)).
3. **Deploy no Render** a cada push na `main`, depois dos testes.

## Processo (F3)

O desenvolvimento segue o processo customizado **RUP + Scrum + XP + Kanban**:
- TDD: testes unitários escritos antes/junto com o código
- Revisão de código via Pull Request (ver [`CONTRIBUTING.md`](CONTRIBUTING.md))
- Rastreabilidade: cada arquivo de teste indica o requisito que valida (ex.: `RF13`)
- Commits seguem a convenção Conventional Commits (`feat:`, `fix:`, `docs:`)

## Code Smells prevenidos

Conforme material de Qualidade de Software (INF323), cada smell foi mapeado para uma medida preventiva: Código Duplicado (Strategy por canal), Classes Grandes (SRP), Shotgun Surgery (aberto/fechado), Feature Envy (Value Objects), Variáveis Globais (injeção de dependência), Obsessão por Tipos Primitivos (Value Objects de domínio), Objetos Mutáveis (dataclasses imutáveis), Speculative Generality (apenas 2 canais implementados), Comentários ruído (nomes auto-explicativos), Métodos Longos (métodos curtos), Métodos com Muitos Parâmetros (agrupamento em objetos), Classes de Dados (comportamento nas próprias classes). Detalhes em [`docs/QUALIDADE.md`](docs/QUALIDADE.md).

## Licença

MIT
