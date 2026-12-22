/**
 * PostToolUse hook (Edit|Write) — ruff sur le fichier Python qui vient d'être modifié.
 *
 * Non bloquant. Pour un `services/<template>/**\/*.py`, lance `ruff check` et
 * `ruff format --check` sur ce seul fichier et renvoie les problèmes à Claude en
 * contexte additionnel — l'erreur est vue au moment de l'écriture, pas au job CI
 * `quality`. Ruff cherché dans le venv du template (services/<t>/.venv), sinon dans
 * celui d'un autre template (même version partout : 0.16.4, CLAUDE.md § Qualité), sinon
 * dans le PATH. La config reste celle du template du fichier (pyproject.toml), résolue
 * par ruff depuis le chemin du fichier, quel que soit le venv qui fournit ruff.
 * Aucun ruff du tout : Claude est prévenu une fois par session (pas de silence).
 *
 * Formatage : jamais à la main, `scripts/fix_style.sh <template>` (CLAUDE.md § Qualité).
 * Origine : js-lint-guard d'un projet perso (ESLint), transposé en ruff le 2026-11-24.
 * Fails open : entrée illisible, fichier hors services/ → exit 0 silencieux.
 */

'use strict';

const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const { readState, writeState } = require('./hook-state');

const ROOT = path.resolve(__dirname, '..', '..');
const TEMPLATE_PY_RE = /^services\/([^/]+)\/.+\.py$/;
const VENV_RE = /(^|\/)\.venv\//;
const MAX_SHOWN = 15;
const TIMEOUT_MS = 20000;
const STATE_PREFIX = 'claude-py-lint-guard';

/** Chemin relatif à la racine en `/`, ou null s'il sort du dépôt. */
function relativeToRoot(filePath, root = ROOT) {
  const rel = path.relative(root, path.resolve(root, filePath)).replace(/\\/g, '/');
  return rel.startsWith('..') || path.isAbsolute(rel) ? null : rel;
}

/** Nom du template d'un `.py` sous services/ (hors .venv), sinon null. */
function templateOf(rel) {
  const m = rel && !VENV_RE.test(rel) && TEMPLATE_PY_RE.exec(rel);
  return m ? m[1] : null;
}

/** ruff d'un venv de template, ou null. */
function venvRuff(root, template) {
  const venv = path.join(root, 'services', template, '.venv');
  return [path.join(venv, 'Scripts', 'ruff.exe'), path.join(venv, 'bin', 'ruff')].find((c) => fs.existsSync(c)) || null;
}

/** ruff du venv du template, sinon d'un autre template, sinon `ruff` (PATH). */
function findRuff(template, root = ROOT) {
  let others = [];
  try { others = fs.readdirSync(path.join(root, 'services')).filter((t) => t !== template).sort(); } catch { /* pas de services/ */ }
  for (const t of [template, ...others]) {
    const ruff = venvRuff(root, t);
    if (ruff) return ruff;
  }
  return 'ruff';
}

/** Message unique de la session quand aucun ruff n'est trouvé. */
function missingRuffNotice(template) {
  const venv = `services/${template}/.venv`;
  return [
    `[py-lint-guard] ruff introuvable (aucun venv de template, rien dans le PATH) : les .py modifiés`,
    "ne sont pas vérifiés à l'écriture, seulement en CI. Préviens l'utilisateur une fois, puis continue.",
    `Pour l'activer, un seul venv suffit (même ruff partout) : python -m venv ${venv} puis`,
    `${venv}/Scripts/pip install --require-hashes -r services/${template}/dev-requirements.txt (bin/ sous Linux).`,
  ].join(' ');
}

/** Lance ruff ; renvoie { ok, output } ou null si ruff est introuvable. */
function runRuff(ruff, args, cwd) {
  const r = spawnSync(ruff, args, { cwd, encoding: 'utf8', timeout: TIMEOUT_MS });
  if (r.error) return null;
  return { ok: r.status === 0, output: `${r.stdout || ''}${r.stderr || ''}`.trim() };
}

/** Lignes de diagnostic ruff utiles (sans le résumé « Found N errors »). */
function diagnostics(output) {
  return output.split(/\r?\n/).filter((l) => l && !/^(Found \d+ error|\[\*\] \d+ fixable|No fixes available|All checks passed)/.test(l));
}

/** { text } à renvoyer à Claude, { missing } si ruff est introuvable, null si le fichier est propre. */
function buildReport(rel, template, run) {
  const ruff = findRuff(template);
  const check = run(ruff, ['check', '--output-format', 'concise', '--no-fix', rel], ROOT);
  if (!check) return { missing: true };
  const format = run(ruff, ['format', '--check', rel], ROOT);
  const issues = check.ok ? [] : diagnostics(check.output);
  const needsFormat = format && !format.ok;
  if (!issues.length && !needsFormat) return null;
  const lines = [`[py-lint-guard] ${rel} :`];
  if (issues.length) {
    lines.push(`  ruff check — ${issues.length} problème(s) :`, ...issues.slice(0, MAX_SHOWN).map((l) => `    ${l}`));
    if (issues.length > MAX_SHOWN) lines.push(`    … et ${issues.length - MAX_SHOWN} autres (make quality)`);
  }
  if (needsFormat) lines.push(`  ruff format — à reformater : scripts/fix_style.sh ${template} (jamais à la main)`);
  lines.push('  Corriger la cause ; pas de # noqa sans raison en ligne (CLAUDE.md § Qualité).');
  return { text: lines.join('\n') };
}

/** Décide d'après l'entrée du hook ; renvoie la sortie JSON à écrire, ou null. */
function evaluate(input, run = runRuff, env = process.env) {
  const target = input && input.tool_input && input.tool_input.file_path;
  const rel = target ? relativeToRoot(target) : null;
  const template = templateOf(rel);
  if (!template) return null;
  const report = buildReport(rel, template, run);
  let text = report && report.text;
  if (report && report.missing) {
    if (readState(STATE_PREFIX, input.session_id, env).warned) return null;
    writeState(STATE_PREFIX, input.session_id, { warned: true }, env);
    text = missingRuffNotice(template);
  }
  if (!text) return null;
  return { hookSpecificOutput: { hookEventName: 'PostToolUse', additionalContext: text } };
}

function main() {
  try {
    const out = evaluate(JSON.parse(fs.readFileSync(0, 'utf8') || '{}'));
    if (out) process.stdout.write(JSON.stringify(out));
  } catch (err) {
    process.stderr.write(`[py-lint-guard] ignoré : ${err.message}\n`);
  }
}

if (require.main === module) main();

module.exports = { relativeToRoot, templateOf, findRuff, missingRuffNotice, diagnostics, buildReport, evaluate };
