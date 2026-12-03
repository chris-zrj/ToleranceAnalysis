# ToleranceAnalysis — Claude Code instructions

Offline stack-up and GD&T tool for STEP assemblies. A light alternative to CETOL / 3DCS.
Spec: `docs/SPEC.md`. Read only the section for the current task.

## Fixed decisions
- Runtime: Python 3.9+ standard library only. Entry point: `run.py`. Default port 47821 (ExplodedView uses 47820). localStorage key prefix `ta.`.
- Dev-only: Playwright (Python) for E2E, in `requirements-dev.txt`. Never imported by runtime code.
- Frontend: plain ES modules, no build step. Vendor libraries in `web/vendor/`. No CDN.
- Reuse ExplodedView (github.com/chris-zrj/ExplodedView). Conventions: `docs/reference/ExplodedView-README.md`. Copy, then adapt: `run.py`, `run.pyw`, `heartbeat.worker.js`, `stepLoader.worker.js`, `commands.js`, `expr.js`, `ui/numField.js`, `ui/fold.js`, `ui/splitters.js`, `ui/colorField.js`, `ui/updateDialog.js`, `session.js` pattern, theme CSS variables, `tests.html`/`tests.js`, `tools/run_tests.py`, `tools/make_shortcut.py`, `tools/fetch_vendor.py`. Do not copy DFM code. If ExplodedView conflicts with this file, this file wins.
- Core units: `mm`, `rad`. Convert only at UI and import boundary.
- Pure logic modules: no DOM, no three.js. Tested in `web/tests.html` (no framework, same as ExplodedView).
- All model edits go through the command stack.
- All colors come from theme CSS tokens. No hard-coded colors.
- No `eval` or `Function()`.
- Do not build backlog items (SPEC §11) unless the user asks.

## ASME Y14.5
- Target edition: Y14.5-2018.
- The PDF in `docs/reference/asme/` is a development reference. It is git-ignored. Never commit it, and never copy it.
- Never put ASME text, figures, tables, or close paraphrase into code, comments, tests, docs, or commit messages.
- Allowed: section numbers, short section titles (≤8 words), symbol names, rule logic in your own words.
- Read the PDF by page range only. Do not read it whole. Build `docs/reference/asme/index.md` once (section number → page number only), and use it to find pages. This index is git-ignored too.
- Every rule in `web/js/core/rules/catalog.json` has a `ref` to a section. Check each `ref` against the PDF before you commit.

## Commands
```
python run.py --no-browser --no-timeout --port 8765   # dev server
python run.py --tests                                 # browser unit tests (tests.html)
python tools/run_tests.py unit|e2e|all                # headless; e2e needs Playwright
```

## Workflow and cost control
- One phase at a time (SPEC §9). Plan mode at phase start. `/clear` after the phase commit.
- Main session: plan, split, integrate, review diffs. No bulk edits.
- Work under ~3 files or ~150 lines: do it inline. Do not spawn a subagent.
- Delegate:
  - Find code → `Explore`. Ask for paths and line numbers only.
  - Bounded module work → `builder` (Sonnet).
  - Run tests → `test-runner` (Haiku).
  - Math and ASME rule review → `math-reviewer` (Opus, read-only). Once per phase.
- Parallel builders only with non-overlapping files, each in its own git worktree.
- Every delegation uses this card:
```
Goal: <one sentence>
Spec section: docs/SPEC.md §<n> (read only this)
Files you own (may edit): <list>
Files you may read: <list>
Interface contract: <signatures / JSON shapes>
Acceptance: <exact test commands>
Return (max 15 lines): changed files, test result, open issues. No code dumps.
```
