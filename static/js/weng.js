/* Weng, the owl guide: floating button, menu, questions and spotlight tours.
   Everything Weng knows lives in TOURS and ANSWERS below. answer() is the one place a
   language model could be plugged in later: it takes the question and returns answer objects. */
(() => {
  const root = document.querySelector('[data-weng]');
  const layer = document.querySelector('[data-tour-layer]');
  if (!root || !layer) return;

  const body = document.body;
  const page = body.dataset.page || '';
  const role = body.dataset.role || 'anon';
  const userId = body.dataset.user || '';
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const local = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } },
  };
  const session = {
    get(k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { sessionStorage.setItem(k, v); } catch (e) { /* private mode */ } },
    del(k) { try { sessionStorage.removeItem(k); } catch (e) { /* private mode */ } },
  };
  const toast = (t) => window.TM && TM.toast && TM.toast(t);

  const K = {
    hidden: 'tm-weng-hidden',
    sound: 'tm-weng-sound',
    hint: 'tm-weng-hint',
    full: 'tm-weng-full',
    done: `tm-weng-done-${userId || 'guest'}`,
    offered: `tm-weng-offered-${userId || 'guest'}`,
  };

  /* ---------------- What Weng says on each page ---------------- */
  const T = (tour) => `[data-tour="${tour}"]`;
  const TOURS = {
    landing: [
      { sel: T('land-hero'), text: 'Hi, I’m Weng. TutorMatch pairs you with a CIT-U classmate who already passed the subject you’re stuck on.' },
      { sel: T('land-roles'), text: 'Pick a side. Find a tutor if you want help, or become a tutor if you want to share what you know.' },
      { sel: '.lnav-links a[href="#how"]', text: 'How it works walks through the five steps, from searching to rating your tutor.' },
      { sel: T('land-create'), text: 'When you’re ready, create an account. It takes under a minute.' },
      { sel: '[data-menu]', text: 'The menu has every section, plus Log in and Create account. It takes under a minute to join.' },
    ],
    student_dashboard: [
      { sel: null, text: 'This is your dashboard. Everything you need today starts here.' },
      { sel: T('tiles'), text: 'These numbers count your sessions, your upcoming bookings and how much your understanding has grown.' },
      { sel: T('to-review'), text: 'Finished sessions waiting for your rating show up here. A short review helps the next student.' },
      { sel: T('upcoming'), text: 'Your next sessions, with the date, time and tutor.' },
      { sel: T('progress-card'), text: 'A quick look at your progress. Open My progress for the full report.' },
      { sel: T('checklist'), text: 'New here? This checklist gets you from zero to your first session.' },
      { sel: T('top-tutors'), text: 'Top-rated tutors right now. Every rating comes from a completed session.' },
      { sel: T('nav-tutors'), text: 'Find tutors is where you search by subject, day, rate and rating.' },
    ],
    tutor_dashboard: [
      { sel: null, text: 'This is your tutor dashboard. Requests, sessions and ratings all meet here.' },
      { sel: T('tiles'), text: 'Your numbers: pending requests, upcoming sessions, sessions taught and your average rating.' },
      { sel: T('requests'), text: 'New booking requests land here. Confirm or decline, and the student gets an email.' },
      { sel: T('to-log'), text: 'Sessions that ended and still need a log. Record the topics and the student’s understanding before and after.' },
      { sel: T('upcoming'), text: 'Your confirmed sessions, soonest first.' },
      { sel: T('performance'), text: 'How much your students improve, on average, across the sessions you logged.' },
      { sel: T('subjects-card'), text: 'The subjects you teach. Students find you through these.' },
      { sel: T('nav-availability'), text: 'Set your weekly hours in Availability so students can pick a free slot.' },
    ],
    tutor_list: [
      { sel: T('search'), text: 'Search tutors by name or subject.' },
      { sel: T('f-subject'), text: 'Narrow the list to one subject.' },
      { sel: T('f-day'), text: 'Only show tutors who are free on the days you choose.' },
      { sel: T('f-rate'), text: 'Set the most you want to pay per hour.' },
      { sel: T('f-rating'), text: 'Hide tutors below a minimum rating.' },
      { sel: T('sorts'), text: 'Sort by top rated, lowest rate or most sessions.' },
      { sel: T('tutor-grid'), text: 'Open a tutor to see their subjects, weekly hours and reviews, then book a slot.' },
    ],
    tutor_detail: role === 'tutor' ? [
      { sel: T('public-hero'), text: 'This is your public profile, exactly as students see it.' },
      { sel: null, text: 'Your subjects, weekly hours and reviews all appear here. Keep them current so students can book you.' },
    ] : [
      { sel: T('public-hero'), text: 'Here’s the tutor’s rate, rating and subjects.' },
      { sel: T('book-btn'), text: 'Book a session to pick a subject and one of their free weekly slots.' },
      { sel: null, text: 'Scroll down for their weekly hours and reviews from past students.' },
    ],
    booking_list: role === 'tutor' ? [
      { sel: T('booking-tabs'), text: 'Filter requests by status: pending, confirmed, completed and more.' },
      { sel: T('booking'), text: 'Each card shows the student, subject, date and time.' },
      { sel: T('status'), text: 'The status tells you where the booking stands.' },
      { sel: T('actions'), text: 'Confirm or decline here. After the session, mark it complete and log what you covered.' },
    ] : [
      { sel: T('booking-tabs'), text: 'Filter your bookings by status.' },
      { sel: T('booking'), text: 'Each card shows your tutor, subject, date and time.' },
      { sel: T('status'), text: 'Pending means your tutor hasn’t answered yet. You’ll get an email when they do.' },
      { sel: T('actions'), text: 'Edit or cancel a booking here. After a completed session, leave a rating.' },
    ],
    progress: [
      { sel: T('tiles'), text: 'Your totals: sessions, subjects, and how much your understanding grew.' },
      { sel: T('by-subject'), text: 'Each row is a subject. The dot on the left is where you started, the one on the right is where you are now.' },
      { sel: T('over-time'), text: 'This line follows your understanding session by session.' },
      { sel: null, text: 'Your tutor fills these numbers in after each session, so the report grows on its own.' },
    ],
    notifications: [
      { sel: T('notes'), text: 'Booking updates, confirmations and reminders arrive here, and by email too.' },
      { sel: null, text: 'Open one to jump to the booking. You can also mark them all as read.' },
    ],
    profile: [
      { sel: T('details'), text: 'Your account details. Your name and photo appear on every booking.' },
      { sel: T('edit-profile'), text: 'Edit profile changes your name, photo, contact details and bio.' },
      { sel: '[data-weng-pref]', text: 'And if you hide me, this is where you bring me back.' },
    ],
    profile_edit: [
      { sel: T('photo'), text: 'Add a photo. I crop it to a square for you.' },
      { sel: '.main form .row', text: 'Your name, as students and tutors will see it.' },
      { sel: '.main form button[type="submit"]', text: 'Save when you’re done.' },
    ],
    availability: [
      { sel: T('week'), text: 'Your weekly hours. Students can only book inside these slots.' },
      { sel: T('add-slot'), text: 'Add a day and a time range. Remove a slot any time.' },
    ],
    my_subjects: [
      { sel: T('subjects-form'), text: 'Tick the subjects you can teach. Students search by these.' },
    ],
    booking_create: [
      { sel: '.main form', text: 'Choose the subject, a free slot and how long you need.' },
      { sel: '.main form button[type="submit"]', text: 'Send the request. Your tutor confirms or declines, and you’ll get an email either way.' },
    ],
    booking_update: [
      { sel: '.main form', text: 'Change the subject, time or length while the booking is still pending.' },
    ],
    session_log: [
      { sel: '.main form', text: 'Record what you covered and the student’s understanding before and after, out of 10.' },
    ],
    review_create: [
      { sel: '.main form', text: 'Rate the session from one to five stars and add a short review for the next student.' },
    ],
  };

  /* Pages visited by the full tour, in order, for each role. */
  const FULL = {
    student: [['student_dashboard', '/dashboard/'], ['tutor_list', '/tutors/'], ['booking_list', '/bookings/'], ['progress', '/progress/'], ['notifications', '/notifications/'], ['profile', '/profile/']],
    tutor: [['tutor_dashboard', '/dashboard/'], ['booking_list', '/bookings/'], ['availability', '/availability/'], ['my_subjects', '/my-subjects/'], ['tutor_detail', `/tutors/${userId}/`], ['notifications', '/notifications/'], ['profile', '/profile/']],
  };

  /* ---------------- Questions ---------------- */
  const ANSWERS = [
    { id: 'book', roles: ['student', 'anon'], q: 'How do I book a session?', keys: 'book booking session schedule reserve slot request',
      a: 'Open Find tutors, choose a tutor, then press Book a session. Pick a subject and one of their free weekly slots. Your tutor confirms or declines, and you get an email either way.',
      link: ['/tutors/', 'Find tutors'] },
    { id: 'cancel', roles: ['student', 'tutor'], q: 'How do I cancel?', keys: 'cancel cancellation stop remove delete',
      a: 'Go to your bookings and press Cancel booking on a pending or confirmed session. Pending, declined and cancelled bookings can also be deleted from your list.',
      link: ['/bookings/', role === 'tutor' ? 'Booking requests' : 'My bookings'] },
    { id: 'edit', roles: ['student'], q: 'Can I change a booking?', keys: 'edit change reschedule move time date',
      a: 'Yes, while it’s still pending. Open My bookings and press Edit. Once the tutor confirms, cancel it and book again instead.',
      link: ['/bookings/', 'My bookings'] },
    { id: 'pay', roles: ['student', 'tutor', 'anon'], q: 'How do payments work?', keys: 'pay payment money price cost fee rate gcash cash',
      a: 'TutorMatch doesn’t handle money. You settle the tutor’s hourly rate directly with them, before or after the session.' },
    { id: 'progress', roles: ['student'], q: 'Where is my progress?', keys: 'progress report understanding improve score chart grow',
      a: 'After each session your tutor logs your understanding before and after, out of 10. My progress shows it by subject and over time.',
      link: ['/progress/', 'My progress'], tour: 'progress' },
    { id: 'review', roles: ['student'], q: 'How do I rate my tutor?', keys: 'rate rating review star feedback',
      a: 'Once your tutor marks a session complete, a Leave a review button appears on it in My bookings and on your dashboard.',
      link: ['/bookings/?status=completed', 'Completed bookings'] },
    { id: 'confirm', roles: ['tutor'], q: 'How do I confirm a request?', keys: 'confirm accept decline request approve reject',
      a: 'Open Booking requests and press Confirm or Decline on a pending request. The student gets an email and an in-app notice.',
      link: ['/bookings/?status=pending', 'Pending requests'] },
    { id: 'log', roles: ['tutor'], q: 'How do I log a session?', keys: 'log complete finish topics understanding record',
      a: 'After the session time, press Mark complete, then Log session. Add the topics you covered and the student’s understanding before and after, out of 10.',
      link: ['/bookings/?status=confirmed', 'Confirmed sessions'] },
    { id: 'hours', roles: ['tutor'], q: 'How do I set my hours?', keys: 'availability hours schedule time slot free day week',
      a: 'In Availability, add a day and a time range for each block you’re free. Students can only book inside these slots.',
      link: ['/availability/', 'Availability'], tour: 'availability' },
    { id: 'subjects', roles: ['tutor'], q: 'How do I add subjects?', keys: 'subject subjects teach course add',
      a: 'Open My subjects and tick everything you can teach. Students find you by subject.',
      link: ['/my-subjects/', 'My subjects'] },
    { id: 'rate', roles: ['tutor'], q: 'How do I change my rate?', keys: 'rate hourly price charge peso',
      a: 'Edit your profile and set your hourly rate, up to ₱1,000 per hour.',
      link: ['/profile/edit/', 'Edit profile'] },
    { id: 'photo', roles: ['student', 'tutor'], q: 'How do I add a photo?', keys: 'photo picture avatar image upload profile',
      a: 'Go to My profile, press Edit profile and choose an image. JPG, PNG or WebP up to 5 MB. It’s cropped to a square.',
      link: ['/profile/edit/', 'Edit profile'] },
    { id: 'email', roles: ['student', 'tutor'], q: 'Will I get emails?', keys: 'email mail notification notify alert message',
      a: 'Yes. You get an email and an in-app notice when a booking is requested, confirmed, declined, cancelled or completed.',
      link: ['/notifications/', 'Notifications'] },
    { id: 'find', roles: ['student', 'anon'], q: 'How do I find a good tutor?', keys: 'find search tutor good best top filter',
      a: 'In Find tutors, filter by subject, day, maximum rate and minimum rating, then sort by Top rated. Ratings come only from completed sessions.',
      link: ['/tutors/', 'Find tutors'], tour: 'tutor_list' },
    { id: 'become', roles: ['anon', 'student'], q: 'How do I become a tutor?', keys: 'become tutor teach join sign register',
      a: 'Create an account and choose I want to tutor. Then add your subjects, weekly hours and rate.',
      link: ['/register/?role=tutor', 'Become a tutor'] },
    { id: 'theme', roles: ['student', 'tutor', 'anon'], q: 'Can I use dark mode?', keys: 'dark light theme mode night colour color',
      a: 'Yes. Use the sun and moon button in the sidebar, or in the top bar on the home page. TutorMatch remembers your choice.' },
    { id: 'weng', roles: ['student', 'tutor', 'anon'], q: 'How do I hide Weng?', keys: 'hide weng owl guide assistant remove',
      a: 'Press Hide Weng at the bottom of this menu. You can bring me back from My profile.' },
  ];
  const mine = ANSWERS.filter((x) => x.roles.includes(role));
  const CHIPS = { student: ['book', 'cancel', 'pay', 'progress', 'review'], tutor: ['confirm', 'log', 'hours', 'cancel', 'pay'], anon: ['book', 'become', 'pay', 'find'] }[role] || [];

  const STOP = new Set('how what where when why who can does the and for you your are with this that there want need get use from about'.split(' '));
  const words = (s) => s.toLowerCase().replace(/[^a-z0-9₱ ]+/g, ' ').split(/\s+/).filter((w) => w.length > 2 && !STOP.has(w));
  /* Swap this for a call to a language model later; keep the return shape. */
  const answer = (query) => {
    const qs = words(query);
    if (!qs.length) return [];
    return mine.map((x) => {
      const hay = words(`${x.q} ${x.keys}`);
      const score = qs.reduce((n, w) => n + (hay.some((h) => h === w) ? 3 : hay.some((h) => h.startsWith(w) || w.startsWith(h)) ? 1 : 0), 0);
      return { x, score };
    }).filter((r) => r.score > 0).sort((a, b) => b.score - a.score)
      .filter((r, i, all) => i === 0 || r.score >= all[0].score * 0.75).slice(0, 2).map((r) => r.x);
  };

  /* ---------------- Floating button and menu ---------------- */
  const btn = $('[data-weng-btn]', root);
  const menu = $('[data-weng-menu]', root);
  const hint = $('[data-weng-hint]', root);
  const views = $$('[data-view]', menu);
  const q = $('[data-weng-q]', menu);
  const chips = $('[data-weng-chips]', menu);
  const out = $('[data-weng-answer]', menu);
  const soundBtn = $('[data-weng-action="sound"]', menu);
  const isHidden = () => local.get(K.hidden) === '1';
  let soundOn = local.get(K.sound) !== '0';

  const showView = (name) => {
    views.forEach((v) => { v.hidden = v.dataset.view !== name; });
    if (name === 'ask') q.focus(); else $('.weng-opt', menu).focus();
  };
  const openMenu = () => {
    closeHint();
    menu.hidden = false;
    btn.setAttribute('aria-expanded', 'true');
    showView('home');
  };
  const closeMenu = (focusBtn = true) => {
    if (menu.hidden) return;
    menu.hidden = true;
    btn.setAttribute('aria-expanded', 'false');
    if (focusBtn) btn.focus();
  };
  let hintTimer;
  const closeHint = () => { hint.hidden = true; clearTimeout(hintTimer); };
  const showHint = (text, action) => {
    if (!menu.hidden || isHidden() || !layer.hidden) return;
    const span = $('span', hint);
    span.textContent = text;
    $$('[data-hint-go]', hint).forEach((b) => b.remove());
    if (action) {
      const go = document.createElement('button');
      go.type = 'button';
      go.className = 'btn sm';
      go.dataset.hintGo = '';
      go.textContent = action[0];
      go.addEventListener('click', () => { closeHint(); action[1](); });
      span.after(go);
    }
    hint.hidden = false;
    clearTimeout(hintTimer);
    hintTimer = setTimeout(closeHint, 12000);
  };

  const setSound = (on) => {
    soundOn = on;
    local.set(K.sound, on ? '1' : '0');
    soundBtn.setAttribute('aria-pressed', String(on));
    $('[data-sound-label]', soundBtn).textContent = on ? 'Sound on' : 'Sound off';
    if (!on) hush();
  };
  const setHidden = (hidden) => {
    local.set(K.hidden, hidden ? '1' : '0');
    root.hidden = hidden;
    if (hidden) { closeMenu(false); closeHint(); }
    $$('[data-weng-pref]').forEach((b) => { b.textContent = hidden ? 'Show Weng' : 'Hide Weng'; });
  };

  const renderAnswers = (list, query) => {
    out.textContent = '';
    if (!list.length) {
      const p = document.createElement('p');
      p.className = 'none';
      p.textContent = query ? 'I don’t know that one yet. Try one of the questions above, or a word like booking, payment or progress.' : '';
      out.append(p);
      return;
    }
    list.forEach((x) => {
      const box = document.createElement('div');
      box.className = 'qa';
      const b = document.createElement('b');
      b.textContent = x.q;
      const p = document.createElement('p');
      p.textContent = x.a;
      box.append(b, p);
      if (x.link || (x.tour && TOURS[x.tour])) {
        const row = document.createElement('div');
        row.className = 'btn-row';
        if (x.link && role !== 'anon' || (x.link && x.link[0].startsWith('/register'))) {
          const a = document.createElement('a');
          a.className = 'btn sm secondary';
          a.href = x.link[0];
          a.textContent = x.link[1];
          row.append(a);
        }
        if (x.tour && x.tour === page) {
          const t = document.createElement('button');
          t.type = 'button';
          t.className = 'btn sm';
          t.textContent = 'Show me';
          t.addEventListener('click', () => { closeMenu(false); startTour(page); });
          row.append(t);
        }
        if (row.children.length) box.append(row);
      }
      out.append(box);
    });
  };

  CHIPS.forEach((id) => {
    const x = mine.find((m) => m.id === id);
    if (!x) return;
    const c = document.createElement('button');
    c.type = 'button';
    c.textContent = x.q;
    c.addEventListener('click', () => { q.value = x.q; renderAnswers([x], x.q); });
    chips.append(c);
  });
  let qTimer;
  q.addEventListener('input', () => {
    clearTimeout(qTimer);
    qTimer = setTimeout(() => renderAnswers(answer(q.value), q.value.trim()), 180);
  });
  q.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); renderAnswers(answer(q.value), q.value.trim()); } });

  const fullList = FULL[role];
  const fullBtn = $('[data-weng-action="full"]', menu);
  if (!fullList) fullBtn.hidden = true;
  else $('[data-full-desc]', fullBtn).textContent = `All ${fullList.length} pages, one after another`;
  if (!TOURS[page]) $('[data-weng-action="page"]', menu).hidden = true;

  menu.addEventListener('click', (e) => {
    const a = e.target.closest('[data-weng-action]');
    if (!a) return;
    const act = a.dataset.wengAction;
    if (act === 'page') { closeMenu(false); startTour(page); }
    else if (act === 'full') { closeMenu(false); startFull(); }
    else if (act === 'ask') showView('ask');
    else if (act === 'home') showView('home');
    else if (act === 'sound') setSound(!soundOn);
    else if (act === 'hide') { setHidden(true); toast('Weng is hidden. Bring Weng back from My profile.'); }
  });
  btn.addEventListener('click', () => (menu.hidden ? openMenu() : closeMenu()));
  $('[data-weng-close]', menu).addEventListener('click', () => closeMenu());
  $('[data-weng-hint-close]', hint).addEventListener('click', closeHint);
  root.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !menu.hidden) { e.stopPropagation(); closeMenu(); } });
  document.addEventListener('click', (e) => { if (!menu.hidden && !root.contains(e.target)) closeMenu(false); });

  $$('[data-weng-pref]').forEach((b) => b.addEventListener('click', () => {
    const hide = !isHidden();
    setHidden(hide);
    toast(hide ? 'Weng is hidden.' : 'Weng is back in the corner.');
  }));
  setSound(soundOn);
  setHidden(isHidden());

  /* ---------------- Voice ----------------
     Every tour line is a recorded clip in static/audio/weng/, named by voiceId(text).
     After changing a line's text, record it again: scripts/weng_voice.py lists the clips
     that are missing. A line without a clip is shown silently. */
  const voiceBase = root.dataset.voice || '';
  const voiceId = (text) => {
    let h = 0x811c9dc5;
    for (const ch of text) { h ^= ch.codePointAt(0); h = Math.imul(h, 0x01000193) >>> 0; }
    return h.toString(16).padStart(8, '0');
  };
  const clipUrl = (text) => `${voiceBase}${voiceId(text)}.mp3`;
  const clip = typeof Audio === 'function' ? new Audio() : null;
  const early = typeof Audio === 'function' ? new Audio() : null;
  if (clip) clip.preload = 'auto';
  if (early) early.preload = 'auto';
  let afterClip = null;
  const finishClip = () => { const f = afterClip; afterClip = null; if (f) f(); };
  if (clip) { clip.addEventListener('ended', finishClip); clip.addEventListener('error', finishClip); }
  const hush = () => { if (clip && !clip.paused) clip.pause(); finishClip(); };
  const say = (text, done) => {
    if (!clip || !voiceBase || !soundOn) return false;
    afterClip = null;
    if (!clip.paused) clip.pause();
    afterClip = done;
    clip.src = clipUrl(text);
    const playing = clip.play();
    if (playing && playing.catch) playing.catch(finishClip);
    return true;
  };
  /* Load the next line while this one plays, so there is no gap on slow phones. */
  const warm = (text) => { if (early && voiceBase && soundOn && text) early.src = clipUrl(text); };

  /* ---------------- Tour ---------------- */
  const spot = $('[data-tour-spot]', layer);
  const bubble = $('[data-tour-bubble]', layer);
  const textEl = $('[data-tour-text]', layer);
  const live = $('[data-tour-live]', layer);
  const count = $('[data-tour-count]', layer);
  const backBtn = $('[data-tour-back]', layer);
  const nextBtn = $('[data-tour-next]', layer);
  const skipBtn = $('[data-tour-skip]', layer);
  let steps = [];
  let idx = 0;
  let tourId = '';
  let full = null; // { i } while a full tour is running
  let lastFocus = null;
  let typer = 0;
  let target = null;

  const visible = (el) => {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden';
  };
  /* The same anchor can exist twice (sidebar on wide screens, tab bar on phones): use the one on screen. */
  const pick = (sel) => $$(sel).find(visible) || null;
  const doneSet = () => { try { return new Set(JSON.parse(local.get(K.done) || '[]')); } catch (e) { return new Set(); } };
  const markDone = (id) => { const s = doneSet(); s.add(id); local.set(K.done, JSON.stringify([...s])); };

  const place = () => {
    if (layer.hidden) return;
    const pad = 8;
    const vw = innerWidth;
    const vh = innerHeight;
    if (!target) {
      spot.classList.add('none');
      bubble.style.left = `${Math.max(16, (vw - bubble.offsetWidth) / 2)}px`;
      bubble.style.top = `${Math.max(16, (vh - bubble.offsetHeight) / 2)}px`;
      return;
    }
    spot.classList.remove('none');
    const r = target.getBoundingClientRect();
    const top = Math.max(4, r.top - pad);
    const left = Math.max(4, r.left - pad);
    const w = Math.min(vw - 8, r.width + pad * 2);
    const h = Math.min(vh - 8, r.height + pad * 2);
    Object.assign(spot.style, { top: `${top}px`, left: `${left}px`, width: `${w}px`, height: `${h}px` });
    const bw = bubble.offsetWidth;
    const bh = bubble.offsetHeight;
    let bt = top + h + 14;
    if (bt + bh > vh - 16) bt = top - bh - 14;
    if (bt < 16) bt = Math.min(vh - bh - 16, Math.max(16, top + 16));
    let bl = left + w / 2 - bw / 2;
    if (left + w + bw + 28 < vw && h > vh * 0.5) { bl = left + w + 14; bt = Math.max(16, Math.min(vh - bh - 16, top)); }
    bubble.style.left = `${Math.max(16, Math.min(vw - bw - 16, bl))}px`;
    bubble.style.top = `${bt}px`;
  };
  let raf = 0;
  const onMove = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(place); };

  const bring = (el) => new Promise((res) => {
    if (!el) return res();
    const r = el.getBoundingClientRect();
    const small = innerWidth <= 640;
    const fits = r.top >= 72 && r.bottom <= innerHeight * (small ? 0.55 : 0.85);
    const nav = el.closest('[data-nav-list], .side');
    if (nav && nav.scrollWidth > nav.clientWidth) el.scrollIntoView({ block: 'nearest', inline: 'center', behavior: reduce ? 'auto' : 'smooth' });
    if (!fits && getComputedStyle(el).position !== 'fixed' && !el.closest('.lnav, .tabbar, .mbar')) {
      const y = scrollY + r.top - (small ? innerHeight * 0.18 : Math.max(80, (innerHeight - r.height) / 2.4));
      scrollTo({ top: Math.max(0, y), behavior: reduce ? 'auto' : 'smooth' });
      setTimeout(res, reduce ? 0 : 420);
    } else setTimeout(res, nav && !reduce ? 250 : 0);
  });

  const typeOut = (text) => {
    clearInterval(typer);
    bubble.classList.add('talking');
    const stopTalk = () => bubble.classList.remove('talking');
    const spoke = say(text, stopTalk);
    if (reduce) { textEl.textContent = text; if (!spoke) stopTalk(); return; }
    let i = 0;
    textEl.textContent = '';
    typer = setInterval(() => {
      i += 2;
      textEl.textContent = text.slice(0, i);
      if (i >= text.length) { clearInterval(typer); textEl.textContent = text; if (!spoke) stopTalk(); }
    }, 22);
  };

  const show = async (i) => {
    idx = i;
    const s = steps[i];
    target = s.sel ? pick(s.sel) : null;
    const last = i === steps.length - 1;
    const morePages = full && full.i < fullList.length - 1;
    count.textContent = full ? `Page ${full.i + 1} of ${fullList.length}, step ${i + 1} of ${steps.length}` : `Step ${i + 1} of ${steps.length}`;
    count.parentElement.classList.toggle('wide', !!full);
    backBtn.disabled = i === 0;
    nextBtn.textContent = last ? (morePages ? 'Next page' : 'Done') : 'Next';
    live.textContent = s.text;
    hush();
    await bring(target);
    if (layer.hidden || idx !== i) return;
    place();
    /* Cards may still be sliding in from the reveal animation; settle the spotlight once it lands. */
    setTimeout(onMove, 450);
    setTimeout(onMove, 1000);
    typeOut(s.text);
    if (steps[i + 1]) warm(steps[i + 1].text);
  };

  const keys = (e) => {
    if (layer.hidden) return;
    if (e.key === 'Escape') { e.preventDefault(); endTour(false); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); next(); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); if (idx > 0) show(idx - 1); }
    else if (e.key === 'Tab') {
      const f = $$('button:not([disabled])', bubble);
      const first = f[0];
      const lastB = f[f.length - 1];
      if (e.shiftKey && (document.activeElement === first || document.activeElement === bubble)) { e.preventDefault(); lastB.focus(); }
      else if (!e.shiftKey && document.activeElement === lastB) { e.preventDefault(); first.focus(); }
      else if (!bubble.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
    }
  };

  const startTour = (id, fullState = null) => {
    const list = (TOURS[id] || []).filter((s) => !s.sel || pick(s.sel));
    if (!list.length) { toast('There’s nothing to show on this page yet.'); return; }
    closeMenu(false);
    closeHint();
    steps = list;
    tourId = id;
    full = fullState;
    lastFocus = document.activeElement;
    layer.hidden = false;
    document.documentElement.classList.add('touring');
    addEventListener('resize', onMove);
    addEventListener('scroll', onMove, true);
    document.addEventListener('keydown', keys, true);
    bubble.focus({ preventScroll: true });
    show(0);
  };

  const endTour = (completed) => {
    if (layer.hidden) return;
    clearInterval(typer);
    hush();
    layer.hidden = true;
    bubble.classList.remove('talking');
    document.documentElement.classList.remove('touring');
    removeEventListener('resize', onMove);
    removeEventListener('scroll', onMove, true);
    document.removeEventListener('keydown', keys, true);
    if (completed) markDone(tourId);
    if (!completed && full) session.del(K.full);
    if (completed && full && full.i >= fullList.length - 1) {
      session.del(K.full);
      markDone('full');
      toast('That’s the full tour. Ask me anything from the owl button.');
    }
    full = null;
    if (lastFocus && document.contains(lastFocus)) lastFocus.focus({ preventScroll: true });
  };

  const next = () => {
    if (idx < steps.length - 1) { show(idx + 1); return; }
    if (full && full.i < fullList.length - 1) {
      const n = full.i + 1;
      markDone(tourId);
      session.set(K.full, JSON.stringify({ i: n }));
      hush();
      location.href = fullList[n][1];
      return;
    }
    endTour(true);
  };

  const startFull = () => {
    if (!fullList) return;
    const here = fullList.findIndex(([p]) => p === page);
    if (here === 0) { session.set(K.full, JSON.stringify({ i: 0 })); startTour(page, { i: 0 }); return; }
    session.set(K.full, JSON.stringify({ i: 0 }));
    location.href = fullList[0][1];
  };

  nextBtn.addEventListener('click', next);
  backBtn.addEventListener('click', () => idx > 0 && show(idx - 1));
  skipBtn.addEventListener('click', () => endTour(false));
  textEl.addEventListener('click', () => { clearInterval(typer); textEl.textContent = steps[idx].text; });

  /* ---------------- On load ---------------- */
  let resumed = false;
  try {
    const st = JSON.parse(session.get(K.full) || 'null');
    if (st && fullList && fullList[st.i] && fullList[st.i][0] === page && !(page === 'tutor_detail' && location.pathname !== fullList[st.i][1])) {
      resumed = true;
      setTimeout(() => startTour(page, st), 500);
    } else if (st) session.del(K.full);
  } catch (e) { session.del(K.full); }

  if (!resumed && !isHidden()) {
    const dash = page === 'student_dashboard' || page === 'tutor_dashboard';
    if (dash && userId && !local.get(K.offered) && !doneSet().has(page)) {
      local.set(K.offered, '1');
      session.set(K.hint, '1');
      setTimeout(() => showHint(`Hi ${body.dataset.name || 'there'}, I’m Weng. Want a quick tour?`, ['Show me', () => startTour(page)]), 1400);
    } else if (!session.get(K.hint)) {
      setTimeout(() => {
        if (session.get(K.hint)) return;
        session.set(K.hint, '1');
        showHint('Not sure what to do? Click me.');
      }, 8000);
    }
  }
})();
