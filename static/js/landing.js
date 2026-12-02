/* Landing page motion: split headline, 3D hero stage, scroll parallax and the pinned horizontal steps. */
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fine = matchMedia('(hover: hover) and (pointer: fine)').matches;

  // Split the headline into letters for a single staggered entrance.
  document.querySelectorAll('[data-split]').forEach(el => {
    const text = el.textContent.trim();
    el.setAttribute('aria-label', text);
    el.textContent = '';
    let n = 0;
    text.split(' ').forEach((word, k, all) => {
      const w = document.createElement('span');
      w.className = 'w';
      w.setAttribute('aria-hidden', 'true');
      [...word].forEach(ch => {
        const l = document.createElement('span');
        l.className = 'l';
        l.style.setProperty('--i', n++);
        l.textContent = ch;
        w.appendChild(l);
      });
      el.appendChild(w);
      if (k < all.length - 1) el.appendChild(document.createTextNode(' '));
    });
  });
  requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.add('ready')));

  // Solid nav after leaving the hero.
  const nav = document.querySelector('[data-nav]');
  const hero = document.querySelector('.hero');

  // 3D stage follows the pointer.
  const stage = document.querySelector('[data-stage]');
  const inner = document.querySelector('[data-stage-inner]');
  if (stage && inner && fine && !reduce) {
    hero.addEventListener('pointermove', e => {
      const r = hero.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
      inner.style.setProperty('--ry', `${x * 14}deg`);
      inner.style.setProperty('--rx', `${-y * 10}deg`);
    });
    hero.addEventListener('pointerleave', () => {
      inner.style.setProperty('--ry', '0deg');
      inner.style.setProperty('--rx', '0deg');
    });
  }

  // Pinned horizontal section: vertical scroll moves the steps sideways.
  const how = document.querySelector('[data-hscroll]');
  const track = document.querySelector('[data-htrack]');
  const bar = document.querySelector('[data-hprogress]');
  let distance = 0;
  const PACE = 1.6; // scroll this many pixels down per pixel moved sideways
  const pinned = () => how && track && !reduce && innerWidth > 640;
  const measure = () => {
    if (!how || !track) return;
    if (!pinned()) {
      how.classList.add('static');
      how.style.height = '';
      track.style.transform = '';
      return;
    }
    how.classList.remove('static');
    distance = Math.max(0, track.scrollWidth - innerWidth);
    how.style.height = `${innerHeight + distance * PACE}px`;
  };

  const drifts = [...document.querySelectorAll('[data-drift]')];
  const grid = document.querySelector('.hero-grid');
  let ticking = false;
  const onScroll = () => {
    ticking = false;
    const y = scrollY;
    if (nav) nav.classList.toggle('solid', y > 40);
    if (!reduce && hero) {
      const h = hero.offsetHeight;
      if (y < h) {
        drifts.forEach(el => el.style.setProperty('--dy', `${y * parseFloat(el.dataset.drift)}px`));
        if (grid) grid.style.setProperty('--gy', `${y * 0.25}px`);
      }
    }
    if (pinned() && distance > 0) {
      const top = how.offsetTop;
      const p = Math.min(1, Math.max(0, (y - top) / (distance * PACE)));
      track.style.transform = `translate3d(${-p * distance}px,0,0)`;
      if (bar) bar.style.setProperty('--p', p.toFixed(3));
    }
  };
  addEventListener('scroll', () => {
    if (!ticking) { ticking = true; requestAnimationFrame(onScroll); }
  }, { passive: true });
  addEventListener('resize', () => { measure(); onScroll(); });
  addEventListener('load', () => { measure(); onScroll(); });
  measure();
  onScroll();
})();
