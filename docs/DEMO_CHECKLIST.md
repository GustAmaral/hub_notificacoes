# Checklist da demonstração (ponta a ponta)

Roteiro para conferir o painel em produção (Render) antes e durante a apresentação. Cobre os quatro
fluxos: **login, envio, histórico e estatísticas**. Marque cada item com o resultado observado.

> **Credenciais:** a URL do webhook do Discord, a senha do administrador, a `SECRET_KEY` e as API Keys
> (`hub_live_...`) não podem aparecer em commit, print ou slide. No painel, os campos de senha, chave e
> webhook ficam ocultos; não abra o `/docs` nem o painel do Render na tela projetada.

## 0. Preparação

- [ ] No Render, as variáveis estão definidas: `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SECRET_KEY` e
      `DISCORD_WEBHOOK_URL` (ver `docs/API.md`). Com a `SECRET_KEY` fixa, a sessão sobrevive ao redeploy.
- [ ] Existe ao menos uma aplicação ativa com uma API Key ativa na aba **API Keys**. Aplicações e chaves
      ficam no banco e sobrevivem ao deploy (#113); a chave em claro só aparece ao ser gerada.
- [ ] O último deploy terminou e `https://<app>.onrender.com/health` responde `{"status": "ok"}`.
- [ ] `https://<app>.onrender.com/versao` mostra o commit esperado, o mesmo do último merge na `main`.
- [ ] No Render, o serviço tem `DATABASE_URL` com a **Internal Database URL** do banco
      `hub-notificacoes-db` (ver `docs/DEPLOY.md`). Sem ela, o histórico vai para um SQLite no disco do
      contêiner e some a cada deploy.
- [ ] O banco `hub-notificacoes-db` aparece como **Available** no painel do Render. O plano gratuito
      **expira em 01/01/2027**; depois dessa data é preciso criar outro banco e trocar a `DATABASE_URL`.
- [ ] O histórico persiste entre deploys: faça um envio, dispare um redeploy e confira que a linha
      continua no Histórico. No plano gratuito, o Render pode suspender a app ociosa; abra o painel
      alguns minutos antes para acordá-la.
- [ ] O canal do Discord que vai receber a mensagem está aberto em outra janela.

## 1. Login

| # | Passo | Resultado esperado | OK |
|---|---|---|---|
| 1.1 | Abrir `https://<app>.onrender.com/painel` | Redireciona para `/painel/` e mostra só "Entrar no painel"; o rodapé mostra `Versão 0.1.0 · <commit>` | [ ] |
| 1.2 | Entrar com a senha errada | "Credenciais inválidas."; continua no login | [ ] |
| 1.3 | Entrar com `ADMIN_EMAIL` e `ADMIN_PASSWORD` | Abre o painel, com o e-mail do administrador e o botão **Sair** no topo | [ ] |
| 1.4 | Recarregar a página | Continua logado na mesma aba | [ ] |

## 2. Envio

| # | Passo | Resultado esperado | OK |
|---|---|---|---|
| 2.1 | Canal **Discord**, mensagem de teste, chave de API **errada** | Cartão vermelho "Chave de API recusada" | [ ] |
| 2.2 | Mesma coisa com uma API Key ativa, gerada no painel | Cartão verde **"Notificação aceita"** com o `id` | [ ] |
| 2.3 | Olhar o canal do Discord | A mensagem chega, enviada por "Hub Notificacoes" | [ ] |
| 2.4 | Canal **E-mail**, destino `teste@exemplo.com` | "Notificação aceita". Com `SMTP_HOST` no Render, a mensagem chega na caixa de entrada; sem ele, **dizer na apresentação que o e-mail é simulado** | [ ] |
| 2.5 | Canal **E-mail** sem destino | Cartão vermelho "Dados incompletos ou inválidos" com o campo que falta | [ ] |

## 3. Histórico

| # | Passo | Resultado esperado | OK |
|---|---|---|---|
| 3.1 | Abrir a aba **Histórico** | As tentativas dos passos 2.2 a 2.4, a mais recente no topo, com badge verde "Entregue" (ou vermelho "Falhou" com o erro) | [ ] |
| 3.2 | Conferir a coluna Destino | Só o destino mascarado (`discord.com/…/abcd`, `t***@exemplo.com`); nunca a URL completa | [ ] |
| 3.3 | Filtrar por canal **E-mail** e depois por status **Falhou** | Só as linhas do filtro; sem resultado, "Nenhuma entrega encontrada para estes filtros." | [ ] |
| 3.4 | Voltar os filtros para "Todos", deixar a aba aberta e enviar outra notificação (outra aba do navegador ou `curl`) | Em até 5 s a linha nova aparece no topo e pisca, **sem recarregar** | [ ] |

## 4. Estatísticas

| # | Passo | Resultado esperado | OK |
|---|---|---|---|
| 4.1 | Abrir a aba **Estatísticas** | Cartões de total, taxa de sucesso, latência média e máxima, e uma barra por canal | [ ] |
| 4.2 | Comparar com o Histórico (filtros em "Todos") | O total e a contagem por canal são os mesmos da tabela; a taxa de sucesso é entregues ÷ total | [ ] |
| 4.3 | Clicar **Sair** | Volta ao login; as abas somem | [ ] |

## 5. Resiliência (opcional, se houver tempo)

| # | Passo | Resultado esperado | OK |
|---|---|---|---|
| 5.1 | Com o Histórico aberto, trocar a `SECRET_KEY` no Render e esperar o redeploy | O painel volta ao login com "Sua sessão expirou. Entre de novo." | [ ] |
| 5.2 | Rodando localmente, parar o servidor com o Histórico aberto | Faixa "Sem conexão com a API…" e as linhas continuam na tela | [ ] |

## Registro da execução

| Data | Ambiente | Commit (`/versao`) | Quem executou | Itens com problema |
|---|---|---|---|---|
| | Render | | | |
