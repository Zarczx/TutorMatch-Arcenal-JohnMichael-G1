/* Landing page: intro, hero entrance, navigation (scrollspy, sliding highlight, mobile sheet) and the slide deck. */
(() => {
  const root = document.documentElement;
  const body = document.body;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const ease = 'cubic-bezier(0.2, 0.8, 0.2, 1)';

  /* Split the headline into words for the blur-to-sharp entrance (screen readers get the full sentence). */
  document.querySelectorAll('[data-words]').forEach(el => {
    const text = el.textContent.trim();
    el.setAttribute('aria-label', text);
    el.textContent = '';
    text.split(' ').forEach((word, i, all) => {
      const w = document.createElement('span');
      w.className = 'w';
      w.setAttribute('aria-hidden', 'true');
      w.style.setProperty('--i', i);
      w.textContent = word;
      el.appendChild(w);
      if (i < all.length - 1) el.appendChild(document.createTextNode(' '));
    });
  });

  /* ---------- Intro ---------- */
  const overlay = document.querySelector('[data-intro]');
  const ready = () => body.classList.add('ready');
  if (root.classList.contains('intro') && overlay) {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      overlay.classList.add('split');
      setTimeout(ready, 120);
      setTimeout(() => { root.classList.remove('intro'); overlay.remove(); }, 750);
      try { sessionStorage.setItem('tm-intro', '1'); } catch (e) { /* ignore */ }
      removeEventListener('keydown', finish);
    };
    const timer = setTimeout(finish, 1450); // letters and line finish at ~1.45s; the split adds 0.65s
    overlay.addEventListener('click', () => { clearTimeout(timer); finish(); });
    addEventListener('keydown', () => { clearTimeout(timer); finish(); }, { once: true });
  } else {
    requestAnimationFrame(() => requestAnimationFrame(ready));
  }

  /* ---------- Navigation ---------- */
  const nav = document.querySelector('[data-nav]');
  const onScroll = () => nav && nav.classList.toggle('solid', scrollY > 24);
  addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  // Smooth scroll to sections; scroll-padding-top in CSS keeps headings clear of the nav.
  document.querySelectorAll('a[href^="#"]').forEach(a => {
    a.addEventListener('click', e => {
      const id = a.getAttribute('href').slice(1);
      const target = id ? document.getElementById(id) : null;
      if (!target) return;
      e.preventDefault();
      closeSheet();
      target.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
      history.replaceState(null, '', id === 'top' ? location.pathname : `#${id}`);
      if (id !== 'top') target.focus({ preventScroll: true });
    });
  });
  document.querySelectorAll('.slide').forEach(s => s.setAttribute('tabindex', '-1'));

  // Pill highlight: follows hover, then returns to the section in view.
  const links = document.querySelector('[data-spy-nav]');
  const hl = document.querySelector('[data-hl]');
  let current = null;
  const moveHl = a => {
    if (!hl) return;
    if (!a) { hl.style.opacity = '0'; return; }
    hl.style.opacity = '1';
    hl.style.width = `${a.offsetWidth}px`;
    hl.style.transform = `translateX(${a.offsetLeft}px)`;
  };
  if (links) {
    links.querySelectorAll('a').forEach(a => {
      a.addEventListener('mouseenter', () => moveHl(a));
      a.addEventListener('focus', () => moveHl(a));
    });
    links.addEventListener('mouseleave', () => moveHl(current));
  }
  const dots = document.querySelectorAll('[data-dot]');
  const setActive = id => {
    current = links ? links.querySelector(`[data-spy="${id}"]`) : null;
    links && links.querySelectorAll('a').forEach(a => {
      const on = a === current;
      a.classList.toggle('on', on);
      if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
    });
    dots.forEach(d => d.classList.toggle('on', d.dataset.dot === id));
    moveHl(current);
  };
  const sections = [...document.querySelectorAll('[data-slide]')];
  const spy = () => {
    const mid = innerHeight * 0.45;
    let id = 'top';
    sections.forEach(s => { if (s.getBoundingClientRect().top <= mid) id = s.id; });
    if (id !== (current && current.dataset.spy) ) setActive(id);
  };
  let spyTick = false;
  addEventListener('scroll', () => { if (!spyTick) { spyTick = true; requestAnimationFrame(() => { spyTick = false; spy(); }); } }, { passive: true });
  addEventListener('resize', () => moveHl(current));
  spy();

  // Mobile sheet
  const menuBtn = document.querySelector('[data-menu]');
  const sheet = document.querySelector('[data-sheet]');
  function closeSheet() {
    if (!sheet || sheet.hidden) return;
    sheet.hidden = true;
    menuBtn.setAttribute('aria-expanded', 'false');
    menuBtn.setAttribute('aria-label', 'Open menu');
  }
  if (menuBtn && sheet) {
    menuBtn.addEventListener('click', () => {
      const open = sheet.hidden;
      sheet.hidden = !open;
      menuBtn.setAttribute('aria-expanded', String(open));
      menuBtn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
      if (open) sheet.querySelector('a')?.focus();
    });
    addEventListener('keydown', e => { if (e.key === 'Escape') { closeSheet(); menuBtn.focus(); } });
    addEventListener('resize', () => { if (innerWidth > 640) closeSheet(); });
  }

  /* ---------- Progress chart: bars grow and the average counts up ---------- */
  const chart = document.querySelector('[data-ps-chart]');
  const gain = chart && chart.querySelector('[data-gain]');
  const playChart = () => {
    if (!chart || chart.dataset.played) return;
    chart.dataset.played = '1';
    if (reduce) return;
    chart.querySelectorAll('.ps-bars span').forEach((b, i) => {
      b.animate([{ transform: 'scaleY(0)' }, { transform: 'scaleY(1)' }], { duration: 900, delay: 80 * i, easing: ease, fill: 'backwards' });
    });
    if (gain) {
      const target = parseFloat(gain.dataset.gain), start = performance.now();
      const tick = now => {
        const p = Math.min(1, (now - start) / 1100), e = 1 - Math.pow(1 - p, 3);
        gain.textContent = `+${(target * e).toFixed(1)}`;
        if (p < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }
  };

  /* ---------- Slide deck ---------- */
  const deckOn = () => window.gsap && window.ScrollTrigger && !reduce && innerWidth > 980;
  const fallback = () => {
    // Small screens and reduced motion: slides simply stack and fade in.
    const io = 'IntersectionObserver' in window && !reduce ? new IntersectionObserver(es => es.forEach(e => {
      if (!e.isIntersecting) return;
      e.target.classList.add('is-in');
      if (e.target === chart) playChart();
      io.unobserve(e.target);
    }), { threshold: 0.2 }) : null;
    document.querySelectorAll('[data-tilt-in], .step, .ps-chart, .role-card').forEach((el, i) => {
      if (!io) { el.classList.add('is-in'); return; }
      el.setAttribute('data-reveal', '');
      if (el.classList.contains('step')) el.style.setProperty('--d', i % 5);
      io.observe(el);
    });
    if (!io && chart) playChart();
  };

  const buildDeck = () => {
    const { gsap, ScrollTrigger } = window;
    gsap.registerPlugin(ScrollTrigger);
    sections.forEach((s, i) => { s.style.zIndex = String(i + 1); });
    sections.forEach((s, i) => {
      const inner = s.querySelector('.slide-in');
      const next = sections[i + 1];
      if (!next) return;
      if (inner.offsetHeight <= innerHeight + 2) {
        ScrollTrigger.create({ trigger: s, start: 'top top', end: 'bottom top', pin: true, pinSpacing: false });
      }
      // The slide behind scales down, dims and rounds its corners while the next one slides over it.
      gsap.fromTo(inner, { scale: 1, '--dim': 0, borderRadius: i === 0 ? 0 : 24 },
        { scale: 0.94, '--dim': 0.45, borderRadius: 24, ease: 'none',
          scrollTrigger: { trigger: next, start: 'top bottom', end: 'top top', scrub: true } });
    });
    gsap.utils.toArray('[data-tilt-in]').forEach(h => {
      gsap.from(h, { rotationX: 30, y: 24, opacity: 0, transformPerspective: 800, duration: 0.9, ease: 'power3.out',
        scrollTrigger: { trigger: h, start: 'top 82%', once: true } });
    });
    gsap.from('.step', { y: 28, opacity: 0, duration: 0.6, ease: 'power3.out', stagger: 0.12,
      scrollTrigger: { trigger: '.steps', start: 'top 80%', once: true } });
    gsap.from('.role-card', { y: 24, opacity: 0, duration: 0.6, ease: 'power3.out', stagger: 0.12,
      scrollTrigger: { trigger: '.join-grid', start: 'top 85%', once: true } });
    if (chart) ScrollTrigger.create({ trigger: chart, start: 'top 75%', once: true, onEnter: playChart });
    addEventListener('load', () => ScrollTrigger.refresh());
  };

  const start = () => (deckOn() ? buildDeck() : fallback());
  if (document.readyState === 'complete' || window.gsap) start();
  else addEventListener('DOMContentLoaded', start);
})();
