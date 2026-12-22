/**
 * Tests de py-lint-guard.js — lancer : node .claude/hooks/py-lint-guard.test.js
 *
 * La logique est testée avec un ruff simulé (runner injecté). Un dernier cas lance
 * le vrai ruff s'il est disponible (venv d'un template ou PATH), sinon il est sauté.
 */

'use strict';

const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const HOOK = path.join(__dirname, 'py-lint-guard.js');
const hook = require(HOOK);
const ROOT = path.resolve(__dirname, '..', '..');

/** Ruff simulé : `check` et `format` renvoient ce qu'on lui donne, et on note les appels. */
function fakeRuff({ check = { ok: true, output: 'All checks passed!' }, format = { ok: true, output: '' } } = {}) {
  const calls = [];
  const run = (ruff, args) => { calls.push(args); return args[0] === 'check' ? check : format; };
  return { run, calls };
}

const input = (p) => ({ tool_input: { file_path: p } });
const cases = [];
const test = (name, fn) => cases.push([name, fn]);

test('seuls les .py sous services/<t>/ sont visés, hors .venv', () => {
  assert.strictEqual(hook.templateOf('services/microservice/src/app/main.py'), 'microservice');
  assert.strictEqual(hook.templateOf('services/microservice/src/app/main.js'), null);
  assert.strictEqual(hook.templateOf('scripts/check_file_length.py'), null);
  assert.strictEqual(hook.templateOf('services/microservice/.venv/Lib/site-packages/x.py'), null);
  assert.strictEqual(hook.templateOf('services/x.py'), null);
  assert.strictEqual(hook.templateOf(null), null);
});

test('chemin absolu Windows ramené en relatif avec des /', () => {
  const abs = path.join(ROOT, 'services', 'review-app', 'src', 'a.py');
  assert.strictEqual(hook.relativeToRoot(abs), 'services/review-app/src/a.py');
  assert.strictEqual(hook.relativeToRoot(path.join(os.tmpdir(), 'a.py')), null);
});

test('ruff : venv du template, sinon venv d\'un autre template, sinon PATH', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'py-lint-'));
  const fakeVenvRuff = (t) => {
    const bin = path.join(root, 'services', t, '.venv', 'bin');
    fs.mkdirSync(bin, { recursive: true });
    fs.writeFileSync(path.join(bin, 'ruff'), '');
    return path.join(bin, 'ruff');
  };
  fs.mkdirSync(path.join(root, 'services', 'svc'), { recursive: true });
  assert.strictEqual(hook.findRuff('svc', root), 'ruff');
  const other = fakeVenvRuff('autre');
  assert.strictEqual(hook.findRuff('svc', root), other, 'repli sur le venv d\'un autre template');
  const own = fakeVenvRuff('svc');
  assert.strictEqual(hook.findRuff('svc', root), own, 'son propre venv d\'abord');
});

test('fichier propre : aucune sortie', () => {
  assert.strictEqual(hook.evaluate(input('services/microservice/src/a.py'), fakeRuff().run), null);
});

test('fichier hors périmètre : ruff jamais lancé', () => {
  const f = fakeRuff();
  assert.strictEqual(hook.evaluate(input('README.md'), f.run), null);
  assert.strictEqual(f.calls.length, 0);
});

test('problèmes ruff check renvoyés à Claude, résumé retiré', () => {
  const f = fakeRuff({ check: { ok: false, output: 'services/m/src/a.py:3:1: F401 `os` imported but unused\nFound 1 error.\n[*] 1 fixable with the `--fix` option.' } });
  const out = hook.evaluate(input('services/m/src/a.py'), f.run);
  const ctx = out.hookSpecificOutput.additionalContext;
  assert.strictEqual(out.hookSpecificOutput.hookEventName, 'PostToolUse');
  assert.match(ctx, /1 problème\(s\)/);
  assert.match(ctx, /F401/);
  assert.doesNotMatch(ctx, /Found 1 error/);
  assert.deepStrictEqual(f.calls[0], ['check', '--output-format', 'concise', '--no-fix', 'services/m/src/a.py']);
});

test('formatage : renvoie vers scripts/fix_style.sh <template>', () => {
  const f = fakeRuff({ format: { ok: false, output: 'Would reformat: services/m/src/a.py' } });
  const ctx = hook.evaluate(input('services/m/src/a.py'), f.run).hookSpecificOutput.additionalContext;
  assert.match(ctx, /scripts\/fix_style\.sh m/);
  assert.doesNotMatch(ctx, /ruff check/);
});

test('plus de 15 problèmes : tronqué avec le reste compté', () => {
  const many = Array.from({ length: 20 }, (_, i) => `a.py:${i + 1}:1: E501 line too long`).join('\n');
  const ctx = hook.evaluate(input('services/m/src/a.py'), fakeRuff({ check: { ok: false, output: many } }).run).hookSpecificOutput.additionalContext;
  assert.match(ctx, /20 problème\(s\)/);
  assert.match(ctx, /… et 5 autres/);
});

test('ruff introuvable : prévenu une fois par session, pas de silence', () => {
  const env = { CLAUDE_HOOK_STATE_DIR: fs.mkdtempSync(path.join(os.tmpdir(), 'py-lint-state-')) };
  const edit = { ...input('services/m/src/a.py'), session_id: 'sess1' };
  const first = hook.evaluate(edit, () => null, env);
  assert.match(first.hookSpecificOutput.additionalContext, /ruff introuvable/);
  assert.match(first.hookSpecificOutput.additionalContext, /services\/m\/dev-requirements\.txt/);
  assert.strictEqual(hook.evaluate(edit, () => null, env), null, 'pas de répétition dans la session');
  assert.ok(hook.evaluate({ ...edit, session_id: 'sess2' }, () => null, env), 'nouvelle session : de nouveau prévenu');
});

test('processus : stdin invalide → exit 0, rien sur stdout', () => {
  const r = spawnSync(process.execPath, [HOOK], { input: 'pas du json', encoding: 'utf8' });
  assert.strictEqual(r.status, 0);
  assert.strictEqual(r.stdout, '');
});

test('vrai ruff (si disponible) sur un fichier fautif temporaire', () => {
  // microservice : sans venv sur ce poste, prouve aussi le repli sur le venv d'un autre template
  const template = 'microservice';
  const ruffAvailable = hook.findRuff(template) !== 'ruff'
    || !spawnSync('ruff', ['--version']).error;
  if (!ruffAvailable) { console.log('      (sauté : aucun ruff, ni venv de template ni PATH)'); return; }
  const file = path.join(ROOT, 'services', template, 'src', `_py_lint_guard_probe_${process.pid}.py`);
  fs.writeFileSync(file, 'import os\nx=1\n');
  try {
    const out = hook.evaluate(input(file));
    assert.ok(out, 'ruff doit signaler le fichier fautif');
    assert.match(out.hookSpecificOutput.additionalContext, /F401/);
    assert.match(out.hookSpecificOutput.additionalContext, /fix_style\.sh/);
  } finally {
    fs.unlinkSync(file);
  }
});

let failed = 0;
for (const [name, fn] of cases) {
  try { fn(); console.log(`ok    ${name}`); } catch (err) { failed++; console.log(`FAIL  ${name}\n      ${err.message}`); }
}
console.log(`\n${cases.length - failed}/${cases.length} passés`);
process.exit(failed ? 1 : 0);
