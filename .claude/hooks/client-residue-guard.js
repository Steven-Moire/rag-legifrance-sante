/**
 * PreToolUse hook — client residue guard.
 *
 * Blocking. Fires on `git commit` / `git push` Bash or PowerShell calls, diffs
 * what's about to be committed/pushed against two confidential-terms lists:
 *   - ~/.claude/known-sensitive-terms.json : every past client, machine-local,
 *     never in a repo (a list committed in atlas would ship to every clone);
 *   - .claude/known-sensitive-terms.json   : the current project's own terms
 *     (empty in atlas itself).
 * Blocks (exit 2) on a match. Which terms apply depends on the zone:
 *   - code, docs, everything else      → global ∪ project
 *   - context (.claude/, **\/CLAUDE.md) → global − project : the current
 *     project may name itself there, a past client may not;
 *   - .claude/known-sensitive-terms.json → not scanned (it is the list).
 *
 * Incidents this closes: a client dataset name was committed and pushed to
 * origin/main in scripts/log_dataset_mlflow.py despite a dedicated
 * sanitization pass; later, a CLAUDE.md naming past clients was committed
 * because .claude/ and CLAUDE.md were excluded wholesale (2026-10-17) — see
 * .claude/rules/common/security.md.
 *
 * Fails open on any error (git unavailable, no upstream, parse error,
 * missing terms file) — never blocks unrelated work for infra reasons.
 */

'use strict';

const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const GLOBAL_TERMS_FILE = path.join(os.homedir(), '.claude', 'known-sensitive-terms.json');
const PROJECT_TERMS_FILE = path.join(__dirname, '..', 'known-sensitive-terms.json');

// Séparateurs bash/PowerShell entre deux commandes (`;`, `&&`, `||`, `|`, blocs).
const SEPARATOR_RE = /[;&|{}()]/;
const TOKEN_RE = /"[^"]*"|'[^']*'|\S+/g;
const SHORT_FLAGS_RE = /^-[a-zA-Z]+$/;

const TERMS_LIST_PATH = '.claude/known-sensitive-terms.json';
const CONTEXT_PATHSPECS = [':(glob).claude/**', ':(glob)**/CLAUDE.md', `:(exclude)${TERMS_LIST_PATH}`];
const CODE_PATHSPECS = ['.', ':(exclude).claude', ':(exclude,glob)**/CLAUDE.md'];

function readTermsFile(file) {
  try {
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    return Array.isArray(parsed.terms) ? parsed.terms.filter(Boolean) : [];
  } catch {
    return []; // absent ou illisible : l'autre liste continue de protéger
  }
}

// Un terme n'est jamais affiché : la sortie du hook atterrit dans la
// conversation. On le désigne par sa liste et son index dans celle-ci.
function toEntries(terms, list) {
  return terms.map((term, i) => {
    const escaped = term.replace(/[.*+?^${}()|[\]\\]/g, String.raw`\$&`);
    return { label: `${list} #${i}`, re: new RegExp(String.raw`\b${escaped}\b`, 'gi'), lower: term.toLowerCase() };
  });
}

function loadTerms() {
  const globalEntries = toEntries(readTermsFile(GLOBAL_TERMS_FILE), 'liste globale');
  const projectEntries = toEntries(readTermsFile(PROJECT_TERMS_FILE), 'liste projet');
  const globalLower = new Set(globalEntries.map(e => e.lower));
  const projectLower = new Set(projectEntries.map(e => e.lower));
  return {
    code: [...globalEntries, ...projectEntries.filter(e => !globalLower.has(e.lower))],
    context: globalEntries.filter(e => !projectLower.has(e.lower)),
  };
}

// `-a`, `-am`, `--all` : commit -a embarque aussi les modifs non indexées.
function isCommitAllFlag(token) {
  return token === '--all' || (SHORT_FLAGS_RE.test(token) && token.includes('a'));
}

