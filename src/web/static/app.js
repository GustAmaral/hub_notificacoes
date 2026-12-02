/* Núcleo do painel: navegação por abas e versão no rodapé.
 *
 * Cada tela se registra com Painel.registrarTela(nome, { aoAbrir, aoSair })
 * e é ativada pelo hash da URL (#enviar, #historico, #estatisticas), o que
 * mantém a aba depois de recarregar a página.
 */
"use strict";

const Painel = (() => {
  const TELAS = ["enviar", "historico", "estatisticas"];
  const TELA_PADRAO = "enviar";
  const ganchos = {};
  let telaAberta = null;

  function registrarTela(nome, gancho) {
    ganchos[nome] = gancho;
    if (nome === telaAberta && gancho.aoAbrir) gancho.aoAbrir();
  }

  function telaDoHash() {
    const nome = window.location.hash.slice(1);
    return TELAS.includes(nome) ? nome : TELA_PADRAO;
  }

  function abrirTela(nome) {
    if (telaAberta && telaAberta !== nome && ganchos[telaAberta]?.aoSair) ganchos[telaAberta].aoSair();
    for (const tela of TELAS) {
      const ativa = tela === nome;
      document.getElementById(`tela-${tela}`).hidden = !ativa;
      document.getElementById(`aba-${tela}`).setAttribute("aria-selected", String(ativa));
    }
    telaAberta = nome;
    ganchos[nome]?.aoAbrir?.();
  }

  async function carregarVersao() {
    const alvo = document.getElementById("versao");
    try {
      const resposta = await fetch("/versao");
      if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
      const { versao, commit } = await resposta.json();
      const curto = commit === "local" ? "local" : commit.slice(0, 7);
      alvo.textContent = `${versao} · ${curto}`;
      alvo.title = `Commit em execução: ${commit}`;
    } catch (erro) {
      alvo.textContent = "indisponível";
      alvo.title = `Não foi possível consultar /versao (${erro.message})`;
    }
  }

  function iniciar() {
    window.addEventListener("hashchange", () => abrirTela(telaDoHash()));
    abrirTela(telaDoHash());
    carregarVersao();
  }

  document.addEventListener("DOMContentLoaded", iniciar);

  return { registrarTela, abrirTela };
})();
