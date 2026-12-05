// Página de demonstração do RAG. Só chama a API (/ask e /health).
// Regra de segurança: tudo que vem da API (resposta do LLM, trechos) é texto não confiável.
// Por isso só textContent, nunca HTML montado a partir dela (um teste confere isso).
"use strict";

const $ = (id) => document.getElementById(id);

const MESSAGES = {
  401: "Chave da API ausente ou inválida. Abra \"Chave da API\" e cole a chave.",
  422: "Pergunta inválida: use de 3 a 500 caracteres.",
  429: "Muitas perguntas seguidas. Tente de novo em alguns segundos.",
  502: "O modelo de linguagem respondeu num formato inválido. Tente de novo.",
  503: "O modelo de linguagem está indisponível ou sem cota agora.",
};

function setStatus(text, isError = false) {
  $("status").textContent = text;
  $("status").classList.toggle("error", isError);
}

function renderSources(citations) {
  const list = $("sources");
  list.replaceChildren();
  for (const c of citations) {
    const item = document.createElement("li");
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = c.label || c.reference;
    summary.append(badge, document.createTextNode(c.source));
    const excerpt = document.createElement("p");
    excerpt.className = "excerpt";
    excerpt.textContent = c.excerpt;
    details.append(summary, excerpt);
    item.append(details);
    list.append(item);
  }
  const has = citations.length > 0;
  $("sources-title").hidden = !has;
  $("sources-help").hidden = !has;
}

function renderAnswer(body) {
  $("result").hidden = false;
  $("not-found").hidden = !body.not_found;
  $("answer").hidden = body.not_found;
  $("answer").textContent = body.answer;
  $("understood").hidden = !body.understood_as;
  $("understood").textContent = body.understood_as ? `Entendi como: ${body.understood_as}` : "";
  renderSources(body.citations || []);
}

async function ask(question) {
  const headers = { "Content-Type": "application/json" };
  const key = $("api-key").value.trim();
  if (key) headers["X-API-Key"] = key;
  const response = await fetch("/ask", {
    method: "POST",
    headers,
    body: JSON.stringify({ question }),
  });
  if (!response.ok) {
    const wait = response.headers.get("Retry-After");
    let message = MESSAGES[response.status] || `Erro ${response.status} no servidor.`;
    if (response.status === 429 && wait) message = `Muitas perguntas seguidas. Tente de novo em ${wait} s.`;
    if (response.status === 401) $("key-box").open = true;
    if (response.status === 503) {
      const body = await response.json().catch(() => ({}));
      if (body.error === "demo_paused") message = "A demo atingiu o limite de perguntas de hoje. Volta à meia-noite (UTC).";
    }
    throw new Error(message);
  }
  return response.json();
}

async function onSubmit(event) {
  event.preventDefault();
  const question = $("question").value.trim();
  if (question.length < 3) {
    setStatus("Escreva uma pergunta com pelo menos 3 caracteres.", true);
    return;
  }
  $("ask-button").disabled = true;
  setStatus("Buscando nos documentos…");
  try {
    renderAnswer(await ask(question));
    setStatus("");
  } catch (error) {
    $("result").hidden = true;
    setStatus(error.message, true);
  } finally {
    $("ask-button").disabled = false;
  }
}

async function showIndexed() {
  try {
    const health = await (await fetch("/health")).json();
    $("indexed").textContent = `${health.indexed_chunks} trechos indexados.`;
  } catch {
    // sem /health a página funciona igual; só não mostra a contagem
  }
}

document.addEventListener("DOMContentLoaded", () => {
  $("ask-form").addEventListener("submit", onSubmit);
  for (const button of document.querySelectorAll("[data-example]")) {
    button.addEventListener("click", () => {
      $("question").value = button.dataset.example;
      $("ask-form").requestSubmit();
    });
  }
  showIndexed();
});
