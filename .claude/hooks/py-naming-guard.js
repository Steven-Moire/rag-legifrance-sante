/**
 * PreToolUse hook — Python file naming guard.
 *
 * Warns when a new .py file is created with a name that doesn't
 * match the project's type-based suffix convention.
 * Non-blocking: exits 0 with a message to stderr.
 *
 * Convention (from coding-style.md):
 *   *_router.py    → FastAPI endpoints only (≤300 lines)
 *   *_service.py   → Business logic (≤200 lines)
 *   *_utils.py     → Utilities (≤200 lines)
 *   *_helpers.py   → Helpers (≤200 lines)
 *   *_constants.py → Constants (unlimited)
 *   *_config.py    → Config (unlimited)
 *   test_*.py      → Tests (≤500 lines)
 *   main.py        → Entry point (≤50 lines)
 *   conftest.py    → Pytest fixtures (ok)
 *   __init__.py    → Package init (ok)
 */

'use strict';

const KNOWN_SUFFIXES = [
  '_router.py', '_service.py', '_utils.py', '_helpers.py',
  '_constants.py', '_config.py',
];
const KNOWN_PREFIXES = ['test_'];
const KNOWN_EXACT = ['main.py', 'conftest.py', '__init__.py'];

const SERVICE_DIRS = [
  'backend/', 'frontend/', 'data-service/', 'embedding-service/',
  'llm-service/', 'dashboard/', 'ecc-browser/',
];

function isServicePythonFile(filePath) {
  if (!filePath.endsWith('.py')) return false;
  return SERVICE_DIRS.some(d => filePath.includes(d + 'src/') || filePath.includes(d + 'tests/'));
}

function isKnownName(basename) {
  if (KNOWN_EXACT.includes(basename)) return true;
  if (KNOWN_PREFIXES.some(p => basename.startsWith(p))) return true;
  if (KNOWN_SUFFIXES.some(s => basename.endsWith(s))) return true;
  return false;
}

let raw = '';
process.stdin.on('data', chunk => { raw += chunk; });
process.stdin.on('end', () => {
  try {
    const input = JSON.parse(raw);
    const filePath = (input.tool_input || {}).file_path || '';
    const basename = filePath.split('/').pop();

    if (isServicePythonFile(filePath) && !isKnownName(basename)) {
      process.stderr.write(
        `[py-naming-guard] ⚠️  Nom de fichier non conforme : "${basename}"\n` +
        `  Convention attendue (coding-style.md) :\n` +
        `    *_router.py   → endpoints FastAPI uniquement (≤300 lignes)\n` +
        `    *_service.py  → logique métier (≤200 lignes)\n` +
        `    *_utils.py    → fonctions utilitaires (≤200 lignes)\n` +
        `    *_constants.py / *_config.py → constantes (illimité)\n` +
        `    test_*.py     → tests (≤500 lignes)\n` +
        `    main.py / conftest.py / __init__.py → ok\n` +
        `  Si le nom est intentionnel, ignorer cet avertissement.\n`
      );
    }
  } catch (_) {
    // parse error → ne pas bloquer
  }
  // Toujours laisser passer (non-bloquant)
  process.stdout.write(raw);
  process.exit(0);
});
