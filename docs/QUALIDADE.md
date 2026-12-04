# Qualidade de Código — Prevenção de Code Smells

Este documento registra como o MVP do Hub (núcleo de envio UC01, consultas de histórico e
estatísticas e painel web) aplica medidas preventivas contra os code smells estudados na disciplina
(material "Qualidade de Software — INF323"). Cada smell é associado a uma medida concreta no código e
ao arquivo onde ela aparece. As ocorrências que o detector automático ainda encontra estão na seção 5.

## 1. Matriz de prevenção

| # | Code Smell | Risco no contexto do Hub | Medida preventiva adotada | Onde |
|---|-----------|--------------------------|---------------------------|------|
| 1 | **Código Duplicado** | Repetir a lógica de formatação/envio em cada canal | Contrato único `CanalAdapter` (`formatar` + `enviar`); o fluxo comum fica no caso de uso | `src/adapters/base.py`, `src/application/caso_uso.py` |
| 2 | **Classes Grandes** (God Class) | Uma classe "faz tudo": HTTP + validação + envio + log | Separação em camadas e uma responsabilidade por classe (SRP) | `src/api/main.py`, `src/application/caso_uso.py`, `src/adapters/*` |
| 3 | **Shotgun Surgery** | Adicionar um canal exigir mudanças em vários arquivos | Novo canal = novo adaptador; as regras de destino também ficam nele (`destino_padrao`, `validar_destino`), então o núcleo não muda (aberto/fechado) | `src/adapters/` |
| 4 | **Feature Envy** | Adaptador ou endpoint acessar dados internos de outras classes | Cada classe opera sobre os próprios dados; validação de e-mail fica em `Email` | `src/domain/value_objects.py` |
| 5 | **Variáveis Globais** | Chaves e configuração em variáveis de módulo | Dependências injetadas no construtor (`adaptadores`, `repositorio`, `autenticador`); variáveis de ambiente lidas só na montagem da app; o estado compartilhado entre rotas fica em `app.state` | `src/application/caso_uso.py`, `src/api/main.py` |
| 6 | **Obsessão por Tipos Primitivos** | `str` cru para e-mail, canal, conteúdo e configuração | Value Objects imutáveis com validação no construtor; `ConfigSmtp` agrupa as variáveis `SMTP_*` | `src/domain/value_objects.py`, `src/adapters/email_adapter.py` |
| 7 | **Objetos Mutáveis** | Estado de notificação/tentativa alterado após criação | `@dataclass(frozen=True)`; fábricas `nova`, `registrar_sucesso`, `registrar_falha` | `src/domain/entidades.py` |
| 8 | **Speculative Generality** | Criar abstrações para canais/recursos futuros | Apenas 2 canais implementados (Discord e e-mail); sem interface genérica especulativa | `src/adapters/` |
| 9 | **Comentários (ruído)** | Comentários repetindo o código | Nomes auto-explicativos; comentários apenas para decisões não óbvias | todo o `src/` |
| 10 | **Métodos Longos** | Fluxo inteiro em um único método | `executar()` só chama `aceitar` (validação) e `entregar` (envio e registro), que delegam a etapas curtas | `src/application/caso_uso.py` |
| 11 | **Métodos com Muitos Parâmetros** | Passar 5+ campos soltos | DTOs `EntradaNotificacao` / `SaidaNotificacao`; `ConfigSmtp` em vez de seis parâmetros de conexão | `src/application/dto.py`, `src/adapters/email_adapter.py` |
| 12 | **Classes de Dados** | Classes só com atributos, sem comportamento | Entidades com fábricas e Value Objects com validação; comportamento junto dos dados | `src/domain/` |

## 2. Métricas de apoio (referência do material)

As métricas abaixo são as usadas para detectar os smells acima. O código foi estruturado para
mantê-las em faixas saudáveis:

| Métrica | Limite de referência | Situação esperada no módulo |
|---------|----------------------|-----------------------------|
| Complexidade Ciclomática | ≤ 10 por método | Métodos de validação e orquestração simples |
| Depth of Conditional Nesting | ≤ 3 níveis | Sem aninhamento profundo (uso de guard clauses / exceções) |
| WMC | ≤ 20 aceitável, > 40 revisar | Classes pequenas, poucos métodos |
| CBO | ≤ 5 aceitável, > 7 revisar | Baixo acoplamento via injeção de dependência |
| LCOM | 0 (alta coesão) | Métodos de cada classe compartilham os mesmos atributos |
| DIT | 1–5 saudável | Herança rasa (apenas `CanalAdapter` → adaptadores) |
| NOC | 1–4 equilibrado | `CanalAdapter` tem 2 filhas (Discord, E-mail) |
| RFC | ≤ 20–25 aceitável | Comportamento previsível por classe |

## 3. Estratégia de testes (XP/TDD do F3)

