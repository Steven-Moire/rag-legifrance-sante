/**
 * Tests de context-budget.js — lancer : node .claude/hooks/context-budget.test.js
 *
 * Chaque cas écrit un transcript jetable (une ligne JSON par entrée, comme Claude
 * Code) et un dossier d'état jetable, puis appelle le hook — en direct (evaluate)
 * ou en processus (stdin → stdout, comme le harness).
 */

'use strict';

const assert = require('assert');
const { spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const HOOK = path.join(__dirname, 'context-budget.js');
const hook = require(HOOK);
const hookState = require('./hook-state');

/** Entrée « réponse de l'assistant » dont le contexte vaut `tokens`. */
function reply(tokens, extra = {}) {
  return {
    type: 'assistant',
    ...extra,
    message: {
      model: extra.model || 'claude-test',
      usage: { input_tokens: 10, cache_read_input_tokens: tokens - 10 - 100, cache_creation_input_tokens: 100, output_tokens: 50 },
    },
  };
}

function sandbox() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ctx-budget-'));
  const transcript = path.join(dir, 'session.jsonl');
  const env = { CLAUDE_HOOK_STATE_DIR: dir, CLAUDE_PROJECT_DIR: dir };
  const write = (entries) => fs.writeFileSync(transcript, entries.map((e) => JSON.stringify(e)).join('\n') + '\n');
  const run = (extraEnv = {}) => hook.evaluate({ transcript_path: transcript, session_id: 's1' }, { ...env, ...extraEnv });
  return { dir, transcript, env, write, run };
}

const cases = [];
const test = (name, fn) => cases.push([name, fn]);

test('compte input + cache_read + cache_creation, pas output', () => {
  assert.strictEqual(hook.contextTokens(reply(5000)), 5000);
});

test('ignore sous-agents, messages synthétiques et entrées utilisateur', () => {
  assert.strictEqual(hook.contextTokens(reply(5000, { isSidechain: true })), 0);
  assert.strictEqual(hook.contextTokens(reply(5000, { model: '<synthetic>' })), 0);
  assert.strictEqual(hook.contextTokens({ type: 'user', message: { content: 'x' } }), 0);
});

test('unité = RATIO × base, jamais sous MIN', () => {
  assert.strictEqual(hook.budgetUnit(50000, {}), 150000);
  assert.strictEqual(hook.budgetUnit(10000, {}), 100000);
  assert.strictEqual(hook.budgetUnit(50000, { CLAUDE_CTX_BUDGET_RATIO: '4' }), 200000);
  assert.strictEqual(hook.budgetUnit(10000, { CLAUDE_CTX_BUDGET_MIN: '20000' }), 30000);
  assert.strictEqual(hook.budgetUnit(50000, { CLAUDE_CTX_BUDGET_RATIO: 'abc' }), 150000);
});

test('sous le 1er palier : rien', () => {
  const s = sandbox();
  s.write([{ type: 'user' }, reply(50000), reply(140000)]);
  assert.strictEqual(s.run(), null);
});

test('base 50 k : alerte à 150 k, une seule fois par palier, puis à 300 k', () => {
  const s = sandbox();
  s.write([reply(50000), reply(160000)]);
  const out = s.run();
  assert.ok(out, 'alerte attendue');
  assert.match(out.hookSpecificOutput.additionalContext, /palier 1/);
  assert.match(out.hookSpecificOutput.additionalContext, /×3\.2 le contexte de départ, ~50 k/);
  assert.strictEqual(out.hookSpecificOutput.hookEventName, 'UserPromptSubmit');
  s.write([reply(50000), reply(170000)]);
  assert.strictEqual(s.run(), null, 'même palier : pas de seconde alerte');
  s.write([reply(50000), reply(310000)]);
  assert.match(s.run().hookSpecificOutput.additionalContext, /palier 2/);
});

test('petite base : le plancher MIN évite une alerte trop tôt', () => {
  const s = sandbox();
  s.write([reply(15000), reply(60000)]);
  assert.strictEqual(s.run(), null, '60 k < plancher 100 k');
  s.write([reply(15000), reply(105000)]);
  assert.ok(s.run());
});

test('après /compact le palier redescend : nouvelle alerte au prochain franchissement', () => {
  const s = sandbox();
  s.write([reply(50000), reply(320000)]);
  assert.ok(s.run());                               // palier 2
  s.write([reply(50000), reply(320000), reply(60000)]);
  assert.strictEqual(s.run(), null);                // compacté → palier 0
  s.write([reply(50000), reply(320000), reply(60000), reply(155000)]);
  assert.match(s.run().hookSpecificOutput.additionalContext, /palier 1/);
});

