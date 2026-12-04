// App shell: menu bar, status bar, heartbeat, exit. Nothing else yet.
import { h, $ } from './ui/dom.js';
import { UpdateDialog } from './ui/updateDialog.js';

class App {
  constructor() {
    this.updates = new UpdateDialog(this);
    this._buildMenu();
    this._startHeartbeat();
    this.status('Ready.');
    this.updates.autoCheck();
  }

  /** Show a short note in the status bar. @param {string} msg */
  status(msg) { $('statusText').textContent = msg; }

  _buildMenu() {
    const menus = [
      { title: 'File', items: [{ label: 'Exit', action: () => this.quit() }] },
      { title: 'Help', items: [{ label: 'Check for updates', action: () => this.updates.open() }] },
    ];
    const bar = $('menubar');
    /** @type {HTMLElement|null} */ let open = null;
    const close = () => { open?.classList.remove('open'); open = null; };
    for (const m of menus) {
      const list = h('div', { class: 'mlist', role: 'menu' });
      const wrap = h('div', { class: 'menu', role: 'menuitem' });
      const title = h('div', { class: 'mtitle' }, m.title);
      for (const it of m.items) {
        const row = h('div', { class: 'mitem', role: 'menuitem' }, h('span', { class: 'lbl' }, it.label));
        row.addEventListener('click', () => { close(); setTimeout(it.action, 0); });
        list.append(row);
      }
      title.addEventListener('mousedown', (e) => {
        e.preventDefault();
        const was = open === wrap;
        close();
        if (!was) { wrap.classList.add('open'); open = wrap; }
      });
      wrap.append(title, list);
      bar.append(wrap);
    }
    document.addEventListener('mousedown', (e) => { if (open && !bar.contains(/** @type {Node} */ (e.target))) close(); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });
  }

  _startHeartbeat() {
    if (location.protocol !== 'http:') return;
    try { this.beat = new Worker('js/heartbeat.worker.js'); } catch { /* no server features */ }
    // Stop the beats first, so no late beat follows the bye.
    window.addEventListener('pagehide', () => { this.beat?.terminate(); navigator.sendBeacon?.('/api/bye'); });
  }

  /** File > Exit: stop the server and close the window. */
  quit() {
    navigator.sendBeacon?.('/api/quit');
    window.close();
    setTimeout(() => this.stopped('ToleranceAnalysis has stopped. You can close this window.'), 300);
  }

  /** Cover the window with a message (the server is gone). @param {string} msg */
  stopped(msg) {
    document.body.append(h('div', { class: 'stopped' }, h('div', { class: 'window' }, h('p', {}, msg))));
  }
}

window.app = new App();
export { App };
