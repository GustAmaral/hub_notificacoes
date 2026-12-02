/* Tela Aplicações (protótipos E02 e E03, UC02, #70).
 *
 * #aplicacoes mostra a lista (busca, status, paginação, ativar e desativar);
 * #aplicacoes/nova e #aplicacoes/<id> mostram o formulário de cadastro e de
 * edição. Os dados da API são escritos só com textContent (sem montar HTML).
 */
"use strict";

(() => {
  const POR_PAGINA = 20;
  const ESPERA_BUSCA_MS = 300;
  const $ = (id) => document.getElementById(id);

  let pagina = 1;
  let geracao = 0; // só a resposta da consulta mais recente desenha a lista
  let esperaBusca = null;
  let editando = null; // id da aplicação no formulário; null = nova

  // --- rotas internas da tela ---

  function subrota() {
    return window.location.hash.slice(1).split("/")[1] || "";
  }

  function mostrarVista(formulario) {
    $("aplicacoes-lista").hidden = formulario;
    $("aplicacoes-form-tela").hidden = !formulario;
  }

  function abrir() {
    const alvo = subrota();
    if (!alvo) {
      mostrarVista(false);
      carregarLista();
    } else {
      mostrarVista(true);
      abrirFormulario(alvo === "nova" ? null : decodeURIComponent(alvo));
    }
  }

  // --- lista (E02) ---

  function consulta() {
    const parametros = new URLSearchParams({ pagina: String(pagina), por_pagina: String(POR_PAGINA) });
    const busca = $("aplicacoes-busca").value.trim();
    if (busca) parametros.set("busca", busca);
    if ($("aplicacoes-status").value) parametros.set("status", $("aplicacoes-status").value);
    return `/aplicacoes?${parametros}`;
  }

  function celula(texto, classe) {
    const td = document.createElement("td");
    if (classe) td.className = classe;
    td.textContent = texto;
    return td;
  }

  function celulaStatus(ativa) {
    const td = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = `badge ${ativa ? "badge-ativa" : "badge-inativa"}`;
    badge.textContent = ativa ? "Ativa" : "Inativa";
    td.append(badge);
    return td;
  }

  function celulaAcoes(aplicacao) {
    const td = document.createElement("td");
    td.className = "acoes";
    const editar = document.createElement("a");
    editar.className = "link-acao";
    editar.href = `#aplicacoes/${encodeURIComponent(aplicacao.id)}`;
    editar.textContent = "Editar";
    const alternar = document.createElement("button");
    alternar.type = "button";
    alternar.className = "link-acao";
    alternar.textContent = aplicacao.ativa ? "Desativar" : "Ativar";
    alternar.addEventListener("click", () => alternarStatus(aplicacao, alternar));
    td.append(editar, alternar);
    return td;
  }

  function montarLinha(aplicacao) {
    const tr = document.createElement("tr");
    tr.append(
      celula(aplicacao.nome),
      celula(aplicacao.descricao || "—"),
      celulaStatus(aplicacao.ativa),
      celula(String(aplicacao.chaves_ativas), "numero"),
      celulaAcoes(aplicacao),
    );
    return tr;
  }

  function mostrarEstado(texto, tipo = "vazio") {
    const estado = $("aplicacoes-estado");
    estado.textContent = texto;
    estado.className = `estado estado-${tipo}`;
    estado.hidden = !texto;
    $("aplicacoes-tabela").hidden = Boolean(texto);
  }

  function mostrarAviso(id, texto) {
    $(id).textContent = texto;
    $(id).hidden = !texto;
  }

  function desenharPaginacao({ total, pagina: atual, por_pagina: tamanho }) {
    const paginas = Math.max(1, Math.ceil(total / tamanho));
    $("aplicacoes-paginacao").hidden = total === 0;
    $("aplicacoes-pagina-texto").textContent = `Pág. ${atual} de ${paginas}`;
    $("aplicacoes-anterior").disabled = atual <= 1;
    $("aplicacoes-proxima").disabled = atual >= paginas;
  }

  function textoVazio() {
    const filtrando = $("aplicacoes-busca").value.trim() || $("aplicacoes-status").value;
    return filtrando
      ? "Nenhuma aplicação encontrada para estes filtros."
      : "Nenhuma aplicação cadastrada ainda. Use “+ Nova aplicação”.";
  }

  function desenharLista(resposta) {
    $("aplicacoes-linhas").replaceChildren(...resposta.itens.map(montarLinha));
    mostrarEstado(resposta.itens.length ? "" : textoVazio());
    desenharPaginacao(resposta);
    mostrarAviso("aplicacoes-aviso", "");
  }

  async function carregarLista() {
    const minha = ++geracao;
    if (!$("aplicacoes-linhas").children.length) mostrarEstado("Carregando aplicações…", "carregando");
    try {
      const resposta = await Painel.apiAdmin(consulta());
      if (minha !== geracao) return;
      if (!resposta.itens.length && pagina > 1) {
        pagina -= 1; // a última página ficou vazia (ex.: depois de um filtro)
        carregarLista();
        return;
      }
      desenharLista(resposta);
    } catch (erro) {
      if (minha === geracao && erro.status !== 401) {
        const causa = erro.status === 0 ? "Sem conexão com a API." : erro.message;
        mostrarEstado(`Não foi possível carregar as aplicações. ${causa}`, "erro");
      }
    }
  }

  async function alternarStatus(aplicacao, botao) {
    const acao = aplicacao.ativa ? "desativar" : "ativar";
    botao.disabled = true;
    try {
      await Painel.apiAdmin(`/aplicacoes/${encodeURIComponent(aplicacao.id)}/${acao}`, { metodo: "POST" });
      const feito = aplicacao.ativa ? "desativada; as chaves dela não autenticam mais" : "ativada";
      mostrarAviso("aplicacoes-sucesso", `Aplicação “${aplicacao.nome}” ${feito}.`);
      await carregarLista();
    } catch (erro) {
      botao.disabled = false;
      if (erro.status !== 401) mostrarAviso("aplicacoes-aviso", `Não foi possível ${acao}: ${erro.message}`);
    }
  }

  function filtrar() {
    pagina = 1;
    mostrarAviso("aplicacoes-sucesso", "");
    carregarLista();
  }

  // --- formulário (E03) ---

  function preencher(aplicacao) {
    $("aplicacao-nome").value = aplicacao ? aplicacao.nome : "";
    $("aplicacao-descricao").value = aplicacao ? aplicacao.descricao : "";
    $("aplicacao-ativa").checked = aplicacao ? aplicacao.ativa : true;
  }

  async function abrirFormulario(id) {
    editando = id;
    $("aplicacoes-form-titulo").textContent = id ? "Editar aplicação" : "Nova aplicação";
    mostrarAviso("aplicacoes-form-erro", "");
    preencher(null);
    $("aplicacoes-salvar").disabled = Boolean(id);
    if (!id) {
      $("aplicacao-nome").focus();
      return;
    }
    try {
      preencher(await Painel.apiAdmin(`/aplicacoes/${encodeURIComponent(id)}`));
      $("aplicacoes-salvar").disabled = false;
    } catch (erro) {
      if (erro.status !== 401) mostrarAviso("aplicacoes-form-erro", `Não foi possível abrir a aplicação: ${erro.message}`);
    }
  }

  function dadosDoFormulario() {
    return {
      nome: $("aplicacao-nome").value.trim(),
      descricao: $("aplicacao-descricao").value.trim(),
      ativa: $("aplicacao-ativa").checked,
    };
  }

  async function salvar(evento) {
    evento.preventDefault();
    const dados = dadosDoFormulario();
    if (!dados.nome) {
      mostrarAviso("aplicacoes-form-erro", "Informe o nome da aplicação.");
      $("aplicacao-nome").focus();
      return;
    }
    const caminho = editando ? `/aplicacoes/${encodeURIComponent(editando)}` : "/aplicacoes";
    $("aplicacoes-salvar").disabled = true;
    try {
      const salva = await Painel.apiAdmin(caminho, { metodo: editando ? "PUT" : "POST", dados });
      mostrarAviso("aplicacoes-sucesso", `Aplicação “${salva.nome}” salva.`);
      window.location.hash = "#aplicacoes";
    } catch (erro) {
      if (erro.status !== 401) mostrarAviso("aplicacoes-form-erro", erro.message);
    } finally {
      $("aplicacoes-salvar").disabled = false;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("aplicacoes-filtros").addEventListener("submit", (e) => e.preventDefault());
    $("aplicacoes-status").addEventListener("change", filtrar);
    $("aplicacoes-busca").addEventListener("input", () => {
      window.clearTimeout(esperaBusca);
      esperaBusca = window.setTimeout(filtrar, ESPERA_BUSCA_MS);
    });
    $("aplicacoes-anterior").addEventListener("click", () => { pagina -= 1; carregarLista(); });
    $("aplicacoes-proxima").addEventListener("click", () => { pagina += 1; carregarLista(); });
    $("aplicacoes-form").addEventListener("submit", salvar);
  });

  Painel.registrarTela("aplicacoes", { aoAbrir: abrir });
})();
