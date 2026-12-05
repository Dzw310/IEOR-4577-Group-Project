// Risk Desk neon mark. Heat-field/palette rendering adapted from React Bits
// NeonLogo by David Haz (2026), MIT + Commons Clause. See licenses/react-bits.txt.
// https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/NeonLogo
// Fixed custom geometry replaces image/font loading. The whole mark (both
// lightning fragments and the dollar) is one 3D neon-tube solid: every stroke
// is a capsule sphere-traced from a signed distance field, so the hover turn
// spins the entire mark in place about its vertical center axis with lit glass
// at every angle instead of a flat card that vanishes edge-on.
(() => {
  'use strict';
  if (window.__riskDeskNeon) return;
  window.__riskDeskNeon = true;

  // Stroke network in the original 64-unit viewBox. Each stroke is sampled to a
  // polyline once; the same polylines feed the SVG fallback and the tube SDF,
  // so the 2D and 3D representations can never drift apart.
  const cubic = (p0, p1, p2, p3, steps = 8) => {
    const pts = [p0];
    for (let i = 1; i <= steps; i++) {
      const t = i / steps, u = 1 - t;
      pts.push([
        u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0],
        u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1],
      ]);
    }
    return pts;
  };
  const STROKES = [
    // Tube radii run heavier than the approved thin pass (bolts +41%, dollar
    // +24%) so the mark reads as chunky glass rods in three dimensions while the
    // dollar's counters stay open. Fallback stroke widths derive from these.
    { group: 'bolts', r: 2.4, pts: [[28, 6], [7, 24], [17, 27]] },
    { group: 'bolts', r: 2.4, pts: [[47, 37], [57, 40], [36, 58]] },
    { group: 'dollar', r: 1.8, pts: [[32, 19], [32, 45]] },
    { group: 'dollar', r: 1.8, pts: cubic([38, 25], [36, 21], [26, 21], [26, 27]) },
    { group: 'dollar', r: 1.8, pts: cubic([26, 27], [26, 31], [30, 32], [33, 32]) },
    { group: 'dollar', r: 1.8, pts: cubic([33, 32], [40, 32], [40, 41], [33, 42]) },
    { group: 'dollar', r: 1.8, pts: cubic([33, 42], [29, 43], [26, 41], [25, 38]) },
  ];
  const pathOf = (pts) => pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(2)} ${p[1].toFixed(2)}`).join(' ');
  // Tube capsules in centered uv space so the rotation axis passes through the
  // origin and the mark spins exactly in place.
  // Screen-up is +y while viewBox y grows downward, so negate the offset to
  // keep the WebGL mark oriented like the SVG fallback.
  const SEGS = [];
  for (const stroke of STROKES) {
    for (let i = 0; i + 1 < stroke.pts.length; i++) {
      SEGS.push({
        a: [stroke.pts[i][0] / 64 - .5, .5 - stroke.pts[i][1] / 64],
        b: [stroke.pts[i + 1][0] / 64 - .5, .5 - stroke.pts[i + 1][1] / 64],
        r: stroke.r / 64,
      });
    }
  }
  const PALETTE = ['#d9fff4', '#a4ffe7', '#50ffc9', '#70ead4', '#32d9ee', '#1894b5', '#0b566a', '#062c35'];
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const fine = matchMedia('(hover: hover) and (pointer: fine)');
  const instances = new Map();
  const TAU = Math.PI * 2;
  const TURN_MS = 900;
  const clamp = (v, low, high) => Math.max(low, Math.min(high, v));
  const smooth = (t) => t * t * (3 - 2 * t);

  // Camera tuning: far enough back and narrow enough that the spin does not
  // swing off-center, close enough to keep a readable perspective turn.
  // The frustum is tuned so the mark's ink fills its host box like the original
  // field renderer did (~88% of the width), keeping brand spacing tight.
  const CAM_DIST = 3.8;
  const FOV_TAN = (0.45 / 3.8) / 0.79;

  const VERTEX = `#version 300 es
  void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
  }`;

  // Tube distance math: capsules in the z=0 plane form one closed solid, so
  // sphere tracing converges smoothly at every viewing angle.
  const TUBE_GLSL = `
  float map(vec3 p) {
    float d = 1e9;
    for (int i = 0; i < uCount; i++) {
      vec4 s = uSeg[i];
      vec2 ab = s.zw - s.xy;
      float h = clamp(dot(p.xy - s.xy, ab) / max(dot(ab, ab), 1e-9), 0.0, 1.0);
      d = min(d, length(vec3(p.xy - (s.xy + h * ab), p.z)) - uRad[i]);
    }
    return d;
  }
  vec3 tubeNormal(vec3 p) {
    vec2 e = vec2(1.0, -1.0) * 0.0012;
    return normalize(e.xyy * map(p + e.xyy) + e.yyx * map(p + e.yyx) +
                     e.yxy * map(p + e.yxy) + e.xxx * map(p + e.xxx));
  }`;

  const FRAGMENT = `#version 300 es
  precision highp float;
  const float FOV_TAN = ${FOV_TAN.toFixed(6)};
  uniform sampler2D uPalette;
  uniform vec4 uSeg[${SEGS.length}];
  uniform float uRad[${SEGS.length}];
  uniform int uCount;
  uniform vec2 uRes;
  uniform float uAngle;
  uniform vec3 uHand;
  out vec4 outColor;

  vec4 heat(float f) { return texture(uPalette, vec2(clamp(f, 0.0, 1.0) * (255.0 / 256.0) + 0.5 / 256.0, 0.5)); }
  ${TUBE_GLSL}

  void main() {
    // Perspective ray from a camera fixed on the mark's center axis.
    vec2 ndc = gl_FragCoord.xy / uRes * 2.0 - 1.0;
    float aspect = uRes.x / uRes.y;
    vec3 ro = vec3(0.0, 0.0, ${CAM_DIST.toFixed(2)});
    vec3 rd = normalize(vec3(ndc.x * aspect * FOV_TAN, ndc.y * FOV_TAN, -1.0));

    // The whole mark turns about the vertical axis through its center and the
    // camera stays on that axis, so the silhouette spins in place: no lateral
    // drift and no fade, only perspective foreshortening of solid glass tubes.
    float c = cos(uAngle), s = sin(uAngle);
    mat3 rot = mat3(c, 0.0, -s, 0.0, 1.0, 0.0, s, 0.0, c);
    vec3 rdo = rot * rd;
    vec3 roo = rot * ro;

    // Sphere-trace inside the tube network's bounding sphere.
    float bq = dot(roo, rdo);
    float cq = dot(roo, roo) - 0.5 * 0.5;
    float disc = bq * bq - cq;
    // Screen-space bloom: distance from each pixel to the mark's plane footprint
    // reproduces the soft neon halo the blurred coverage field used to give.
    float glow = 0.0;
    if (abs(rdo.z) > 1e-5) {
      float tPlane = -roo.z / rdo.z;
      if (tPlane > 0.0) {
        vec2 q = roo.xy + rdo.xy * tPlane;
        glow = exp(-max(map(vec3(q, 0.0)), 0.0) * 45.0);
      }
    }
    outColor = vec4(0.0);
    if (disc > 0.0) {
      float sq = sqrt(disc);
      float t = max(-bq - sq, 0.0);
      float tEnd = min(-bq + sq, ${'8.0'});
      bool hit = false;
      for (int i = 0; i < 72 && !hit; i++) {
        float d = map(roo + rdo * t);
        if (d < 0.0012) { hit = true; break; }
        t += d * 0.85;
        if (t > tEnd) break;
      }
      if (hit) {
        vec3 p = roo + rdo * t;
        // rot carries world rays into object space, so the surface normal has to
        // come back out through its inverse. Reusing rot would spin the lighting
        // with the mark and read camera-facing glass as grazing mid-turn.
        vec3 n = transpose(rot) * tubeNormal(p);
        float facing = clamp(abs(n.z), 0.0, 1.0);

        // Pointer-local heat response, as in the original NeonLogo treatment:
        // the hot region swells the field slightly and opens bright contour
        // bands around the cursor while it is over the mark.
        vec2 dv = gl_FragCoord.xy / uRes - uHand.xy;
        float d2 = dot(dv, dv);
        float on = uHand.z;
        // The palette runs bright -> deep with increasing index, so facing glass
        // takes the near-white neon end and grazing flanks fall into teal.
        float f = mix(0.88, 0.28, pow(facing, 0.6));
        f = max(f * (1.0 - 0.055 * on * exp(-d2 / (0.28 * 0.28))), 0.0);
        float r = sqrt(d2) / 0.46;
        float k = r < 0.45 ? mix(1.0, 0.6, r / 0.45) : mix(0.6, 0.0, clamp((r - 0.45) / 0.55, 0.0, 1.0));
        f *= 1.0 - 0.32 * on * k;

        // Emissive glass: facing surfaces stay near-white neon, grazing flanks
        // fall through teal into the deep base and a rim keeps edges glowing.
        vec3 col = heat(f).rgb * (0.74 + 0.36 * facing);
        float spec = pow(max(dot(reflect(-vec3(0.0, 0.0, 1.0), n), vec3(0.0, 0.0, 1.0)), 0.0), 42.0);
        col += vec3(0.85, 1.0, 0.96) * spec * 0.35;
        col += heat(0.7).rgb * pow(1.0 - facing, 2.2) * 0.5;
        col += heat(0.5).rgb * glow * 0.30;
        // The hovering hand also lifts the neon itself: a soft halo brightens
        // the strokes near the cursor, restoring the original glow response.
        float halo = on * exp(-d2 / (0.34 * 0.34));
        col += heat(0.85).rgb * halo * 0.9 + vec3(0.55, 1.0, 0.9) * halo * halo * 0.5;
        float a = clamp(max(max(col.r, col.g), col.b) * 1.6, 0.0, 1.0);
        outColor = vec4(col * a, a);
      }
      else if (glow > 0.02) {
        // Miss pixels near the tubes carry the soft neon halo outward.
        float ga = clamp(glow * 0.9, 0.0, 1.0);
        vec3 gcol = heat(0.55).rgb * glow;
        outColor = vec4(gcol * ga, ga);
      }
    }
  }`;

  function fallbackMarkup() {
    const group = (name) => STROKES.filter(s => s.group === name).map(s => `<path d="${pathOf(s.pts)}"/>`).join('');
    const widthOf = (name) => (STROKES.find(s => s.group === name).r * 2).toFixed(2);
    return `<svg class="rd-logo-svg" viewBox="0 0 64 64" fill="none" aria-hidden="true" focusable="false"><g class="rd-logo-bolts" stroke="currentColor" stroke-width="${widthOf('bolts')}" stroke-linecap="round" stroke-linejoin="round">${group('bolts')}</g><g class="rd-logo-dollar" stroke="currentColor" stroke-width="${widthOf('dollar')}" stroke-linecap="round" stroke-linejoin="round">${group('dollar')}</g></svg><canvas class="rd-logo-canvas" aria-hidden="true"></canvas>`;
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
      for (const name of ['uPalette', 'uSeg', 'uRad', 'uCount', 'uRes', 'uAngle', 'uHand']) uniforms[name] = gl.getUniformLocation(program, name);
      gpu = { gl, program, uniforms, vao: gl.createVertexArray(), textures: [] };
      // The tube network is static geometry: upload its capsules once.
      gl.useProgram(program);
      const segFlat = new Float32Array(SEGS.length * 4);
      const radFlat = new Float32Array(SEGS.length);
      SEGS.forEach((seg, i) => {
        segFlat.set([...seg.a, ...seg.b], i * 4);
        radFlat[i] = seg.r;
      });
      gl.uniform4fv(uniforms.uSeg, segFlat);
      gl.uniform1fv(uniforms.uRad, radFlat);
      gl.uniform1i(uniforms.uCount, SEGS.length);
      dirty = true;
    }

    function resizeTextures() {
      if (!gpu || !dirty) return;
      const size = Math.max(1, Math.round(width * pixelRatio));
      const { gl } = gpu;
      gpu.textures.forEach(t => gl.deleteTexture(t));
      canvas.width = canvas.height = size;
      gpu.textures = [texture(gl, 256, 1, paletteBytes())];
      dirty = false;
    }

    function render() {
      if (reduced.matches) { host.removeAttribute('data-neon-ready'); return; }
      prepareGPU();
      resizeTextures();
      if (!gpu || lost) return;
      const { gl, uniforms: u, program, vao, textures } = gpu;
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.disable(gl.BLEND);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(program); gl.bindVertexArray(vao);
      textures.forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); });
      gl.uniform1i(u.uPalette, 0);
      gl.uniform2f(u.uRes, canvas.width, canvas.height);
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
