/* Núcleo do painel: sessão do administrador, navegação por abas e versão.
 *
 * Cada tela se registra com Painel.registrarTela(nome, { aoAbrir, aoSair })
 * e é ativada pelo hash da URL (#aplicacoes, #chaves, #enviar, #historico,
 * #estatisticas), o que mantém a aba depois de recarregar a página. O que
 * vem depois de uma barra (#aplicacoes/nova) fica para a própria tela.
 * A sessão é o cookie HttpOnly que a API grava no login (#66): o
 * JavaScript não guarda nenhum token, só pergunta a /auth/me quem está
 * logado. Sem sessão, só o login (E01) aparece.
 */
"use strict";

const Painel = (() => {
  const TELAS = ["aplicacoes", "chaves", "enviar", "historico", "estatisticas"];
  const TELA_PADRAO = "enviar";
  const ganchos = {};
  let telaAberta = null;
  let administrador = null;
  let aoDeslogar = () => {};

  // --- sessão (cookie HttpOnly; o navegador envia sozinho) ---

  const sessao = {
    logado: () => administrador !== null,
    /* Pergunta à API quem está logado; sem sessão, mostra o login. */
    async verificar() {
      try {
        const resposta = await fetch("/auth/me");
        if (resposta.ok) return sessao.entrar(await resposta.json());
      } catch {
        // API fora do ar: o login mostra o erro quando a pessoa tentar entrar.
      }
      mostrarSessao();
    },
    entrar(dados) {
      administrador = dados;
      mostrarSessao();
    },
    /* Encerra a sessão na API e volta ao login, com um motivo opcional. */
    async sair(motivo) {
      administrador = null;
      window.sessionStorage.clear(); // chave de API lembrada na tela Enviar
      mostrarSessao(motivo);
      await fetch("/auth/logout", { method: "POST" }).catch(() => {});
    },
    aoDeslogar(callback) {
      aoDeslogar = callback;
    },
  };

  function mostrarSessao(motivo) {
    const logado = sessao.logado();
    document.getElementById("topo").hidden = !logado;
    document.getElementById("tela-login").hidden = logado;
    document.getElementById("usuario-atual").textContent = logado ? administrador.email : "";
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
    if (!sessao.logado()) return;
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

  const MOTIVO_401 = "Sua sessão expirou. Entre de novo.";

  /* Chamada a uma rota do painel com a sessão (o cookie vai sozinho). GET
   * por padrão; `metodo` e `dados` para gravar, com `dados` em JSON. Devolve
   * o JSON ou lança um Error com `status` (0 quando a API não respondeu).
   * Um 401 encerra a sessão e volta ao login. */
  async function apiAdmin(caminho, { metodo = "GET", dados } = {}) {
    const headers = dados === undefined ? {} : { "Content-Type": "application/json" };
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
    sessao.verificar();
    carregarVersao();
  }

  document.addEventListener("DOMContentLoaded", iniciar);

  return { registrarTela, abrirTela, sessao, mensagensDeErro, apiAdmin };
})();
