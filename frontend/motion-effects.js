const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

const magneticTargets = [];
let magneticListening = false;

function bindMagnetic(el, intensity = 0.2, range = 200) {
  if (reduced || !el || el.dataset.magneticBound) return;
  el.dataset.magneticBound = '1';
  el.classList.add('magnetic-ready');
  // Wrap plain button text in a span once for nested inner-label magnetic motion.
  let inner = el.querySelector('.magnetic-inner');
  if (!inner && el.childElementCount === 0 && el.textContent.trim()) {
    inner = document.createElement('span');
    inner.className = 'magnetic-inner';
    inner.textContent = el.textContent;
    el.textContent = '';
    el.appendChild(inner);
  }
  magneticTargets.push({ el, inner, intensity, range });
  if (!magneticListening) {
    magneticListening = true;
    let magRaf = 0;
    let lastEvent = null;
    document.addEventListener('pointermove', e => {
      lastEvent = e;
      if (magRaf) return;
      magRaf = requestAnimationFrame(() => {
        magRaf = 0;
        const ev = lastEvent;
        if (!ev) return;
        for (const item of magneticTargets) {
          if (!item.el.isConnected) continue;
          const r = item.el.getBoundingClientRect();
          if (!r.width || !r.height) continue;
          const dx = ev.clientX - (r.left + r.width / 2);
          const dy = ev.clientY - (r.top + r.height / 2);
          const dist = Math.hypot(dx, dy);
          if (dist <= item.range) {
            const factor = (1 - dist / item.range) * item.intensity;
            item.el.style.transform = `translate3d(${(dx * factor).toFixed(1)}px, ${(dy * factor).toFixed(1)}px, 0)`;
            if (item.inner) {
              const innerFactor = factor * 0.5;
              item.inner.style.transform = `translate3d(${(dx * innerFactor).toFixed(1)}px, ${(dy * innerFactor).toFixed(1)}px, 0)`;
            }
          } else if (item.el.style.transform) {
            item.el.style.transform = '';
            if (item.inner) item.inner.style.transform = '';
          }
        }
      });
    }, { passive: true });
  }
  el.addEventListener('blur', () => {
    el.style.transform = '';
    if (inner) inner.style.transform = '';
  });
}

function applyTextEffectPerChar(el) {
  if (!el || el.dataset.textEffectDone) return;
  el.dataset.textEffectDone = '1';
  if (el.matches('.dash-hero h2')) {
    el.querySelectorAll('em, span').forEach(node => {
      if (/\b3\.\s/.test(node.textContent) && !node.querySelector('br')) {
        node.innerHTML = node.innerHTML.replace(/\s+(3\.\s)/, '<br>$1');
      }
    });
  }
  if (reduced) return;
  let idx = 0;
  const walk = node => {
    if (node.nodeType === Node.TEXT_NODE) {
      const frag = document.createDocumentFragment();
      const parts = node.textContent.split(/(\s+)/);
      for (const part of parts) {
        if (!part) continue;
        if (/^\s+$/.test(part)) {
          frag.appendChild(document.createTextNode(part));
        } else {
          const word = document.createElement('span');
          word.className = 'char-word';
          for (const ch of part) {
            const span = document.createElement('span');
            span.className = 'char-fade';
            span.textContent = ch;
            span.style.animationDelay = `${(idx++ * 20)}ms`;
            word.appendChild(span);
          }
          frag.appendChild(word);
        }
      }
      node.replaceWith(frag);
    } else if (node.nodeType === Node.ELEMENT_NODE) {
      [...node.childNodes].forEach(walk);
    }
  };
  walk(el);
}

function bindTilt(el, rotationFactor = 8, isReverse = true) {
  if (reduced || !el || el.dataset.tiltBound) return;
  el.dataset.tiltBound = '1';
  el.classList.add('tilt-ready');
  const sign = isReverse ? -1 : 1;
  el.addEventListener('pointermove', e => {
    const r = el.getBoundingClientRect();
    const px = Math.max(-0.5, Math.min(0.5, (e.clientX - r.left) / Math.max(1, r.width) - 0.5));
    const py = Math.max(-0.5, Math.min(0.5, (e.clientY - r.top) / Math.max(1, r.height) - 0.5));
    const rx = (py * rotationFactor * 2 * -sign).toFixed(2);
    const ry = (px * rotationFactor * 2 * sign).toFixed(2);
    el.style.transform = `perspective(800px) rotateX(${rx}deg) rotateY(${ry}deg)`;
  });
  const reset = () => { el.style.transform = ''; };
  el.addEventListener('pointerleave', reset);
  el.addEventListener('blur', reset);
}

