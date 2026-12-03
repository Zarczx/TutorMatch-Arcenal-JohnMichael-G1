const EYE='<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
const EYEOFF='<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17.9 17.9A10.9 10.9 0 0 1 12 19C5.5 19 2 12 2 12a18 18 0 0 1 4.1-5.2M9.9 5.1A9.7 9.7 0 0 1 12 5c6.5 0 10 7 10 7a18 18 0 0 1-2.2 3.2M1 1l22 22"/></svg>';
// Add a show/hide eye button to every password input
document.querySelectorAll('input[type=password]').forEach(input => {
  const wrap = document.createElement('div');
  wrap.className = 'fld';
  input.parentNode.insertBefore(wrap, input);
  wrap.appendChild(input);
  const btn = document.createElement('button');
  btn.type = 'button'; btn.className = 'eye'; btn.innerHTML = EYE;
  btn.setAttribute('aria-label', 'Show password');
  btn.onclick = () => {
    const hide = input.type === 'password';
    input.type = hide ? 'text' : 'password';
    btn.innerHTML = hide ? EYEOFF : EYE;
    btn.setAttribute('aria-label', hide ? 'Hide password' : 'Show password');
  };
  wrap.appendChild(btn);
});

/* ---------- Motion and interaction ---------- */
(() => {
  document.documentElement.classList.remove('no-js');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const finePointer = matchMedia('(hover: hover) and (pointer: fine)').matches;

  // Reveal on scroll: each element animates in once.
  const io = 'IntersectionObserver' in window && !reduce
    ? new IntersectionObserver(entries => entries.forEach(e => {
        if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); }
      }), { threshold: 0.12, rootMargin: '0px 0px -40px 0px' })
    : null;
  document.querySelectorAll('[data-reveal], .meter, [data-count]').forEach(el => {
    if (io) io.observe(el); else el.classList.add('is-in');
  });

  // Count up numbers when they appear.
  const countUp = el => {
    const target = parseFloat(el.dataset.count);
    if (isNaN(target) || reduce) return;
    const decimals = (el.dataset.count.split('.')[1] || '').length;
    const start = performance.now(), dur = 900;
    const tick = now => {
      const p = Math.min(1, (now - start) / dur), eased = 1 - Math.pow(1 - p, 3);
      el.textContent = (target * eased).toFixed(decimals);
      if (p < 1) requestAnimationFrame(tick);
    };
    el.textContent = (0).toFixed(decimals);
    requestAnimationFrame(tick);
  };
  if (io && !reduce) {
    const co = new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting) { countUp(e.target); co.unobserve(e.target); }
    }), { threshold: 0.5 });
    document.querySelectorAll('[data-count]').forEach(el => co.observe(el));
  }

  // 3D tilt that follows the pointer, with a soft glare.
  if (finePointer && !reduce) {
    document.querySelectorAll('[data-tilt]').forEach(card => {
      const max = parseFloat(card.dataset.tilt) || 6;
      if (!card.querySelector('.glare')) card.insertAdjacentHTML('beforeend', '<span class="glare" aria-hidden="true"></span>');
      let raf = 0;
      card.addEventListener('pointermove', e => {
        cancelAnimationFrame(raf);
        raf = requestAnimationFrame(() => {
          const r = card.getBoundingClientRect();
          const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
          card.classList.add('tilting');
          card.style.transform = `perspective(900px) rotateX(${(0.5 - y) * max}deg) rotateY(${(x - 0.5) * max}deg) translateZ(0)`;
          card.style.setProperty('--gx', `${x * 100}%`);
          card.style.setProperty('--gy', `${y * 100}%`);
        });
      });
      card.addEventListener('pointerleave', () => {
        cancelAnimationFrame(raf);
        card.classList.remove('tilting');
        card.style.transform = '';
      });
    });
  }

  // Horizontal sliders: buttons, drag with the mouse, and vertical wheel to sideways scroll.
  document.querySelectorAll('[data-slider]').forEach(root => {
    const track = root.querySelector('.slider-track');
    const prev = root.querySelector('[data-prev]'), next = root.querySelector('[data-next]');
    if (!track) return;
    const step = () => (track.firstElementChild ? track.firstElementChild.getBoundingClientRect().width + 14 : 300);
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
      if (e.pointerType !== 'mouse' || e.button !== 0) return;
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

  // Booking form: choosing a tutor's free slot fills in the next matching date and time.
  document.querySelectorAll('[data-pick-slot]').forEach(btn => {
    btn.addEventListener('click', () => {
      const date = document.getElementById('id_date'), time = document.getElementById('id_start_time');
      if (!date || !time) return;
      const want = parseInt(btn.dataset.day, 10); // 1 = Monday ... 7 = Sunday
      const d = new Date(); d.setHours(0, 0, 0, 0);
      const [h, m] = btn.dataset.start.split(':').map(Number);
      for (let i = 0; i < 15; i++) {
        const iso = d.getDay() === 0 ? 7 : d.getDay();
        const later = i > 0 || (h * 60 + m) > (new Date().getHours() * 60 + new Date().getMinutes());
        if (iso === want && later) break;
        d.setDate(d.getDate() + 1);
      }
      const pad = n => String(n).padStart(2, '0');
      date.value = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
      time.value = btn.dataset.start;
      [date, time].forEach(el => { el.dispatchEvent(new Event('change')); });
      document.querySelectorAll('[data-pick-slot]').forEach(b => b.setAttribute('aria-pressed', b === btn));
      time.focus();
    });
  });

  // Star rating input: say what the chosen rating means.
  const words = { 1: 'Poor', 2: 'Fair', 3: 'Good', 4: 'Very good', 5: 'Excellent' };
  document.querySelectorAll('.star-input').forEach(group => {
    const out = document.querySelector(group.dataset.out);
    group.addEventListener('change', e => { if (out) out.textContent = `${e.target.value} of 5: ${words[e.target.value]}`; });
  });
})();
