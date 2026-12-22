/**
 * UserPromptSubmit hook — budget de contexte.
 *
 * Non bloquant. Chaque tour renvoie tout le contexte au modèle : une conversation
 * qui grossit coûte de plus en plus cher par tour. Mais repartir à neuf a aussi un
 * coût fixe (system prompt, CLAUDE.md, règles, outils + fichiers à relire). Le seuil
 * est donc RELATIF au contexte de départ, pas absolu :
 *
 *   base  = contexte de la 1re réponse de la session (coût fixe d'une conversation)
 *   unité = max(MIN, RATIO × base)        palier n atteint à n × unité
 *
 * Exemple : base 50 k, RATIO 3 → alerte à 150 k, 300 k, 450 k…
 * Au franchissement d'un palier, consigne injectée à Claude : prévenir l'utilisateur,
 * peser « continuer ici » contre « repartir » (chiffres fournis), et ne proposer un
 * découpage en conversations dédiées que si la suite se découpe vraiment.
 *
 * Réglages (variables d'environnement) :
 *   CLAUDE_CTX_BUDGET_RATIO   multiple du contexte de départ (défaut 3)
 *   CLAUDE_CTX_BUDGET_MIN     unité minimale en tokens (défaut 100000)
 *   CLAUDE_HOOK_STATE_DIR / CLAUDE_HOOK_STATE_TTL_DAYS  état par session (hook-state.js)
 *
 * Un avertissement par palier et par session. Après un /compact, le palier mémorisé
 * redescend avec le contexte : on est de nouveau prévenu au prochain franchissement.
 * Origine : hook d'un projet perso (seuil fixe 150 k), généralisé le 2026-11-24.
 * Fails open : toute erreur → sortie silencieuse (exit 0), la saisie n'est jamais bloquée.
 */

'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { readState, writeState } = require('./hook-state');

const DEFAULT_RATIO = 3;
const DEFAULT_MIN = 100000;
const HEAD_BYTES = 512 * 1024;            // la 1re réponse est tout en haut du transcript
const TAIL_STEPS = [256 * 1024, 2 * 1024 * 1024, 16 * 1024 * 1024];
const INDEX_FILE = path.join('docs', 'INDEX.md');
const STATE_PREFIX = 'claude-ctx-budget';

/** Lit `length` octets à partir de `start` (borné à la taille du fichier). */
function readChunk(file, start, length) {
  const fd = fs.openSync(file, 'r');
  try {
    const buf = Buffer.alloc(length);
    const n = fs.readSync(fd, buf, 0, length, start);
    return buf.subarray(0, n).toString('utf8');
  } finally {
    fs.closeSync(fd);
  }
}

/** Taille du contexte d'une entrée de transcript, ou 0 si elle ne compte pas. */
function contextTokens(entry) {
  if (!entry || entry.type !== 'assistant' || entry.isSidechain) return 0;   // sous-agents : autre contexte
  const msg = entry.message || {};
  if (msg.model === '<synthetic>' || !msg.usage) return 0;                   // message d'erreur local
  const u = msg.usage;
  return (u.input_tokens || 0) + (u.cache_read_input_tokens || 0) + (u.cache_creation_input_tokens || 0);
}

/** Lignes JSON complètes d'un morceau (la 1re et la dernière peuvent être tronquées). */
function parseLines(text) {
  const out = [];
  for (const line of text.split('\n')) {
    try { out.push(JSON.parse(line)); } catch { /* ligne tronquée ou vide */ }
  }
  return out;
}

/** Contexte de la 1re réponse de la session (coût fixe), 0 si aucune. */
function baselineTokens(file) {
  for (const entry of parseLines(readChunk(file, 0, HEAD_BYTES))) {
    const t = contextTokens(entry);
    if (t > 0) return t;
  }
  return 0;
}

/** Contexte de la dernière réponse : lit la fin du fichier, élargit si besoin. */
function lastContextTokens(file) {
  const size = fs.statSync(file).size;
  for (const step of TAIL_STEPS) {
    const start = Math.max(0, size - step);
    const entries = parseLines(readChunk(file, start, size - start));
    for (let i = entries.length - 1; i >= 0; i--) {
      const t = contextTokens(entries[i]);
      if (t > 0) return t;
    }
    if (start === 0) break;
  }
  return 0;
}