function bindDisclosureShowcase() {
  const wrap = document.querySelector('.showcase-visual');
  if (!wrap || wrap.dataset.disclosureBound) return;
  wrap.dataset.disclosureBound = '1';
  wrap.classList.add('disclosure-card');
  const drawer = document.createElement('div');
  drawer.className = 'disclosure-drawer';
  drawer.innerHTML = `
    <button type="button" class="disclosure-trigger" aria-expanded="false">
      <span>Shuttle Sense Studio</span>
      <span class="disclosure-hint">Details ↑</span>
    </button>
    <div class="disclosure-content" hidden>
      <p>Track sticks, court zones, jump height (ft), and hit power from any practice video—all processed privately without wearables.</p>
      <button type="button" class="primary disclosure-cta" data-enter>Open Studio ↗</button>
    </div>
  `;
  const trigger = drawer.querySelector('.disclosure-trigger');
  const content = drawer.querySelector('.disclosure-content');
  const hint = drawer.querySelector('.disclosure-hint');
  const toggle = () => {
    const open = !wrap.classList.contains('is-open');
    wrap.classList.toggle('is-open', open);
    content.hidden = !open;
    trigger.setAttribute('aria-expanded', String(open));
    hint.textContent = open ? 'Close ↓' : 'Details ↑';
  };
  trigger.addEventListener('click', toggle);
  wrap.querySelector('.showcase-window')?.addEventListener('click', toggle);
  drawer.querySelector('.disclosure-cta')?.addEventListener('click', () => {
    document.querySelector('[data-enter]')?.click();
  });
  wrap.appendChild(drawer);
}

function bindSegmentedControl(row) {
  if (!row || row.dataset.segBound) return;
  const buttons = [...row.querySelectorAll('.nudge-btn')];
  if (buttons.length < 2) return;
  row.dataset.segBound = '1';
  row.classList.add('seg-control');
  const pill = document.createElement('span');
  pill.className = 'seg-pill';
  pill.setAttribute('aria-hidden', 'true');
  row.prepend(pill);
  const sync = () => {
    const active = row.querySelector('.nudge-btn.active') || buttons[0];
    if (!active || active.offsetWidth === 0) { pill.style.opacity = '0'; return; }
    pill.style.opacity = '1';
    pill.style.width = `${active.offsetWidth}px`;
    pill.style.height = `${active.offsetHeight}px`;
    pill.style.transform = `translate3d(${active.offsetLeft}px, ${active.offsetTop}px, 0)`;
  };
  sync();
  new MutationObserver(sync).observe(row, { attributes: true, subtree: true, attributeFilter: ['class', 'hidden'] });
  window.addEventListener('resize', sync, { passive: true });
}

function bindTransitionPanel() {
  const host = document.querySelector('.landing-steps > div:first-child');
  if (!host || host.dataset.tpBound) return;
  host.dataset.tpBound = '1';
  const steps = [
    { title: 'Pose & Angles', desc: 'Tracks full-body joints, knee bends, and arm swing angles directly from your match video.' },
    { title: 'Court Calibration', desc: '4-corner Auto-detect with sub-pixel snapping and moving-camera auto-follow.' },
    { title: 'Doubles & Player Lock', desc: 'Tracks both court players or strictly locks onto 1 chosen player without switching.' },
    { title: 'Hits, Jumps & Exports', desc: 'Calculates jump height (ft), Total hits, Avg/Peak power, plus MP4, CSV, and PDF exports.' },
  ];
  let idx = 0, dir = 1;
  const card = document.createElement('div');
  card.className = 'tp-card';
  card.innerHTML = `
    <div class="tp-stage"><div class="tp-panel"></div></div>
    <div class="tp-nav">
      <button type="button" class="outline tp-prev">Previous</button>
      <span class="tp-dots" aria-hidden="true"></span>
      <button type="button" class="outline tp-next">Next</button>
    </div>
  `;
  const panel = card.querySelector('.tp-panel');
  const prev = card.querySelector('.tp-prev');
  const next = card.querySelector('.tp-next');
  const dots = card.querySelector('.tp-dots');
  const render = (animate = true) => {
    const item = steps[idx];
    panel.classList.remove('tp-in-next', 'tp-in-prev');
    if (animate && !reduced) {
      void panel.offsetWidth;
      panel.classList.add(dir > 0 ? 'tp-in-next' : 'tp-in-prev');
    }
    panel.innerHTML = `<h3>${item.title}</h3><p>${item.desc}</p>`;
    prev.style.visibility = idx > 0 ? 'visible' : 'hidden';
    next.textContent = idx === steps.length - 1 ? 'Restart' : 'Next';
    dots.textContent = `${idx + 1} / ${steps.length}`;
  };
  prev.addEventListener('click', () => { if (idx > 0) { dir = -1; idx--; render(true); } });
  next.addEventListener('click', () => { dir = idx === steps.length - 1 ? -1 : 1; idx = (idx + 1) % steps.length; render(true); });
  render(false);
  host.appendChild(card);
}

function bindTextMorph(el) {
  if (reduced || !el || el.dataset.morphBound) return;
  el.dataset.morphBound = '1';
  let last = el.textContent;
  new MutationObserver(() => {
    const cur = el.textContent;
    if (cur === last) return;
    last = cur;
    el.classList.remove('text-morph-in');
    void el.offsetWidth;
    el.classList.add('text-morph-in');
  }).observe(el, { childList: true, characterData: true, subtree: true });
}

