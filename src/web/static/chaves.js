/* Tela API Keys (protótipos E04 e E05, UC03, #75).
 *
 * #chaves mostra a lista (filtros de aplicação e status, revogação);
 * #chaves/gerar mostra o formulário. A chave em claro só existe na caixa
 * amarela logo depois de gerada: sair da tela (outra aba, voltar à lista ou
 * gerar outra) apaga o valor da página (RN06). Tudo é escrito com
 * textContent, sem montar HTML.
 */
"use strict";

(() => {
  const NOMES_CANAL = { discord: "Discord", email: "E-mail" };
  const TODOS_OS_CANAIS = Object.keys(NOMES_CANAL);
  const NOMES_STATUS = { ativa: "Ativa", expirada: "Expirada", revogada: "Revogada" };
  const $ = (id) => document.getElementById(id);

  let geracao = 0; // só a resposta da consulta mais recente desenha a lista

  // --- rotas internas da tela ---

  function abrir() {
    apagarChave();
    const gerando = window.location.hash.slice(1).split("/")[1] === "gerar";
    $("chaves-lista").hidden = gerando;
    $("chaves-form-tela").hidden = !gerando;
    if (gerando) abrirFormulario();
    else abrirLista();
  }

  function apagarChave() {
    $("chave-valor").value = "";
    $("chave-gerada").hidden = true;
    $("chave-copiada").hidden = true;
  }

  // --- formatação ---

  function formatarData(iso) {
    if (!iso) return "—";
    return new Date(iso).toLocaleDateString("pt-BR", { timeZone: "UTC" });
  }

  function formatarUltimoUso(iso) {
    if (!iso) return "nunca";
    const segundos = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
    if (segundos < 60) return `há ${segundos} s`;
    if (segundos < 3600) return `há ${Math.round(segundos / 60)} min`;
    if (segundos < 86400) return `há ${Math.round(segundos / 3600)} h`;
    return new Date(iso).toLocaleDateString("pt-BR");
  }

  function formatarCanais(canais) {
    if (TODOS_OS_CANAIS.every((canal) => canais.includes(canal))) return "Todos";
    return canais.map((canal) => NOMES_CANAL[canal] || canal).join(", ");
  }

  // --- avisos e estados ---

  function mostrarAviso(id, texto) {
    $(id).textContent = texto;
    $(id).hidden = !texto;
  }

  function mostrarEstado(texto, tipo = "vazio") {
    const estado = $("chaves-estado");
    estado.textContent = texto;
    estado.className = `estado estado-${tipo}`;
    estado.hidden = !texto;
    $("chaves-tabela").hidden = Boolean(texto);
  }

  function causa(erro) {
    return erro.status === 0 ? "Sem conexão com a API." : erro.message;
  }

  // --- aplicações (filtro da lista e campo do formulário) ---

  async function carregarAplicacoes() {
    const resposta = await Painel.apiAdmin("/aplicacoes?por_pagina=100");
    return resposta.itens;
  }

  function preencherSelect(select, aplicacoes, primeira) {
    const atual = select.value;
    const opcoes = aplicacoes.map((aplicacao) => new Option(aplicacao.nome, aplicacao.id));
    select.replaceChildren(...(primeira ? [primeira] : []), ...opcoes);
    if ([...select.options].some((opcao) => opcao.value === atual)) select.value = atual;
  }

  // --- lista (E04) ---

  function consulta() {
    const parametros = new URLSearchParams();
    if ($("chaves-aplicacao").value) parametros.set("aplicacao_id", $("chaves-aplicacao").value);
    if ($("chaves-status").value) parametros.set("status", $("chaves-status").value);
    return `/api-keys?${parametros}`;
  }

  function celula(texto, classe) {
    const td = document.createElement("td");
    if (classe) td.className = classe;
    td.textContent = texto;
    return td;
  }

  function celulaStatus(status) {
    const td = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = `badge badge-${status}`;
    badge.textContent = NOMES_STATUS[status] || status;
    td.append(badge);
    return td;
  }

  function celulaAcoes(chave) {
    const td = document.createElement("td");
    td.className = "acoes";
    if (chave.status === "revogada") {
      td.textContent = "—";
      return td;
    }
    const revogar = document.createElement("button");
    revogar.type = "button";
    revogar.className = "link-acao";
    revogar.textContent = "Revogar";
    revogar.addEventListener("click", () => revogarChave(chave, revogar));
    td.append(revogar);
    return td;
  }

  function montarLinha(chave) {
    const tr = document.createElement("tr");
    tr.append(
      celula(chave.prefixo, "prefixo"),
      celula(chave.aplicacao_nome),
      celulaStatus(chave.status),
      celula(formatarData(chave.expira_em)),
      celula(formatarUltimoUso(chave.ultimo_uso)),
      celula(formatarCanais(chave.canais)),
      celula(`${chave.limite_por_minuto}/min`, "numero"),
      celulaAcoes(chave),
    );
    return tr;
  }

  function textoVazio() {
    const filtrando = $("chaves-aplicacao").value || $("chaves-status").value;
    return filtrando
      ? "Nenhuma chave encontrada para estes filtros."
      : "Nenhuma chave gerada ainda. Use “+ Gerar API Key”.";
  }

  async function carregarLista() {
    const minha = ++geracao;
    if (!$("chaves-linhas").children.length) mostrarEstado("Carregando chaves…", "carregando");
    try {
      const chaves = await Painel.apiAdmin(consulta());
      if (minha !== geracao) return;
      $("chaves-linhas").replaceChildren(...chaves.map(montarLinha));
      mostrarEstado(chaves.length ? "" : textoVazio());
      mostrarAviso("chaves-aviso", "");
    } catch (erro) {
      if (minha === geracao && erro.status !== 401) mostrarEstado(`Não foi possível carregar as chaves. ${causa(erro)}`, "erro");
    }
  }

  async function abrirLista() {
    try {
      preencherSelect($("chaves-aplicacao"), await carregarAplicacoes(), new Option("Todas", ""));
    } catch (erro) {
      if (erro.status !== 401) mostrarAviso("chaves-aviso", `Não foi possível carregar as aplicações. ${causa(erro)}`);
    }
    carregarLista();
  }

  async function revogarChave(chave, botao) {
    const pergunta = `Revogar a chave ${chave.prefixo}… de “${chave.aplicacao_nome}”? `
      + "As requisições com ela passam a ser recusadas, e isso não pode ser desfeito.";
    if (!window.confirm(pergunta)) return;
    botao.disabled = true;
    try {
      await Painel.apiAdmin(`/api-keys/${encodeURIComponent(chave.id)}/revogar`, { metodo: "POST" });
      mostrarAviso("chaves-sucesso", `Chave ${chave.prefixo}… revogada.`);
      await carregarLista();
    } catch (erro) {
      botao.disabled = false;
      if (erro.status !== 401) mostrarAviso("chaves-aviso", `Não foi possível revogar: ${causa(erro)}`);
    }
  }

  // --- formulário (E05) ---

  function amanha() {
    const data = new Date();
    data.setDate(data.getDate() + 1);
    return data.toISOString().slice(0, 10);
  }

  async function abrirFormulario() {
    mostrarAviso("chaves-form-erro", "");
    $("chave-expira").min = amanha();
    $("chaves-gerar-botao").disabled = true;
    try {
      const ativas = (await carregarAplicacoes()).filter((aplicacao) => aplicacao.ativa);
      preencherSelect($("chave-aplicacao"), ativas, null);
      const semAplicacao = ativas.length === 0;
      if (semAplicacao) mostrarAviso("chaves-form-erro", "Nenhuma aplicação ativa. Cadastre ou ative uma na aba Aplicações.");
      $("chaves-gerar-botao").disabled = semAplicacao;
    } catch (erro) {
      if (erro.status !== 401) mostrarAviso("chaves-form-erro", `Não foi possível carregar as aplicações. ${causa(erro)}`);
    }
  }

  function dadosDoFormulario() {
    const canais = [...document.querySelectorAll('#chaves-form input[name="canal"]:checked')].map((c) => c.value);
    const dados = {
      aplicacao_id: $("chave-aplicacao").value,
      canais,
      limite_por_minuto: Number($("chave-limite").value),
    };
    if ($("chave-expira").value) dados.expira_em = $("chave-expira").value;
    return dados;
  }

  function validar(dados) {
    if (!dados.aplicacao_id) return "Escolha a aplicação.";
    if (!dados.canais.length) return "Marque pelo menos um canal.";
    if (!Number.isInteger(dados.limite_por_minuto) || dados.limite_por_minuto < 1) {
      return "O limite precisa ser um número inteiro maior que zero.";
    }
    if (dados.expira_em && dados.expira_em < amanha()) return "A expiração precisa ser uma data futura.";
    return "";
  }

  async function gerar(evento) {
    evento.preventDefault();
    apagarChave();
    const dados = dadosDoFormulario();
    const problema = validar(dados);
    mostrarAviso("chaves-form-erro", problema);
    if (problema) return;
    $("chaves-gerar-botao").disabled = true;
    try {
      const gerada = await Painel.apiAdmin("/api-keys", { metodo: "POST", dados });
      $("chave-valor").value = gerada.chave;
      $("chave-gerada").hidden = false;
      $("chave-valor").select();
    } catch (erro) {
      if (erro.status !== 401) mostrarAviso("chaves-form-erro", causa(erro));
    } finally {
      $("chaves-gerar-botao").disabled = false;
    }
  }

  async function copiar() {
    const campo = $("chave-valor");
    try {
      await navigator.clipboard.writeText(campo.value);
    } catch {
      campo.select(); // sem a API de área de transferência (ex.: http fora do localhost)
      document.execCommand("copy");
    }
    $("chave-copiada").hidden = false;
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("chaves-filtros").addEventListener("submit", (e) => e.preventDefault());
    $("chaves-aplicacao").addEventListener("change", carregarLista);
    $("chaves-status").addEventListener("change", carregarLista);
    $("chaves-form").addEventListener("submit", gerar);
    $("chave-copiar").addEventListener("click", copiar);
  });

  Painel.registrarTela("chaves", { aoAbrir: abrir, aoSair: apagarChave });
})();
