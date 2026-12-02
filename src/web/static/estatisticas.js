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

  let carregouAlgumaVez = false;

  /* Mensagem no lugar das barras: tipo "carregando", "vazio" ou "erro". */
  function mostrarEstado(texto, tipo = "vazio") {
    const estado = $("estatisticas-estado");
    estado.textContent = texto;
    estado.className = `estado estado-${tipo}`;
    estado.hidden = !texto;
  }

  /* Faixa acima dos cartões: a API falhou, mas os números antigos continuam. */
  function mostrarAviso(texto) {
    $("estatisticas-aviso").textContent = texto;
    $("estatisticas-aviso").hidden = !texto;
  }

  function preencherBarras(est) {
    const canais = Object.entries(est.total_por_canal).sort((a, b) => b[1] - a[1]);
    $("estatisticas-barras").replaceChildren(...canais.map(([c, n]) => linhaDeCanal(c, n, est.total)));
    const mais = est.canal_mais_usado;
    $("estatisticas-canal-mais-usado").textContent = mais ? `Canal mais usado: ${NOMES_CANAL[mais] || mais}` : "";
    mostrarEstado(canais.length ? "" : "Nenhum envio registrado ainda. Envie uma notificação pela aba Enviar.");
  }

  function tratarErro(erro) {
    const causa = erro.status === 0 ? "Sem conexão com a API." : `A API não devolveu as estatísticas (${erro.message}).`;
    if (carregouAlgumaVez) {
      mostrarAviso(`${causa} Os números abaixo podem estar desatualizados. Use Atualizar para tentar de novo.`);
    } else {
      mostrarEstado(`${causa} Use Atualizar para tentar de novo.`, "erro");
    }
  }

  async function carregar() {
    const kpis = $("estatisticas-kpis");
    kpis.setAttribute("aria-busy", "true");
    if (!carregouAlgumaVez) mostrarEstado("Carregando estatísticas…", "carregando");
    try {
      const est = await Painel.apiAdmin("/estatisticas");
      preencherCartoes(est);
      preencherBarras(est);
      carregouAlgumaVez = true;
      mostrarAviso("");
      $("estatisticas-atualizado").textContent = `Atualizado às ${new Date().toLocaleTimeString("pt-BR")}`;
    } catch (erro) {
      if (erro.status !== 401) tratarErro(erro); // 401: a sessão já voltou ao login
    } finally {
      kpis.removeAttribute("aria-busy");
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("estatisticas-atualizar").addEventListener("click", carregar);
  });

  Painel.registrarTela("estatisticas", { aoAbrir: carregar });
})();