function bindAppleDock() {
  const sideNav = document.querySelector('.sidebar > nav[aria-label="Main navigation"]');
  if (!sideNav) return;
  const items = [
    { page: 'overview', label: 'Home', icon: '◫', click: () => sideNav.querySelector('button[data-page="overview"]')?.click() },
    { page: 'sessions', label: 'My videos', icon: '▤', click: () => sideNav.querySelector('button[data-page="sessions"]')?.click() },
    { page: 'live', label: 'Live', icon: '◉', click: () => sideNav.querySelector('button[data-page="live"]')?.click() },
    { page: 'goals', label: 'Reminders', icon: '✓', click: () => sideNav.querySelector('button[data-page="goals"]')?.click() },
    { page: 'reports', label: 'Downloads', icon: '▧', click: () => sideNav.querySelector('button[data-page="reports"]')?.click() },
  ];
  let dock = document.querySelector('.shuttle-dock');
  if (!dock) {
    dock = document.createElement('nav');
    dock.className = 'shuttle-dock';
    dock.setAttribute('aria-label', 'Quick dock');
    dock.innerHTML = items.map((it, i) => `
      <button type="button" class="dock-item" data-dock-idx="${i}"${it.page ? ` data-page="${it.page}"` : ''} aria-label="${it.label}">
        <span class="dock-label" aria-hidden="true">${it.label}</span>
        <span class="dock-icon" aria-hidden="true">${it.icon}</span>
      </button>
    `).join('');
    sideNav.insertAdjacentElement('afterend', dock);
  }
  if (dock.dataset.dockBound) return;
  dock.dataset.dockBound = '1';
  const btns = [...dock.querySelectorAll('.dock-item')];
  btns.forEach((btn, i) => btn.addEventListener('click', items[i].click));
  const syncActive = () => {
    const activePage = sideNav.querySelector('button.active')?.dataset.page;
    btns.forEach(b => b.classList.toggle('active', Boolean(b.dataset.page && b.dataset.page === activePage)));
  };
  syncActive();
  new MutationObserver(syncActive).observe(sideNav, { attributes: true, subtree: true, attributeFilter: ['class'] });
  if (!reduced) {
    let dockRaf = 0;
    let lastY = 0;
    dock.addEventListener('pointermove', e => {
      lastY = e.clientY;
      dock.classList.add('is-tracking');
      if (dockRaf) return;
      dockRaf = requestAnimationFrame(() => {
        dockRaf = 0;
        for (const btn of btns) {
          const r = btn.getBoundingClientRect();
          const dist = Math.abs(lastY - (r.top + r.height / 2));
          const scale = Math.max(1, 1.09 - Math.min(1, dist / 95) * 0.09);
          btn.style.transform = `translate3d(${((scale - 1) * 44).toFixed(1)}px, 0, 0) scale(${scale.toFixed(3)})`;
        }
      });
    }, { passive: true });
    dock.addEventListener('pointerleave', () => {
      dock.classList.remove('is-tracking');
      btns.forEach(b => { b.style.transform = ''; });
    });
  }
}

function bindDynamicToolbar() {
  const headerRight = document.querySelector('.main > header .header-right');
  if (!headerRight || headerRight.dataset.dynToolbarBound) return;
  headerRight.dataset.dynToolbarBound = '1';
  const box = document.createElement('div');
  box.className = 'dyn-toolbar';
  box.innerHTML = `
    <div class="dyn-collapsed">
      <button type="button" class="dyn-btn" data-dyn-user aria-label="User profile"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg></button>
      <button type="button" class="dyn-btn" data-dyn-open aria-label="Search videos"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg></button>
    </div>
    <div class="dyn-expanded" hidden>
      <button type="button" class="dyn-btn" data-dyn-close aria-label="Back">←</button>
      <input type="search" class="dyn-input" placeholder="Search videos…" aria-label="Search videos">
    </div>
  `;
  const collapsed = box.querySelector('.dyn-collapsed');
  const expanded = box.querySelector('.dyn-expanded');
  const input = box.querySelector('.dyn-input');
  const setOpen = open => {
    box.classList.toggle('is-open', open);
    collapsed.hidden = open;
    expanded.hidden = !open;
    if (open) setTimeout(() => input.focus(), 20);
  };
  box.querySelector('[data-dyn-user]').addEventListener('click', () => document.querySelector('#profile')?.click());
  box.querySelector('[data-dyn-open]').addEventListener('click', () => setOpen(true));
  box.querySelector('[data-dyn-close]').addEventListener('click', () => setOpen(false));
  input.addEventListener('input', () => {
    const navSessions = document.querySelector('.sidebar nav button[data-page="sessions"]');
    if (navSessions && !navSessions.classList.contains('active')) navSessions.click();
    const sInput = document.querySelector('#session-search');
    if (sInput) {
      sInput.value = input.value;
      sInput.dispatchEvent(new Event('input', { bubbles: true }));
    }
  });
  document.addEventListener('click', e => { if (box.classList.contains('is-open') && !box.contains(e.target)) setOpen(false); });
  box.addEventListener('keydown', e => { if (e.key === 'Escape') setOpen(false); });
  headerRight.appendChild(box);
}

let lastTriggerRect = null;

function bindMorphingDialogs() {
  if (reduced || document.body.dataset.morphDialogsBound) return;
  document.body.dataset.morphDialogsBound = '1';
  document.addEventListener('click', e => {
    const t = e.target.closest?.('button, a');
    if (t) lastTriggerRect = t.getBoundingClientRect();
  }, true);
  document.querySelectorAll('dialog').forEach(dlg => {
    new MutationObserver(() => {
      if (!dlg.open) return;
      if (lastTriggerRect) {
        const dr = dlg.getBoundingClientRect();
        const dx = (lastTriggerRect.left + lastTriggerRect.width / 2) - (dr.left + dr.width / 2);
        const dy = (lastTriggerRect.top + lastTriggerRect.height / 2) - (dr.top + dr.height / 2);
        dlg.style.setProperty('--morph-dx', `${Math.round(dx * 0.45)}px`);
        dlg.style.setProperty('--morph-dy', `${Math.round(dy * 0.45)}px`);
      }
      dlg.classList.remove('morph-open');
      void dlg.offsetWidth;
      dlg.classList.add('morph-open');
    }).observe(dlg, { attributes: true, attributeFilter: ['open'] });
  });
}

