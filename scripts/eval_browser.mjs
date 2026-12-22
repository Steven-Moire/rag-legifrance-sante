// Evaluates the 3 demo modes with the SAME code path as the page (core.js + q8 ONNX model).
// Needs: npm i @huggingface/transformers@3.8.1 ; run from the repo root: node scripts/eval_browser.mjs
// Behind an HTTP proxy: NODE_USE_ENV_PROXY=1 node scripts/eval_browser.mjs
import { pipeline } from "@huggingface/transformers";
import { readFileSync, writeFileSync } from "node:fs";
import { BM25, tokenize, decodeIndex, denseScores, order, rrf, topArticles } from "../docs/core.js";

const chunks = JSON.parse(readFileSync("docs/data/chunks.json", "utf8"));
const idx = decodeIndex(JSON.parse(readFileSync("docs/data/emb.json", "utf8")));
const gold = readFileSync("eval/questions.jsonl", "utf8").trim().split("\n").map(JSON.parse);
const old = JSON.parse(readFileSync("docs/data/eval_modes.json", "utf8"));
const bm = new BM25(chunks.map(c => tokenize(c.a + " " + c.h + " " + c.t)));
const ex = await pipeline("feature-extraction", "Xenova/multilingual-e5-small", { dtype: "q8" });

const ranks = { kw: [], sem: [], hyb: [] };
for (const g of gold) {
  const kw = order(bm.scores(tokenize(g.q))).slice(0, 50);
  const q = await ex("query: " + g.q, { pooling: "mean", normalize: true });
  const sem = order(denseScores(idx, q.data)).slice(0, 50);
  const lists = { kw, sem, hyb: rrf([kw, sem]) };
  for (const m in lists) {
    const top = topArticles(lists[m], chunks, 50).map(i => chunks[i].a);
    const r = top.findIndex(a => g.articles.includes(a));
    ranks[m].push(r < 0 ? null : r + 1);
  }
}
const sum = rs => ({ ...Object.fromEntries([1, 3, 5].map(k => [`recall@${k}`, +(rs.filter(r => r && r <= k).length / rs.length).toFixed(3)])),
  mrr: +(rs.reduce((a, r) => a + (r ? 1 / r : 0), 0) / rs.length).toFixed(3) });
const out = {
  "keywords (BM25)": sum(ranks.kw),
  "semantic (e5-small q8, in browser)": sum(ranks.sem),
  "hybrid (RRF, in browser)": sum(ranks.hyb),
  "reference: semantic e5-small float32 (Python)": old["semantic (e5-small, float index)"] ?? old["reference: semantic e5-small float32 (Python)"],
  "reference: semantic e5-large (Python, full project)": { "recall@1": 0.393, "recall@3": 0.643, "recall@5": 0.786, mrr: 0.526 },
  n_questions: gold.length,
};
writeFileSync("docs/data/eval_modes.json", JSON.stringify(out, null, 2) + "\n");
console.log(JSON.stringify(out, null, 2));
