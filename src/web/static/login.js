/* Login do administrador (protótipo E01, UC10, RF15): e-mail e senha em
 * POST /auth/login. A API grava a sessão num cookie HttpOnly; o JavaScript
 * não guarda senha nem token.
 */
"use strict";

(() => {
  const MENSAGENS = {
    401: "Credenciais inválidas.",
    vazio: "Informe o e-mail e a senha.",
    rede: "Não foi possível falar com a API. Verifique se o servidor está no ar.",
  };

  const $ = (id) => document.getElementById(id);

  function mostrarErro(texto) {
    $("login-erro").textContent = texto;
    $("login-erro").hidden = !texto;
  }

  function mensagemDeErro(resposta) {
    if (resposta.status === 429) {
      const segundos = Number(resposta.headers.get("Retry-After")) || 0;
      return `Muitas tentativas inválidas. Tente de novo em ${Math.max(1, Math.ceil(segundos / 60))} min.`;
    }
    if (resposta.status === 422) return MENSAGENS.vazio;
    return MENSAGENS[resposta.status] || `A API respondeu HTTP ${resposta.status}.`;
  }

  async function entrar(evento) {
    evento.preventDefault();
    const email = $("login-email").value.trim();
    const senha = $("login-senha").value;
    if (!email || !senha) return mostrarErro(MENSAGENS.vazio);

    const botao = $("login-entrar");
    botao.disabled = true;
    botao.textContent = "Entrando…";
    try {
      const resposta = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, senha }),
      });
      if (!resposta.ok) return mostrarErro(mensagemDeErro(resposta));
      mostrarErro("");
      $("form-login").reset();
      Painel.sessao.entrar(await resposta.json());
    } catch {
      mostrarErro(MENSAGENS.rede);
    } finally {
      $("login-senha").value = "";
      botao.disabled = false;
      botao.textContent = "Entrar";
    }
  }

  Painel.sessao.aoDeslogar((motivo) => {
    mostrarErro(motivo || "");
    $("login-email").focus();
  });

  document.addEventListener("DOMContentLoaded", () => $("form-login").addEventListener("submit", entrar));
})();