function bindMorphingPopover() {
  const headerRight = document.querySelector('.main > header .header-right');
  if (!headerRight || headerRight.dataset.mpBound) return;
  headerRight.dataset.mpBound = '1';
  const wrap = document.createElement('div');
  wrap.className = 'mp-wrap';
  wrap.innerHTML = `
    <button type="button" class="outline mp-trigger" aria-expanded="false" aria-haspopup="dialog">Quick tips</button>
    <div class="mp-popover" role="dialog" aria-label="Quick accuracy tips" hidden>
      <h4>Accuracy tips</h4>
      <p>Get the cleanest stick, speed, and hit results.</p>
      <ul>
        <li><strong>Camera:</strong> Keep it steady with full body in view.</li>
        <li><strong>Court:</strong> Tap <em>Auto-detect</em> or mark all 4 corners.</li>
        <li><strong>Doubles:</strong> Use <em>Pick 1 player</em> to lock one person.</li>
      </ul>
    </div>
  `;
  const trigger = wrap.querySelector('.mp-trigger');
  const pop = wrap.querySelector('.mp-popover');
  const closePop = () => {
    if (pop.hidden) return;
    pop.classList.remove('is-open');
    trigger.setAttribute('aria-expanded', 'false');
    setTimeout(() => { if (!pop.classList.contains('is-open')) pop.hidden = true; }, reduced ? 0 : 250);
  };
  trigger.addEventListener('click', () => {
    if (!pop.hidden && pop.classList.contains('is-open')) return closePop();
    pop.hidden = false;
    void pop.offsetWidth;
    pop.classList.add('is-open');
    trigger.setAttribute('aria-expanded', 'true');
  });
  document.addEventListener('click', e => { if (!wrap.contains(e.target)) closePop(); });
  wrap.addEventListener('keydown', e => { if (e.key === 'Escape') { closePop(); trigger.focus(); } });
  headerRight.prepend(wrap);
}

function bindSegmentedScoreGauge() {
  const host = document.querySelector('#detail-content');
  if (!host || host.querySelector('.iq-gauge-card')) return;
  const heading = [...host.querySelectorAll('h2, h3, strong, p')].find(el => /\b(\d{1,3})\s*\/\s*100\b/.test(el.textContent));
  if (!heading) return;
  const m = heading.textContent.match(/\b(\d{1,3})\s*\/\s*100\b/);
  const pct = Math.max(0, Math.min(100, Number(m[1])));
  const total = 12;
  const lit = Math.round((pct / 100) * total);
  const segs = Array.from({ length: total }, (_, i) => {
    const a1 = Math.PI + (i / total) * Math.PI + 0.04;
    const a2 = Math.PI + ((i + 1) / total) * Math.PI - 0.04;
    const rIn = 62, rOut = 92, cx = 110, cy = 104;
    const x1 = cx + rOut * Math.cos(a1), y1 = cy + rOut * Math.sin(a1);
    const x2 = cx + rOut * Math.cos(a2), y2 = cy + rOut * Math.sin(a2);
    const x3 = cx + rIn * Math.cos(a2), y3 = cy + rIn * Math.sin(a2);
    const x4 = cx + rIn * Math.cos(a1), y4 = cy + rIn * Math.sin(a1);
    const fill = i < lit ? '#c7f464' : 'var(--soft)';
    return `<path d="M${x1.toFixed(1)},${y1.toFixed(1)} A${rOut},${rOut} 0 0,1 ${x2.toFixed(1)},${y2.toFixed(1)} L${x3.toFixed(1)},${y3.toFixed(1)} A${rIn},${rIn} 0 0,0 ${x4.toFixed(1)},${y4.toFixed(1)} Z" fill="${fill}" />`;
  }).join('');
  const card = document.createElement('div');
  card.className = 'iq-gauge-card';
  card.innerHTML = `<svg class="iq-gauge-svg" viewBox="0 0 220 112" aria-hidden="true">${segs}</svg><span class="iq-gauge-label">Overall</span><strong class="iq-gauge-val">${pct}%</strong><span class="iq-gauge-sub">Practice Score</span>`;
  host.prepend(card);
}

