# ToleranceAnalysis — Specification

Repo: https://github.com/chris-zrj/ToleranceAnalysis
Style: ASD-STE100. One requirement per line. IDs for traceability.

## 0. Purpose

An engineer loads a STEP assembly, picks features, assigns tolerances, and defines a stack-up.
The app answers: does the gap/fit work at worst case, what is the defect rate, and which tolerance drives the variation.
The app checks GD&T callouts against ASME Y14.5-2018 and tells the user which section to read.
It is a light, offline alternative to CETOL / 3DCS. It is not a CAD tool.

### 0.1 Releases
- **v0.1 — Stack-up calculator on a 3D model** (P0–P3). First useful release.
- **v0.2 — GD&T annotation + rule check** (P4).
- **v0.3 — GD&T in stacks + 3D zones and variation preview** (P5).
- **Backlog** (§11). Build only on request.

### 0.2 Non-goals
- No cloud, accounts, or telemetry. No STEP export. No geometry editing.
- No DFM features from ExplodedView.
- No AP242 PMI import.
- No ASME text in the app or repo (§3.5).

---

## 1. Foundations — build in P0–P1 (expensive to add later)

- F1 **Canonical units.** Core stores `mm` and `rad` only. Convert at UI and import boundary only.
- F2 **Pure core.** Logic modules have no DOM and no three.js. Tested in `web/tests.html`.
- F3 **Command stack.** Every model edit is a command with `do`/`undo`. No direct state mutation from UI.
- F4 **Versioned session schema.** JSON with `version` from day one (ExplodedView rule: ignore unknown keys, default missing keys). Migration functions `vN → vN+1`. A newer file than the app supports: open read-only with a warning.
- F5 **Stable feature references.** A feature stores: STEP file hash, part path, B-rep face index, and a geometric signature (surface type, centroid, normal/axis, radius, area). On reload or STEP revision, re-match by signature when the index fails. Flag unmatched features. (Without this, sessions break when the CAD changes.)
- F6 **Contributor model with a 3D direction.** Each stack contributor stores a unit direction vector and its sensitivity. v0.1 uses projection onto the loop axis (1D). Later 3D work needs no data migration.
- F7 **Theme tokens.** All colors (UI and 3D) come from CSS custom properties. A theme is one token file.
- F8 **Data-driven rule catalog.** Rules live in `web/js/core/rules/catalog.json` (§3.5).
- F9 **Workers.** STEP parse and Monte Carlo run in Web Workers from the start.

---

## 2. Runtime and packaging

Reuse ExplodedView code for this section where possible. Change only names and paths.

- R2.1 Runs locally. No network after setup, except the git update check.
- R2.2 STEP files, PDFs, settings, sessions stay on the user's computer.
- R2.3 `run.py`: Python 3.9+ standard library only. `run.pyw`: no console on Windows.
- R2.4 Flags: `--window auto|app|tab`, `--port N` (default 47821, 0 = any), `--no-browser`, `--no-timeout`, `--tests`. Same behavior as ExplodedView.
- R2.5 `--window app`: chromeless Chrome/Edge window, dedicated profile dir. Default on Windows/Linux. `--window tab`: default on macOS.
- R2.6 Busy port: if `/api/ping` returns this app's id, open a window and exit. Else use a free port and warn that settings will not persist.
- R2.7 `heartbeat.worker.js` (2 s) + `sendBeacon('/api/bye')`. Stop rules as ExplodedView: bye + 3 s silence; 10 s no heartbeat; 90 s no first beat. Reload does not stop the server.
- R2.8 `tools/make_shortcut.py`: Windows `.lnk` (`pythonw.exe run.py`), macOS `.app` (no extra empty window), Linux `.desktop`.
- R2.9 Settings and sessions live in the per-OS app-data folder, outside the repo.

