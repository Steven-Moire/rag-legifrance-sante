import { BM25, tokenize, decodeIndex, denseScores, order, rrf, topArticles } from "./core.js";
import { T, EXAMPLES } from "./i18n.js";

const $ = id => document.getElementById(id);
const state = { lang: null, chunks: null, bm25: null, index: null, extractor: null, loadingModel: null, results: null };

/* ---------- language + theme ---------- */
function pickLang() {
  const saved = localStorage.getItem("lang");
  return saved || ((navigator.language || "fr").toLowerCase().startsWith("fr") ? "fr" : "en");
}
function setLang(l) {
  state.lang = l; localStorage.setItem("lang", l); document.documentElement.lang = l;
  const t = T[l];
  document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t[el.dataset.i18n]; });
  $("q").placeholder = t.ph;
  document.title = t.title;
  $("lang").textContent = l === "fr" ? "EN" : "FR";
  const ul = (id, items) => { const e = $(id); e.replaceChildren(...items.map(x => Object.assign(document.createElement("li"), { textContent: x }))); };
  ul("how", t.how); ul("lim", t.lim);
  renderExamples(); renderResultsTable(); if (state.results) renderResults();
}
function setTheme(th) { document.documentElement.dataset.theme = th; localStorage.setItem("theme", th); $("theme").textContent = th === "dark" ? "☀" : "☾"; }
function initTheme() {
  const saved = localStorage.getItem("theme");
  setTheme(saved || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
}

/* ---------- data ---------- */
async function loadData() {
  if (state.chunks) return;
  $("status").textContent = T[state.lang].loading_data;
  const [chunks, emb] = await Promise.all([fetch("data/chunks.json").then(r => r.json()), fetch("data/emb.json").then(r => r.json())]);
  state.chunks = chunks; state.index = decodeIndex(emb);
  state.bm25 = new BM25(chunks.map(c => tokenize(c.a + " " + c.h + " " + c.t)));
  $("status").textContent = "";
}
async function loadModel() {
  if (state.extractor) return state.extractor;
  if (!state.loadingModel) {
    state.loadingModel = (async () => {
      // transformers.min.js is the self-contained browser build (onnxruntime-web bundled). The .web build
      // keeps bare imports ("onnxruntime-common") meant for bundlers and fails in a browser.
      const { pipeline, env } = await import("./vendor/transformers.min.js");
      env.allowLocalModels = false;
      return pipeline("feature-extraction", "Xenova/multilingual-e5-small", {
        dtype: "q8",
        revision: "761b726dd34fb83930e26aab4e9ac3899aa1fa78", // pinned commit of Xenova/multilingual-e5-small
        progress_callback: p => { if (p.status === "progress" && p.total) $("status").textContent = `${T[state.lang].loading_model} ${Math.round(p.loaded / p.total * 100)} %`; }
      });
    })();
  }
  try { state.extractor = await state.loadingModel; $("status").textContent = T[state.lang].model_ready; return state.extractor; }
  catch (e) { state.loadingModel = null; console.error("model load failed:", e); $("status").textContent = T[state.lang].model_fail; throw e; }
}

/* ---------- search ---------- */
async function search(q, mode) {
  await loadData();
  // The text of an article is searched together with its number and chapter titles (same as the embedded text).
  const kw = order(state.bm25.scores(tokenize(q))).slice(0, 50);
  if (mode === "kw") return topArticles(kw, state.chunks);
  const ex = await loadModel();
  const out = await ex("query: " + q, { pooling: "mean", normalize: true });
  const sem = order(denseScores(state.index, out.data)).slice(0, 50);
  return topArticles(mode === "sem" ? sem : rrf([kw, sem]), state.chunks);
}

function renderResults() {
  const t = T[state.lang], box = $("results");
  if (!state.results.length) { box.replaceChildren(Object.assign(document.createElement("p"), { textContent: t.no_result })); return; }
  box.replaceChildren(...state.results.map((i, n) => {
    const c = state.chunks[i], card = document.createElement("article"); card.className = "card";
    const h = document.createElement("h3"); h.textContent = `${n + 1}. ${t.article} ${c.a}`;
    const p = document.createElement("p"); p.className = "hier"; p.textContent = c.h.split(">").slice(-2).join(" > ").trim();
    const d = document.createElement("p"); d.textContent = c.t.length > 700 ? c.t.slice(0, 700) + "…" : c.t;
    card.append(h, p, d); return card;
  }));
}

async function run() {
  const q = $("q").value.trim(); if (!q) return;
  const mode = document.querySelector('input[name="mode"]:checked').value;
  $("go").disabled = true;
  try { state.results = await search(q, mode); renderResults(); }
  catch (e) {
    // The model failed (reported in #status): show keyword results for THIS question, never the previous ones.
    try { state.results = await search(q, "kw"); renderResults(); } catch { state.results = []; renderResults(); }
  }
  finally { $("go").disabled = false; }
}

function renderExamples() {
  $("examples").replaceChildren(...EXAMPLES.map(e => {
    const b = document.createElement("button"); b.type = "button"; b.className = "chip"; b.textContent = e;
    b.onclick = () => { $("q").value = e; run(); }; return b;
  }));
}

/* ---------- results table ---------- */
let evalData = null;
async function renderResultsTable() {
  evalData ??= await fetch("data/eval_modes.json").then(r => r.json());
  const rows = Object.entries(evalData).filter(([k]) => k !== "n_questions");
  const body = $("evalbody");
  body.replaceChildren(...rows.map(([name, m]) => {
    const tr = document.createElement("tr");
    for (const v of [name, m["recall@1"], m["recall@3"], m["recall@5"], m.mrr]) {
      const td = document.createElement("td"); td.textContent = typeof v === "number" ? v.toFixed(2) : v; tr.append(td);
    }
    return tr;
  }));
}

/* ---------- init ---------- */
initTheme(); setLang(pickLang());
$("theme").onclick = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
$("lang").onclick = () => setLang(state.lang === "fr" ? "en" : "fr");
$("form").onsubmit = e => { e.preventDefault(); run(); };
// Shareable link: ?q=...&mode=kw|sem|hyb runs the search on load.
{ const p = new URLSearchParams(location.search), q = p.get("q"), m = p.get("mode");
  if (m && document.querySelector(`input[name="mode"][value="${m}"]`)) document.querySelector(`input[name="mode"][value="${m}"]`).checked = true;
  if (q) { $("q").value = q.slice(0, 300); run(); } }
