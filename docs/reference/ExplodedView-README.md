# ExplodedView conventions reference

Source: github.com/chris-zrj/ExplodedView (public, shallow clone read). 77 tracked files.
Read: README.md, run.py, index.html, tests.html, and the head of several JS files.
Not read in full: scene.js, main.js, annotations.js, e2e_check.py. DFM is left out.

## Folder layout
- `run.py`: launcher. Standard library only. Python 3.9+.
- `run.pyw`: start with no console (Windows).
- `web/index.html`: page, toolbar, tabs. Uses an importmap for `three`. No CDN.
- `web/css/app.css`: layout and all themes (CSS variables per `data-theme`).
- `web/js/*.js`: ES modules, flat. Pure logic and viewer code.
- `web/js/ui/*.js`: one file per panel or widget.
- `web/js/*.worker.js`: classic workers.
- `web/vendor/`: pinned copies of three.js 0.187.0, occt-import-js 0.0.23, JSZip 3.10.1. Committed.
- `web/tests.html` and `web/js/tests.js`: browser unit tests.
- `tools/`: dev scripts (fetch_vendor, make_shortcut, make_icon, make_sample*, make_stress, run_tests, test_run, e2e_check).
- `samples/`: two .step files.
- No CLAUDE.md, package.json, tsconfig, or lint config found.
- `.gitignore`: `__pycache__/`, `*.pyc`, one sample, `web/_testfiles/`.

## Runtime
- `python run.py` starts a local server on 127.0.0.1 and opens a browser window.
- Flags: `--port N` (default 47820, 0 = any free port), `--window auto|app|tab`, `--no-browser`, `--no-timeout`, `--tests`, `--wait-port` (hidden, used by update restart).
- Env var `SEV_WINDOW` sets the default for `--window`. Windows/Linux default to app window, macOS to tab.
- Server is read-only static files from `web/`. MIME types are set in `run.py`, not taken from the OS.
- API paths: `/api/ping`, `/api/heartbeat`, `/api/bye`, `/api/quit`, `/api/update/check|apply|restart`.
- Heartbeat: `web/js/heartbeat.worker.js` POSTs `/api/heartbeat` every 2 s. A worker is used so background windows are not throttled.
- Close beacon: main.js sends `navigator.sendBeacon('/api/bye')` on `pagehide`. File > Exit sends `/api/quit`.
- Stop rules in `run.py`: no first heartbeat in 90 s; bye and 3 s silence; no heartbeat for 10 s; quit; Ctrl+C. A reload sends a new beat, so it does not stop the server.
- Port handling: fixed port so the browser keeps localStorage per origin. If busy and `/api/ping` returns the app id, it opens a window and exits. If busy by something else, it takes a free port and warns that settings are not kept.
- Launchers: `tools/make_shortcut.py` makes a .lnk (Windows, pythonw), .app (macOS), .desktop (Linux). Without a console, logs go to a temp-folder log file and start errors show in a message box.
- Git update flow: `update_check()` runs git fetch and compares to upstream. `update_apply()` runs `git merge --ff-only`. It refuses on a dirty tree or a missing upstream. Python changes outside `tools/` cause a restart; web-only changes reload the page.
- Git is found on PATH, else in the GitHub Desktop copy (`find_git`). The app checks quietly at start, at most every 12 hours.
- Update UI: `web/js/ui/updateDialog.js`.

