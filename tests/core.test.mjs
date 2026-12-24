// node --test tests/core.test.mjs   (run from the repo root; no dependency)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { BM25, tokenize, topArticles, order, rrf, decodeIndex } from "../docs/core.js";

const chunks = JSON.parse(readFileSync("docs/data/chunks.json", "utf8"));
const gold = readFileSync("eval/questions.jsonl", "utf8").trim().split("\n").map(JSON.parse);
const expected = JSON.parse(readFileSync("docs/data/eval_modes.json", "utf8"));

test("tokenize strips accents and punctuation", () => {
  assert.deepEqual(tokenize("Qu'est-ce qu'une officine ? L5121-1"), ["qu", "est", "ce", "qu", "une", "officine", "l5121"]);
});

test("rrf merges two rankings", () => {
  assert.deepEqual(rrf([[1, 2, 3], [3, 2, 1]]).slice(0, 3).sort(), [1, 2, 3]);
});

test("JS keyword search gives the same recall as the Python build script", () => {
  const bm = new BM25(chunks.map(c => tokenize(c.a + " " + c.h + " " + c.t)));
  const hits = k => gold.filter(g => topArticles(order(bm.scores(tokenize(g.q))).slice(0, 50), chunks, k)
    .some(i => g.articles.includes(chunks[i].a))).length / gold.length;
  for (const k of [1, 3, 5]) {
    assert.ok(Math.abs(hits(k) - expected["keywords (BM25)"][`recall@${k}`]) < 0.001, `recall@${k}`);
  }
});

test("index decodes to the right size", () => {
  const idx = decodeIndex(JSON.parse(readFileSync("docs/data/emb.json", "utf8")));
  assert.equal(idx.a.length, chunks.length * idx.dim);
});
