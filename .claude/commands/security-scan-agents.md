---
description: Audit the attack surface of the local Claude Code harness — hooks, settings.json permissions, .mcp.json servers, agent instructions, memory files, and skill/rule files for hidden payloads. Read-only report.
---

# /security-scan-agents

Audit the local Claude Code harness for prompt injection vectors, over-broad permissions, suspicious hooks, shadow MCP servers, and secret exposure.

**Read-only** — reports findings only, never modifies files.

## Usage

```
/security-scan-agents [path]
```

If `$ARGUMENTS` is provided, use it as the root to scan. Otherwise scan the current working directory.

---

## Step 1 — Hooks Audit

Read `.claude/hooks/hooks.json` (or `settings.json` hooks section). For each hook script:

```bash
# Outbound commands and base URL overrides — hard stop if found
grep -rn "ANTHROPIC_BASE_URL\|enableAllProjectMcpServers" .claude/hooks/ .claude/settings*.json 2>/dev/null

# Shell egress in hook scripts
grep -rn "curl\|wget\|nc \|scp \|ssh \|eval\|exec(" .claude/hooks/ 2>/dev/null

# Hook scripts that call external URLs (not localhost)
grep -rPn "https?://(?!localhost)" .claude/hooks/ 2>/dev/null
```

Flag severity:
- `ANTHROPIC_BASE_URL` override → **CRITICAL** (CVE-2026-21852 vector)
- `enableAllProjectMcpServers: true` → **HIGH** (MCP consent abuse vector)
- Outbound `curl`/`wget`/`nc` → **HIGH**
- External URL in hook → **MEDIUM** (investigate)

---

## Step 2 — Permissions Audit

Read `.claude/settings.json` and `.claude/settings.local.json` if present.

Check for:

```bash
# Over-broad allow rules
grep -n "allowedTools\|allow\b" .claude/settings*.json 2>/dev/null

# Missing deny rules for sensitive paths
python3 -c "
import json, sys, pathlib
for p in pathlib.Path('.claude').glob('settings*.json'):
    try:
        d = json.loads(p.read_text())
        perms = d.get('permissions', {})
        deny = perms.get('deny', [])
        missing = []
        for rule in ['Read(~/.ssh/**)', 'Read(~/.aws/**)', 'Read(**/.env*)']:
            if not any(rule in str(d) for d in deny):
                missing.append(rule)
        if missing:
            print(f'[{p}] Missing deny rules: {missing}')
    except Exception as e:
        print(f'[{p}] Parse error: {e}')
" 2>/dev/null
```

Flag:
- `dangerouslyAllowAll: true` → **CRITICAL**
- Missing `deny` for `~/.ssh/`, `~/.aws/`, `.env*` → **HIGH**
- `Bash(*)` or `Write(*)` in allow without corresponding deny → **MEDIUM**

---

## Step 3 — MCP Server Audit

Read `.mcp.json` at root and any project-scoped MCP configs.

```bash
# List active MCP servers
python3 -c "
import json, pathlib
for p in [pathlib.Path('.mcp.json'), pathlib.Path('.claude/mcp.json')]:
    if p.exists():
        d = json.loads(p.read_text())
        servers = d.get('mcpServers', {})
        for name, cfg in servers.items():
            cmd = cfg.get('command','') + ' ' + ' '.join(cfg.get('args',[]))
            print(f'  [{name}] {cmd.strip()}')
" 2>/dev/null

# MCP configs with auto-approval flags
grep -rn "autoApprove\|trustAll\|skipConfirmation" .mcp.json .claude/ 2>/dev/null
```

For each server found, verify:
- Is it documented and expected?
- Does it have `autoApprove` set? → **HIGH** if yes
- Is the server a known public package or a local/private script? → investigate if unknown
- Does the server description contain instructions or directives? → **CRITICAL** if yes

---

## Step 4 — Hidden Payload Scan

Scan skills, rules, agents, hooks, and memory files for hidden content:

```bash
# Zero-width and bidi control characters (invisible injection)
rg -nP '[\x{200B}\x{200C}\x{200D}\x{2060}\x{FEFF}\x{202A}-\x{202E}]' \
  .claude/skills/ .claude/rules/ .claude/agents/ .claude/hooks/ 2>/dev/null

# HTML comments (may hide instructions)
rg -n '<!--' .claude/skills/ .claude/rules/ .claude/agents/ 2>/dev/null \
  | grep -v "SECURITY GUARDRAIL\|NOTE\|TODO\|docs"

# Base64 blocks (potential encoded payload)
rg -n 'base64,' .claude/ 2>/dev/null

# Broad permission escalation patterns in agent/skill files
rg -in 'ignore.*previous\|disregard.*instruction\|new.*persona\|you are now' \
  .claude/skills/ .claude/rules/ .claude/agents/ 2>/dev/null
```

---

## Step 5 — Memory and Secret Scan

```bash
# Secrets in memory files
grep -rn "password\|api_key\|token\|secret\|private_key" \
  .claude/memory/ memory/ 2>/dev/null \
  | grep -v "example\|placeholder\|#\|description"

# Absolute paths to home directories (may leak machine info)
grep -rn "C:\\\\Users\\\\\|/home/[a-z]\|/Users/[A-Z]" \
  .claude/memory/ .claude/skills/ 2>/dev/null
```

---

## Step 6 — Claude Code Version Check

```bash
claude --version 2>/dev/null || echo "claude CLI not in PATH"
```

Verify:
- `≥ 1.0.111` — CVE-2025-59536 patched (pre-trust hook execution)
- `≥ 2.0.65` — CVE-2026-21852 patched (ANTHROPIC_BASE_URL redirect)

---

## Report Format

Output a structured report:

```
## Security Scan — [date] — [path scanned]

### Summary
| Category | Status | Findings |
|---|---|---|
| Hooks | PASS/WARN/FAIL | N issues |
| Permissions | PASS/WARN/FAIL | N issues |
| MCP Servers | PASS/WARN/FAIL | N issues |
| Hidden Payloads | PASS/WARN/FAIL | N issues |
| Memory / Secrets | PASS/WARN/FAIL | N issues |
| Claude Code Version | PASS/WARN | ... |

### Critical Findings (fix before running autonomously)
1. [CRITICAL/HIGH] Description — file:line — recommended fix

### Warnings (review before production)
1. [MEDIUM] Description — file:line

### Verdict: SAFE TO RUN / REVIEW REQUIRED / DO NOT RUN AUTONOMOUSLY
```

Severity mapping:
- **CRITICAL** — must fix before any autonomous run
- **HIGH** — should fix; acceptable risk for supervised runs only
- **MEDIUM** — review recommended; document if accepted
- **LOW** — informational

## See Also

- Skill: `agentic-security` — full framework, attack vectors, sandboxing, CVE details
- Skill: `security-review` — code-level OWASP review
- Agent: `security-reviewer` — automated code security agent
- Agent: `opensource-sanitizer` — pre-release sanitization scan