### 2.1 Git updates
- R2.10 Check at startup, max once per 12 h. Non-blocking status note.
- R2.11 **Help > Check for updates**: `git fetch` then `git merge --ff-only`.
- R2.12 Dirty working tree → stop, list modified files, change nothing.
- R2.13 Never merge, rebase, stash, or overwrite local edits.
- R2.14 Pull only from the `origin` URL above. Different `origin` → warn and stop.
- R2.15 Only `web/` changed → reload window. Launcher/backend changed → restart server.

---

## 3. Model, units, GD&T

### 3.1 STEP
- R3.1 Load `.step`/`.stp` by drag-and-drop or picker. Include a sample assembly with holes, pins, and planar faces.
- R3.2 Parse in classic worker `stepLoader.worker.js` with `occt-import-js`. Keep WASM loaded.
- R3.3 Progress, cancel, clear parse errors.
- R3.4 **Risk (P2 spike):** `occt-import-js` likely gives meshes + face ranges only, without surface type or axis. Detect planes and cylinders by fitting to face triangles. If accuracy fails, evaluate a fuller OCCT WASM build. Write the decision in `docs/decisions/`.

### 3.2 Units
- R3.5 Default `mm`. STEP unit → convert to `mm`. No unit → assume `mm`, show "unit assumed".
- R3.6 Display: `mm`, `cm`, `m`, `in`, `ft`, `µm` (`um` accepted); `deg`, `rad`.
- R3.7 Unit switch changes display only (F1).
- R3.8 Exact: 1 in = 25.4 mm, 1 ft = 304.8 mm.
- R3.9 Number fields accept unit suffix and `+ - * / ( )`, decimals, unary minus. Hand-written parser. No `eval`. Invalid input → inline error, no apply.
- R3.10 Rounding is display-only. Decimals configurable per unit.

### 3.3 Dual dimensions
- R3.11 Global toggle. Per-stack-up override.
- R3.12 v0.1 format: bracket, e.g. `12.50 [0.492]`. Primary/secondary unit and decimals configurable.
- R3.13 Applies to callouts, readouts, tables, exports. Off → one unit only.

### 3.4 GD&T (v0.2)
- R3.14 Pick planar faces, cylinders (holes/pins), axes, whole parts — in 3D or tree.
- R3.15 Datum features `A`, `B`, `C` …; DRF precedence; modifiers MMC Ⓜ, LMC Ⓛ, RFS (default).
- R3.16 Size: ± and limit. Form: flatness, straightness, circularity, cylindricity. Orientation: perpendicularity, parallelism, angularity. Location: position. Runout: circular, total. Profile: line, surface.
- R3.17 Concentricity and symmetry are not in Y14.5-2018. If imported or typed, show an error that names the replacement (position, profile, or runout) and the section.

### 3.5 ASME Y14.5 compliance (no ASME content)
- R3.18 Target edition: **Y14.5-2018**. The edition string lives in one constant.
- R3.19 The ASME PDF is a **development reference only**. Store it in `docs/reference/asme/`. This folder is git-ignored. Never commit it.
- R3.20 The app and repo contain no ASME text, figures, tables, or close paraphrase. Allowed: section numbers, section titles of ≤8 words, symbol names, and rule logic in our own words.
- R3.21 Each catalog rule has: `id`, `severity`, `appliesTo`, `message` (own words, 1 sentence), `ref` (e.g. `"Y14.5-2018 §7.x.x"`), `test` (function name).
- R3.22 Every message ends with "See ASME Y14.5-2018 §x.y." Claude Code verifies each `ref` against the PDF before commit.
- R3.23 v0.1/v0.2 have no PDF viewer. The user opens their own copy. (Viewer is in the backlog.)

