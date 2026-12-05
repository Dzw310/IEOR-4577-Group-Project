// Risk Desk neon mark. Heat-field/palette rendering adapted from React Bits
// NeonLogo by David Haz (2026), MIT + Commons Clause. See licenses/react-bits.txt.
// https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/NeonLogo
// Fixed custom geometry replaces image/font loading. The whole mark is a real
// 3D relief: each stroke is rasterized into an extruded height field and lit
// with a directional light, so the hover turn is a perspective rotation about
// the vertical axis instead of a flat in-plane spin.
(() => {
  'use strict';
  if (window.__riskDeskNeon) return;
  window.__riskDeskNeon = true;

  const BOLTS = ['M28 6 L7 24 L17 27', 'M47 37 L57 40 L36 58'];
  const DOLLAR = ['M32 19 V45', 'M38 25 C36 21 26 21 26 27 C26 31 30 32 33 32 C40 32 40 41 33 42 C29 43 26 41 25 38'];
  const PALETTE = ['#d9fff4', '#a4ffe7', '#50ffc9', '#70ead4', '#32d9ee', '#1894b5', '#0b566a', '#062c35'];
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const fine = matchMedia('(hover: hover) and (pointer: fine)');
  const instances = new Map();
  const TAU = Math.PI * 2;
  const TURN_MS = 900;
  const clamp = (v, low, high) => Math.max(low, Math.min(high, v));
  const smooth = (t) => t * t * (3 - 2 * t);

  // Relief tuning: stroke height in texture units and the perspective camera.
  const RELIEF = 0.06;
  const CAM_DIST = 2.6;
  const FOV_TAN = Math.tan(0.32);

  const VERTEX = `#version 300 es
  void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
  }`;

  // Shared relief math: extrude the grayscale stroke field along +z with a
  // rounded cap, then shade it with a fixed light and a neon rim term.
  const RELIEF_GLSL = `
  float heightAt(vec2 uv) {
    if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) return 0.0;
    return texture(uHeight, uv).r * uRelief;
  }
  vec3 reliefNormal(vec2 uv, float h) {
    vec2 e = vec2(1.5 / uRes.x, 1.5 / uRes.y);
    float hx = heightAt(uv + vec2(e.x, 0.0)) - heightAt(uv - vec2(e.x, 0.0));
    float hy = heightAt(uv + vec2(0.0, e.y)) - heightAt(uv - vec2(0.0, e.y));
    return normalize(vec3(-hx / (2.0 * uRelief), -hy / (2.0 * uRelief), 1.0));
  }
  vec3 shade(vec3 n, float f) {
    // Two opposing fills plus a key keep every face of the relief lit while it
    // turns, so rotated geometry stays readable instead of going black.
    vec3 key = normalize(vec3(-0.42, 0.55, 0.72));
    vec3 fill = normalize(vec3(0.55, -0.35, 0.65));
    float diff = max(dot(n, key), 0.0) + 0.45 * max(dot(n, fill), 0.0);
    float spec = pow(max(dot(reflect(-key, n), vec3(0.0, 0.0, 1.0)), 0.0), 26.0);
    float rim = pow(1.0 - clamp(abs(n.z), 0.0, 1.0), 1.6);
    // The heat map drives the color: bright stroke cores stay near-white neon,
    // sloped flanks fall through teal into the dark base like NeonLogo.
    vec3 col = heat(f).rgb * (0.52 + 0.58 * diff);
    col += vec3(0.78, 1.0, 0.94) * spec * 0.6;
    col += heat(0.62).rgb * rim * 0.30;
    return col;
  }`;

  const FRAGMENT = `#version 300 es
  precision highp float;
  const float FOV_TAN = ${FOV_TAN.toFixed(6)};
  uniform sampler2D uBolts;
  uniform sampler2D uHeight;
  uniform sampler2D uPalette;
  uniform vec2 uRes;
  uniform vec2 uGain;
  uniform float uRelief;
  uniform float uAngle;
  uniform vec3 uHand;
  out vec4 outColor;

  vec4 heat(float f) { return texture(uPalette, vec2(clamp(f, 0.0, 1.0) * (255.0 / 256.0) + 0.5 / 256.0, 0.5)); }
  ${RELIEF_GLSL}
  vec2 markUV(vec3 p) { return p.xy + 0.5; }

  void main() {
    // Perspective ray through the mark plane at z=0.
    vec2 ndc = gl_FragCoord.xy / uRes * 2.0 - 1.0;
    float aspect = uRes.x / uRes.y;
    vec3 ro = vec3(0.0, 0.0, ${CAM_DIST.toFixed(2)});
    vec3 rd = normalize(vec3(ndc.x * aspect * FOV_TAN, ndc.y * FOV_TAN, -1.0));

    // Rotate the ray into mark space: the dollar relief turns about the
    // vertical axis, so the hover reads as a real 3D rotation. The slab is
    // widened so grazing rays still cross the thin relief during the turn.
    float c = cos(uAngle), s = sin(uAngle);
    mat3 rot = mat3(c, 0.0, -s, 0.0, 1.0, 0.0, s, 0.0, c);
    vec3 rdo = rot * rd;
    vec3 roo = rot * ro;
    float slab = uRelief + 0.5 * abs(rdo.x / max(abs(rdo.z), 1e-4));

    // Intersect the widened slab and refine the surface by bisection.
    float tA = (0.0 - roo.z) / rdo.z;
    float tB = (slab - roo.z) / rdo.z;
    float tNear = min(tA, tB), tFar = max(tA, tB);
    outColor = vec4(0.0);
    if (!(tFar < 0.0 || tNear > 6.0)) {
      float t0 = max(tNear, 0.0), t1 = tFar;
      for (int i = 0; i < 24; i++) {
        float mid = 0.5 * (t0 + t1);
        if (heightAt(markUV(roo + rdo * mid)) > roo.z + rdo.z * mid) t1 = mid; else t0 = mid;
      }
      vec3 pos = roo + rdo * 0.5 * (t0 + t1);
      vec2 uv = markUV(pos);
      float h = heightAt(uv);
      if (h > 0.0) {
        // Pointer-local heat swell, applied in screen space after shading.
        vec2 dv = gl_FragCoord.xy / uRes - uHand.xy;
        float d2 = dot(dv, dv);
        float on = uHand.z;
        float k = 1.0 + 0.05 * on * exp(-d2 / (0.28 * 0.28));

        vec3 n = rot * reliefNormal(uv, h);
        vec3 col = shade(n, clamp(h / max(uRelief, 1e-4), 0.0, 1.0)) * k;
        float alpha = smoothstep(0.02, 0.25, max(max(col.r, col.g), col.b));
        outColor = vec4(col, alpha);
      }
    }

    // The bolt fragments never turn: they are shaded as a fixed relief in
    // screen space and composited over the rotating dollar.
    vec2 staticUV = gl_FragCoord.xy / uRes;
    float boltH = texture(uBolts, staticUV).r * uGain.x;
    if (boltH > 0.01) {
      vec2 e = vec2(1.5 / uRes.x, 1.5 / uRes.y);
      float hx = texture(uBolts, staticUV + vec2(e.x, 0.0)).r - texture(uBolts, staticUV - vec2(e.x, 0.0)).r;
      float hy = texture(uBolts, staticUV + vec2(0.0, e.y)).r - texture(uBolts, staticUV - vec2(0.0, e.y)).r;
      vec3 bn = normalize(vec3(-hx / (2.0 * e.x) * uRelief, -hy / (2.0 * e.y) * uRelief, 1.0));
      vec3 bcol = shade(bn, clamp(boltH, 0.0, 1.0));
      float ba = smoothstep(0.02, 0.25, max(max(bcol.r, bcol.g), bcol.b));
      outColor = mix(outColor, vec4(bcol, ba), ba);
    }
  }`;

  function fallbackMarkup() {
    return `<svg class="rd-logo-svg" viewBox="0 0 64 64" fill="none" aria-hidden="true" focusable="false"><g class="rd-logo-bolts" stroke="currentColor" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round">${BOLTS.map(d => `<path d="${d}"/>`).join('')}</g><g class="rd-logo-dollar" stroke="currentColor" stroke-width="2.9" stroke-linecap="round" stroke-linejoin="round">${DOLLAR.map(d => `<path d="${d}"/>`).join('')}</g></svg><canvas class="rd-logo-canvas" aria-hidden="true"></canvas>`;
  }

  function compile(gl, type, source) {
    const shader = gl.createShader(type);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return shader;
    gl.deleteShader(shader);
    return null;
  }

  function texture(gl, width, height, pixels, flip = false) {
    const result = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, result);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, flip);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    if (pixels instanceof HTMLCanvasElement) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    return result;
  }

  function paletteBytes() {
    const stops = PALETTE.map(color => [1, 3, 5].map(offset => parseInt(color.slice(offset, offset + 2), 16)));
    const table = new Uint8Array(256 * 4);
    const floor = 34;
    for (let i = floor; i < 256; i++) {
      const x = (i - floor) / (255 - floor) * (stops.length - 1);
      const k = Math.min(stops.length - 2, Math.floor(x)), blend = x - k;
      for (let c = 0; c < 3; c++) table[i * 4 + c] = Math.round(stops[k][c] + (stops[k + 1][c] - stops[k][c]) * blend);
      table[i * 4 + 3] = Math.round(255 * clamp((i - floor) / 26, 0, 1));
    }
    return table;
  }

  function field(paths, stroke, size) {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = size;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (!ctx) return null;
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, size, size);
    // Shadow-only drawing produces a smooth grayscale field, not a sharp
    // source stroke surrounded by a cosmetic drop shadow.
    const offset = size * 3 + 64;
    ctx.shadowColor = '#fff';
    ctx.shadowBlur = (6 + .22 * 16) * (stroke * size / 64 / 17);
    ctx.shadowOffsetX = offset;
    ctx.strokeStyle = '#fff';
    ctx.lineCap = ctx.lineJoin = 'round';
    for (let pass = 0; pass < 2; pass++) {
      ctx.save();
      ctx.translate(-offset, 0);
      ctx.scale(size / 64, size / 64);
      ctx.lineWidth = stroke;
      for (const path of paths) ctx.stroke(new Path2D(path));
      ctx.restore();
    }
    const data = ctx.getImageData(0, 0, size, size).data;
    let peak = 0;
    for (let i = 0; i < data.length; i += 4) peak = Math.max(peak, data[i]);
    return { canvas, gain: peak ? clamp(235 / peak, 1, 4) : 1 };
  }

  function initialize(host) {
    if (instances.has(host)) return;
    host.innerHTML = fallbackMarkup();
    const canvas = host.querySelector('.rd-logo-canvas');
    const target = host.closest('.brand, .entry-brand, .pp-mark') || host;
    let gpu = null, failed = false, lost = false, disposed = false;
    let raf = 0, last = 0, inView = true, pausedAt = null;
    let width = 0, pixelRatio = 1, dirty = true, hovered = false, focused = false;
    let angle = 0, turnStart = null;
    const hand = { x: .5, y: .5, tx: .5, ty: .5, power: 0 };

    function releaseGPU(lose = false) {
      host.removeAttribute('data-neon-ready');
      if (!gpu) return;
      const { gl, program, vao, textures } = gpu;
      if (!gl.isContextLost()) {
        textures.forEach(t => gl.deleteTexture(t));
        gl.deleteVertexArray(vao);
        gl.deleteProgram(program);
        if (lose) gl.getExtension('WEBGL_lose_context')?.loseContext();
      }
      gpu = null;
    }

    function prepareGPU() {
      if (gpu || failed || lost || reduced.matches) return;
      let gl;
      try {
        gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false, powerPreference: 'low-power' });
      } catch { failed = true; return; }
      if (!gl) { failed = true; return; }
      const vertex = compile(gl, gl.VERTEX_SHADER, VERTEX), fragment = compile(gl, gl.FRAGMENT_SHADER, FRAGMENT);
      const program = vertex && fragment ? gl.createProgram() : null;
      if (!vertex || !fragment || !program) {
        if (vertex) gl.deleteShader(vertex);
        if (fragment) gl.deleteShader(fragment);
        gl.getExtension('WEBGL_lose_context')?.loseContext();
        failed = true; return;
      }
      gl.attachShader(program, vertex); gl.attachShader(program, fragment); gl.linkProgram(program);
      gl.deleteShader(vertex); gl.deleteShader(fragment);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
        gl.deleteProgram(program);
        gl.getExtension('WEBGL_lose_context')?.loseContext();
        failed = true; return;
      }
      const uniforms = {};
      for (const name of ['uBolts', 'uHeight', 'uPalette', 'uRes', 'uGain', 'uRelief', 'uAngle', 'uHand']) uniforms[name] = gl.getUniformLocation(program, name);
      gpu = { gl, program, uniforms, vao: gl.createVertexArray(), textures: [], gains: [1, 1] };
      dirty = true;
    }

    function resizeTextures() {
      if (!gpu || !dirty) return;
      const size = Math.max(1, Math.round(width * pixelRatio));
      const a = field(BOLTS, 3.4, size), b = field(DOLLAR, 2.9, size);
      if (!a || !b) { failed = true; releaseGPU(true); return; }
      const { gl } = gpu;
      gpu.textures.forEach(t => gl.deleteTexture(t));
      canvas.width = canvas.height = size;
      gpu.textures = [texture(gl, size, size, a.canvas, true), texture(gl, size, size, b.canvas, true), texture(gl, 256, 1, paletteBytes())];
      gpu.gains = [a.gain, b.gain];
      dirty = false;
    }

    function render() {
      if (reduced.matches) { host.removeAttribute('data-neon-ready'); return; }
      prepareGPU();
      resizeTextures();
      if (!gpu || lost) return;
      const { gl, uniforms: u, program, vao, textures, gains } = gpu;
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.disable(gl.BLEND);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(program); gl.bindVertexArray(vao);
      textures.forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); });
      gl.uniform1i(u.uBolts, 0); gl.uniform1i(u.uHeight, 1); gl.uniform1i(u.uPalette, 2);
      gl.uniform2f(u.uRes, canvas.width, canvas.height);
      gl.uniform2f(u.uGain, gains[0], gains[1]);
      gl.uniform1f(u.uRelief, RELIEF);
      gl.uniform1f(u.uAngle, angle);
      gl.uniform3f(u.uHand, hand.x, 1 - hand.y, hand.power);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindVertexArray(null);
      if (!host.hasAttribute('data-neon-ready') && gl.getError() !== gl.NO_ERROR) {
        failed = true; releaseGPU(true); return;
      }
      host.setAttribute('data-neon-ready', 'true');
    }

    function frame(now) {
      raf = 0;
      if (disposed || document.hidden || !inView) return;
      const dt = last ? Math.min((now - last) / 1000, .05) : 1 / 60;
      last = now;
      if (turnStart !== null) {
        const progress = clamp((now - turnStart) / TURN_MS, 0, 1);
        angle = TAU * smooth(progress);
        if (progress === 1) { turnStart = null; angle = 0; }
      }
      const want = !reduced.matches && (hovered || focused) ? 1 : 0;
      const follow = 1 - Math.pow(.002, dt);
      hand.x += (hand.tx - hand.x) * follow;
      hand.y += (hand.ty - hand.y) * follow;
      hand.power += (want - hand.power) * (1 - Math.pow(.001, dt));
      if (Math.abs(want - hand.power) < .003) hand.power = want;
      render();
      if (turnStart !== null || Math.abs(want - hand.power) > .003 || Math.abs(hand.tx - hand.x) > .001 || Math.abs(hand.ty - hand.y) > .001) wake();
      else last = 0;
    }

    function wake() {
      if (!raf && !disposed && !document.hidden && inView) raf = requestAnimationFrame(frame);
    }
    function beginTurn() {
      // Re-entry while a turn is running never stacks a second animation or
      // resets the current angle. The next completed hover can turn again.
      if (turnStart === null) { turnStart = performance.now(); angle = 0; }
    }
    function locate(event) {
      const box = host.getBoundingClientRect();
      hand.tx = clamp((event.clientX - box.left) / (box.width || 1), -.5, 1.5);
      hand.ty = clamp((event.clientY - box.top) / (box.height || 1), -.5, 1.5);
    }
    function enter(event) {
      if (reduced.matches || !fine.matches || event.pointerType === 'touch') return;
      hovered = true; locate(event); beginTurn(); wake();
    }
    function move(event) {
      if (!hovered || reduced.matches || !fine.matches || event.pointerType === 'touch') return;
      locate(event); wake();
    }
    function leave() { hovered = false; wake(); }
    function focus(event) {
      if (reduced.matches || !event.target.matches(':focus-visible')) return;
      focused = true; hand.tx = hand.ty = .5; beginTurn(); wake();
    }
    function blur(event) { if (!target.contains(event.relatedTarget)) { focused = false; wake(); } }
    function clearHover() { hovered = focused = false; wake(); }
    function sync() {
      if (document.hidden || !inView) {
        if (pausedAt === null) pausedAt = performance.now();
        cancelAnimationFrame(raf); raf = 0; last = 0;
        hovered = focused = false;
        return;
      }
      if (pausedAt !== null) {
        if (turnStart !== null) turnStart += performance.now() - pausedAt;
        pausedAt = null;
      }
      if (reduced.matches || !fine.matches) {
        hovered = focused = false; turnStart = null; angle = 0; hand.power = 0;
      }
      wake();
    }
    function resize() {
      const next = host.getBoundingClientRect().width;
      const nextRatio = Math.min(devicePixelRatio || 1, 2);
      if (next > 0 && (next !== width || nextRatio !== pixelRatio)) {
        width = next; pixelRatio = nextRatio; dirty = true; wake();
      }
    }
    function contextLost(event) {
      event.preventDefault(); lost = true; host.removeAttribute('data-neon-ready');
      gpu = null;
      // The turn can complete with the readable SVG while WebGL recovers.
      wake();
    }
    function contextRestored() { lost = failed = false; dirty = true; wake(); }

    const resizeObserver = new ResizeObserver(resize);
    const intersection = new IntersectionObserver(entries => { inView = entries.some(e => e.isIntersecting); sync(); });
    const instance = {
      sync,
      clearHover,
      dispose() {
        disposed = true; cancelAnimationFrame(raf);
        resizeObserver.disconnect(); intersection.disconnect();
        target.removeEventListener('pointerenter', enter);
        target.removeEventListener('pointermove', move);
        target.removeEventListener('pointerleave', leave);
        target.removeEventListener('pointercancel', leave);
        target.removeEventListener('focusin', focus);
        target.removeEventListener('focusout', blur);
        window.removeEventListener('resize', resize);
        canvas.removeEventListener('webglcontextlost', contextLost);
        canvas.removeEventListener('webglcontextrestored', contextRestored);
        releaseGPU(true);
      },
    };
    instances.set(host, instance);
    target.addEventListener('pointerenter', enter);
    target.addEventListener('pointermove', move);
    target.addEventListener('pointerleave', leave);
    target.addEventListener('pointercancel', leave);
    target.addEventListener('focusin', focus);
    target.addEventListener('focusout', blur);
    window.addEventListener('resize', resize, { passive: true });
    canvas.addEventListener('webglcontextlost', contextLost);
    canvas.addEventListener('webglcontextrestored', contextRestored);
    resizeObserver.observe(host); intersection.observe(host);
    resize(); sync();
  }

  function scan(root) {
    if (root.nodeType === 1 && root.matches('[data-neon-logo]')) initialize(root);
    root.querySelectorAll?.('[data-neon-logo]').forEach(initialize);
  }
  function boot() {
    scan(document);
    new MutationObserver(records => {
      for (const record of records) record.addedNodes.forEach(node => { if (node.nodeType === 1) scan(node); });
      for (const [host, instance] of instances) if (!host.isConnected) { instance.dispose(); instances.delete(host); }
    }).observe(document.body, { childList: true, subtree: true });
    document.addEventListener('visibilitychange', () => instances.forEach(instance => instance.sync()));
    window.addEventListener('blur', () => instances.forEach(instance => instance.clearHover()));
    window.addEventListener('pageshow', () => instances.forEach(instance => instance.sync()));
    reduced.addEventListener('change', () => instances.forEach(instance => instance.sync()));
    fine.addEventListener('change', () => instances.forEach(instance => instance.sync()));
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
})();
