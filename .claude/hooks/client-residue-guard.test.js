/**
 * Tests de client-residue-guard.js — lancer : node .claude/hooks/client-residue-guard.test.js
 *
 * Chaque cas crée un dépôt git jetable (copie du hook sous .claude/hooks/) et un
 * HOME jetable, indexe des fichiers, puis simule l'appel PreToolUse d'un
 * `git commit` (ou de la commande fournie par le cas).
 *
 * Options d'un cas :
 *   files     : { chemin: contenu } indexés (ou commités, si `remote`)
 *   committed : { chemin: contenu } commités avant le cas (état de base)
 *   unstaged  : { chemin: contenu } modifiés sans être indexés (`git commit -a`)
 *   remote    : dépôt distant nu + upstream ; `files` part dans un commit à pousser
 *   command   : commande simulée (défaut `git commit -m test`)
 */

'use strict';

const assert = require('assert');
const { execFileSync, spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const HOOK_SRC = path.join(__dirname, 'client-residue-guard.js');
const GIT_ENV = {
  ...process.env,
  GIT_AUTHOR_NAME: 'test', GIT_AUTHOR_EMAIL: 'test@example.com',
  GIT_COMMITTER_NAME: 'test', GIT_COMMITTER_EMAIL: 'test@example.com',
};

function git(cwd, args) {
  execFileSync('git', ['-c', 'commit.gpgsign=false', ...args], { cwd, env: GIT_ENV, stdio: 'ignore' });
}

function writeFiles(repo, files) {
  for (const [rel, content] of Object.entries(files || {})) {
    fs.mkdirSync(path.dirname(path.join(repo, rel)), { recursive: true });
    fs.writeFileSync(path.join(repo, rel), content);
  }
}

function addFiles(repo, files) {
  const paths = Object.keys(files || {});
  if (paths.length) git(repo, ['add', '-f', '--', ...paths]);
}

function commitAll(repo, files, message) {
  writeFiles(repo, files);
  addFiles(repo, files);
  git(repo, ['commit', '-q', '-m', message]);
}

function setup({ userTerms, projectTerms, files, committed, unstaged, remote }) {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'residue-guard-'));
  const repo = path.join(base, 'repo');
  const home = path.join(base, 'home');
  fs.mkdirSync(path.join(repo, '.claude', 'hooks'), { recursive: true });
  fs.mkdirSync(path.join(home, '.claude'), { recursive: true });
  fs.copyFileSync(HOOK_SRC, path.join(repo, '.claude', 'hooks', 'client-residue-guard.js'));
  if (userTerms) {
    fs.writeFileSync(path.join(home, '.claude', 'known-sensitive-terms.json'), JSON.stringify({ terms: userTerms }));
  }
  if (projectTerms) {
    fs.writeFileSync(path.join(repo, '.claude', 'known-sensitive-terms.json'), JSON.stringify({ terms: projectTerms }));
  }
  git(repo, ['init', '-q']);
  if (committed || remote) commitAll(repo, committed || { 'README.md': 'base\n' }, 'base');
  if (remote) {
    const bare = path.join(base, 'remote.git');
    git(base, ['init', '-q', '--bare', bare]);
    git(repo, ['remote', 'add', 'origin', bare]);
    git(repo, ['push', '-q', '-u', 'origin', 'HEAD']);
    commitAll(repo, files, 'à pousser');
  } else {
    writeFiles(repo, files);
    addFiles(repo, files);
  }
  writeFiles(repo, unstaged);
  return { base, repo, home };
}

function runHook({ repo, home }, command = 'git commit -m test') {
  return spawnSync('node', [path.join(repo, '.claude', 'hooks', 'client-residue-guard.js')], {
    cwd: repo,
    input: JSON.stringify({ tool_input: { command } }),
    env: { ...process.env, HOME: home, USERPROFILE: home },
    encoding: 'utf8',
  });
}

const U = ['AcmeCorp']; // liste globale (anciens clients)
const P = ['ProjetX']; // liste du projet en cours

