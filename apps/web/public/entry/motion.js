/* Risk Desk motion primitives shared by React and native Keycloak forms. */
(() => {
  "use strict";
  if (window.__riskDeskMotion) return;
  window.__riskDeskMotion = true;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const fine = matchMedia("(hover: hover) and (pointer: fine)");
  const effects = new Map();
  const controls = 'button, input[type="submit"], input[type="button"], input[type="reset"], a.button, a[data-magnetic], .entry-form-body a';
  const clamp = (value, bound) => Math.max(-bound, Math.min(bound, value));
  const moving = () => !reduced.matches && !document.hidden;
  const enabled = (el) => !el.matches(':disabled, [aria-disabled="true"]');
  const register = (el, effect) => effects.set(el, effect);

  function initControl(el) {
    if (effects.has(el)) return;
    const family = el.matches('.icon-button, .drag-handle, [data-password-toggle]') ? 'icon'
      : el.matches('.choice') ? 'choice'
      : el.matches('[role="tab"], .nav-item') || el.closest('.chart-tabs, .time-tabs') ? 'tab'
      : el.matches('.primary, .send-button, .pf-m-primary, [type="submit"]') ? 'primary'
      : el.matches('.button, .pf-v5-c-button, .pf-v6-c-button') ? 'secondary' : 'action';
    el.dataset.motionControl = family;
    if (el.matches('a.button, button.button') && !el.classList.contains('icon-button')) el.classList.add('rd-button-beam');
    let rect;
    const reset = () => {
      rect = undefined;
      el.style.setProperty('--rd-magnet-x', '0px');
      el.style.setProperty('--rd-magnet-y', '0px');
      el.removeAttribute('data-motion-hover');
    };
    const enter = () => { rect = el.getBoundingClientRect(); };
    const move = (event) => {
      if (!moving() || !fine.matches || !enabled(el) || event.pointerType === 'touch') return reset();
      rect ||= el.getBoundingClientRect();
      const large = family === 'primary' || family === 'secondary';
      const limit = large ? 5 : 2;
      el.style.setProperty('--rd-magnet-x', `${clamp((event.clientX - rect.left - rect.width / 2) * .085, limit).toFixed(2)}px`);
      el.style.setProperty('--rd-magnet-y', `${clamp((event.clientY - rect.top - rect.height / 2) * .12, limit).toFixed(2)}px`);
      el.setAttribute('data-motion-hover', '');
    };
    el.addEventListener('pointerenter', enter);
    el.addEventListener('pointermove', move);
    el.addEventListener('pointerleave', reset);
    el.addEventListener('pointercancel', reset);
    el.addEventListener('blur', reset);
    register(el, {
      sync: reset,
      cleanup() {
        reset();
        el.removeEventListener('pointerenter', enter);
        el.removeEventListener('pointermove', move);
        el.removeEventListener('pointerleave', reset);
        el.removeEventListener('pointercancel', reset);
        el.removeEventListener('blur', reset);
      },
    });
  }

  function initSpotlight(el) {
    if (effects.has(el)) return;
    const move = (event) => {
      if (!moving() || !fine.matches) return;
      const box = el.getBoundingClientRect();
      // The legacy dashboard surface uses the same coordinates as the entry.
      el.style.setProperty('--spot-x', `${event.clientX - box.left}px`);
      el.style.setProperty('--spot-y', `${event.clientY - box.top}px`);
    };
    el.addEventListener('pointermove', move);
    register(el, { sync() {}, cleanup() { el.removeEventListener('pointermove', move); } });
  }

  function initScramble(group) {
    if (effects.has(group)) return;
    const hosts = group.matches('[data-scramble-text]') ? [group] : [...group.querySelectorAll('[data-scramble-text]')];
    if (!hosts.length) return;
    const letters = [];
    const measure = document.createElement('canvas').getContext('2d');
    for (const host of hosts) {
      const text = host.dataset.scrambleText || host.textContent;
      host.setAttribute('aria-label', text);
      const visual = document.createElement('span');
      visual.className = 'rd-scramble-visual';
      visual.setAttribute('aria-hidden', 'true');
      for (const char of text) {
        const cell = document.createElement('span');
        cell.className = 'rd-scramble-cell';
        const measure = document.createElement('span');
        measure.className = 'rd-scramble-measure';
        measure.textContent = char;
        const glyph = document.createElement('span');
        glyph.className = 'rd-scramble-glyph';
        const node = document.createTextNode(char);
        glyph.append(node);
        cell.append(measure, glyph);
        visual.append(cell);
        letters.push({ char, node, glyph, host });
      }
      host.replaceChildren(visual);
      host.classList.add('rd-scramble-ready');
    }
    const alphabet = '$0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
    const start = performance.now();
    const initialEnd = start + 2000;
    let mode = reduced.matches ? 'idle' : 'initial';
    let hovered = false, frame = 0, last = -Infinity, settleStart = 0;
    const restore = () => {
      letters.forEach(({char, node, glyph}) => {
        node.nodeValue = char;
        glyph.style.removeProperty('transform');
      });
      mode = 'idle';
      cancelAnimationFrame(frame);
      frame = 0;
    };
    const render = (progress) => {
      const fonts = new Map(hosts.map(host => {
        const style = getComputedStyle(host);
        return [host, {
          font: `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`,
          spacing: parseFloat(style.letterSpacing) || 0,
        }];
      }));
      letters.forEach(({char, node, glyph, host}, index) => {
        const next = char === ' ' || index / letters.length < progress
          ? char : alphabet[Math.floor(Math.random() * alphabet.length)];
        node.nodeValue = next;
        if (measure && next !== char) {
          const { font, spacing } = fonts.get(host);
          measure.font = font;
          // Keep the final title's width, but fit complete random glyphs in
          // narrow character cells instead of visibly cutting their edges off.
          const available = Math.max(1, measure.measureText(char).width + spacing);
          const scale = Math.min(1, available / measure.measureText(next).width);
          glyph.style.transform = `scaleX(${scale})`;
        } else glyph.style.removeProperty('transform');
      });
    };
    function tick(now) {
      frame = 0;
      if (!moving()) return;
      if (mode === 'initial' && now >= initialEnd) {
        if (hovered) mode = 'hover';
        else return restore();
      }
      if (mode === 'settle' && now - settleStart >= 900) return restore();
      if (mode === 'idle') return;
      if (now - last >= 45) {
        last = now;
        const progress = mode === 'initial' ? Math.max(0, (now - (initialEnd - 700)) / 700)
          : mode === 'settle' ? (now - settleStart) / 900 : 0;
        render(progress);
      }
      frame = requestAnimationFrame(tick);
    }
    const schedule = () => { if (!frame && moving() && mode !== 'idle') frame = requestAnimationFrame(tick); };
    const enter = (event) => {
      if (!moving() || !fine.matches || event.pointerType === 'touch') return;
      hovered = true;
      if (performance.now() >= initialEnd) mode = 'hover';
      render(0);
      schedule();
    };
    const leave = () => {
      hovered = false;
      if (mode === 'hover') { mode = 'settle'; settleStart = performance.now(); }
      schedule();
    };
    group.addEventListener('pointerenter', enter);
    group.addEventListener('pointerleave', leave);
    group.addEventListener('pointercancel', leave);
    window.addEventListener('blur', leave);
    if (mode === 'initial') { render(0); schedule(); }
    register(group, {
      sync() {
        cancelAnimationFrame(frame); frame = 0;
        if (reduced.matches) restore();
        else {
          // Pointer leave is not guaranteed when a tab hides or input changes.
          if (document.hidden || !fine.matches || !group.matches(':hover')) {
            hovered = false;
            if (mode === 'hover') { mode = 'settle'; settleStart = performance.now(); }
          }
          if (!fine.matches && mode === 'settle') restore();
          else schedule();
        }
      },
      cleanup() {
        cancelAnimationFrame(frame);
        group.removeEventListener('pointerenter', enter);
        group.removeEventListener('pointerleave', leave);
        group.removeEventListener('pointercancel', leave);
        window.removeEventListener('blur', leave);
      },
    });
  }

  function initField(canvas) {
    if (effects.has(canvas)) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    // Decorative symbols only; this is not the supported investment universe.
    const tickers = [
      'AAPL', 'MSFT', 'NVDA', 'AMZN', 'GOOGL', 'META', 'AVGO', 'ORCL', 'CRM', 'ADBE',
      'AMD', 'INTC', 'QCOM', 'TXN', 'MU', 'AMAT', 'LRCX', 'KLAC', 'PANW', 'CRWD',
      'NOW', 'PLTR', 'TSLA', 'HD', 'LOW', 'MCD', 'SBUX', 'NKE', 'BKNG', 'ABNB',
      'MAR', 'RCL', 'JPM', 'BAC', 'WFC', 'C', 'GS', 'MS', 'V', 'MA',
      'AXP', 'BLK', 'SCHW', 'SPGI', 'LLY', 'UNH', 'JNJ', 'ABBV', 'MRK', 'PFE',
      'TMO', 'ABT', 'ISRG', 'AMGN', 'WMT', 'COST', 'PG', 'KO', 'PEP', 'PM',
      'MO', 'MDLZ', 'CAT', 'DE', 'GE', 'HON', 'UPS', 'RTX', 'LMT', 'UNP',
      'XOM', 'CVX', 'COP', 'SLB', 'EOG', 'NEE', 'DUK', 'SO', 'LIN', 'APD',
      'SHW', 'PLD', 'AMT', 'NFLX', 'DIS',
      'SPY', 'QQQ', 'VTI', 'VOO', 'IWM', 'DIA', 'VEA', 'VWO', 'BND', 'TLT', 'GLD', 'XLK',
      'BTC', 'ETH', 'SOL',
    ];
    const formatter = new Intl.NumberFormat('en-US');
    let width = 0, height = 0, particles = [], frame = 0, last = 0;
    const pointer = { x: -1000, y: -1000 };
    const resize = () => {
      const box = canvas.getBoundingClientRect();
      width = box.width; height = box.height;
      const dpr = Math.min(devicePixelRatio || 1, 2);
      canvas.width = Math.round(width * dpr); canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const cols = Math.ceil(width / 112) + 1, rows = Math.ceil(height / 44) + 1;
      let deck = [];
      const nextTicker = (neighbors) => {
        if (!deck.length) {
          deck = [...tickers];
          for (let i = deck.length - 1; i > 0; i--) {
            const j = Math.floor(Math.random() * (i + 1));
            [deck[i], deck[j]] = [deck[j], deck[i]];
          }
        }
        const available = deck.findIndex((ticker) => !neighbors.has(ticker));
        // Keep blocked leftovers for a later cell instead of repeating a neighbor.
        return available === -1 ? null : deck.splice(available, 1)[0];
      };
      const nextParticles = [];
      for (let index = 0; index < cols * rows; index++) {
        const row = Math.floor(index / cols), col = index % cols;
        let label = null;
        if (Math.random() >= .48) {
          const neighbors = new Set();
          for (let r = Math.max(0, row - 2); r <= row; r++) {
            for (let c = Math.max(0, col - 2); c <= Math.min(cols - 1, col + 2); c++) {
              const neighbor = nextParticles[r * cols + c];
              if (neighbor) neighbors.add(neighbor.label);
            }
          }
          label = nextTicker(neighbors);
        }
        nextParticles.push({
          x: col * 112 + (row % 2) * 28 - 12, y: row * 44 + 14,
          phase: Math.random() * Math.PI * 2, depth: .5 + Math.random() * .5,
          label: label ?? `$${formatter.format(1000 + Math.floor(Math.random() * 999000))}`,
          ox: 0, oy: 0, vx: 0, vy: 0,
        });
      }
      particles = nextParticles;
      draw(performance.now());
    };
    const move = (event) => {
      if (!fine.matches || event.pointerType === 'touch') return;
      const box = canvas.getBoundingClientRect();
      pointer.x = event.clientX - box.left; pointer.y = event.clientY - box.top;
    };
    const leave = (event) => { if (!event || !event.relatedTarget) pointer.x = pointer.y = -1000; };
    function draw(now) {
      ctx.clearRect(0, 0, width, height);
      const t = reduced.matches ? 0 : now / 5000;
      for (const p of particles) {
        const x = p.x + Math.sin(p.phase + t) * 8 * p.depth;
        const y = p.y + Math.cos(p.phase + t * .7) * 11 * p.depth;
        const dx = x - pointer.x, dy = y - pointer.y, distance = Math.hypot(dx, dy);
        const force = !reduced.matches && distance < 180 ? (1 - distance / 180) * 34 : 0;
        const tx = force * dx / (distance || 1), ty = force * dy / (distance || 1);
        p.vx = (p.vx + (tx - p.ox) * .07) * .75;
        p.vy = (p.vy + (ty - p.oy) * .07) * .75;
        p.ox = reduced.matches ? 0 : p.ox + p.vx;
        p.oy = reduced.matches ? 0 : p.oy + p.vy;
        const gradient = (Math.sin(x / 400 + y / 260 + t * .3) + 1) / 2;
        ctx.font = `${p.depth > .7 ? 11 : 10}px "IBM Plex Mono", monospace`;
        ctx.fillStyle = `rgba(80, 255, 201, ${(.24 + gradient * .30) * p.depth})`;
        ctx.fillText(p.label, x + p.ox, y + p.oy);
      }
    }
    function tick(now) {
      frame = 0;
      if (!moving()) return;
      if (now - last >= 32) { draw(now); last = now; }
      frame = requestAnimationFrame(tick);
    }
    const sync = () => {
      cancelAnimationFrame(frame); frame = 0;
      if (document.hidden) return;
      if (reduced.matches) draw(0);
      else frame = requestAnimationFrame(tick);
    };
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    window.addEventListener('pointermove', move, { passive: true });
    window.addEventListener('pointerout', leave);
    window.addEventListener('blur', leave);
    resize(); sync();
    register(canvas, {
      sync,
      cleanup() {
        cancelAnimationFrame(frame); observer.disconnect();
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerout', leave);
        window.removeEventListener('blur', leave);
      },
    });
  }

  function collect(root, selector, init) {
    if (root.nodeType === 1 && root.matches(selector)) init(root);
    root.querySelectorAll?.(selector).forEach(init);
  }
  function scan(root) {
    collect(root, controls, initControl);
    collect(root, '[data-spotlight]', initSpotlight);
    collect(root, '[data-finance-field]', initField);
    collect(root, '[data-scramble-group]', initScramble);
    collect(root, '[data-scramble-text]', (el) => {
      if (!el.closest('[data-scramble-group]')) initScramble(el);
    });
  }
  function sync() { effects.forEach((effect) => effect.sync()); }
  function boot() {
    scan(document);
    new MutationObserver((records) => {
      for (const record of records) {
        if (record.type === 'attributes') effects.get(record.target)?.sync();
        else record.addedNodes.forEach((node) => { if (node.nodeType === 1) scan(node); });
      }
      for (const [el, effect] of effects) {
        if (!el.isConnected) { effect.cleanup(); effects.delete(el); }
      }
    }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled', 'aria-disabled'] });
    document.addEventListener('visibilitychange', sync);
    reduced.addEventListener('change', sync);
    fine.addEventListener('change', sync);
    window.addEventListener('pagehide', sync);
    window.addEventListener('pageshow', sync);
    window.addEventListener('blur', sync);
    window.addEventListener('scroll', () => {
      effects.forEach((effect, el) => { if (el.hasAttribute('data-motion-control')) effect.sync(); });
    }, { passive: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
