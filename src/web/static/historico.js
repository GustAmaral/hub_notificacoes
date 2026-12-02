/* Tela Histórico (esboço E07 da F2): tabela de tentativas com filtros de
 * canal e status, badge colorido e atualização automática a cada 5 s
 * enquanto a aba está aberta e visível.
 */
"use strict";

(() => {
  const INTERVALO_MS = 5000;
  const LIMITE = 50;
  const NOMES_CANAL = { discord: "Discord", email: "E-mail" };
  const NOMES_STATUS = { entregue: "Entregue", falhou: "Falhou" };

  const $ = (id) => document.getElementById(id);
  let temporizador = null;
  let carregando = false;
  let geracao = 0; // cada carga ganha um número; só a mais recente desenha
  let idsConhecidos = null;

  function caminhoDaConsulta() {
    const parametros = new URLSearchParams({ limite: String(LIMITE) });
    if ($("historico-canal").value) parametros.set("canal", $("historico-canal").value);
    if ($("historico-status").value) parametros.set("status", $("historico-status").value);
    return `/historico?${parametros}`;
  }

  function celula(texto, classe) {
    const td = document.createElement("td");
    if (classe) td.className = classe;
    td.textContent = texto;
    return td;
  }

  function celulaBadge(texto, classe) {
    const td = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = `badge ${classe}`;
    badge.textContent = texto;
    td.append(badge);
    return td;
  }

  function formatarQuando(iso) {
    const data = new Date(iso);
    if (Number.isNaN(data.getTime())) return iso;
    return data.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "medium" });
  }

  function formatarLatencia(ms) {
    return `${Number(ms).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} ms`;
  }

  function montarLinha(entrega, nova) {
    const tr = document.createElement("tr");
    if (nova) tr.className = "nova";
    tr.append(
      celula(formatarQuando(entrega.timestamp), "quando"),
      celulaBadge(NOMES_CANAL[entrega.canal] || entrega.canal, "badge-canal"),
      celula(entrega.destino_mascarado, "destino"),
      celulaBadge(NOMES_STATUS[entrega.status] || entrega.status, `badge-${entrega.status}`),
      celula(formatarLatencia(entrega.latencia_ms), "numero"),
      celula(entrega.erro || "—", entrega.erro ? "erro-texto" : ""),
    );
    return tr;
  }

  const temLinhas = () => $("historico-linhas").children.length > 0;

  /* Mensagem no lugar da tabela: tipo "carregando", "vazio" ou "erro". */
  function mostrarEstado(texto, tipo = "vazio") {
    const estado = $("historico-estado");
    estado.textContent = texto;
    estado.className = `estado estado-${tipo}`;
    estado.hidden = !texto;
    $("historico-tabela").hidden = Boolean(texto);
  }

  /* Faixa acima da tabela: a API falhou, mas os dados antigos continuam visíveis. */
  function mostrarAviso(texto) {
    $("historico-aviso").textContent = texto;
    $("historico-aviso").hidden = !texto;
  }

  function textoVazio() {
    const filtrando = $("historico-canal").value || $("historico-status").value;
    return filtrando
      ? "Nenhuma entrega encontrada para estes filtros."
      : "Nenhuma entrega registrada ainda. Envie uma notificação pela aba Enviar.";
  }

  function desenhar(entregas) {
    const anteriores = idsConhecidos;
    $("historico-linhas").replaceChildren(
      ...entregas.map((e) => montarLinha(e, anteriores !== null && !anteriores.has(e.id))),
    );
    idsConhecidos = new Set(entregas.map((e) => e.id));
    mostrarEstado(entregas.length ? "" : textoVazio());
    mostrarAviso("");
    const agora = new Date().toLocaleTimeString("pt-BR");
    $("historico-atualizado").textContent = `Atualizado às ${agora}`;
  }

  function tratarErro(erro) {
    const proxima = $("historico-auto").checked ? "Nova tentativa em 5 s." : "Use Atualizar para tentar de novo.";
    const causa = erro.status === 0 ? "Sem conexão com a API." : `A API não devolveu o histórico (${erro.message}).`;
    if (temLinhas()) mostrarAviso(`${causa} Os dados abaixo podem estar desatualizados. ${proxima}`);
    else mostrarEstado(`${causa} ${proxima}`, "erro");
  }

  /* `forcar` passa por cima de uma carga em andamento (filtro novo); a resposta
   * antiga, do filtro anterior, chega depois e é descartada. */
  async function carregar({ silencioso = false, forcar = false } = {}) {
    if (carregando && !forcar) return;
    const minha = ++geracao;
    carregando = true;
    if (!silencioso && !temLinhas()) mostrarEstado("Carregando histórico…", "carregando");
    try {
      const itens = await Painel.apiAdmin(caminhoDaConsulta());
      if (minha === geracao) desenhar(itens);
    } catch (erro) {
      if (minha === geracao && erro.status !== 401) tratarErro(erro); // 401: a sessão já voltou ao login
    } finally {
      if (minha === geracao) carregando = false;
    }
  }

  function recomecarDoZero() {
    idsConhecidos = null; // filtro novo: nada deve piscar como "novo"
    $("historico-linhas").replaceChildren(); // nem ficar com linhas do filtro anterior
    carregar({ forcar: true });
  }

  function ligarAutomatico() {
    desligarAutomatico();
    if (!$("historico-auto").checked) return;
    temporizador = window.setInterval(() => {
      if (!document.hidden) carregar({ silencioso: true });
    }, INTERVALO_MS);
  }

  function desligarAutomatico() {
    window.clearInterval(temporizador);
    temporizador = null;
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("historico-canal").addEventListener("change", recomecarDoZero);
    $("historico-status").addEventListener("change", recomecarDoZero);
    $("historico-atualizar").addEventListener("click", () => carregar());
    $("historico-auto").addEventListener("change", ligarAutomatico);
    $("historico-filtros").addEventListener("submit", (e) => e.preventDefault());
  });

  Painel.registrarTela("historico", {
    aoAbrir() {
      carregar();
      ligarAutomatico();
    },
    aoSair: desligarAutomatico,
  });
})();
