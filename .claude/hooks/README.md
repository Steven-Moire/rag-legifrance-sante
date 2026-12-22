# Hooks

Hooks are event-driven automations that fire before or after Claude Code tool executions. They enforce code quality, catch mistakes early, and automate repetitive checks.

## How Hooks Work

```
User request → Claude picks a tool → PreToolUse hook runs → Tool executes → PostToolUse hook runs
```

- **PreToolUse** hooks run before the tool executes. They can **block** (exit code 2) or **warn** (stderr without blocking).
- **PostToolUse** hooks run after the tool completes. They can analyze output but cannot block.
- **Stop** hooks run after each Claude response.
- **SessionStart/SessionEnd** hooks run at session lifecycle boundaries.
- **PreCompact** hooks run before context compaction, useful for saving state.

## Hooks projet atlas (actifs via `.claude/settings.json`)

Ces hooks sont ceux qui tournent réellement dans atlas et dans tout projet cloné
depuis atlas. Ce sont les seuls hooks du dépôt (voir plus bas). Chaque
hook a son test, lancé à la main : `node .claude/hooks/<hook>.test.js`.

| Hook | Événement | Rôle | Bloque ? |
|---|---|---|---|
| `context-budget.js` | `UserPromptSubmit` | Alerte à chaque palier de contexte : `max(MIN, RATIO × contexte de départ)`. Claude pèse alors continuer ici ou repartir, chiffres à l'appui. Réglages : `CLAUDE_CTX_BUDGET_RATIO` (3), `CLAUDE_CTX_BUDGET_MIN` (100000) | non |
| `py-lint-guard.js` | `PostToolUse` `Edit\|Write` | `ruff check` + `ruff format --check` du `.py` modifié sous `templates/`. Ruff pris dans le venv du template, sinon dans celui d'un autre template (même version partout), sinon dans le PATH. S'il n'y en a aucun, Claude est prévenu une fois par session | non |
| `py-naming-guard.js` | `PreToolUse` `Write` | Signale un nouveau `.py` qui ne suit pas la convention de suffixes | non |
| `client-residue-guard.js` | `PreToolUse` `Bash\|PowerShell` | Bloque `git commit`/`push` si le diff contient un terme confidentiel (`.claude/rules/common/security.md`) | oui (exit 2) |

Pourquoi un seuil relatif pour `context-budget` : repartir à neuf a un coût fixe,
le contexte de départ (system prompt, CLAUDE.md, règles, outils), plus les fichiers
à relire. Un seuil fixe à 150 k n'a pas de sens quand on démarre à 80 k : on paierait
trois démarrages pour économiser peu. Le palier mémorisé redescend après un `/compact`.

État par session (`hook-state.js`) : un petit JSON par hook et par session dans le
dossier temporaire, avec une fenêtre glissante. À chaque nouvelle session, les états
de plus de `CLAUDE_HOOK_STATE_TTL_DAYS` jours (30 par défaut) sont supprimés. Le
dossier se règle avec `CLAUDE_HOOK_STATE_DIR`.

Les tests tournent en CI (job `test_scripts`) et en local (`make test-scripts`). Un hook
qui casse échoue en silence, puisqu'il laisse tout passer : sans ses tests, personne ne
le verrait.

## Hooks ECC : retirés

Le graphe de hooks d'ECC (`.claude/hooks/hooks.json`, 32 hooks, scripts sous
`scripts/hooks/` et `scripts/lib/`) a été retiré le 2026-11-26 : aucun n'était branché,
24 plantaient tels quels. Détail, récupération depuis git et hooks candidats à une
réécriture en hook atlas testé : `.claude/decisions/2026-11-26-retrait-outillage-node-ecc.md`.

Un nouveau hook se branche dans `.claude/settings.json`, avec son test
`.claude/hooks/<hook>.test.js` (lancé par `make test-scripts` et le job CI `test_scripts`).

## Writing Your Own Hook

Hooks are shell commands that receive tool input as JSON on stdin and must output JSON on stdout.

**Basic structure:**