## Frontend architecture
- Entry: `web/js/main.js` has the `App` class. It wires model, viewer, panels, keys, menus.
- Model: `partModel.js` is data only, no DOM, no three.js. State changes go through `model.apply(changes)` and `model.read(change)`.
- Pure-function modules: `geomMath.js`, `edges.js`, `colors.js`, `callouts.js`, `bom.js`, `expr.js`, `videoPlan.js`, `videoSize.js`, `play.js`. They are the unit-tested ones.
- Viewer: `scene.js` (three.js, OrbitControls, LineSegments2 fat lines). 2D overlay: `annotations.js`.
- Workers: `stepLoader.worker.js` is a classic worker using `importScripts` for occt-import-js (WASM, loaded from `web/vendor/occt/`). Heartbeat worker as above.
- three.js: ES modules through the importmap. JSZip is a UMD script that sets `window.JSZip`.
- Undo: `commands.js`. Command pattern with `do()`, `undo()`, `label`. `SetPropsCommand` stores before and after values. `CompositeCommand` groups steps. `CommandStack` (limit 500) extends EventTarget.
- Drags and held +/- repeats preview first, then commit as one undo step.
- View options (edges, quality) and camera moves are not undoable.
- Session: `session.js` saves JSON with a `version` (now 3). Rule: unknown keys ignored, missing keys get defaults. Old files migrate.
- Selection: `selection.js`. UI helpers: `ui/dom.js` (`$`, `h`).
- Typing: JSDoc `@typedef` and `@param` comments. No TypeScript found.

## UI conventions
- Layout: menu bar, toolbar, left pane (tabs), 3D view, right pane (tabs), status bar. Splitters in `ui/splitters.js`.
- Panes: left has Parts, Groups, Callouts, BOM. Right has Part, Explode, Display, Camera, Section, Output.
- Panel boxes are `fieldset` with a `legend`. Click the legend to fold. State is kept in localStorage key `sev.fold` (`ui/fold.js`).
- Number fields (`ui/numField.js`): [-] input [+]. Hold to repeat. Shift = x10, Alt = x0.1. Math and units typed in the field via `expr.js` (no eval). Enter applies, Esc reverts, red outline = invalid. Wheel does not change values. Kinds: length, angle, percent, int, px, ratio, dpi, each with a default step and digits.
- Length fields use a global Nudge step (1, 5, 10, 25, 50, 100 mm; default 10).
- Themes: 7, listed in `themes.js`; set as `data-theme` on `<html>`; CSS variables in `app.css`. Choice saved.
- Persistence: browser localStorage, keys prefixed `sev.` (helpers `readPref` and `writePref` in main.js; try/catch for storage off). Session files are JSON download/upload.
- Keys: single letters for toolbar actions, Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y, Ctrl+O, Ctrl+S.
- Button titles carry the shortcut text.
- Colors: reusable color drop-down in `ui/colorField.js`.

## Testing
- `python run.py --tests` opens `web/tests.html`. It loads `js/tests.js` as a module.
- `tests.js` has no framework: `test(name, fn)`, `assert`, `near`, `nearVec`, `deepEq`. Results go to a table and `window.testResults = {total, failed, results}`.
- `tests.html` starts the heartbeat worker so `run.py` stays alive while it is open.
- Unit tests import the same modules as the app. About 100 tests (README claim). The file is 1270 lines.
- `tools/test_run.py`: Python unit tests for `run.py` (git finding). No browser.
- `tools/e2e_check.py`: Playwright checks in headless Chrome with the real UI (about 160 per README).
- `tools/run_tests.py [unit|e2e|all] [--port N]`: starts `run.py --no-browser --no-timeout` on port 8765, runs the tests, stops the server. Exit 0 = pass. `CHROME` env var picks the browser.
- CI config: not found.

## Coding standards
- Python: standard library only. Docstrings at top of files and functions. Constants in caps at the top.
- JS: ES modules, no build step, no bundler, no npm at run time. Vendor libs pinned and committed. `tools/fetch_vendor.py` re-downloads them and warns on hash mismatch.
- Logic without DOM is kept in pure modules and tested.
- JSDoc type comments on functions. Short comment on top of each file saying what it is.
- Empty `catch` blocks carry a comment such as `/* storage off */`.
- Comments and README use short plain sentences.
- Linter or formatter: not found.
- Local only: server binds 127.0.0.1; files never leave the machine.