test('dernière entrée synthétique ou de sous-agent : on prend la réponse précédente', () => {
  const s = sandbox();
  s.write([reply(50000), reply(160000), reply(0, { model: '<synthetic>' }), reply(999999, { isSidechain: true })]);
  assert.match(s.run().hookSpecificOutput.additionalContext, /~160 k tokens/);
});

test('la base est mémorisée : elle ne dépend plus du haut du transcript', () => {
  const s = sandbox();
  s.write([reply(50000), reply(100000)]);
  assert.strictEqual(s.run(), null);
  const state = JSON.parse(fs.readFileSync(hookState.stateFile(hook.STATE_PREFIX, 's1', s.env), 'utf8'));
  assert.strictEqual(state.baseline, 50000);
});

test('gros transcript : lit la fin même derrière une très longue ligne', () => {
  const s = sandbox();
  const huge = { type: 'user', message: { content: 'x'.repeat(600 * 1024) } };
  s.write([reply(50000), huge, reply(160000), huge]);
  assert.match(s.run().hookSpecificOutput.additionalContext, /~160 k tokens/);
});

test('mentionne docs/INDEX.md seulement s\'il existe', () => {
  const s = sandbox();
  s.write([reply(50000), reply(160000)]);
  assert.doesNotMatch(s.run().hookSpecificOutput.additionalContext, /INDEX\.md/);
  const t = sandbox();
  fs.mkdirSync(path.join(t.dir, 'docs'));
  fs.writeFileSync(path.join(t.dir, 'docs', 'INDEX.md'), '# index');
  t.write([reply(50000), reply(160000)]);
  assert.match(t.run().hookSpecificOutput.additionalContext, /docs\/INDEX\.md/);
});

test("id de session assaini dans le nom du fichier d'état", () => {
  const f = hookState.stateFile('claude-ctx-budget', '../../x y', { CLAUDE_HOOK_STATE_DIR: os.tmpdir() });
  assert.strictEqual(path.basename(f), 'claude-ctx-budget-______x_y.json');
});

test('fenêtre glissante : les vieux états de ce hook seuls sont supprimés', () => {
  const s = sandbox();
  const old = path.join(s.dir, 'claude-ctx-budget-vieux.json');
  const recent = path.join(s.dir, 'claude-ctx-budget-recent.json');
  const other = path.join(s.dir, 'autre-hook-vieux.json');
  for (const f of [old, recent, other]) fs.writeFileSync(f, '{}');
  const past = (Date.now() - 31 * 24 * 3600 * 1000) / 1000;
  fs.utimesSync(old, past, past);
  fs.utimesSync(other, past, past);
  s.write([reply(50000), reply(60000)]);
  s.run();                                           // 1re écriture de la session s1 → nettoyage
  assert.ok(!fs.existsSync(old), 'état de plus de 30 jours supprimé');
  assert.ok(fs.existsSync(recent), 'état récent gardé');
  assert.ok(fs.existsSync(other), "état d'un autre hook jamais touché");
  assert.strictEqual(hookState.pruneOld('claude-ctx-budget', { CLAUDE_HOOK_STATE_DIR: s.dir, CLAUDE_HOOK_STATE_TTL_DAYS: '0.0000001' }, Date.now() + 1000), 2);
});

test('processus : stdin invalide ou transcript absent → exit 0, rien sur stdout', () => {
  for (const stdin of ['pas du json', JSON.stringify({ transcript_path: '/nexiste/pas' }), '']) {
    const r = spawnSync(process.execPath, [HOOK], { input: stdin, encoding: 'utf8' });
    assert.strictEqual(r.status, 0);
    assert.strictEqual(r.stdout, '');
  }
});

test('processus : alerte écrite en JSON sur stdout', () => {
  const s = sandbox();
  s.write([reply(50000), reply(160000)]);
  const r = spawnSync(process.execPath, [HOOK], {
    input: JSON.stringify({ transcript_path: s.transcript, session_id: 'p1' }),
    encoding: 'utf8',
    env: { ...process.env, ...s.env },
  });
  assert.strictEqual(r.status, 0);
  assert.match(JSON.parse(r.stdout).systemMessage, /palier 1/);
});

let failed = 0;
for (const [name, fn] of cases) {
  try { fn(); console.log(`ok    ${name}`); } catch (err) { failed++; console.log(`FAIL  ${name}\n      ${err.message}`); }
}
console.log(`\n${cases.length - failed}/${cases.length} passés`);
process.exit(failed ? 1 : 0);
