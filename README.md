# FlowFix 🩺

**An AI assistant that investigates why your CI/CD pipeline failed, shows the evidence, and suggests a fix you can approve.**

---

## The problem, in simple words

You push code. A few minutes later GitHub Actions turns red. ❌

Now the detective work starts:

1. Open the failed run and scroll through hundreds (sometimes thousands) of log lines.
2. Find the real error. It is often *not* the last line, and often not the first one either.
3. Check which commits and files changed recently.
4. Compare with the last time the pipeline was green.
5. Guess the cause, try a fix, push, and wait for the pipeline again.

This is slow, repetitive, and gets harder when a repository has many workflows and many commits.

**FlowFix does this detective work for you.**

---

## What FlowFix does

Think of it as a doctor for your pipeline:

| A doctor...                         | FlowFix...                                                            |
| ----------------------------------- | --------------------------------------------------------------------- |
| Reads your symptoms                 | Reads the failed workflow's logs and picks out the real errors        |
| Checks your history                 | Looks at recent commits, changed files and code diffs                 |
| Compares with when you were healthy | Compares against the **last successful run**                          |
| Orders tests before concluding      | Collects evidence before naming a cause                               |
| Gives a diagnosis with confidence   | Writes a report that says what is confirmed, likely, or only possible |
| Prescribes treatment                | Suggests a fix, which **a human must approve**                        |
| Follows up                          | Checks that the fix really made the pipeline pass                     |

---

## How it works

```mermaid
flowchart LR
    A["❌ GitHub Actions<br/>run fails"] --> B["📥 Collect<br/>logs, commits,<br/>diffs, files"]
    B --> C["🔎 Investigate<br/>find errors, compare with<br/>last green run"]
    C --> D["🧾 Report<br/>cause + evidence<br/>+ confidence"]
    D --> E["🛠️ Suggest fix"]
    E --> F{"👤 Human<br/>approves?"}
    F -- Yes --> G["🌿 Apply on a<br/>separate branch"]
    G --> H["✅ Re-run CI and<br/>verify the fix"]
    F -- No --> I["Nothing is changed"]
```

The key idea: **normal code collects the facts, the AI reasons about them, and code checks the AI's claims.** The AI is never trusted to invent repository details.

---

## What a result looks like

```
Failure:      Docker image build failed
Failed step:  "Build image" (job: build)

Likely cause: requirements.txt changed in the latest commit
              (somepackage 1.4 -> 2.0), and the Dockerfile uses a
              Python version that package 2.0 does not support.

Evidence:
  [log]   "ERROR: Requires-Python >=3.10" (build step, line 212)
  [diff]  requirements.txt: somepackage 1.4 -> 2.0
  [file]  Dockerfile line 1: FROM python:3.8

Confidence:   Medium
Suggested fix: Upgrade the base image to Python 3.10+ (patch ready for review)
Status:        Waiting for developer approval
```

Every claim points to real evidence, and findings are labeled **confirmed**, **likely**, or **possible**, so you always know how much to trust them.

---

## Why this is needed

- **Debugging CI failures is mostly searching, not thinking.** Most of the time goes into finding the right lines and the right change.
- **Logs are noisy.** Warnings, repeated lines and a final "exit code 1" hide the real cause.
- **The newest commit is not always the culprit.** Sometimes a dependency or an external service is the problem.
- **Teams repeat the same failures.** Without a record, the same investigation happens again and again.

---

## Why this approach is better

Other ways to handle a failed pipeline all work to a degree. Here is how they compare:

|                                             | Manual debugging | Paste the log into a chatbot | RAG chatbot over your repo | **FlowFix**                              |
| ------------------------------------------- | ---------------- | ---------------------------- | -------------------------- | ---------------------------------------- |
| Finds the real error in a long log          | You do it        | Partly                       | Partly                     | ✅ Automated                              |
| Sees what changed since it last worked      | You do it        | ❌                            | ❌                          | ✅ Last-known-good comparison             |
| Backs claims with evidence                  | You do it        | ❌ Often just a guess         | ❌                          | ✅ Every claim cites logs, diffs or files |
| Says how sure it is                         | ❌                | ❌                            | ❌                          | ✅ Confirmed / likely / possible          |
| Avoids blaming the latest commit by default | You do it        | ❌                            | ❌                          | ✅ Must show a connection first           |
| Proposes a fix                              | You write it     | ✅                            | ✅                          | ✅ Reviewed by a human                    |
| Checks the fix actually works               | You do it        | ❌                            | ❌                          | ✅ Runs CI again to verify                |
| Remembers past failures                     | ❌                | ❌                            | ❌                          | ✅ Investigation history                  |

**In short:** a chatbot answers *"what does this error mean?"*. FlowFix answers *"what changed, what is the evidence, and did the fix really work?"*

> Honest note: other AI tools for CI failures exist too. FlowFix does not claim to be the only one. It focuses on a stricter, evidence-first process.

---

## Design principles

- 🔒 **Safe by default.** Read-only access at first. Nothing in your repository changes without human approval.
- 🧾 **Evidence over guesses.** If there is not enough evidence, FlowFix says so instead of inventing a cause.
- 🧠 **AI reasons, code verifies.** Facts come from the GitHub API and parsers, not from the model's imagination.
- ✅ **A fix only counts once it is verified** by tests and a new CI run.
- 🛡️ **Untrusted input stays untrusted.** Logs, commit messages and files are treated as data, never as instructions, and secrets are removed before anything is sent to an AI model.

---

## Built with

Python · FastAPI · LangGraph · GitHub REST API · Groq (hosted LLM) · ChromaDB · SQLite · Docker · GitHub Actions

---

## Roadmap

1. 🔹 Log analysis: clean logs, find errors, classify the failure
2. 🔹 GitHub integration: fetch failed runs and logs automatically
3. 🔹 Repository awareness: compare commits and files against the last green run
4. 🔹 Investigation agent: multi-step reasoning with evidence checks
5. 🔹 Documentation-backed explanations (RAG)
6. 🔹 Human-approved fixes
7. 🔹 Automatic fix verification
8. 🔹 Failure history and evaluation
