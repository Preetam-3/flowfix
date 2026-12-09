# GitHub Actions Log Format Notes (Step 3 Spec)

## Logs Examined
- `01-Failing_Pytest.txt` (failed on `pip install -r requirements.txt` due to invalid `pytest=8.3.4` requirement syntax)
- `02-missing-dependency.txt` (failed on `python -c "import fastapi, langchain_core"` with `ModuleNotFoundError`)
- `03 - bad -docker` (failed during action resolution with `##[error]Unable to resolve action docker/setup-buildx-actions, repository not found`)
- `04-missing_secret` (failed in shell step `: "${OPENAI_API_KEY:?...}"` with ANSI color codes around echoed commands)
- `06-lint or syntax error` (failed in `ruff check .` with file:line:col `SyntaxError` diagnostics and ANSI color codes)

## Repeating Patterns & Regexes

### 1. Line-Start Timestamps
- **Pattern:** ISO-8601 UTC timestamp with fractional seconds and `Z` at the start of each line.
- **Example:** `2026-12-07T19:53:38.8050361Z Current runner version: '2.338.2'`
- **Regex:** `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+Z\s*`

### 2. ANSI Color / Escape Codes
- **Pattern:** Terminal escape sequences (such as `\x1b[36;1m` and `\x1b[0m`) inside echoed commands or tool output.
- **Examples:** `[36;1mset -euo pipefail [0m`, `[36;1mruff check . [0m` (raw `ESC` byte `\x1b` / `\033` before `[36;1m`)
- **Regex:** `\x1b\[[0-9;]*[A-Za-z]`
- **Rule:** Strip ANSI escape sequences early so regexes, diagnostics, and summaries do not see raw color codes.

### 3. Group Markers (`##[group]` / `##[endgroup]`)
- **Pattern:** Collapsible runner sections after the timestamp.
- **Examples:**
  - `2026-12-07T19:53:38.8076752Z ##[group]Runner Image Provisioner`
  - `2026-12-07T19:53:38.8082244Z ##[endgroup]`
- **Regexes:**
  - Start: `##\[group\](.+)$`
  - End: `##\[endgroup\]`
- **Note:** Failures can happen *before* a step's `##[group]Run ...` block starts (as in `03 - bad -docker` during action resolution).

### 4. Runner Error & Warning Markers
- **Pattern:** Runner workflow commands prefixed with `##[error]` or `##[warning]`.
- **Examples:**
  - `2026-12-07T19:53:39.1966983Z ##[error]Unable to resolve action docker/setup-buildx-actions, repository not found`
  - `2026-12-07T19:53:42.5370615Z ##[error]Process completed with exit code 1.`
  - `2026-12-07T19:53:42.7852289Z ##[warning]Node.js 20 is deprecated...`
- **Regex:** `##\[(error|warning)\](.*)$`
- **Note:** `Process completed with exit code 1.` is generic; the real root cause usually appears on earlier lines (such as `SyntaxError` lines in `ruff` or `ModuleNotFoundError` in Python), unless `##[error]` itself carries the specific message (as in `03 - bad -docker`).

## Parser Requirements for Step 5
1. Normalize line endings and strip ANSI escape sequences before matching or extracting snippets.
2. Strip leading ISO-8601 timestamps when building clean evidence lines, while preserving raw lines if needed for debugging.
3. Track current step/group context via `##[group]` and `##[endgroup]`.
4. Extract both specific `##[error]` lines and nearby pre-error diagnostic lines (tracebacks, `ERROR:` lines, `file:line:col` lint errors).
