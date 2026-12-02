/* Tela Enviar notificação: monta o POST /notificacoes e mostra o resultado
 * (202 com o id, ou os erros 400, 401 e 422 em linguagem legível).
 */
"use strict";

(() => {
  const CHAVE_API = "hub.apiKey";

  const DESTINO = {
    discord: {
      rotulo: "URL do webhook",
      tipo: "password",
      ajuda: "Opcional se o Hub tiver um webhook padrão configurado. A URL é uma credencial: fica oculta na tela.",
    },
    email: {
      rotulo: "E-mail de destino",
      tipo: "email",
      ajuda: "Endereço que vai receber a mensagem.",
    },
  };

  const TITULOS_ERRO = {
    400: "Canal não suportado",
    401: "Chave de API recusada",
    422: "Dados incompletos ou inválidos",
  };

  const $ = (id) => document.getElementById(id);

  function ajustarDestino() {
    const config = DESTINO[$("enviar-canal").value];
    // Limpa ao trocar de canal: senão a URL do webhook apareceria no campo de e-mail.
    $("enviar-destino").value = "";
    $("enviar-destino-rotulo").textContent = config.rotulo;
    $("enviar-destino").type = config.tipo;
    $("enviar-destino-ajuda").textContent = config.ajuda;
  }

  function montarCorpo() {
    const corpo = {
      canal: $("enviar-canal").value,
      tipo: $("enviar-tipo").value.trim(),
      conteudo: $("enviar-conteudo").value,
    };
    const destino = $("enviar-destino").value.trim();
    if (destino) corpo.destino = destino;
    return corpo;
  }

  function mostrarResultado(tipo, titulo, linhas, extra) {
    const caixa = $("enviar-resultado");
    caixa.replaceChildren();
    caixa.className = `resultado resultado-${tipo}`;
    const h2 = document.createElement("h2");
    h2.textContent = titulo;
    caixa.append(h2);
    if (linhas.length === 1) {
      const p = document.createElement("p");
      p.textContent = linhas[0];
      caixa.append(p);
    } else if (linhas.length > 1) {
      const lista = document.createElement("ul");
      for (const linha of linhas) {
        const item = document.createElement("li");
        item.textContent = linha;
        lista.append(item);
      }
      caixa.append(lista);
    }
    if (extra) caixa.append(extra);
    caixa.hidden = false;
  }

  function detalhesDoAceite(corpo) {
    const bloco = document.createElement("div");
    const id = document.createElement("p");
    id.className = "codigo";
    id.textContent = `id: ${corpo.notificacao_id}`;
    const dica = document.createElement("p");
    dica.append("A entrega ao canal roda em segundo plano. Acompanhe o resultado no ");
    const link = document.createElement("a");
    link.href = "#historico";
    link.textContent = "Histórico";
    dica.append(link, ".");
    bloco.append(id, dica);
    return bloco;
  }

  function tratarResposta(status, corpo) {
    if (status === 202 && corpo.status === "aceito_com_falha") {
      return mostrarResultado("aviso", "Notificação aceita, mas a entrega falhou", [corpo.mensagem], detalhesDoAceite(corpo));
    }
    if (status === 202) {
      return mostrarResultado("sucesso", "Notificação aceita", [corpo.mensagem], detalhesDoAceite(corpo));
    }
    const titulo = TITULOS_ERRO[status] || `Erro inesperado (HTTP ${status})`;
    const linhas = Painel.mensagensDeErro(corpo);
    mostrarResultado("erro", titulo, linhas.length ? linhas : ["A API não informou o motivo."]);
  }

  async function enviar(evento) {
    evento.preventDefault();
    const chave = $("enviar-chave").value.trim();
    const botao = $("enviar-botao");
    botao.disabled = true;
    botao.textContent = "Enviando…";
    try {
      const resposta = await fetch("/notificacoes", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-API-Key": chave },
        body: JSON.stringify(montarCorpo()),
      });
      const corpo = await resposta.json().catch(() => ({}));
      tratarResposta(resposta.status, corpo);
    } catch {
      mostrarResultado("erro", "API fora do ar", ["Não foi possível falar com a API. Tente de novo em instantes."]);
    } finally {
      botao.disabled = false;
      botao.textContent = "Enviar notificação";
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("enviar-canal").addEventListener("change", ajustarDestino);
    $("form-enviar").addEventListener("submit", enviar);
    $("enviar-chave").addEventListener("input", (e) => window.sessionStorage.setItem(CHAVE_API, e.target.value));
    ajustarDestino();
  });

  Painel.registrarTela("enviar", {
    aoAbrir() {
      // Lembrada só nesta aba; o Sair limpa a sessão e o campo volta vazio.
      $("enviar-chave").value = window.sessionStorage.getItem(CHAVE_API) || "";
    },
  });
})();
