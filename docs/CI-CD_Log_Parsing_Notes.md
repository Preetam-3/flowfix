# CI/CD Log Parsing — Cleaner & Step Parser

> **Study note:** How raw GitHub Actions logs become structured, step-level diagnostic data.
>
> **Modules:** `app/parsing/cleaner.py` · `app/parsing/steps.py`

---

## 1. Overview

The parser works in two stages:

1. **Cleaning:** Remove terminal formatting, extract timestamps and preserve original line numbers.
2. **Grouping:** Organize cleaned lines into workflow steps and identify errors, warnings and failures.

```text
Raw multiline log (str)
        │
        ▼
    clean_log()
        │  clean_line() → strip_ansi() → split_timestamp()
        ▼
  list[CleanedLine]
        │
        ▼
  split_into_steps()
        │  ensure_active_step()
        ▼
    list[LogStep]
```

## 2. Function reference

| Function | Input | Output / purpose |
| --- | --- | --- |
| `clean_log()` | Raw log string | `list[CleanedLine]` |
| `clean_line()` | One line and its number | `CleanedLine` |
| `strip_ansi()` | Text with ANSI codes | Text without ANSI codes |
| `split_timestamp()` | Cleaned line | Timestamp and message |
| `parse_steps_from_raw_log()` | Raw log string | `list[LogStep]` |
| `split_into_steps()` | `list[CleanedLine]` | `list[LogStep]` |
| `ensure_active_step()` | Enclosing parser state | Appropriate active `LogStep` |

---

# Part I — Cleaning
### `app/parsing/cleaner.py`

## 3. `clean_log(raw_log)`

**Purpose:** Split the raw log into individual lines, number them starting at 1, and pass each line to `clean_line()`.

### Input

```python
raw_log = (
    "2026-12-07T19:53:42.5204988Z \x1b[36;1mruff check .\x1b[0m\r\n"
    "2026-12-07T19:53:42.5350956Z tests/test_app.py:1:8: "
    "SyntaxError: Expected 'import', found '/'\r\n"
)
```

Here, `\r\n` represents a CRLF line ending and `\x1b` represents the escape character used in ANSI formatting.

### Intermediate representation

```python
[
    (1, "2026-12-07T19:53:42.5204988Z \x1b[36;1mruff check .\x1b[0m\r"),
    (2, "2026-12-07T19:53:42.5350956Z tests/test_app.py:1:8: SyntaxError: Expected 'import', found '/'\r")
]
```

Each pair is processed as `clean_line(line, line_number=idx)`.

### Output

```python
list[CleanedLine]
```

> **Remember:** The numbered pairs illustrate intermediate processing, not the function's final return value.

## 4. `clean_line(line, line_number)`

**Purpose:** Convert one raw log line into a structured object.

### Input (line 1)

```python
line = "2026-12-07T19:53:42.5204988Z \x1b[36;1mruff check .\x1b[0m\r"
line_number = 1
```

### Transformation

| Stage | Value |
| --- | --- |
| Remove trailing line endings → `raw` | `2026-12-07T19:53:42.5204988Z \x1b[36;1mruff check .\x1b[0m` |
| Call `strip_ansi(raw)` → `no_ansi` | `2026-12-07T19:53:42.5204988Z ruff check .` |
| Call `split_timestamp(no_ansi)` → `timestamp` | `2026-12-07T19:53:42.5204988Z` |
| Extract `content` | `ruff check .` |

### Output

```python
CleanedLine(
    line_number=1,
    timestamp="2026-12-07T19:53:42.5204988Z",
    text="ruff check .",
    raw="2026-12-07T19:53:42.5204988Z \x1b[36;1mruff check .\x1b[0m"
)
```

| Field | Why retain it? |
| --- | --- |
| `line_number` | Trace findings to the original log. |
| `timestamp` | Preserve the event time. |
| `text` | Provide readable content for later parsing. |
| `raw` | Retain original formatting for reference, except trailing line endings. |

## 5. `strip_ansi(text)`

**Called inside:** `clean_line()`

**Purpose:** Remove ANSI terminal formatting such as color and reset codes.

**Before:**

```python
"2026-12-07T19:53:42.5204988Z \x1b[36;1mruff check .\x1b[0m"
```

**After:**

```python
"2026-12-07T19:53:42.5204988Z ruff check ."
```