function bindJumpHeightBar() {
  const host = document.querySelector('#detail-content');
  if (!host) return;
  const rows = [...host.querySelectorAll('div, p')];
  for (const row of rows) {
    if (row.dataset.jumpBarBound || !/Highest jump:/i.test(row.textContent)) continue;
    const m = row.textContent.match(/(\d+(?:\.\d+)?)\s*ft/i);
    if (!m) continue;
    row.dataset.jumpBarBound = '1';
    const ft = Math.max(0, Number(m[1]));
    const total = 12;
    const minFt = 0.1;
    const maxFt = 3.0;
    const ratio = Math.max(0, Math.min(1, (ft - minFt) / (maxFt - minFt)));
    const lit = ft > 0 ? Math.min(total, Math.max(1, Math.round(ratio * total))) : 0;
    const segs = Array.from({ length: total }, (_, i) =>
      `<span class="iq-jump-seg${i < lit ? ' is-lit' : ''}" style="--seg-i:${i}"></span>`
    ).join('');
    const wrap = document.createElement('div');
    wrap.className = 'iq-jump-bar-wrap';
    wrap.innerHTML = `
      <div class="iq-jump-levels" role="img" aria-label="Jump height ${ft.toFixed(2)} feet on 0.1 to 3.0 feet scale (${lit} of ${total} levels)">${segs}</div>
      <div class="iq-jump-scale"><span>0.1 ft · Low</span><span>1.5 ft · Mid</span><span>3.0 ft · Peak</span></div>
    `;
    row.classList.add('iq-jump-card');
    row.appendChild(wrap);
  }
}

function bindStudioIntro() {
  if (reduced || window.__ssIntroPlayed || document.querySelector('.studio-intro')) return;
  window.__ssIntroPlayed = true;
  const overlay = document.createElement('div');
  overlay.className = 'studio-intro';
  overlay.setAttribute('role', 'presentation');
  overlay.innerHTML = `
    <div class="studio-intro-orbit" aria-hidden="true">
      <span class="sio-tile" style="--a:0deg;background:#111111;color:#fff">◫</span>
      <span class="sio-tile" style="--a:60deg;background:#ff5d2e;color:#111111">▤</span>
      <span class="sio-tile" style="--a:120deg;background:#f6d64a;color:#111111">◉</span>
      <span class="sio-tile" style="--a:180deg;background:#5bb4ff;color:#111111">⇧</span>
      <span class="sio-tile" style="--a:240deg;background:#e8b4ff;color:#111111">⚡</span>
      <span class="sio-tile" style="--a:300deg;background:#86efac;color:#111111">▧</span>
    </div>
    <div class="studio-intro-copy">
      <small>Shuttle Sense studio</small>
      <strong>delivering <em>morrre</em> clarity on court</strong>
    </div>
  `;
  const close = () => {
    if (!overlay.isConnected || overlay.classList.contains('is-leaving')) return;
    overlay.classList.add('is-leaving');
    setTimeout(() => overlay.remove(), 520);
  };
  overlay.addEventListener('click', close);
  const onKey = e => { if (e.key === 'Escape') { close(); document.removeEventListener('keydown', onKey); } };
  document.addEventListener('keydown', onKey);
  document.body.appendChild(overlay);
  setTimeout(close, 1150);
}