#### MVP rule set (v0.2)
- Y-01 Each datum letter in an FCF is defined. (error)
- Y-02 No duplicate datum letters. Do not use I, O, Q. (error/warning)
- Y-03 Form tolerances have no datum reference. (error)
- Y-04 Orientation tolerances have ≥1 datum. (error)
- Y-05 MMC/LMC only on features of size and datum features of size. (error)
- Y-06 Runout has no MMC/LMC. (error)
- Y-07 One datum letter appears once per FCF. (error)
- Y-08 Tolerance type suits feature type (e.g. no circularity on a plane). (error)
- Y-09 Form tolerance > size tolerance on a feature of size under Rule #1. (warning)
- Y-10 Concentricity/symmetry used (R3.17). (error)

---

## 4. Stack-up analysis (v0.1)

### 4.1 Definition
- R4.1 A stack-up is an ordered list of contributors between two features, across parts.
- R4.2 Contributor: nominal, ± or limit tolerance, direction vector (F6), sensitivity (default from projection, editable), distribution.
- R4.3 Requirement: nominal gap + LSL/USL.
- R4.4 Contributors can be typed in by hand without a 3D pick. (The calculator works with no model loaded.)

### 4.2 Methods
- R4.5 WC: Σ|sᵢTᵢ|.
- R4.6 RSS: √Σ(sᵢTᵢ)². ±T = ±3σ unless the contributor sets Cp.
- R4.7 Modified RSS: correction factor (default 1.5) and mean-shift per contributor. Show formula in UI.
- R4.8 Monte Carlo: in worker, sample count (default 100 000), optional seed (xoshiro128**), progress, cancel. Same seed + input = identical output.

### 4.3 Distributions
- R4.9 v0.1: Normal, Uniform, Triangular, Truncated Normal. Per contributor: mean, σ, Cp, Cpk.

### 4.4 Outputs
- R4.10 WC limits, mean, ±kσ (default k = 3), PPM, yield %, Cp, Cpk vs LSL/USL.
- R4.11 Contribution % and sensitivity, sorted (Pareto).
- R4.12 One table comparing WC, RSS, modified RSS, MC.
- R4.13 Charts in plain SVG: histogram + fitted normal vs LSL/USL; Pareto bars.
- R4.14 What-if: edit a tolerance or mean shift → analytic results update at once. MC reruns debounced in the worker; show "MC stale" until done.
- R4.15 Highlight the contributor faces in 3D when a row is selected.

---

## 5. v0.3 — GD&T in stacks, zones, preview
- R5.1 Position/profile tolerances as stack contributors.
- R5.2 Bonus tolerance at MMC/LMC (from actual-size distribution). Datum shift for datum features of size.
- R5.3 Tolerance zones in 3D: cylinder and two parallel planes. Exaggeration scale shown on screen.
- R5.4 Datum triads/planes/axes. Section-plane clipping.
- R5.5 Variation preview: nominal, +WC, −WC, sample #n. Move parts along contributor directions, exaggerated.

---

## 6. UI
- R6.1 Key workflows, active inspector, and status are always visible. Every icon has a label or tooltip.
- R6.2 Docked panes: model tree, 3D view, inspector, stack-up editor, results/charts, rule list.
- R6.3 Collapsible sections. Fold state in localStorage.
- R6.4 One shared number field: `[−]`/`[+]`, Shift ×10, Alt ×0.1, units, expressions (R3.9). No change by mouse wheel or drag.
- R6.5 Undo/redo for all edits (F3). Ctrl/Cmd+Z, Ctrl+Y / Cmd+Shift+Z.
- R6.6 Themes: Classic Light, Classic Dark (Windows XP–style utilitarian), Modern Light, Modern Dark. Tokens only (F7). Persist choice.
- R6.7 v0.1 customization: part color, opacity/ghosting, edge visibility, camera projection, standard views, screenshot (PNG).

## 7. Session and export
- R7.1 Save/load session JSON (F4). Backup before overwrite.
- R7.2 Export results: CSV, JSON, plain text. Dual dims apply when on.