- `\x1b[36;1m` — ANSI cyan and intensity/bold formatting.
- `\x1b[0m` — reset formatting.

## 6. `split_timestamp(line)`

**Called inside:** `clean_line()`

**Purpose:** Separate the leading timestamp from the actual log message.

**Before:**

```python
"2026-12-07T19:53:42.5204988Z ruff check ."
```

**After:**

```python
(
    "2026-12-07T19:53:42.5204988Z",
    "ruff check ."
)
```

---

# Part II — Step parsing
### `app/parsing/steps.py`

## 7. `parse_steps_from_raw_log(raw_log)`

**Purpose:** Expose a single entry point for converting a raw log into structured workflow steps.

### Input / output

```text
raw_log: str
    → clean_log(raw_log)
    → list[CleanedLine]
    → split_into_steps(...)
    → list[LogStep]
```

The caller does not need to clean the log separately.

## 8. `split_into_steps(lines)`

**Purpose:** Group a flat list of cleaned lines into workflow steps and collect their diagnostic information.

### Input — five cleaned lines

| Line | Timestamp | `text` |
| --- | --- | --- |
| 1 | `2026-12-07T19:53:42.5204650Z` | `##[group]Run ruff check .` |
| 2 | `2026-12-07T19:53:42.5204988Z` | `ruff check .` |
| 3 | `2026-12-07T19:53:42.5350956Z` | `tests/test_app.py:1:8: SyntaxError: Expected 'import', found '/'` |
| 4 | `2026-12-07T19:53:42.5360000Z` | `##[endgroup]` |
| 5 | `2026-12-07T19:53:42.5370615Z` | `##[error]Process completed with exit code 1.` |

Every row represents a `CleanedLine` object, including its original `raw` field.

### Processing sequence

| Line | Parser action |
| --- | --- |
| 1 | Open group named `Run ruff check .`. |
| 2 | Add command to the step. |
| 3 | Add syntax-error output to the step. |
| 4 | Close explicit group. |
| 5 | Attach runner error to the preceding step using `ensure_active_step()`. |

### Output — one grouped step (illustrative)

```python
LogStep(
    name="Run ruff check .",
    index=1,
    lines=[line1, line2, line3, line4, line5],
    errors=["Process completed with exit code 1."],
    warnings=[],
    failed=True
)
```

Here, `line1` through `line5` stand for the five `CleanedLine` objects above.

> **Important:** The syntax error appears in the step's log lines. In this supplied example, only the explicit `##[error]` message appears in the `errors` list.

## 9. `ensure_active_step()`

**Called inside:** `split_into_steps()`

**Purpose:** Choose the appropriate step for a non-group line, including runner output occurring after a group has ended.

### State before line 5

```python
current = LogStep(
    name="Post-Group / Runner",
    index=2,
    lines=[],
    ...
)
in_explicit_group = False
```

The preceding step is `steps[-1]`, named `Run ruff check .`.

The next incoming line is:

```text
##[error]Process completed with exit code 1.
```

### Why not just append to current?

The error appears after the closing group marker, but belongs to the command that just ran.

```text
Incorrect attribution             Intended attribution
─────────────────────             ────────────────────
Run ruff check .                  Run ruff check .
    command                           command
    SyntaxError                       SyntaxError
    endgroup                          endgroup
Post-Group / Runner                   exit code 1
    exit code 1                       failed = True
```

### Output

```python
steps[-1]  # LogStep(name="Run ruff check .", index=1, ...)
```

The error attaches to the previously completed step rather than an empty runner bucket.

---

## 10. Quick revision

| Question | Answer |
| --- | --- |
| Why retain line numbers? | To locate the original evidence. |
| Why preserve both raw and cleaned text? | To retain evidence while simplifying analysis. |
| What marks an explicit group in the example? | `##[group]` and `##[endgroup]`. |
| Why is the step marked failed? | Its runner error reports exit code 1. |
| Why use `ensure_active_step()`? | To attribute post-group diagnostics to the relevant step. |
| Which function returns the final structured steps? | `parse_steps_from_raw_log()`. |

> **Key takeaway:** The cleaner makes individual lines usable; the step parser restores workflow context so downstream diagnosis can connect failures to the step responsible.

---

*Scope: These notes document the supplied examples and intended behavior. They are not a source-code audit; unshown edge cases and implementation details are not assumed.*