let menuDrawerOpen = false;
function buildMenuDrawer(isLanding) {
  const existing = document.querySelector('.studio-menu-drawer');
  if (existing) existing.remove();
  const drawer = document.createElement('nav');
  drawer.className = 'studio-menu-drawer';
  drawer.setAttribute('aria-label', 'Quick menu');
  const items = isLanding
    ? [
        { num: '01', label: 'The studio', act: () => document.querySelector('#possibilities')?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' }) },
        { num: '02', label: 'How it works', act: () => document.querySelector('#how-it-works')?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' }) },
        { num: '03', label: 'Capabilities', act: () => document.querySelector('.studio-index-band')?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' }) },
        { num: '04', label: 'Questions', act: () => document.querySelector('#questions')?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' }) },
        { num: '05', label: 'Enter studio ↗', act: () => document.querySelector('[data-enter]')?.click() },
      ]
    : [
        { num: '01', label: 'Home', act: () => document.querySelector('.sidebar nav button[data-page="overview"]')?.click() },
        { num: '02', label: 'My videos', act: () => document.querySelector('.sidebar nav button[data-page="sessions"]')?.click() },
        { num: '03', label: 'Live camera', act: () => document.querySelector('.sidebar nav button[data-page="live"]')?.click() },
        { num: '04', label: 'Reminders', act: () => document.querySelector('.sidebar nav button[data-page="goals"]')?.click() },
        { num: '05', label: 'Downloads', act: () => document.querySelector('.sidebar nav button[data-page="reports"]')?.click() },
      ];
  drawer.innerHTML = items.map((it, i) => `
    <button type="button" class="smd-item" style="--mi:${i}">
      <span class="smd-num">${it.num}</span>
      <span class="smd-label">${it.label}</span>
      <span class="smd-arrow" aria-hidden="true">↳</span>
    </button>
  `).join('');
  const btns = [...drawer.querySelectorAll('.smd-item')];
  btns.forEach((b, i) => b.addEventListener('click', () => {
    closeMenuDrawer();
    items[i].act();
  }));
  document.body.appendChild(drawer);
  requestAnimationFrame(() => drawer.classList.add('is-open'));
  menuDrawerOpen = true;
  document.querySelectorAll('.studio-scroll-pill').forEach(p => {
    p.setAttribute('aria-expanded', 'true');
    p.classList.add('is-open');
  });
}

function closeMenuDrawer() {
  const drawer = document.querySelector('.studio-menu-drawer');
  if (drawer) {
    drawer.classList.remove('is-open');
    setTimeout(() => drawer.remove(), 280);
  }
  menuDrawerOpen = false;
  document.querySelectorAll('.studio-scroll-pill').forEach(p => {
    p.setAttribute('aria-expanded', 'false');
    p.classList.remove('is-open');
  });
}

let menuScrollBound = false;
function bindMenuProgressPill() {
  const targets = [
    { host: document.querySelector('.landing-nav'), isLanding: true },
    { host: document.querySelector('.main > header'), isLanding: false },
  ];
  for (const { host, isLanding } of targets) {
    if (!host || host.querySelector('.studio-scroll-pill')) continue;
    const pill = document.createElement('button');
    pill.type = 'button';
    pill.className = 'studio-scroll-pill';
    pill.setAttribute('aria-label', 'Open quick menu and scroll progress');
    pill.setAttribute('aria-expanded', 'false');
    pill.innerHTML = `<span class="ssp-bars" aria-hidden="true">=</span><span>Menu</span><span class="ssp-pct">0%</span>`;
    pill.addEventListener('click', e => {
      e.stopPropagation();
      if (menuDrawerOpen) closeMenuDrawer();
      else buildMenuDrawer(isLanding);
    });
    if (isLanding) {
      pill.classList.add('is-floating');
      host.appendChild(pill);
    } else {
      host.insertBefore(pill, host.querySelector('.header-right'));
    }
  }
  if (!menuScrollBound) {
    menuScrollBound = true;
    let pctRaf = 0;
    const updateScroll = () => {
      pctRaf = 0;
      const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const pct = Math.min(100, Math.max(0, Math.round((window.scrollY / max) * 100)));
      const band = document.querySelector('.studio-dark-band');
      const overDark = Boolean(band && document.body.classList.contains('landing-open') && (() => {
        const br = band.getBoundingClientRect();
        return br.top <= 68 && br.bottom >= 26;
      })());
      document.querySelectorAll('.studio-scroll-pill').forEach(pill => {
        const pctEl = pill.querySelector('.ssp-pct');
        if (pctEl) pctEl.textContent = `${pct}%`;
        pill.classList.toggle('on-dark', overDark && pill.classList.contains('is-floating'));
      });
    };
    window.addEventListener('scroll', () => { if (!pctRaf) pctRaf = requestAnimationFrame(updateScroll); }, { passive: true });
    document.addEventListener('click', e => {
      if (menuDrawerOpen && !e.target.closest?.('.studio-menu-drawer, .studio-scroll-pill')) closeMenuDrawer();
    });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && menuDrawerOpen) closeMenuDrawer();
    });
    updateScroll();
  }
}

function bindHeroTileStrip() {
  const copy = document.querySelector('.landing-hero .landing-copy');
  if (copy && !copy.querySelector('.studio-tile-strip')) {
    const strip = document.createElement('div');
    strip.className = 'studio-tile-strip';
    strip.setAttribute('aria-label', 'Core capabilities');
    const tiles = [
      { icon: '◫', bg: '#111111', fg: '#ffffff', label: 'Pose' },
      { icon: '▤', bg: '#ff5d2e', fg: '#111111', label: 'Court' },
      { icon: '◉', bg: '#f6d64a', fg: '#111111', label: 'Live' },
      { icon: '⇧', bg: '#5bb4ff', fg: '#111111', label: 'Jumps' },
      { icon: '⚡', bg: '#e8b4ff', fg: '#111111', label: 'Hits' },
    ];
    strip.innerHTML = tiles.map((t, i) => `<span class="studio-tile" style="background:${t.bg};color:${t.fg};--tile-i:${i}" title="${t.label}" aria-label="${t.label}">${t.icon}</span>`).join('');
    const actions = copy.querySelector('.landing-actions');
    if (actions) copy.insertBefore(strip, actions);
    else copy.appendChild(strip);
  }

  const hero = document.querySelector('.landing-hero');
  if (hero && !hero.querySelector('.studio-hero-mosaic')) {
    const mosaic = document.createElement('div');
    mosaic.className = 'studio-hero-mosaic';
    mosaic.setAttribute('aria-hidden', 'true');
    const colors = ['#111111', '#ff5d2e', '#f6d64a', '#5bb4ff', '#e8b4ff', '#86efac', '#f3f4f6', '#ff8c66'];
    const icons = ['◫', '▤', '◉', '⇧', '⚡', '▧', '✳', '◎'];
    mosaic.innerHTML = colors.map((c, i) => `<span class="shm-cell" style="background:${c};--mi:${i}">${icons[i]}</span>`).join('');
    hero.appendChild(mosaic);
  }

  const ribbon = document.querySelector('.landing-ribbon');
  if (ribbon && !ribbon.querySelector('.studio-skater')) {
    const glider = document.createElement('span');
    glider.className = 'studio-skater';
    glider.setAttribute('aria-hidden', 'true');
    glider.textContent = '🏸';
    ribbon.appendChild(glider);
  }
}

function bindStudioDarkBand() {
  const about = document.querySelector('.landing-about');
  if (!about || document.querySelector('.studio-dark-band')) return;
  const band = document.createElement('section');
  band.className = 'studio-dark-band';
  band.setAttribute('aria-label', 'Shuttle Sense kinetic showcase');
  band.innerHTML = `
    <div class="sdb-floaters" aria-hidden="true">
      <span class="sdb-tile" style="left:9%;top:18%;background:#5bb4ff;--rot:-9deg;--spd:0.08">⇧</span>
      <span class="sdb-tile" style="left:22%;top:62%;background:#f6d64a;--rot:8deg;--spd:-0.06">◉</span>
      <span class="sdb-tile" style="right:18%;top:16%;background:#e8b4ff;--rot:11deg;--spd:0.10">⚡</span>
      <span class="sdb-tile" style="right:9%;top:58%;background:#86efac;--rot:-7deg;--spd:-0.07">▧</span>
    </div>
    <div class="sdb-center">
      <span class="sdb-kicker"><i></i> BUILT FOR MODERN PRACTICE</span>
      <h2 class="sdb-headline">We make <span class="sdb-ticket" aria-live="polite"><span class="sdb-ticket-icon" aria-hidden="true">◫</span><span class="sdb-ticket-word">Pose</span></span><br>feel different</h2>
    </div>
    <div class="sdb-marquee-wrap" aria-hidden="true">
      <div class="sdb-marquee">shuuuuttttllle <em>🏸</em> sense <em>·</em> morrre clarity <em>·</em> real video</div>
    </div>
  `;
  about.parentNode.insertBefore(band, about);

  const states = [
    { icon: '◫', word: 'Pose', bg: '#ff5d2e', fg: '#111111' },
    { icon: '▤', word: 'Court', bg: '#f6d64a', fg: '#111111' },
    { icon: '◉', word: 'Live', bg: '#5bb4ff', fg: '#111111' },
    { icon: '⇧', word: 'Jumps', bg: '#e8b4ff', fg: '#111111' },
    { icon: '⚡', word: 'Hits', bg: '#86efac', fg: '#111111' },
  ];
  const ticket = band.querySelector('.sdb-ticket');
  const tIcon = band.querySelector('.sdb-ticket-icon');
  const tWord = band.querySelector('.sdb-ticket-word');
  const marquee = band.querySelector('.sdb-marquee');
  const floaters = [...band.querySelectorAll('.sdb-tile')];
  let idx = 0;
  if (!reduced) {
    setInterval(() => {
      if (!document.body.classList.contains('landing-open')) return;
      idx = (idx + 1) % states.length;
      const st = states[idx];
      ticket.classList.add('is-flipping');
      setTimeout(() => {
        tIcon.textContent = st.icon;
        tWord.textContent = st.word;
        ticket.style.background = st.bg;
        ticket.style.color = st.fg;
        ticket.classList.remove('is-flipping');
      }, 210);
    }, 2200);

    let raf = 0;
    const onScroll = () => {
      raf = 0;
      if (!document.body.classList.contains('landing-open')) return;
      const r = band.getBoundingClientRect();
      const progress = Math.max(-1.2, Math.min(1.2, (window.innerHeight * 0.5 - (r.top + r.height * 0.5)) / Math.max(1, window.innerHeight)));
      marquee.style.transform = `translate3d(${(progress * -180).toFixed(1)}px, 0, 0)`;
      for (const el of floaters) {
        const spd = Number(el.style.getPropertyValue('--spd')) || 0.08;
        const rot = el.style.getPropertyValue('--rot') || '0deg';
        el.style.transform = `translate3d(0, ${(progress * spd * 380).toFixed(1)}px, 0) rotate(${rot})`;
      }
    };
    window.addEventListener('scroll', () => { if (!raf) raf = requestAnimationFrame(onScroll); }, { passive: true });
    onScroll();
  }
}

function bindStudioIndex() {
  const finalSec = document.querySelector('.landing-final');
  if (!finalSec || document.querySelector('.studio-index-band')) return;
  const sec = document.createElement('section');
  sec.className = 'studio-index-band';
  sec.setAttribute('aria-label', 'Platform capabilities index');
  const rows = [
    { name: 'Pose Analysis', idx: '01', note: 'Elbow & knee angles from video' },
    { name: 'Court Tracking', idx: '02', note: '4-corner calibration & zones' },
    { name: 'Player Lock', idx: '03', note: 'Strict single-player focus' },
    { name: 'Jump Height', idx: '04', note: 'Level meter & takeoff physics' },
    { name: 'Hit Power', idx: '05', note: 'Total, avg & peak stroke power' },
    { name: 'PDF & CSV Exports', idx: '06', note: 'Tracked video & reports' },
  ];
  sec.innerHTML = `
    <div class="sib-head">
      <span class="landing-kicker"><i></i> CAPABILITIES</span>
      <h2>Built for your game.</h2>
      <p>Driven by real video analysis — zero invented stats.</p>
    </div>
    <div class="sib-list">
      ${rows.map(r => `<button type="button" class="sib-word" data-enter><span>${r.name}</span><sup>${r.idx}</sup><small>${r.note}</small></button>`).join('')}
    </div>
  `;
  sec.querySelectorAll('[data-enter]').forEach(btn => btn.addEventListener('click', () => {
    document.querySelector('.landing-nav [data-enter]')?.click();
  }));
  finalSec.parentNode.insertBefore(sec, finalSec);
}

function bindScrollWordSweep() {
  if (reduced) return;
  const nodes = [...document.querySelectorAll('.landing-copy > p, .about-heading > p, .landing-trust > p')];
  const entries = [];
  for (const el of nodes) {
    if (el.dataset.wordSweep) continue;
    el.dataset.wordSweep = '1';
    const text = el.textContent.trim();
    const words = text.split(/\s+/);
    el.innerHTML = words.map(w => `<span class="ws-word">${w}</span>`).join(' ');
    entries.push({ el, spans: [...el.querySelectorAll('.ws-word')] });
  }
  if (!entries.length) return;
  let raf = 0;
  const update = () => {
    raf = 0;
    if (!document.body.classList.contains('landing-open')) return;
    const vh = window.innerHeight || 800;
    for (const { el, spans } of entries) {
      const r = el.getBoundingClientRect();
      const prog = Math.max(0, Math.min(1, (vh * 0.90 - r.top) / Math.max(120, vh * 0.50)));
      const litCount = Math.round(prog * spans.length);
      for (let i = 0; i < spans.length; i++) {
        spans[i].classList.toggle('is-lit', i < litCount);
      }
    }
  };
  window.addEventListener('scroll', () => { if (!raf) raf = requestAnimationFrame(update); }, { passive: true });
  update();
}

function bindHoverCursorPill() {
  if (reduced || !matchMedia('(pointer: fine)').matches) return;
  const cards = document.querySelectorAll('.landing-features article, .about-grid article');
  if (!cards.length || document.querySelector('.studio-cursor-pill')) return;
  const pill = document.createElement('span');
  pill.className = 'studio-cursor-pill';
  pill.setAttribute('aria-hidden', 'true');
  pill.textContent = '↳ Explore';
  document.body.appendChild(pill);
  let raf = 0, mx = 0, my = 0;
  const move = () => {
    raf = 0;
    pill.style.transform = `translate3d(${mx + 14}px, ${my - 12}px, 0)`;
  };
  cards.forEach(card => {
    card.addEventListener('pointerenter', () => pill.classList.add('is-visible'));
    card.addEventListener('pointerleave', () => pill.classList.remove('is-visible'));
    card.addEventListener('pointermove', e => {
      mx = e.clientX;
      my = e.clientY;
      if (!raf) raf = requestAnimationFrame(move);
    }, { passive: true });
  });
}

function bindCursorPixels() {
  const scope = document.querySelector('.landing');
  if (reduced || !scope || scope.dataset.pixelsBound) return;
  scope.dataset.pixelsBound = '1';
  const colors = ['#ff5d2e', '#f6d64a', '#5bb4ff', '#e8b4ff', '#111111'];
  const pool = Array.from({ length: 12 }, (_, i) => {
    const dot = document.createElement('span');
    dot.className = 'studio-pixel';
    dot.style.background = colors[i % colors.length];
    document.body.appendChild(dot);
    return dot;
  });
  let idx = 0, lastAt = 0;
  scope.addEventListener('pointermove', e => {
    if (!document.body.classList.contains('landing-open')) return;
    const now = performance.now();
    if (now - lastAt < 38) return;
    lastAt = now;
    const dot = pool[idx++ % pool.length];
    dot.style.transform = `translate3d(${e.clientX}px, ${e.clientY}px, 0) scale(1)`;
    dot.style.opacity = '0.88';
    clearTimeout(dot._t);
    dot._t = setTimeout(() => { dot.style.opacity = '0'; dot.style.transform = `translate3d(${e.clientX}px, ${e.clientY + 8}px, 0) scale(.4)`; }, 300);
  }, { passive: true });
}

let studioIO = null;
function bindStudioReveals() {
  const targets = document.querySelectorAll('.dash-grid .panel, .goal-card, .report-row, .insight');
  if (!targets.length) return;
  if (reduced || !('IntersectionObserver' in window)) {
    targets.forEach(el => el.classList.add('studio-in'));
    return;
  }
  if (!studioIO) {
    studioIO = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.classList.add('studio-in');
        studioIO.unobserve(entry.target);
      }
    }, { threshold: 0.06, rootMargin: '0px 0px -18px 0px' });
  }
  targets.forEach((el, i) => {
    if (el.dataset.studioObs || el.classList.contains('reveal-ready')) return;
    el.dataset.studioObs = '1';
    el.classList.add('studio-reveal');
    el.style.setProperty('--rev-i', String(i % 6));
    studioIO.observe(el);
  });
}

