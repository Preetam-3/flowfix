# Failure Categories & Rule Signatures 

Each parsed log is assigned a single primary `category` in priority order (more specific signatures first) along with matching `evidence` lines (`line_number`, `step_name`, and cleaned `text`).

## Categories & Text Signatures

### 1. `config_or_secret` (Config or Secret)
- **What it covers:** Missing or empty environment variables, unset secrets, dotenv/config errors, or missing auth tokens.
- **Text signatures:**
  - `OPENAI_API_KEY is missing or empty` or `:\s*"\$\{[A-Z0-9_]+:\?`
  - `(?:missing|unset|not set|required)\b.*\b(?:secret|env|environment variable|api[_-]?key|token|credentials)`
  - `KeyError:\s*['"][A-Z0-9_]+['"]` when associated with `os.environ`

### 2. `lint` (Lint or Syntax Error)
- **What it covers:** Code style/linter violations (`ruff`, `flake8`, `black`, `isort`, `mypy`) or Python/YAML syntax errors outside runtime tests.
- **Text signatures:**
  - `SyntaxError:\s+`
  - `IndentationError:\s+|TabError:\s+`
  - `ruff check` followed by `<path>:<line>:<col>:\s+(?:SyntaxError|[A-Z]{1,4}\d{2,4})`
  - `Found \d+ errors?\.` inside a lint/check step

### 3. `dependency` (Missing or Broken Dependency)
- **What it covers:** Missing Python packages, import errors, failed `pip` / `uv` / `poetry` installs, or invalid requirement specs.
- **Text signatures:**
  - `ModuleNotFoundError:\s+No module named\s+['"][^'"]+['"]`
  - `ImportError:\s+(?:cannot import name|No module named)`
  - `ERROR:\s+Invalid requirement:\s+`
  - `(?:No matching distribution found for|Could not find a version that satisfies the requirement|ERROR: Failed building wheel for)`

### 4. `build` (Build / Image / Action Resolution Failure)
- **What it covers:** Docker builds, container image layers, buildx/action resolution errors, or compilation/packaging failures.
- **Text signatures:**
  - `Unable to resolve action\s+[^\s,]+,\s*repository not found`
  - `docker build` or `ERROR \[[^\]]*\]` / `failed to solve:` / `Dockerfile:\d+`
  - `COPY failed:|RUN .*(?:returned a non-zero code|exit code: [1-9]\d*)`

### 5. `test_failure` (Failing Test Suite)
- **What it covers:** Unit or integration test assertions and test runner failures (`pytest`, `unittest`).
- **Text signatures:**
  - `={2,}\s*FAILURES\s*={2,}` or `^FAILED\s+\S+::\S+`
  - `AssertionError` inside a test run (`pytest` / `tests/`)
  - `\b\d+\s+failed\b` on a `pytest` summary line (`=== ... failed ... ===`)

### 6. `unknown` (Fallback)
- **What it covers:** Any failed log that does not match a higher-priority category rule.
- **Evidence:** Captures `##[error]...` lines and the last several non-empty lines from failed steps.

## Tie-Breaking Order
1. `config_or_secret`
2. `lint`
3. `dependency`
4. `build`
5. `test_failure`
6. `unknown`
