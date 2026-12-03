/* My progress: "Over time" line chart. Two series (before, after) on one 0 to 10 axis,
   a crosshair tooltip on hover or arrow keys, subject filter chips and a draw-in on first view. */
(() => {
  const host = document.querySelector('[data-lc]');
  const src = document.getElementById('progress-data');
  if (!host || !src) return;
  const all = JSON.parse(src.textContent);
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const NS = 'http://www.w3.org/2000/svg';
  const el = (tag, attrs = {}, parent) => {
    const n = document.createElementNS(NS, tag);
    Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v));
    if (parent) parent.append(n);
    return n;
  };
  const fmt = (iso, withYear) => new Date(`${iso}T00:00:00`).toLocaleDateString('en-US', withYear ? { month: 'short', day: 'numeric', year: 'numeric' } : { month: 'short', day: 'numeric' });

  const tip = document.createElement('div');
  tip.className = 'lc-tip';
  tip.hidden = true;
  tip.setAttribute('aria-hidden', 'true');
  const live = document.createElement('p');
  live.className = 'sr-only';
  live.setAttribute('aria-live', 'polite');
  host.append(tip, live);

  let data = all;
  let svg;
  let sel = -1;
  let geo = null;
  let drawn = false;

  const render = (animate) => {
    if (svg) svg.remove();
    const W = Math.max(280, host.clientWidth);
    const small = W < 520;
    const H = small ? 220 : 280;
    const m = { t: 12, r: small ? 16 : 64, b: 30, l: 28 };
    const iw = W - m.l - m.r;
    const ih = H - m.t - m.b;
    const n = data.length;
    const x = (i) => m.l + (n === 1 ? iw / 2 : (i * iw) / (n - 1));
    const y = (v) => m.t + ih - (v / 10) * ih;
    geo = { x, y, m, W, H };

    svg = el('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: 'img', tabindex: '0',
      'aria-label': `Understanding before and after for ${n} session${n === 1 ? '' : 's'}, out of 10. Use the left and right arrow keys to read each session.` });
    host.prepend(svg);

    const grid = el('g', { class: 'grid' }, svg);
    const axis = el('g', { class: 'axis', 'aria-hidden': 'true' }, svg);
    for (let v = 0; v <= 10; v += 2) {
      el('line', { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }, grid);
      const t = el('text', { x: m.l - 8, y: y(v) + 4, 'text-anchor': 'end' }, axis);
      t.textContent = v;
    }
    /* Date labels: first, last and evenly spaced in between, never crowded. */
    const maxLabels = Math.max(2, Math.floor(iw / 72));
    const step = Math.max(1, Math.ceil((n - 1) / (maxLabels - 1)));
    data.forEach((d, i) => {
      const keep = i === n - 1 || (i % step === 0 && (i === 0 || n - 1 - i >= step * 0.6));
      if (!keep) return;
      const anchor = n === 1 ? 'middle' : i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle';
      const t = el('text', { x: x(i), y: H - 8, 'text-anchor': anchor }, axis);
      t.textContent = fmt(d.date);
    });

    const cross = el('line', { class: 'cross', y1: m.t, y2: m.t + ih, x1: -10, x2: -10, opacity: 0 }, svg);
    const series = [['a', 'after'], ['b', 'before']].map(([cls, key]) => {
      const g = el('g', { class: `series ${cls}` }, svg);
      const pts = data.map((d, i) => [x(i), y(d[key])]);
      /* The band between the two lines is the gain, washed in the after colour. */
      if (cls === 'a' && n > 1) {
        const back = data.map((d, i) => [x(i), y(d.before)]).reverse();
        el('path', { class: 'wash', d: `M${pts.map((p) => p.join(',')).join('L')}L${back.map((p) => p.join(',')).join('L')}Z` }, g);
      }
      let path = null;
      if (n > 1) path = el('path', { d: `M${pts.map((p) => p.join(',')).join('L')}` }, g);
      const dots = pts.map(([cx, cy]) => el('circle', { cx, cy, r: n > 24 ? 3 : 4 }, g));
      return { g, path, dots, key, last: pts[n - 1] };
    });
    /* Direct labels at the right end, only when they don't collide; the legend always carries identity. */
    if (!small && Math.abs(series[0].last[1] - series[1].last[1]) >= 16) {
      const end = el('g', { class: 'end', 'aria-hidden': 'true' }, svg);
      series.forEach((s) => {
        const t = el('text', { x: s.last[0] + 10, y: s.last[1] + 4 }, end);
        t.textContent = s.key === 'after' ? 'After' : 'Before';
      });
    }
    geo.cross = cross;
    geo.series = series;

    if (animate && !reduce) {
      series.forEach((s, k) => {
        if (s.path) {
          const len = s.path.getTotalLength();
          s.path.style.strokeDasharray = `${len}`;
          s.path.style.strokeDashoffset = `${len}`;
          s.path.getBoundingClientRect();
          s.path.style.transition = `stroke-dashoffset .9s cubic-bezier(.2,.7,.2,1) ${k * 120}ms`;
          s.path.style.strokeDashoffset = '0';
        }
        s.dots.forEach((c, i) => {
          c.style.opacity = '0';
          c.style.transition = `opacity .25s ${k * 120 + (n > 1 ? (i / (n - 1)) * 800 : 0)}ms`;
          requestAnimationFrame(() => { c.style.opacity = '1'; });
        });
      });
      const wash = svg.querySelector('.wash');
      if (wash) { wash.style.opacity = '0'; wash.style.transition = 'opacity .6s .6s'; requestAnimationFrame(() => { wash.style.opacity = ''; }); }
    }

    svg.addEventListener('pointermove', (e) => {
      const r = svg.getBoundingClientRect();
      const px = ((e.clientX - r.left) / r.width) * W;
      let best = 0;
      data.forEach((d, i) => { if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i; });
      show(best, false);
    });
    svg.addEventListener('pointerleave', hide);
    svg.addEventListener('blur', hide);
    svg.addEventListener('focus', () => show(sel < 0 ? n - 1 : Math.min(sel, n - 1), true));
    svg.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault();
        const nx = Math.max(0, Math.min(n - 1, (sel < 0 ? n - 1 : sel) + (e.key === 'ArrowRight' ? 1 : -1)));
        show(nx, true);
      } else if (e.key === 'Escape') hide();
    });
    if (sel >= n) sel = -1;
  };

  const show = (i, announce) => {
    sel = i;
    const d = data[i];
    const { x, y, W, cross, series } = geo;
    cross.setAttribute('x1', x(i));
    cross.setAttribute('x2', x(i));
    cross.setAttribute('opacity', 1);
    series.forEach((s) => s.dots.forEach((c, k) => c.setAttribute('r', k === i ? 6 : (data.length > 24 ? 3 : 4))));
    tip.innerHTML = '';
    const b = document.createElement('b');
    b.textContent = d.subject;
    const sub = document.createElement('small');
    sub.textContent = `${fmt(d.date, true)}, with ${d.tutor}`;
    const row = (cls, label, v) => {
      const k = document.createElement('div');
      k.className = 'k';
      const dot = document.createElement('i');
      dot.style.background = `var(--c-${cls})`;
      const em = document.createElement('em');
      em.textContent = v;
      k.append(dot, label, em);
      return k;
    };
    tip.append(b, sub, row('before', 'Before', d.before), row('after', 'After', d.after));
    if (d.topics) { const t = document.createElement('small'); t.textContent = d.topics; tip.append(t); }
    tip.hidden = false;
    const scale = svg.getBoundingClientRect().width / W;
    const tw = tip.offsetWidth;
    let left = x(i) * scale + 14;
    if (left + tw > host.clientWidth) left = x(i) * scale - tw - 14;
    tip.style.transform = `translate(${Math.max(0, left)}px, ${Math.max(0, y(Math.max(d.before, d.after)) * scale - 20)}px)`;
    if (announce) live.textContent = `${d.subject}, ${fmt(d.date, true)}: before ${d.before}, after ${d.after}.`;
  };
  const hide = () => {
    if (!geo) return;
    tip.hidden = true;
    geo.cross.setAttribute('opacity', 0);
    geo.series.forEach((s) => s.dots.forEach((c) => c.setAttribute('r', data.length > 24 ? 3 : 4)));
  };

  /* Draw in the first time the chart scrolls into view. */
  render(false);
  if ('IntersectionObserver' in window && !reduce) {
    const hidden = svg;
    hidden.style.visibility = 'hidden';
    const io = new IntersectionObserver((es) => {
      if (es.some((e) => e.isIntersecting) && !drawn) { drawn = true; io.disconnect(); render(true); }
    }, { threshold: 0.3 });
    io.observe(host);
  }

  let rw = host.clientWidth;
  let t;
  addEventListener('resize', () => {
    clearTimeout(t);
    t = setTimeout(() => { if (host.clientWidth !== rw) { rw = host.clientWidth; hide(); render(false); } }, 120);
  });

  document.querySelectorAll('[data-lc-chips] button').forEach((b, _, list) => b.addEventListener('click', () => {
    list.forEach((o) => o.setAttribute('aria-pressed', String(o === b)));
    const s = b.dataset.subject;
    data = s ? all.filter((d) => d.subject === s) : all;
    sel = -1;
    hide();
    render(true);
  }));
})();
