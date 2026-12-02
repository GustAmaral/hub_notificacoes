/* Tela Estatísticas (esboço E10 da F2): cartões com total, taxa de sucesso
 * e latências, e uma barra por canal feita só com HTML e CSS. Os números
 * vêm de GET /estatisticas, calculados sobre o mesmo histórico da tela
 * Histórico.
 */
"use strict";

(() => {
  const NOMES_CANAL = { discord: "Discord", email: "E-mail" };
  const $ = (id) => document.getElementById(id);
  const numero = (valor, casas = 0) =>
    Number(valor).toLocaleString("pt-BR", { maximumFractionDigits: casas });
  const percentual = (fracao) =>
    Number(fracao).toLocaleString("pt-BR", { style: "percent", maximumFractionDigits: 1 });

  function preencherCartoes(est) {
    const vazio = est.total === 0;
    $("kpi-total").textContent = numero(est.total);
    $("kpi-taxa").textContent = vazio ? "—" : percentual(est.taxa_sucesso);
    $("kpi-taxa-medidor").style.width = vazio ? "0" : `${est.taxa_sucesso * 100}%`;
    $("kpi-latencia-media").textContent = vazio ? "—" : `${numero(est.latencia_media_ms, 1)} ms`;
    $("kpi-latencia-maxima").textContent = vazio ? "—" : `${numero(est.latencia_maxima_ms, 1)} ms`;
  }

  function linhaDeCanal(canal, quantidade, total) {
    const nome = NOMES_CANAL[canal] || canal;
    const fracao = total ? quantidade / total : 0;

    const li = document.createElement("li");
    li.className = "barra-linha";
    li.title = `${nome}: ${numero(quantidade)} de ${numero(total)} envios (${percentual(fracao)})`;

    const rotulo = document.createElement("span");
    rotulo.className = "barra-nome";
    rotulo.textContent = nome;

    const trilho = document.createElement("span");
    trilho.className = "barra-trilho";
    const preenchida = document.createElement("span");
    preenchida.className = "barra-preenchida";
    preenchida.style.display = "block";
    preenchida.style.width = `${fracao * 100}%`;
    trilho.append(preenchida);

    const valor = document.createElement("span");
    valor.className = "barra-valor";
    const forte = document.createElement("strong");
    forte.textContent = numero(quantidade);
    valor.append(forte, ` · ${percentual(fracao)}`);

    li.append(rotulo, trilho, valor);
    return li;
  }

  function preencherBarras(est) {
    const canais = Object.entries(est.total_por_canal).sort((a, b) => b[1] - a[1]);
    $("estatisticas-barras").replaceChildren(...canais.map(([c, n]) => linhaDeCanal(c, n, est.total)));
    const mais = est.canal_mais_usado;
    $("estatisticas-canal-mais-usado").textContent = mais ? `Canal mais usado: ${NOMES_CANAL[mais] || mais}` : "";
    $("estatisticas-estado").textContent = canais.length ? "" : "Nenhum envio registrado ainda.";
    $("estatisticas-estado").hidden = canais.length > 0;
  }

  async function carregar() {
    try {
      const est = await Painel.apiAdmin("/estatisticas");
      preencherCartoes(est);
      preencherBarras(est);
      $("estatisticas-atualizado").textContent = `Atualizado às ${new Date().toLocaleTimeString("pt-BR")}`;
    } catch (erro) {
      $("estatisticas-barras").replaceChildren();
      $("estatisticas-estado").textContent = `Não foi possível carregar as estatísticas: ${erro.message}`;
      $("estatisticas-estado").hidden = false;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("estatisticas-atualizar").addEventListener("click", carregar);
  });

  Painel.registrarTela("estatisticas", { aoAbrir: carregar });
})();
