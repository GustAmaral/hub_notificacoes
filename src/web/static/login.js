/* Login simplificado (esboço E01 da F2): pede o ADMIN_TOKEN e o valida
 * com GET /estatisticas antes de guardá-lo na sessão do navegador.
 */
"use strict";

(() => {
  const MENSAGENS = {
    401: "Token inválido. Confira o valor de ADMIN_TOKEN no servidor.",
    vazio: "Informe o token de administrador.",
    rede: "Não foi possível falar com a API. Verifique se o servidor está no ar.",
  };

  const form = () => document.getElementById("form-login");
  const campo = () => document.getElementById("login-token");
  const erro = () => document.getElementById("login-erro");
  const botao = () => document.getElementById("login-entrar");

  function mostrarErro(texto) {
    erro().textContent = texto;
    erro().hidden = !texto;
  }

  async function validarToken(token) {
    const resposta = await fetch("/estatisticas", { headers: { "X-Admin-Token": token } });
    if (resposta.ok) return null;
    return MENSAGENS[resposta.status] || `A API respondeu HTTP ${resposta.status}.`;
  }

  async function entrar(evento) {
    evento.preventDefault();
    const token = campo().value.trim();
    if (!token) return mostrarErro(MENSAGENS.vazio);

    botao().disabled = true;
    botao().textContent = "Validando…";
    try {
      const problema = await validarToken(token);
      if (problema) return mostrarErro(problema);
      mostrarErro("");
      form().reset();
      Painel.sessao.entrar(token);
    } catch {
      mostrarErro(MENSAGENS.rede);
    } finally {
      botao().disabled = false;
      botao().textContent = "Entrar";
    }
  }

  Painel.sessao.aoDeslogar((motivo) => {
    mostrarErro(motivo || "");
    campo().focus();
  });

  document.addEventListener("DOMContentLoaded", () => form().addEventListener("submit", entrar));
})();