const cases = [
  // Fusion des deux listes, hors zone contexte
  ['bloque un terme de la liste utilisateur (~/.claude)', { userTerms: U, projectTerms: [], files: { 'file.txt': 'client AcmeCorp\n' } }, 2],
  ['bloque un terme de la liste du projet', { userTerms: null, projectTerms: P, files: { 'file.txt': 'nom ProjetX\n' } }, 2],
  ['fusionne les deux listes', { userTerms: U, projectTerms: P, files: { 'file.txt': 'nom ProjetX\n' } }, 2],
  ['laisse passer un diff propre', { userTerms: U, projectTerms: P, files: { 'file.txt': 'rien de sensible\n' } }, 0],
  ['laisse passer sans aucune liste (fail open)', { userTerms: null, projectTerms: null, files: { 'file.txt': 'AcmeCorp\n' } }, 0],
  ['une liste illisible ne désactive pas l\'autre', { userTerms: U, projectTerms: null, files: { 'file.txt': 'AcmeCorp\n' }, brokenProject: true }, 2],
  // Zone contexte (.claude/ + **/CLAUDE.md) : liste globale moins liste projet
  ['bloque un terme global dans CLAUDE.md', { userTerms: U, projectTerms: null, files: { 'CLAUDE.md': 'client AcmeCorp\n' } }, 2],
  ['bloque un terme global ailleurs dans .claude/', { userTerms: U, projectTerms: null, files: { '.claude/notes.md': 'client AcmeCorp\n' } }, 2],
  ['bloque un terme global dans un CLAUDE.md imbriqué', { userTerms: U, projectTerms: null, files: { 'templates/x/CLAUDE.md': 'client AcmeCorp\n' } }, 2],
  ['autorise un terme projet dans CLAUDE.md', { userTerms: U, projectTerms: P, files: { 'CLAUDE.md': 'projet ProjetX\n' } }, 0],
  ['autorise un terme projet dans .claude/rules/', { userTerms: U, projectTerms: P, files: { '.claude/rules/x.md': 'projet ProjetX\n' } }, 0],
  ['autorise un terme projet dans un CLAUDE.md imbriqué', { userTerms: U, projectTerms: P, files: { 'templates/x/CLAUDE.md': 'projet ProjetX\n' } }, 0],
  ['bloque un terme projet dans le code', { userTerms: U, projectTerms: P, files: { 'src/app.py': 'NAME = "ProjetX"\n' } }, 2],
  ['client de retour (2 listes) : autorisé dans CLAUDE.md', { userTerms: U, projectTerms: U, files: { 'CLAUDE.md': 'client AcmeCorp\n' } }, 0],
  ['client de retour (2 listes) : bloqué dans le code', { userTerms: U, projectTerms: U, files: { 'src/app.py': 'AcmeCorp\n' } }, 2],
  ['exempte la liste de termes elle-même', { userTerms: U, projectTerms: null, files: { '.claude/known-sensitive-terms.json': '{"terms":["AcmeCorp"]}\n' } }, 0],
  // Push : mêmes règles sur ce qui n'est pas encore sur l'upstream
  ['push : bloque un terme global dans CLAUDE.md', { userTerms: U, projectTerms: P, files: { 'CLAUDE.md': 'client AcmeCorp\n' }, remote: true, command: 'git push' }, 2],
  ['push : autorise un terme projet dans CLAUDE.md', { userTerms: U, projectTerms: P, files: { 'CLAUDE.md': 'projet ProjetX\n' }, remote: true, command: 'git push' }, 0],
  // Détection de la commande
  ['bloque un commit chaîné façon PowerShell', { userTerms: U, projectTerms: null, files: { 'file.txt': 'AcmeCorp\n' }, command: 'git add .; git commit -m x' }, 2],
  ['bloque un commit dans un bloc PowerShell', { userTerms: U, projectTerms: null, files: { 'file.txt': 'AcmeCorp\n' }, command: 'git add .; if ($?) { git commit -m x }' }, 2],
  ['bloque git -C <dir> commit', { userTerms: U, projectTerms: null, files: { 'file.txt': 'AcmeCorp\n' }, command: 'git -C . commit -m x' }, 2],
  ['bloque git commit -am sur une modif non indexée', { userTerms: U, projectTerms: null, committed: { 'file.txt': 'propre\n' }, unstaged: { 'file.txt': 'AcmeCorp\n' }, command: 'git commit -am x' }, 2],
  ['ignore une modif non indexée sans -a', { userTerms: U, projectTerms: null, committed: { 'file.txt': 'propre\n' }, unstaged: { 'file.txt': 'AcmeCorp\n' } }, 0],
  // Message : jamais le terme en clair (la sortie du hook atterrit dans la conversation)
  ['message : index + liste + fichier, sans le terme', { userTerms: ['Autre', 'AcmeCorp'], projectTerms: [], files: { 'src/app.py': 'AcmeCorp\n' },
    stderrHas: ['#1', 'liste globale', 'src/app.py'] }, 2],
  ['message : index dans la liste projet', { userTerms: U, projectTerms: P, files: { 'src/app.py': 'ProjetX\n' },
    stderrHas: ['#0', 'liste projet'] }, 2],
  ['message : terme masqué aussi dans le nom de fichier', { userTerms: U, projectTerms: null, files: { 'docs/AcmeCorp.md': 'rien\n' },
    stderrHas: ['docs/<masqué>.md'] }, 2],
];

const ALL_TERMS = /AcmeCorp|ProjetX/i;

let failed = 0;
for (const [name, opts, expected] of cases) {
  const env = setup(opts);
  if (opts.brokenProject) fs.writeFileSync(path.join(env.repo, '.claude', 'known-sensitive-terms.json'), '{pas du json');
  try {
    const res = runHook(env, opts.command);
    assert.strictEqual(res.status, expected);
    assert.ok(!ALL_TERMS.test(res.stderr), `terme en clair dans stderr : ${res.stderr}`);
    for (const part of opts.stderrHas || []) assert.ok(res.stderr.includes(part), `"${part}" absent de stderr : ${res.stderr}`);
    console.log(`ok   - ${name}`);
  } catch (e) {
    failed++;
    console.log(`FAIL - ${name} : ${e.message}`);
  } finally {
    fs.rmSync(env.base, { recursive: true, force: true });
  }
}
process.exit(failed ? 1 : 0);