- **Testes unitários** com `pytest`, rápidos e sem rede real: uma fixture automática do
  `tests/conftest.py` faz o transporte HTTP real do httpx falhar em qualquer teste.
- **Dublês de teste**: `AdapterFalso` simula sucesso e falha de provedores externos;
  `httpx.MockTransport` simula as respostas do Discord (2xx, 429, 5xx, timeout); um SMTP falso simula
  o servidor de e-mail (login recusado, mensagem recusada, timeout, conexão recusada).
- **Banco nos testes (#63)**: o `tests/conftest.py` define `DATABASE_URL=sqlite://` antes de qualquer
  import, e as fixtures `engine_sqlite` (SQLite em memória por teste) e `url_sqlite_arquivo` (arquivo em
  `tmp_path`, para testes de reinício) isolam cada teste. Se algum teste criar ou alterar o `hub.db` real,
  a suíte falha. Os testes marcados com `postgres` rodam de verdade só no job "Repositórios no
  PostgreSQL" do CI (service container `postgres:16`); fora dele, são pulados.
- **Aceite assíncrono (RNF01)**: o teste chama o app direto pelo protocolo ASGI e prova que o `202` sai
  antes de o provedor ser chamado e em menos de 500 ms.
- **Painel**: `tests/unit/test_web.py` confere que `/painel` responde com os elementos de cada tela e
  que todo arquivo citado pelo `index.html` é servido. Os fluxos de navegador estão no roteiro manual
  `docs/DEMO_CHECKLIST.md`.
- **Rastreabilidade**: cada arquivo de teste indica o requisito que valida, e os testes levam o ID do
  requisito no nome/docstring, conforme GRE3 do F3.
- **CI**: workflow do GitHub Actions executa a suíte em Python 3.10, 3.11 e 3.12.

### Cobertura por requisito

| Requisito | Testes |
|-----------|--------|
| RF01 — receber requisição HTTP autenticada | `tests/unit/test_api.py` |
| RF02 — validar API Key e payload | `tests/unit/test_caso_uso.py`, `tests/unit/test_value_objects.py`, `tests/unit/test_api.py` |
| RF03 — rotear para o canal e o destino | `tests/unit/test_caso_uso.py`, `tests/unit/test_destino_discord.py` |
| RF04 — formatar por canal | `tests/unit/test_adapter_discord.py`, `tests/unit/test_adapter_email.py`, `tests/unit/test_email_smtp.py` |
| RF05 — enviar ao provedor | `tests/unit/test_adapter_discord.py`, `tests/unit/test_email_smtp.py`, `tests/unit/test_caso_uso.py` |
| RF06 — registrar log da tentativa | `tests/unit/test_caso_uso.py`, `tests/unit/test_entidades.py`, `tests/unit/test_email_smtp.py` |
| RF13 — histórico de entregas | `tests/unit/test_api_admin.py`, `tests/unit/test_gerenciador_historico.py` |
| RF14 — estatísticas | `tests/unit/test_api_admin.py`, `tests/unit/test_gerenciador_historico.py` |
| RF15 — autenticação do administrador | `tests/unit/test_api_sistema.py`, `tests/unit/test_api_admin.py` |
| RNF01 — aceite em até 500 ms | `tests/unit/test_api.py` (`TestAceiteAssincrono`) |
| RNF03 — segurança | `tests/unit/test_api.py` (chaves), `tests/unit/test_api_admin.py` (destino mascarado), `tests/unit/test_destino_discord.py` (SSRF), `tests/unit/test_email_smtp.py` (injeção de cabeçalho) |
| RNF05 — rastreabilidade/auditoria | `tests/unit/test_entidades.py` |
| RNF06 — usabilidade (painel) | `tests/unit/test_web.py` |

## 4. Decisões de projeto relevantes

1. **Provedores reais, isolados nos adaptadores.** O `DiscordAdapter` envia com `httpx` (timeout de 5 s)
   e o `EmailAdapter` com `smtplib` (timeout de 10 s) quando `SMTP_HOST` está definido; sem ele, o
   e-mail é simulado. Falhas levantam `EntregaFalhouErro`, e o caso de uso registra o motivo na
   tentativa sem mudar o núcleo. Nenhuma mensagem de erro inclui a URL do webhook, a senha do SMTP ou o
   endereço do destinatário.
2. **Persistência com SQLAlchemy (#62).** `RepositorioTentativasSql` implementa o mesmo contrato
   `RepositorioTentativas` do repositório em memória e passa nos mesmos testes, então o caso de uso
   não mudou. A URL vem de `DATABASE_URL` (PostgreSQL no Render; `postgres://` vira
   `postgresql+psycopg://`, com `pool_pre_ping` porque o Render gratuito derruba conexões ociosas); sem
   ela, SQLite local `hub.db`. Um único repositório é compartilhado pelo envio e pelas consultas
   (`criar_app`). O repositório SQL não altera nem apaga tentativas (RN07, RNF05). **Sem Alembic no MVP:** o esquema é criado na subida (`create_all`), que não altera
   tabelas existentes. Coluna nova em tabela que já existe em produção entra em `COLUNAS_NOVAS`
   (`banco.py`): a subida roda o `ALTER TABLE ... ADD COLUMN` só se ela faltar (foi assim com
   `tentativas.entrega_id`, no #77). Mudar ou apagar coluna ainda exige recriar a tabela (ou adotar Alembic).
3. **API Keys persistidas (#71, #73).** O cliente envia a chave no header `X-API-Key`; o Hub guarda só o
   SHA-256 e o prefixo (RNF03) e procura pelo hash. O `AutenticadorDeChaves` (`src/application/autenticador.py`)
   recusa chave inexistente, revogada, expirada ou de aplicação desativada (401, RN01, RN06), canal fora da
   política (403, RN02) e excesso do limite por minuto (429 com `Retry-After`), e registra o último uso.
   Ele lê os mesmos repositórios (`app.state.api_keys` e `app.state.aplicacoes`) em que o painel cadastra
   aplicações e gera chaves (#69, #72). Nenhuma chave fica no código nem em variável de ambiente.
   Aplicações, chaves e administradores ficam no mesmo banco das tentativas (`repositorio_cadastros_sql.py`,
   #113), com os mesmos testes de contrato das versões em memória.
4. **Envio em segundo plano (RNF01).** O caso de uso tem duas etapas: `aceitar` valida, grava a
   notificação e uma Entrega Enfileirada por canal, sem rede; `entregar` leva cada entrega a EmEnvio, chama
   o provedor, grava Entregue ou Falhou e registra a tentativa ligada à entrega (`entrega_id`, #77).
   Notificações e entregas ficam nas tabelas `notificacoes` e `entregas` (`repositorio_notificacoes_sql.py`). O endpoint responde 202
   logo depois de `aceitar` e agenda `entregar` em `BackgroundTasks`. As tarefas rodam no mesmo
   processo: se o servidor cair antes da entrega, ela se perde. A fila persistente (RNF02) e o reenvio
   automático (UC06) ficam para a próxima fase.
5. **Segurança por padrão (RNF03).**
   - **Falha fechada:** sem API Key cadastrada, nenhum envio é aceito; sem administrador cadastrado, ninguém entra no painel.
   - **Login do painel (#66):** senha só como hash scrypt com sal (#65); sessão num cookie `HttpOnly`,
     `Secure` e `SameSite=Strict`, assinado com HMAC-SHA256 (`SECRET_KEY`) e comparado com
     `hmac.compare_digest`; logout revoga a sessão; 5 senhas erradas seguidas bloqueiam o e-mail por
     5 min; e-mail desconhecido e senha errada têm a mesma resposta e o mesmo custo (sem enumeração).
   - As consultas só devolvem o destino mascarado (`src/application/mascaramento.py`).
   - O destino do Discord é restrito a `https://discord.com` e `discordapp.com` em `/api/webhooks/...`, inclusive o `DISCORD_WEBHOOK_URL`, o que impede usar o Hub para chamar outros servidores (SSRF).
   - O destino de e-mail passa pelo Value Object `Email`, o que bloqueia injeção de cabeçalho.
6. **Painel sem build.** HTML, CSS e JavaScript puros, servidos pela própria API. O token de
   administrador fica em `sessionStorage` (só na aba aberta), e os dados da API são escritos com
   `textContent`, nunca com `innerHTML`, para não abrir espaço para XSS.

## 5. Detecção automática

O pipeline detecta seis smells (God Class, Código Duplicado, Variável Global, Objeto Mutável, Método Longo e
Muitos Parâmetros) e abre uma issue por ocorrência. Regras, métricas e limiares estão em `docs/SMELLS.md`.

Ocorrências registradas pelo pipeline. Desde a integração da #61 o detector não encontra nenhuma:

| Issue | Smell | Situação |
|-------|-------|----------|
| #33 | Método Longo: `criar_app` | Resolvido: `criar_app` só monta a app; a rota foi para `rotas_notificacoes.py` |
| #34 | Método Longo: `criar_app.enviar_notificacao` | Resolvido: erros de domínio viram HTTP por tabela (`STATUS_POR_ERRO`) |
| #35 | Método Longo: `EnviarNotificacao.executar` | Não é mais detectado desde a A3 (`aceitar`/`entregar`) |
| #36 | Muitos Parâmetros: `EnviarNotificacao._registrar_tentativa` | Resolvido: o resultado do envio foi agrupado em `ResultadoEnvio` |
| #37 | Muitos Parâmetros: `Notificacao.nova` | Resolvido: canal e destino agrupados no Value Object `Rota` |

Rodar `python tools/detectar_smells.py src` mostra a lista atual.
