// Help > Check for updates, and the quiet startup check (at most once per 12 h).
import { h } from './dom.js';
import { CHECK_KEY, isCheckDue, checkStatus, applyStatus } from '../updateStatus.js';

/** @typedef {{status: (msg: string) => void, stopped: (msg: string) => void}} App */

/** POST to the update API of run.py. @param {string} what check | apply | restart */
async function api(what) {
  const r = await fetch('/api/update/' + what, { method: 'POST', headers: { 'X-TA': '1' } });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.status === 204 ? {} : r.json();
}

const stamp = (v) => {
  try {
    if (v === undefined) return localStorage.getItem(CHECK_KEY);
    localStorage.setItem(CHECK_KEY, String(v));
  } catch { /* storage off */ }
  return null;
};

export class UpdateDialog {
  /** @param {App} app */
  constructor(app) {
    this.app = app;
    this.body = h('div', { class: 'body' });
    this.dlg = /** @type {HTMLDialogElement} */ (h('dialog', { class: 'window update-dlg' }, h('div', { class: 'title' }, 'Check for updates'), this.body));
    document.body.append(this.dlg);
  }

  /** Quiet check at start. Only a status note. Never blocks. */
  async autoCheck() {
    if (location.protocol !== 'http:' || !isCheckDue(stamp(), Date.now())) return;
    try {
      const r = await api('check');
      stamp(Date.now());
      const s = checkStatus(r);
      if (s.kind !== 'current') this.app.status(s.text);
    } catch { /* offline: say nothing */ }
  }

  async open() {
    this.dlg.showModal();
    this.show(h('p', {}, 'Looking for updates…'));
    let r;
    try {
      r = await api('check');
      stamp(Date.now());
    } catch (e) {
      const text = 'The update check needs the app started with run.py. (' + /** @type {any} */ (e).message + ')';
      this.app.status(text);
      this.show(h('p', { class: 'err' }, text));
      return;
    }
    const s = checkStatus(r);
    this.app.status(s.text);
    const nodes = [h('p', { class: s.kind === 'current' || s.kind === 'behind' ? '' : 'err' }, s.text)];
    if (r && Array.isArray(r.commits) && r.commits.length && s.kind === 'behind') {
      nodes.push(h('div', { class: 'update-list sunken' }, ...r.commits.map((c) => h('div', {}, h('span', { class: 'num' }, `${c.date || ''}  ${c.sha || ''}  `), c.subject || ''))));
    }
    if (s.kind === 'behind') {
      const go = /** @type {HTMLButtonElement} */ (h('button', { onclick: () => this.apply(go) }, h('b', {}, 'Update now')));
      nodes.push(go);
    }
    this.show(...nodes);
  }

  /** @param {HTMLButtonElement} btn */
  async apply(btn) {
    btn.disabled = true;
    btn.textContent = 'Updating…';
    let r;
    try { r = await api('apply'); } catch (e) {
      this.show(h('p', { class: 'err' }, 'Update failed: ' + /** @type {any} */ (e).message));
      return;
    }
    const s = applyStatus(r);
    this.app.status(s.text);
    if (!s.ok) { this.show(h('p', { class: 'err' }, s.text)); return; }
    if (r.restart) {
      this.show(h('p', {}, s.text + ' A new window opens.'), h('button', { onclick: async () => {
        try { await api('restart'); } catch { /* the server stops */ }
        this.dlg.close();
        this.app.stopped('Restarting… A new window opens. You can close this one.');
        setTimeout(() => window.close(), 1500);
      } }, h('b', {}, 'Restart now')));
    } else {
      this.show(h('p', {}, s.text), h('button', { onclick: () => location.reload() }, h('b', {}, 'Reload now')));
    }
  }

  /** @param {...(Node|null)} nodes */
  show(...nodes) {
    this.body.replaceChildren(...nodes.filter(Boolean),
      h('div', { class: 'right' }, h('button', { onclick: () => this.dlg.close() }, 'Close')));
  }
}
