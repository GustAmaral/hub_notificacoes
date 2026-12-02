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

  function mostrarEstado(texto) {
    $("historico-estado").textContent = texto;
    $("historico-estado").hidden = !texto;
    $("historico-tabela").hidden = Boolean(texto);
  }

  function desenhar(entregas) {
    const anteriores = idsConhecidos;
    $("historico-linhas").replaceChildren(
      ...entregas.map((e) => montarLinha(e, anteriores !== null && !anteriores.has(e.id))),
    );
    idsConhecidos = new Set(entregas.map((e) => e.id));
    mostrarEstado(entregas.length ? "" : "Nenhuma entrega encontrada para estes filtros.");
    const agora = new Date().toLocaleTimeString("pt-BR");
    $("historico-atualizado").textContent = `Atualizado às ${agora}`;
  }

  async function carregar() {
    if (carregando) return;
    carregando = true;
    try {
      desenhar(await Painel.apiAdmin(caminhoDaConsulta()));
    } catch (erro) {
      mostrarEstado(`Não foi possível carregar o histórico: ${erro.message}`);
    } finally {
      carregando = false;
    }
  }

  function recomecarDoZero() {
    idsConhecidos = null; // filtro novo: nada deve piscar como "novo"
    carregar();
  }

  function ligarAutomatico() {
    desligarAutomatico();
    if (!$("historico-auto").checked) return;
    temporizador = window.setInterval(() => {
      if (!document.hidden) carregar();
    }, INTERVALO_MS);
  }

  function desligarAutomatico() {
    window.clearInterval(temporizador);
    temporizador = null;
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("historico-canal").addEventListener("change", recomecarDoZero);
    $("historico-status").addEventListener("change", recomecarDoZero);
    $("historico-atualizar").addEventListener("click", carregar);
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