// Segment `git [-C <dir>] commit|push <args>` → { action, dir, isCommitAll }, ou null.
function parseSegment(segment) {
  const tokens = segment.match(TOKEN_RE) || [];
  if (tokens[0] !== 'git') return null;
  let i = 1;
  let dir = '.';
  if (tokens[i] === '-C' && tokens[i + 1]) {
    dir = tokens[i + 1].replace(/^["']|["']$/g, '');
    i += 2;
  }
  const action = tokens[i];
  if (action !== 'commit' && action !== 'push') return null;
  const isCommitAll = action === 'commit' && tokens.slice(i + 1).some(isCommitAllFlag);
  return { action, dir, isCommitAll };
}

function parseGitCommand(command) {
  for (const segment of command.split(SEPARATOR_RE)) {
    const cmd = parseSegment(segment);
    if (cmd) return cmd;
  }
  return null;
}

// git appelé SANS shell (liste d'arguments) : avec execSync, les guillemets
// simples des pathspecs n'étaient pas compris par cmd.exe sous Windows, git
// échouait, la sortie vide passait pour "aucun diff" → hook muet (2026-10-14).
function safeGit(args, cwd) {
  try {
    // S4036 : git résolu via le PATH, comme tout outil lancé par le harnais — faux positif assumé
    return execFileSync('git', args, { cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }); // NOSONAR
  } catch {
    return ''; // erreur d'infra → fail open, cf. en-tête
  }
}

// Arguments `git diff` (sans pathspecs) couvrant ce qui va partir, ou null.
function getDiffBase(cmd) {
  if (cmd.action === 'commit') {
    const hasHead = safeGit(['rev-parse', '--verify', '-q', 'HEAD'], cmd.dir).trim() !== '';
    return cmd.isCommitAll && hasHead ? ['diff', '-U0', 'HEAD'] : ['diff', '--cached', '-U0'];
  }
  // push: only what's not already on the upstream, if one is configured
  const upstream = safeGit(['rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}'], cmd.dir).trim();
  return upstream ? ['diff', '-U0', `${upstream}..HEAD`] : null;
}

function matches(entry, text) {
  entry.re.lastIndex = 0; // regex /g réutilisée : repartir du début
  return entry.re.test(text);
}

// Premier { entry, file } trouvé, fichier par fichier, ou null.
function findMatch(diff, entries) {
  for (const chunk of diff.split(/^diff --git /m).filter(Boolean)) {
    const file = / b\/(.+)$/m.exec(chunk.split('\n')[0])?.[1] || '?';
    const entry = entries.find(e => matches(e, chunk));
    if (entry) return { entry, file: file.replace(entry.re, '<masqué>') };
  }
  return null;
}

function findLeak(cmd) {
  const base = getDiffBase(cmd);
  if (!base) return null;
  const terms = loadTerms();
  const zones = [
    ['code', CODE_PATHSPECS, terms.code],
    ['contexte (.claude/, CLAUDE.md)', CONTEXT_PATHSPECS, terms.context],
  ];
  for (const [zone, pathspecs, zoneTerms] of zones) {
    const hit = findMatch(safeGit([...base, '--', ...pathspecs], cmd.dir), zoneTerms);
    if (hit) return { ...hit, zone };
  }
  return null;
}

let raw = '';
process.stdin.on('data', chunk => { raw += chunk; });
process.stdin.on('end', () => {
  try {
    const input = JSON.parse(raw);
    const cmd = parseGitCommand(input.tool_input?.command || '');
    const leak = cmd && findLeak(cmd);
    if (leak) {
      process.stderr.write(
        `[client-residue-guard] BLOQUÉ : terme confidentiel (${leak.entry.label}) détecté dans ${leak.file} (zone ${leak.zone}).\n` +
        `  Terme volontairement non affiché : retrouve-le par son index dans la liste.\n` +
        `  Listes : ~/.claude/known-sensitive-terms.json + .claude/known-sensitive-terms.json\n` +
        `  Corrige le contenu (variable d'env, valeur générique) avant de committer/pousser.\n` +
        `  Un terme du projet en cours est permis dans .claude/ et CLAUDE.md s'il est dans la liste projet.\n`
      );
      process.exit(2);
    }
  } catch {
    // erreur d'infra (git absent, JSON invalide, pas de upstream...) → ne jamais bloquer
  }
  process.stdout.write(raw);
  process.exit(0);
});
