/*  Libero Studio storage: a library of named dialogs, the autosaved session
 *  and tutorial progress, kept in any Storage-like object (localStorage in
 *  the browser, a plain object in tests).  Every read tolerates missing or
 *  damaged data: a corrupt entry is treated as absent, never thrown.        */
(function (root) {
  'use strict';

  const KEYS = { dialogs: 'libero.studio.dialogs', session: 'libero.studio.session',
                 progress: 'libero.studio.progress' };
  const MAX_NAME = 60;

  function cleanName(name) {
    return String(name || '').replace(/[\u0000-\u001f]/g, ' ').trim().slice(0, MAX_NAME);
  }

  function Store(storage) {
    this.storage = storage;
    this.ok = true;                       // false once a write fails (quota, private mode)
  }
  const P = Store.prototype;

  P._read = function (key, fallback) {
    try {
      const raw = this.storage.getItem(key);
      if (raw === null || raw === undefined) return fallback;
      const v = JSON.parse(raw);
      return v && typeof v === 'object' ? v : fallback;
    } catch (e) { return fallback; }
  };
  P._write = function (key, value) {
    try { this.storage.setItem(key, JSON.stringify(value)); return true; }
    catch (e) { this.ok = false; return false; }
  };

  /*  Library: {name: {text, saved}}.  Held as a Map in memory: assigning
   *  plain-object keys like "__proto__" would change the prototype instead
   *  of storing an entry.                                                    */
  P._lib = function () {
    const raw = this._read(KEYS.dialogs, {});
    const lib = new Map();
    for (const name of Object.keys(raw)) {
      const e = raw[name];
      if (e && typeof e.text === 'string') lib.set(name, { text: e.text, saved: typeof e.saved === 'string' ? e.saved : '' });
    }
    return lib;
  };
  P._saveLib = function (lib) { return this._write(KEYS.dialogs, Object.fromEntries(lib)); };

  P.list = function () {
    return [...this._lib()].map(([name, e]) => ({ name, saved: e.saved, size: e.text.length }))
      .sort((a, b) => (b.saved > a.saved ? 1 : b.saved < a.saved ? -1 : a.name.localeCompare(b.name)));
  };
  P.has = function (name) { return this._lib().has(cleanName(name)); };
  P.get = function (name) {
    const e = this._lib().get(cleanName(name));
    return e ? e.text : null;
  };
  /*  Returns false for an empty name or a failed write.                      */
  P.put = function (name, text) {
    name = cleanName(name);
    if (!name) return false;
    const lib = this._lib();
    lib.set(name, { text: String(text), saved: new Date().toISOString() });
    return this._saveLib(lib);
  };
  P.remove = function (name) {
    const lib = this._lib();
    if (!lib.delete(name)) return false;
    return this._saveLib(lib);
  };
  /*  Fails (false) if `to` exists or `from` does not.                       */
  P.rename = function (from, to) {
    to = cleanName(to);
    const lib = this._lib();
    if (!to || !lib.has(from) || (to !== from && lib.has(to))) return false;
    if (to === from) return true;
    lib.set(to, lib.get(from)); lib.delete(from);
    return this._saveLib(lib);
  };
  /*  A free name based on `base`: base, base-2, base-3 ...                  */
  P.uniqueName = function (base) {
    base = cleanName(base) || 'dialog';
    if (!this.has(base)) return base;
    for (let n = 2; ; n++) {
      const cand = cleanName(base.slice(0, MAX_NAME - String(n).length - 1) + '-' + n);
      if (!this.has(cand)) return cand;
    }
  };

  /*  Session: what was on the canvas last, so a reload restores it.         */
  P.getSession = function () {
    const s = this._read(KEYS.session, null);
    return s && typeof s.text === 'string' ? { name: s.name || '', text: s.text } : null;
  };
  P.setSession = function (name, text) { return this._write(KEYS.session, { name: name || '', text }); };
  P.clearSession = function () { try { this.storage.removeItem(KEYS.session); } catch (e) { /* ignore */ } };

  /*  Tutorial progress: {current: {id, step} | null, done: {lessonId: true}} */
  P.getProgress = function () {
    const p = this._read(KEYS.progress, {});
    return { current: p.current && typeof p.current.id === 'string' ? p.current : null,
             done: p.done && typeof p.done === 'object' ? p.done : {} };
  };
  P.setProgress = function (p) { return this._write(KEYS.progress, p); };

  const api = { Store, cleanName, KEYS, MAX_NAME };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.LiberoStore = api;
})(typeof self !== 'undefined' ? self : this);
