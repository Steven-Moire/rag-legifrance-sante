// Retrieval core: no DOM here, so it can be tested in Node (tests/core.test.mjs).
// tokenize() and BM25 mirror scripts/build_demo.py exactly.
export function tokenize(s) {
  return s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .split(/[^a-z0-9]+/).filter(t => t.length > 1);
}

export class BM25 {
  constructor(docs, k1 = 1.5, b = 0.75) {
    this.k1 = k1; this.b = b;
    this.tf = docs.map(d => { const m = new Map(); for (const t of d) m.set(t, (m.get(t) || 0) + 1); return m; });
    this.len = docs.map(d => d.length);
    this.avg = this.len.reduce((a, c) => a + c, 0) / docs.length;
    const df = new Map();
    for (const d of docs) for (const t of new Set(d)) df.set(t, (df.get(t) || 0) + 1);
    const n = docs.length;
    this.idf = new Map([...df].map(([t, c]) => [t, Math.log(1 + (n - c + 0.5) / (c + 0.5))]));
  }
  scores(q) {
    const out = new Float64Array(this.tf.length);
    for (const t of new Set(q)) {
      const idf = this.idf.get(t); if (idf === undefined) continue;
      for (let i = 0; i < this.tf.length; i++) {
        const f = this.tf[i].get(t); if (!f) continue;
        out[i] += idf * f * (this.k1 + 1) / (f + this.k1 * (1 - this.b + this.b * this.len[i] / this.avg));
      }
    }
    return out;
  }
}

export function decodeIndex(emb) {            // base64 int8 -> Int8Array
  const bin = atob(emb.data), a = new Int8Array(bin.length);
  for (let i = 0; i < bin.length; i++) a[i] = (bin.charCodeAt(i) << 24) >> 24;
  return { dim: emb.dim, scale: emb.scale, a };
}

export function denseScores(index, q) {       // q: normalised float vector
  const n = index.a.length / index.dim, out = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    let s = 0, o = i * index.dim;
    for (let j = 0; j < index.dim; j++) s += index.a[o + j] * q[j];
    out[i] = s / index.scale;
  }
  return out;
}

export const order = s => Array.from(s.keys()).sort((a, b) => s[b] - s[a]);

export function rrf(lists, k = 60) {
  const sc = new Map();
  for (const l of lists) l.forEach((i, pos) => sc.set(i, (sc.get(i) || 0) + 1 / (k + pos + 1)));
  return [...sc.keys()].sort((a, b) => sc.get(b) - sc.get(a));
}

// Keep the best chunk of each article, return the first `k` articles.
export function topArticles(ranking, chunks, k = 5) {
  const seen = new Set(), out = [];
  for (const i of ranking) {
    const a = chunks[i].a; if (seen.has(a)) continue;
    seen.add(a); out.push(i); if (out.length === k) break;
  }
  return out;
}