```javascript
// my-hook.js
let data = '';
process.stdin.on('data', chunk => data += chunk);
process.stdin.on('end', () => {
  const input = JSON.parse(data);

  // Access tool info
  const toolName = input.tool_name;        // "Edit", "Bash", "Write", etc.
  const toolInput = input.tool_input;      // Tool-specific parameters
  const toolOutput = input.tool_output;    // Only available in PostToolUse

  // Warn (non-blocking): write to stderr
  console.error('[Hook] Warning message shown to Claude');

  // Block (PreToolUse only): exit with code 2
  // process.exit(2);

  // Always output the original data to stdout
  console.log(data);
});
```

**Exit codes:**
- `0` — Success (continue execution)
- `2` — Block the tool call (PreToolUse only)
- Other non-zero — Error (logged but does not block)

### Hook Input Schema

```typescript
interface HookInput {
  tool_name: string;          // "Bash", "Edit", "Write", "Read", etc.
  tool_input: {
    command?: string;         // Bash: the command being run
    file_path?: string;       // Edit/Write/Read: target file
    old_string?: string;      // Edit: text being replaced
    new_string?: string;      // Edit: replacement text
    content?: string;         // Write: file content
  };
  tool_output?: {             // PostToolUse only
    output?: string;          // Command/tool output
  };
}
```

### Async Hooks

For hooks that should not block the main flow (e.g., background analysis):

```json
{
  "type": "command",
  "command": "node my-slow-hook.js",
  "async": true,
  "timeout": 30
}
```

Async hooks run in the background. They cannot block tool execution.

## Common Hook Recipes

### Warn about TODO comments

```json
{
  "matcher": "Edit",
  "hooks": [{
    "type": "command",
    "command": "node -e \"let d='';process.stdin.on('data',c=>d+=c);process.stdin.on('end',()=>{const i=JSON.parse(d);const ns=i.tool_input?.new_string||'';if(/TODO|FIXME|HACK/.test(ns)){console.error('[Hook] New TODO/FIXME added - consider creating an issue')}console.log(d)})\""
  }],
  "description": "Warn when adding TODO/FIXME comments"
}
```

### Block large file creation

```json
{
  "matcher": "Write",
  "hooks": [{
    "type": "command",
    "command": "node -e \"let d='';process.stdin.on('data',c=>d+=c);process.stdin.on('end',()=>{const i=JSON.parse(d);const c=i.tool_input?.content||'';const lines=c.split('\\n').length;if(lines>800){console.error('[Hook] BLOCKED: File exceeds 800 lines ('+lines+' lines)');console.error('[Hook] Split into smaller, focused modules');process.exit(2)}console.log(d)})\""
  }],
  "description": "Block creation of files larger than 800 lines"
}
```

### Auto-format Python files with ruff

```json
{
  "matcher": "Edit",
  "hooks": [{
    "type": "command",
    "command": "node -e \"let d='';process.stdin.on('data',c=>d+=c);process.stdin.on('end',()=>{const i=JSON.parse(d);const p=i.tool_input?.file_path||'';if(/\\.py$/.test(p)){const{execFileSync}=require('child_process');try{execFileSync('ruff',['format',p],{stdio:'pipe'})}catch(e){}}console.log(d)})\""
  }],
  "description": "Auto-format Python files with ruff after edits"
}
```

### Require test files alongside new source files

```json
{
  "matcher": "Write",
  "hooks": [{
    "type": "command",
    "command": "node -e \"const fs=require('fs');let d='';process.stdin.on('data',c=>d+=c);process.stdin.on('end',()=>{const i=JSON.parse(d);const p=i.tool_input?.file_path||'';if(/src\\/.*\\.(ts|js)$/.test(p)&&!/\\.test\\.|\\.spec\\./.test(p)){const testPath=p.replace(/\\.(ts|js)$/,'.test.$1');if(!fs.existsSync(testPath)){console.error('[Hook] No test file found for: '+p);console.error('[Hook] Expected: '+testPath);console.error('[Hook] Consider writing tests first (/tdd)')}}console.log(d)})\""
  }],
  "description": "Remind to create tests when adding new source files"
}
```

## Related

- [rules/common/hooks.md](../rules/common/hooks.md) — Hook architecture guidelines
