/* TutorMatch shared behaviour: theme, toasts, buttons, forms, sliders and small motion. */
(() => {
  const root = document.documentElement;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const finePointer = matchMedia('(hover: hover) and (pointer: fine)').matches;
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } },
  };
  window.TM = window.TM || {};
  TM.store = store;
  TM.reduce = reduce;

  /* ---------- Theme ---------- */
  const labelToggles = () => {
    const dark = root.dataset.theme === 'dark';
    document.querySelectorAll('[data-theme-toggle]').forEach(b => {
      b.setAttribute('aria-label', dark ? 'Switch to light theme' : 'Switch to dark theme');
      b.setAttribute('aria-pressed', String(dark));
    });
  };
  TM.setTheme = theme => {
    if (!reduce) {
      root.classList.add('theme-fade');
      setTimeout(() => root.classList.remove('theme-fade'), 350);
    }
    root.dataset.theme = theme;
    store.set('tm-theme', theme);
    labelToggles();
    document.dispatchEvent(new CustomEvent('tm:theme', { detail: theme }));
  };
  document.addEventListener('click', e => {
    const t = e.target.closest('[data-theme-toggle]');
    if (t) TM.setTheme(root.dataset.theme === 'dark' ? 'light' : 'dark');
  });
  // Follow the system setting until the person picks a theme themselves.
  matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', e => {
    if (!store.get('tm-theme')) { root.dataset.theme = e.matches ? 'dark' : 'light'; labelToggles(); }
  });
  labelToggles();

  /* ---------- Toasts ---------- */
  const region = document.querySelector('[data-toasts]');
  const dismiss = toast => {
    if (!toast || toast.classList.contains('out')) return;
    toast.classList.add('out');
    setTimeout(() => toast.remove(), reduce ? 0 : 260);
  };
  const arm = toast => {
    let timer = setTimeout(() => dismiss(toast), toast.classList.contains('err') ? 8000 : 5000);
    toast.addEventListener('mouseenter', () => clearTimeout(timer));
    toast.addEventListener('mouseleave', () => { timer = setTimeout(() => dismiss(toast), 2500); });
  };
  if (region) {
    region.querySelectorAll('.toast').forEach(arm);
    region.addEventListener('click', e => { if (e.target.closest('[data-dismiss]')) dismiss(e.target.closest('.toast')); });
  }
  TM.toast = (text, kind = 'ok') => {
    if (!region) return;
    const el = document.createElement('div');
    el.className = `toast${kind === 'err' ? ' err' : ''}`;
    el.setAttribute('role', kind === 'err' ? 'alert' : 'status');
    el.innerHTML = `<span class="mark"><svg class="i" aria-hidden="true"><use href="#${kind === 'err' ? 'i-x' : 'i-check'}"/></svg></span><span></span><button type="button" data-dismiss aria-label="Dismiss"><svg class="i" aria-hidden="true" style="width:16px;height:16px"><use href="#i-x"/></svg></button>`;
    el.children[1].textContent = text;
    region.appendChild(el);
    arm(el);
  };

  /* ---------- Password show/hide ---------- */
  const EYE = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  const EYEOFF = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17.9 17.9A10.9 10.9 0 0 1 12 19C5.5 19 2 12 2 12a18 18 0 0 1 4.1-5.2M9.9 5.1A9.7 9.7 0 0 1 12 5c6.5 0 10 7 10 7a18 18 0 0 1-2.2 3.2M1 1l22 22"/></svg>';
  document.querySelectorAll('input[type=password]').forEach(input => {
    const wrap = document.createElement('div');
    wrap.className = 'fld';
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    const btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'eye'; btn.innerHTML = EYE;
    btn.setAttribute('aria-label', 'Show password');
    btn.addEventListener('click', () => {
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.innerHTML = show ? EYEOFF : EYE;
      btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    });
    wrap.appendChild(btn);
  });

  /* ---------- Forms: error wiring and loading buttons ---------- */
  document.querySelectorAll('.field').forEach(f => {
    const input = f.querySelector('input,select,textarea');
    if (!input) return;
    const ids = [...f.querySelectorAll('.help[id],.fe[id]')].map(n => n.id);
    if (ids.length) input.setAttribute('aria-describedby', ids.join(' '));
    if (f.classList.contains('has-error')) input.setAttribute('aria-invalid', 'true');
    input.addEventListener('input', () => {
      if (!f.classList.contains('has-error')) return;
      f.classList.remove('has-error');
      input.removeAttribute('aria-invalid');
      f.querySelectorAll('.fe').forEach(n => n.remove());
    });
  });
  const firstError = document.querySelector('.field.has-error input,.field.has-error select,.field.has-error textarea');
  if (firstError) firstError.focus({ preventScroll: false });
  document.addEventListener('submit', e => {
    const form = e.target;
    if (e.defaultPrevented || form.method.toLowerCase() === 'get') return;
    const btn = e.submitter || form.querySelector('[type=submit]');
    if (btn && btn.classList.contains('btn')) {
      btn.classList.add('is-loading');
      btn.setAttribute('aria-busy', 'true');
    }
  });
  addEventListener('pageshow', () => document.querySelectorAll('.btn.is-loading').forEach(b => { b.classList.remove('is-loading'); b.removeAttribute('aria-busy'); }));

  /* ---------- Confirm before destructive actions ---------- */
  document.addEventListener('click', e => {
    const trigger = e.target.closest('[data-confirm]');
    if (!trigger) return;
    const dlg = document.getElementById(trigger.dataset.confirm);
    if (!dlg || typeof dlg.showModal !== 'function') return; // no dialog support: fall back to the confirm page
    e.preventDefault();
    const form = dlg.querySelector('form');
    if (form && trigger.dataset.action) form.action = trigger.dataset.action;
    const text = dlg.querySelector('[data-confirm-text]');
    if (text && trigger.dataset.text) text.textContent = trigger.dataset.text;
    dlg.showModal();
    dlg.querySelector('[data-cancel]')?.focus();
  });
  document.querySelectorAll('dialog.confirm').forEach(dlg => {
    dlg.addEventListener('click', e => { if (e.target === dlg || e.target.closest('[data-cancel]')) dlg.close(); });
  });

  /* ---------- Sidebar: the active highlight slides from the last page's item ---------- */
  const list = document.querySelector('[data-nav-list]');
  if (list && innerWidth > 820) {
    const active = list.querySelector('a.nav.on');
    if (active) {
      const ind = document.createElement('span');
      ind.className = 'nav-ind';
      ind.setAttribute('aria-hidden', 'true');
      list.prepend(ind);
      list.classList.add('has-ind');
      const place = y => { ind.style.transform = `translateY(${y}px)`; };
      const target = active.offsetTop;
      const prev = parseFloat(sessionStorage.getItem('tm-nav-y'));
      if (!reduce && !isNaN(prev) && prev !== target) {
        ind.style.transition = 'none';
        place(prev);
        requestAnimationFrame(() => requestAnimationFrame(() => { ind.style.transition = ''; place(target); }));
      } else place(target);
      try { sessionStorage.setItem('tm-nav-y', target); } catch (e) { /* ignore */ }
    }
  }

  /* ---------- Phone account menu in the top bar ---------- */
  const mm = document.querySelector('[data-mmenu]');
  if (mm) {
    const btn = mm.querySelector('[data-mmenu-btn]');
    const menuList = mm.querySelector('[data-mmenu-list]');
    const setOpen = (open, focusBtn) => {
      menuList.hidden = !open;
      btn.setAttribute('aria-expanded', String(open));
      if (open) menuList.querySelector('a, button')?.focus();
      else if (focusBtn) btn.focus();
    };
    btn.addEventListener('click', () => setOpen(menuList.hidden));
    document.addEventListener('click', e => { if (!menuList.hidden && !mm.contains(e.target)) setOpen(false); });
    mm.addEventListener('keydown', e => { if (e.key === 'Escape' && !menuList.hidden) { e.stopPropagation(); setOpen(false, true); } });
  }

  /* ---------- Tile backgrounds pause when off-screen or when the tab is hidden ---------- */
  const tiles = [...document.querySelectorAll('[data-tiles]')];
  if (tiles.length) {
    const seen = new Map();
    const sync = () => tiles.forEach(t => t.classList.toggle('paused', document.hidden || !seen.get(t)));
    if ('IntersectionObserver' in window) {
      const to = new IntersectionObserver(es => { es.forEach(e => seen.set(e.target, e.isIntersecting)); sync(); });
      tiles.forEach(t => to.observe(t));
    } else tiles.forEach(t => seen.set(t, true));
    document.addEventListener('visibilitychange', sync);
  }

  /* ---------- Reveal on scroll and count-up numbers ---------- */
  const io = 'IntersectionObserver' in window && !reduce
    ? new IntersectionObserver(entries => entries.forEach(e => {
        if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); }
      }), { threshold: 0.12, rootMargin: '0px 0px -40px 0px' })
    : null;
  document.querySelectorAll('[data-reveal], .meter').forEach(el => { if (io) io.observe(el); else el.classList.add('is-in'); });
  const countUp = el => {
    const target = parseFloat(el.dataset.count);
    if (isNaN(target)) return;
    const decimals = (el.dataset.count.split('.')[1] || '').length;
    const prefix = el.dataset.prefix || '';
    const start = performance.now(), dur = 900;
    const tick = now => {
      const p = Math.min(1, (now - start) / dur), eased = 1 - Math.pow(1 - p, 3);
      el.textContent = prefix + (target * eased).toFixed(decimals);
      if (p < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  };
  TM.countUp = countUp;
  if (io) {
    const co = new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting) { countUp(e.target); co.unobserve(e.target); }
    }), { threshold: 0.5 });
    document.querySelectorAll('[data-count]').forEach(el => co.observe(el));
  }

  /* ---------- Horizontal sliders ---------- */
  document.querySelectorAll('[data-slider]').forEach(box => {
    const track = box.querySelector('.slider-track');
    const prev = box.querySelector('[data-prev]'), next = box.querySelector('[data-next]');
    if (!track) return;
    const step = () => (track.firstElementChild ? track.firstElementChild.getBoundingClientRect().width + 16 : 300);
    const update = () => {
      if (prev) prev.disabled = track.scrollLeft <= 2;
      if (next) next.disabled = track.scrollLeft + track.clientWidth >= track.scrollWidth - 2;
    };
    prev && prev.addEventListener('click', () => track.scrollBy({ left: -step(), behavior: reduce ? 'auto' : 'smooth' }));
    next && next.addEventListener('click', () => track.scrollBy({ left: step(), behavior: reduce ? 'auto' : 'smooth' }));
    track.addEventListener('scroll', update, { passive: true });
    addEventListener('resize', update);
    update();
    if (!finePointer) return;
    let down = false, startX = 0, startLeft = 0, moved = false;
    track.addEventListener('pointerdown', e => {
      if (e.pointerType !== 'mouse' || e.button !== 0 || e.target.closest('a,button')) return;
      down = true; moved = false; startX = e.clientX; startLeft = track.scrollLeft;
    });
    addEventListener('pointermove', e => {
      if (!down) return;
      const dx = e.clientX - startX;
      if (!moved && Math.abs(dx) > 5) { moved = true; track.classList.add('dragging'); }
      if (moved) track.scrollLeft = startLeft - dx;
    });
    addEventListener('pointerup', () => {
      if (!down) return;
      down = false;
      if (moved) {
        track.classList.remove('dragging');
        const w = step();
        track.scrollTo({ left: Math.round(track.scrollLeft / w) * w, behavior: reduce ? 'auto' : 'smooth' });
      }
    });
  });

  /* ---------- Booking form: a tutor's free slot fills in the next matching date and time ---------- */
  document.querySelectorAll('[data-pick-slot]').forEach(btn => {
    btn.addEventListener('click', () => {
      const date = document.getElementById('id_date'), time = document.getElementById('id_start_time');
      if (!date || !time) return;
      const want = parseInt(btn.dataset.day, 10); // 1 = Monday ... 7 = Sunday
      const d = new Date(); d.setHours(0, 0, 0, 0);
      const [h, m] = btn.dataset.start.split(':').map(Number);
      const now = new Date();
      for (let i = 0; i < 15; i++) {
        const iso = d.getDay() === 0 ? 7 : d.getDay();
        const later = i > 0 || (h * 60 + m) > (now.getHours() * 60 + now.getMinutes());
        if (iso === want && later) break;
        d.setDate(d.getDate() + 1);
      }
      const pad = n => String(n).padStart(2, '0');
      date.value = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
      time.value = btn.dataset.start;
      [date, time].forEach(el => el.dispatchEvent(new Event('change')));
      document.querySelectorAll('[data-pick-slot]').forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
      time.focus();
    });
  });

  /* ---------- Star rating input: say what the chosen rating means ---------- */
  const words = { 1: 'Poor', 2: 'Fair', 3: 'Good', 4: 'Very good', 5: 'Excellent' };
  document.querySelectorAll('.star-input').forEach(group => {
    const out = document.querySelector(group.dataset.out);
    group.addEventListener('change', e => { if (out) out.textContent = `${e.target.value} of 5: ${words[e.target.value]}`; });
  });
})();

/* Messages badge: refresh the unread chat count every 30 seconds while the tab is visible.
   The open conversation (chat.js) updates it on its own faster poll. */
(() => {
  const link = document.querySelector('[data-chat-unread-url]');
  if (!link || document.querySelector('[data-chat]')) return;
  const url = link.dataset.chatUnreadUrl;
  const set = n => document.querySelectorAll('[data-chat-badge]').forEach(b => { b.textContent = n; b.hidden = !n; });
  const tick = () => {
    if (document.hidden) return;
    fetch(url, { headers: { 'x-requested-with': 'fetch' }, credentials: 'same-origin' })
      .then(r => (r.ok && (r.headers.get('content-type') || '').includes('json')) ? r.json() : null)
      .then(d => { if (d) set(d.count); })
      .catch(() => {});
  };
  setInterval(tick, 30000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) tick(); });
})();
