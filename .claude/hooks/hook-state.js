/**
 * État par session des hooks projet (context-budget, py-lint-guard).
 *
 * Un petit fichier JSON par hook et par session dans le dossier temporaire. Fenêtre
 * glissante : à la création d'un nouvel état (une fois par session et par hook),
 * les fichiers du même hook plus vieux que la rétention sont supprimés.
 *
 * Réglages (variables d'environnement) :
 *   CLAUDE_HOOK_STATE_DIR       dossier d'état (défaut : dossier temporaire)
 *   CLAUDE_HOOK_STATE_TTL_DAYS  rétention en jours (défaut 30). Perdre l'état d'une
 *                               session reprise après ce délai est sans gravité :
 *                               au pire, une alerte de plus.
 */

'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const DEFAULT_TTL_DAYS = 30;
const DAY_MS = 24 * 60 * 60 * 1000;

function stateDir(env = process.env) {
  return env.CLAUDE_HOOK_STATE_DIR || os.tmpdir();
}

/** Fichier d'état `<prefix>-<session>.json` (id assaini : il finit dans un nom de fichier). */
function stateFile(prefix, sessionId, env = process.env) {
  const id = String(sessionId || 'unknown').replace(/[^A-Za-z0-9_-]/g, '_');
  return path.join(stateDir(env), `${prefix}-${id}.json`);
}

/** Supprime les états de ce hook plus vieux que la rétention ; renvoie le nombre supprimé. */
function pruneOld(prefix, env = process.env, now = Date.now()) {
  const ttl = Number(env.CLAUDE_HOOK_STATE_TTL_DAYS);
  const maxAge = (Number.isFinite(ttl) && ttl > 0 ? ttl : DEFAULT_TTL_DAYS) * DAY_MS;
  const dir = stateDir(env);
  let removed = 0;
  for (const name of fs.readdirSync(dir)) {
    if (!name.startsWith(`${prefix}-`) || !name.endsWith('.json')) continue;
    const file = path.join(dir, name);
    try {
      if (now - fs.statSync(file).mtimeMs > maxAge) { fs.unlinkSync(file); removed++; }
    } catch { /* supprimé entre-temps par une autre session */ }
  }
  return removed;
}

/** État de la session, ou {} s'il n'existe pas encore. */
function readState(prefix, sessionId, env = process.env) {
  try { return JSON.parse(fs.readFileSync(stateFile(prefix, sessionId, env), 'utf8')); } catch { return {}; }
}

/** Écrit l'état ; à la première écriture de la session, nettoie les vieux états. */
function writeState(prefix, sessionId, state, env = process.env) {
  const file = stateFile(prefix, sessionId, env);
  const isNew = !fs.existsSync(file);
  fs.writeFileSync(file, JSON.stringify(state));
  if (isNew) pruneOld(prefix, env);
}

module.exports = { stateFile, pruneOld, readState, writeState };