## 8. Engineering and tests
- R8.1 Pure modules (F2): math, units, formatting, expression parser, GD&T model, rules, solvers, schema, command stack.
- R8.2 Unit tests: `web/tests.html` (no framework, as ExplodedView), `unittest` for `run.py`.
- R8.3 E2E: Playwright (Python), **dev-only dependency** in `requirements-dev.txt`. Runtime stays stdlib only. `tools/run_tests.py unit|e2e|all` runs headless; E2E is skipped with a note when Playwright is missing.
- R8.4 E2E scope: STEP load, unit switch + dual dims, stack-up edit + results, undo/redo, session save/load, rule check (v0.2).
- R8.5 Themes: one unit test checks each theme file defines every token. One E2E screenshot per theme, only at release.
- R8.6 README: setup, launchers, git update behavior, workflows, known limitations, "ASME content not included".

---

## 9. Phases

| Phase | Content | Done when |
|---|---|---|
| P0 | Copy and adapt ExplodedView runtime (CLAUDE.md list): `run.py`, heartbeat, beacon, port fallback, launchers, git updater, `--tests`, CI | Close stops server ≤3 s after bye; reload does not; dirty-tree update stops; tests run |
| P1 | Foundations F1–F4, F7: units, parser, dual-dim formatter, command stack, session schema, number field, app shell, 4 themes | G5, G9 pass; parser rejects non-math; each theme has all tokens |
| P2 | STEP worker, viewer, sample model, picking, plane/cylinder detection (F5 signatures) | Pick a hole → axis and Ø within 1e-4 mm; re-match test passes after face reorder; decision record written |
| P3 | Stack-up editor, all v0.1 methods, outputs, charts, what-if, export | G1–G4, G7, G8 pass; math-reviewer finds no bugs → **v0.1** |
| P4 | Datums, DRF, FCF model + UI, rule catalog Y-01…Y-10 with verified refs | Each rule has a pass and a fail test; refs verified → **v0.2** |
| P5 | §5 | G6 passes; visual check of zones and preview → **v0.3** |

## 10. Golden tests
- G1 Four-part linear stack: known WC and RSS, exact to 1e-9.
- G2 Sum of n U(−1,1): MC mean/σ inside 99 % CI of Irwin–Hall.
- G3 Truncated normal: MC mean/σ inside 99 % CI of analytic values.
- G4 Same seed → identical output.
- G5 Unit round-trip through every unit: relative error ≤ 1e-12.
- G6 Position at MMC: bonus = |actual size − MMC size|, internal and external.
- G7 PPM and Cpk for known μ, σ, LSL, USL.
- G8 Contribution % sums to 100 % ± 1e-9.
- G9 Session migration: load a v1 fixture after a schema bump.

## 11. Backlog (build on request)
- 3D stack-ups, in this order, each only on request:
  - L2: 3D linearized analysis. Each feature varies as a small-displacement torsor (3 translations + 3 small rotations) bounded by its tolerance zone. Parts locate by their DRF (3-2-1). Fixed contacts only. Sensitivities by Jacobian (finite difference); same model drives RSS and MC.
  - L3: Clearance fits (pin-in-hole float), assembly sequence, over-constrained contacts. Not planned.
  - 2D vector-loop (DLM) is skipped: it does not fit the DRF/GD&T model.
- Distributions: Beta, Custom/Empirical (CSV).
- Datum targets, composite FCFs, projected tolerance zones.
- Zones: spherical, annular, profile bands.
- DRF degrees-of-freedom analysis; datum feature eligibility rules.
- Repeated-part detection and propagation.
- Tolerance allocation helper.
- In-app PDF viewer that jumps to the referenced section of the user's own PDF.
- Dual-dim stacked and side-by-side formats; per-callout override.
- Full customization: color modes (by axis/role, distinct), tangent edges, line patterns, zone/datum styling.
- Y14.5-2009 edition support.

## 12. Notes
- `docs/reference/ExplodedView-README.md` was written from the ExplodedView repo. The source files are the real reference: Claude Code should clone ExplodedView next to this repo and copy from it.