function initEffects() {
  document.querySelectorAll('.landing-cta, .landing-login, .primary').forEach(btn => bindMagnetic(btn));
  document.querySelectorAll('.landing-hero h1, .dash-hero h2, .auth-story h1, .landing-final h2').forEach(h => applyTextEffectPerChar(h));
  document.querySelectorAll('.dash-stat, .landing-features article, .about-grid article, .goal-card').forEach(c => bindTilt(c, 8, true));
  document.querySelectorAll('.live-chip-row').forEach(row => bindSegmentedControl(row));
  document.querySelectorAll('#entry-submit, #process-job, #pause-live, [data-detail-target-toggle], [data-live-target-toggle], [data-theme-toggle] .theme-label').forEach(el => bindTextMorph(el));
  bindDisclosureShowcase();
  bindTransitionPanel();
  bindAppleDock();
  bindDynamicToolbar();
  bindMorphingDialogs();
  bindSegmentedScoreGauge();
  bindJumpHeightBar();
  bindStudioReveals();
}

initEffects();
let effectsRaf = 0;
new MutationObserver(() => {
  if (effectsRaf) return;
  effectsRaf = requestAnimationFrame(() => {
    effectsRaf = 0;
    initEffects();
  });
}).observe(document.body, { childList: true, subtree: true });
