/* Chat thread: short polling transport. 3 s while visible, 15 s while the tab is hidden.
   All rules (who may write, rate limit, delete window) are enforced on the server; this file only
   moves data and keeps the view tidy. */
(() => {
  const root = document.querySelector('[data-chat]');
  if (!root) return;
  const pollUrl = root.dataset.poll;
  const scroller = root.querySelector('[data-chat-scroll]');
  const list = root.querySelector('[data-chat-msgs]');
  const foot = root.querySelector('[data-chat-foot]');
  let form = root.querySelector('[data-chat-form]');
  let last = Number(root.dataset.last) || 0;
  let timer = null, busy = false;
  const DELETE_SECONDS = 300, MAX = 2000;
  const headers = { 'x-requested-with': 'fetch' };

  const nearBottom = () => scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 140;
  const toBottom = () => { scroller.scrollTop = scroller.scrollHeight; };
  const setBadge = n => document.querySelectorAll('[data-chat-badge]').forEach(b => { b.textContent = n; b.hidden = !n; });
  const isJson = r => r.ok && (r.headers.get('content-type') || '').includes('json');

  function setSeen(id) {
    root.querySelectorAll('[data-seen-label]').forEach(e => e.remove());
    const el = id && document.getElementById('m' + id);
    if (!el) return;
    const meta = el.querySelector('.cmsg-meta');
    if (meta) meta.insertAdjacentHTML('beforeend', '<span class="seen" data-seen-label>Seen</span>');
  }

  function markDeleted(id) {
    const el = document.getElementById('m' + id);
    if (!el || el.classList.contains('gone')) return;
    el.classList.add('gone');
    el.querySelector('.bubble').innerHTML = '<i>Message deleted</i>';
    el.querySelector('[data-msg-del]')?.remove();
    el.removeAttribute('data-sent');
  }

  function expireDeletes() {
    const now = Date.now() / 1000;
    root.querySelectorAll('.cmsg[data-sent]').forEach(el => {
      if (now - Number(el.dataset.sent) > DELETE_SECONDS) { el.querySelector('[data-msg-del]')?.remove(); el.removeAttribute('data-sent'); }
    });
  }

  function tidy() {
    // Drop repeated day separators and any message rendered twice.
    const days = new Set(), ids = new Set();
    list.querySelectorAll('.chat-day').forEach(d => { if (days.has(d.dataset.day)) d.remove(); else days.add(d.dataset.day); });
    list.querySelectorAll('.cmsg').forEach(m => { if (ids.has(m.id)) m.remove(); else ids.add(m.id); });
    root.querySelector('.chat-hello')?.remove();
  }

  function close(reason) {
    if (!form) return;
    foot.innerHTML = '<p class="chat-closed"><svg class="i" aria-hidden="true"><use href="#i-ban"/></svg></p>';
    foot.querySelector('.chat-closed').append(reason || 'This conversation is read-only.');
    form = null;
  }

  function apply(d) {
    if (d.html) {
      const stick = nearBottom();
      list.insertAdjacentHTML('beforeend', d.html);
      tidy();
      if (stick) toBottom();
    }
    last = Math.max(last, d.last_id || 0);
    (d.deleted || []).forEach(markDeleted);
    setSeen(d.seen_id);
    setBadge(d.unread || 0);
    if (!d.writable) close(d.reason);
    expireDeletes();
  }

  function schedule(ms) {
    clearTimeout(timer);
    timer = setTimeout(poll, ms ?? (document.hidden ? 15000 : 3000));
  }

  async function poll() {
    if (busy) return schedule();
    busy = true;
    try {
      const r = await fetch(`${pollUrl}?after=${last}&visible=${document.hidden ? 0 : 1}`, { headers, credentials: 'same-origin' });
      if (isJson(r)) apply(await r.json());
    } catch (e) { /* offline for a moment: try again on the next tick */ }
    finally { busy = false; schedule(); }
  }

  document.addEventListener('visibilitychange', () => schedule(document.hidden ? 15000 : 0));

  // Delete own message (within 5 minutes)
  root.addEventListener('submit', async e => {
    const del = e.target.closest('[data-msg-del]');
    if (!del) return;
    e.preventDefault();
    const r = await fetch(del.action, { method: 'POST', body: new FormData(del), headers, credentials: 'same-origin' }).catch(() => null);
    if (r && isJson(r)) {
      const d = await r.json();
      if (d.ok) markDeleted(del.closest('.cmsg').dataset.id); else showError(d.error);
    }
  });

  // Block needs a second thought
  root.querySelector('[data-confirm-block]')?.addEventListener('click', e => {
    const btn = e.currentTarget;
    if (btn.dataset.armed) return;
    e.preventDefault();
    btn.dataset.armed = '1';
    btn.querySelector('span').textContent = 'Tap again to block';
    btn.title = btn.dataset.confirmBlock;
    setTimeout(() => { delete btn.dataset.armed; btn.querySelector('span').textContent = 'Block'; }, 4000);
  });

  // Composer
  const err = root.querySelector('[data-chat-error]');
  const count = root.querySelector('[data-chat-count]');
  function showError(text) { if (err) err.textContent = text || ''; }

  if (form) {
    const box = form.querySelector('textarea');
    const file = form.querySelector('input[type=file]');
    const chip = form.querySelector('[data-chat-file]');
    const button = form.querySelector('button[type=submit]');
    const grow = () => { box.style.height = 'auto'; box.style.height = Math.min(box.scrollHeight, 160) + 'px'; };
    const counter = () => { const n = box.value.length; count.textContent = n > MAX - 200 ? `${n.toLocaleString()} / ${MAX.toLocaleString()}` : ''; };
    box.addEventListener('input', () => { grow(); counter(); showError(''); });
    box.addEventListener('keydown', e => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !matchMedia('(pointer:coarse)').matches) { e.preventDefault(); form.requestSubmit(); }
    });
    const clearFile = () => { file.value = ''; chip.hidden = true; chip.textContent = ''; };
    file.addEventListener('change', () => {
      const f = file.files[0];
      showError('');
      if (!f) return clearFile();
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(f.type)) { clearFile(); return showError('Images must be JPG, PNG or WebP.'); }
      if (f.size > 5 * 1024 * 1024) { clearFile(); return showError('Images must be 5 MB or smaller.'); }
      chip.hidden = false;
      chip.innerHTML = '<span></span><button type="button" class="link-btn" aria-label="Remove image">Remove</button>';
      chip.querySelector('span').textContent = f.name;
      chip.querySelector('button').addEventListener('click', clearFile);
    });
    form.addEventListener('submit', async e => {
      e.preventDefault();
      if (!box.value.trim() && !file.files.length) return showError('Write a message or attach an image.');
      button.disabled = true;
      try {
        const r = await fetch(form.action, { method: 'POST', body: new FormData(form), headers, credentials: 'same-origin' });
        const d = isJson(r) || r.status === 400 ? await r.json().catch(() => ({})) : {};
        if (d.ok) { box.value = ''; clearFile(); grow(); counter(); showError(''); clearTimeout(timer); await poll(); toBottom(); }
        else showError(d.error || 'The message didn’t send. Check your connection and try again.');
      } catch (e2) { showError('The message didn’t send. Check your connection and try again.'); }
      finally { button.disabled = false; box.focus(); }
    });
  }

  // Keep the thread pinned to the newest message while images finish loading.
  let pinned = true;
  scroller.addEventListener('scroll', () => { pinned = nearBottom(); }, { passive: true });
  list.addEventListener('load', e => { if (e.target.tagName === 'IMG' && pinned) toBottom(); }, true);

  setSeen(root.dataset.seenId);
  toBottom();
  schedule();
  setInterval(expireDeletes, 15000);
})();
