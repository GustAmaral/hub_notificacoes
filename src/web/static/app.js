/* Núcleo do painel: sessão do administrador, navegação por abas e versão.
 *
 * Cada tela se registra com Painel.registrarTela(nome, { aoAbrir, aoSair })
 * e é ativada pelo hash da URL (#aplicacoes, #enviar, #historico,
 * #estatisticas), o que mantém a aba depois de recarregar a página. O que
 * vem depois de uma barra (#aplicacoes/nova) fica para a própria tela. Sem token de administrador
 * na sessão, nenhuma tela abre: só o formulário de login aparece.
 */
"use strict";

const Painel = (() => {
  const TELAS = ["aplicacoes", "enviar", "historico", "estatisticas"];
  const TELA_PADRAO = "enviar";
  const CHAVE_TOKEN = "hub.adminToken";
  const ganchos = {};
  let telaAberta = null;
  let aoDeslogar = () => {};

  // --- sessão (token guardado só nesta aba do navegador) ---

  const sessao = {
    token: () => window.sessionStorage.getItem(CHAVE_TOKEN),
    entrar(token) {
      window.sessionStorage.setItem(CHAVE_TOKEN, token);
      atualizarSessao();
    },
    sair(motivo) {
      window.sessionStorage.clear(); // token e chave de API lembrada no envio
      atualizarSessao(motivo);
    },
    aoDeslogar(callback) {
      aoDeslogar = callback;
    },
  };

  function atualizarSessao(motivo) {
    const logado = Boolean(sessao.token());
    document.getElementById("topo-acoes").hidden = !logado;
    document.getElementById("tela-login").hidden = logado;
    if (logado) {
      abrirTela(telaDoHash());
    } else {
      fecharTelas();
      aoDeslogar(motivo);
    }
  }

  // --- telas e abas ---

  function registrarTela(nome, gancho) {
    ganchos[nome] = gancho;
    if (nome === telaAberta && gancho.aoAbrir) gancho.aoAbrir();
  }

  function telaDoHash() {
    const nome = window.location.hash.slice(1).split("/")[0];
    return TELAS.includes(nome) ? nome : TELA_PADRAO;
  }

  function fecharTelas() {
    if (telaAberta) ganchos[telaAberta]?.aoSair?.();
    telaAberta = null;
    for (const tela of TELAS) document.getElementById(`tela-${tela}`).hidden = true;
  }

  function abrirTela(nome) {
    if (!sessao.token()) return;
    if (telaAberta && telaAberta !== nome) ganchos[telaAberta]?.aoSair?.();
    for (const tela of TELAS) {
      const ativa = tela === nome;
      document.getElementById(`tela-${tela}`).hidden = !ativa;
      document.getElementById(`aba-${tela}`).setAttribute("aria-selected", String(ativa));
    }
    telaAberta = nome;
    ganchos[nome]?.aoAbrir?.();
  }

  // --- erros da API ---

  const TRADUCOES = {
    "Field required": "campo obrigatório",
    "Input should be a valid string": "deve ser um texto",
  };

  /* Converte o `detail` de um erro da API em frases legíveis. O FastAPI
   * devolve texto (erros do Hub) ou uma lista de {loc, msg} (validação). */
  function mensagensDeErro(corpo) {
    const detalhe = corpo && corpo.detail;
    if (typeof detalhe === "string") return [detalhe];
    if (Array.isArray(detalhe)) {
      return detalhe.map((item) => {
        const campo = (item.loc || []).filter((parte) => parte !== "body").join(".");
        const texto = TRADUCOES[item.msg] || item.msg;
        return campo ? `${campo}: ${texto}` : texto;
      });
    }
    return [];
  }

  // --- chamadas administrativas ---

  const MOTIVO_401 = "Sua sessão expirou ou o token de administrador mudou. Entre de novo.";

  /* Chamada a uma rota de administrador (GET por padrão; `metodo` e `dados`
   * para gravar, com `dados` enviados em JSON). Devolve o JSON ou lança um
   * Error com `status` (0 quando a API não respondeu). Um 401 encerra a
   * sessão e volta ao login. */
  async function apiAdmin(caminho, { metodo = "GET", dados } = {}) {
    const headers = { "X-Admin-Token": sessao.token() || "" };
    if (dados !== undefined) headers["Content-Type"] = "application/json";
    const body = dados === undefined ? undefined : JSON.stringify(dados);
    let resposta;
    try {
      resposta = await fetch(caminho, { method: metodo, headers, body });
    } catch {
      throw Object.assign(new Error("Não foi possível falar com a API."), { status: 0 });
    }
    const corpo = await resposta.json().catch(() => null);
    if (resposta.ok) return corpo;
    if (resposta.status === 401) sessao.sair(MOTIVO_401);
    const motivo = mensagensDeErro(corpo).join(" ") || `A API respondeu HTTP ${resposta.status}.`;
    throw Object.assign(new Error(motivo), { status: resposta.status });
  }

  // --- rodapé ---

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
    document.getElementById("botao-sair").addEventListener("click", () => sessao.sair());
    atualizarSessao();
    carregarVersao();
  }

  document.addEventListener("DOMContentLoaded", iniciar);

  return { registrarTela, abrirTela, sessao, mensagensDeErro, apiAdmin };
})();
