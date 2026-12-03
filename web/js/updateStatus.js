// Pure helpers for the update check: when is a check due, and what to tell the user. No DOM.

export const CHECK_INTERVAL_MS = 12 * 3600 * 1000;
export const CHECK_KEY = 'ta.updateCheckedAt';

/**
 * Is a startup update check due?
 * @param {number|string|null|undefined} last time of the last check (ms since epoch)
 * @param {number} now ms since epoch
 * @param {number} [interval]
 */
export function isCheckDue(last, now, interval = CHECK_INTERVAL_MS) {
  const t = Number(last);
  if (!last || !Number.isFinite(t) || t <= 0) return true;
  if (t > now) return true; // clock went back: check again
  return now - t >= interval;
}

const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;

/** @param {any} r result of /api/update/check @returns {{kind: 'error'|'origin'|'dirty'|'behind'|'current', text: string}} */
export function checkStatus(r) {
  if (!r || typeof r !== 'object') return { kind: 'error', text: 'Update check failed: no answer.' };
  if (r.error || (r.ok === false && r.origin_ok !== false && !('behind' in r))) {
    return { kind: 'error', text: 'Update check failed: ' + (r.error || r.reason || 'unknown error') + '.' };
  }
  if (r.origin_ok === false) {
    return { kind: 'origin', text: "Updates stopped: this copy's origin is not the expected repository. Nothing was changed." };
  }
  const behind = Number(r.behind) || 0;
  const ahead = Number(r.ahead) || 0;
  const dirty = Array.isArray(r.dirty) ? r.dirty : [];
  if (behind > 0 && dirty.length) {
    return { kind: 'dirty', text: `Update available (${plural(behind, 'change')}), but these files have local edits: ${dirty.join(', ')}. Nothing was changed.` };
  }
  if (behind > 0) return { kind: 'behind', text: `Update available: ${plural(behind, 'change')}. Help > Check for updates.` };
  const extra = ahead > 0 ? ` (${plural(ahead, 'local commit')} not on origin)` : '';
  return { kind: 'current', text: 'Up to date.' + extra };
}

/** @param {any} r result of /api/update/apply @returns {{ok: boolean, text: string}} */
export function applyStatus(r) {
  if (!r || typeof r !== 'object') return { ok: false, text: 'Update failed: no answer.' };
  if (r.ok) {
    if (r.restart) return { ok: true, text: 'Updated. The app must restart.' };
    return { ok: true, text: 'Updated. Reload the window.' };
  }
  const dirty = Array.isArray(r.dirty) ? r.dirty : [];
  switch (r.reason) {
    case 'dirty':
      return { ok: false, text: 'Update stopped: local edits in ' + (dirty.length ? dirty.join(', ') : 'the working tree') + '. Nothing was changed.' };
    case 'origin':
      return { ok: false, text: 'Update stopped: origin is not the expected repository. Nothing was changed.' };
    case 'no-upstream':
      return { ok: false, text: 'Update stopped: this branch has no upstream branch.' };
    default:
      return { ok: false, text: 'Update failed: ' + (r.error || r.reason || 'unknown error') + '.' };
  }
}