/** Nombre lu dans l'environnement, ou la valeur par défaut s'il est absent/invalide. */
function envNumber(env, name, fallback) {
  const v = Number(env[name]);
  return Number.isFinite(v) && v > 0 ? v : fallback;
}

/** Taille d'un palier : RATIO × contexte de départ, jamais sous MIN. */
function budgetUnit(baseline, env = process.env) {
  const ratio = envNumber(env, 'CLAUDE_CTX_BUDGET_RATIO', DEFAULT_RATIO);
  const min = envNumber(env, 'CLAUDE_CTX_BUDGET_MIN', DEFAULT_MIN);
  return Math.max(min, Math.round(ratio * baseline));
}

/** Consigne injectée à Claude au franchissement d'un palier. */
function buildContext({ tokens, baseline, level, projectDir }) {
  const k = (n) => `${Math.round(n / 1000)} k`;
  const ratio = baseline > 0 ? ` (×${(tokens / baseline).toFixed(1)} le contexte de départ, ~${k(baseline)})` : '';
  const hasIndex = projectDir && fs.existsSync(path.join(projectDir, INDEX_FILE));
  const docsHint = hasIndex
    ? `passe par ${INDEX_FILE.replace(/\\/g, '/')} et ne lis que la section utile (offset/limit)`
    : 'ne relis que la section utile (offset/limit)';
  return [
    `[Budget de contexte] La conversation pèse ~${k(tokens)} tokens de contexte${ratio}, palier ${level}.`,
    'Chaque tour renvoie tout ce contexte. Avant de continuer, préviens l\'utilisateur en une ou deux phrases',
    `et pèse les deux options chiffrées : continuer ici (~${k(tokens)} par tour, en hausse) ou repartir`,
    `(~${k(baseline || 0)} de coût fixe + les fichiers à relire).`,
    'Ne propose un découpage en conversations dédiées que si la suite se sépare en sujets indépendants :',
    'alors une conversation par sujet, chacune avec son point de départ (fichiers à lire, état, prochaine étape).',
    'Si la suite reste couplée au contexte actuel, recommande de continuer ici (ou /compact).',
    `Vérifie aussi si le poids vient de documents lus en entier : dans ce cas, ${docsHint},`,
    'ou propose d\'archiver les parties obsolètes.',
  ].join(' ');
}

/** Décide d'après l'entrée du hook ; renvoie la sortie JSON à écrire, ou null. */
function evaluate(input, env = process.env) {
  const transcript = input && input.transcript_path;
  if (!transcript || !fs.existsSync(transcript)) return null;
  const state = readState(STATE_PREFIX, input.session_id, env);
  const baseline = state.baseline || baselineTokens(transcript);
  const tokens = lastContextTokens(transcript);
  const level = Math.floor(tokens / budgetUnit(baseline, env));
  const previous = state.level || 0;
  if (level !== previous || baseline !== state.baseline) {
    writeState(STATE_PREFIX, input.session_id, { level, baseline }, env);   // redescend après /compact
  }
  if (level <= previous) return null;
  const k = Math.round(tokens / 1000);
  return {
    systemMessage: `Budget de contexte : ~${k} k tokens (palier ${level}) — Claude va peser continuer ici ou repartir.`,
    hookSpecificOutput: {
      hookEventName: 'UserPromptSubmit',
      additionalContext: buildContext({ tokens, baseline, level, projectDir: env.CLAUDE_PROJECT_DIR || process.cwd() }),
    },
  };
}

function main() {
  try {
    const raw = fs.readFileSync(0, 'utf8');
    const out = evaluate(JSON.parse(raw || '{}'));
    if (out) process.stdout.write(JSON.stringify(out));
  } catch (err) {
    process.stderr.write(`[context-budget] ignoré : ${err.message}\n`);
  }
}

if (require.main === module) main();

module.exports = { contextTokens, baselineTokens, lastContextTokens, budgetUnit, buildContext, STATE_PREFIX, evaluate };
