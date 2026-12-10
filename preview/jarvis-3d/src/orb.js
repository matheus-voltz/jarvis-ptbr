// 3D holographic orb: particle shell + orbital particles + fresnel rim.
// Rendering only. Knows nothing about states or audio sources; it receives
// a target "look" and an audio level every frame.
import * as THREE from 'three';

const VERT = /* glsl */`
  uniform float uTime;
  uniform float uAudio;     // 0..1 smoothed audio level
  uniform float uSpin;      // rotation speed
  uniform float uBreath;    // breathing amplitude
  uniform float uOrbit;     // orbital particle speed
  uniform float uInstab;    // error instability
  uniform float uSuccess;   // success flash
  uniform float uSize;      // point size in px
  uniform float uPixel;     // device pixel ratio
  uniform float uRadius;    // sphere radius

  attribute vec4 aRand;     // x: shell depth, y: phase, z: tilt, w: size/brightness
  attribute float aLayer;   // 0 = shell, 1 = orbital ring

  varying float vAlpha;
  varying float vDepth;

  // cheap smooth noise from sines, good enough for organic drift
  float wob(vec3 p, float t) {
    return sin(p.x * 3.1 + t) * 0.5 + sin(p.y * 2.7 - t * 1.3) * 0.3 + sin(p.z * 3.7 + t * 0.7) * 0.2;
  }

  void main() {
    vec3 p;
    if (aLayer < 0.5) {
      // Shell: point on the sphere, thickness from aRand.x
      p = normalize(position) * uRadius * (0.92 + aRand.x * 0.16);
      // organic breathing + noise drift
      float n = wob(p, uTime * 0.8);
      p *= 1.0 + uBreath * sin(uTime * 1.6 + aRand.y * 6.2831) + 0.02 * n;
      // audio push: particles bulge out, more on the front-facing band
      float band = 0.5 + 0.5 * sin(p.y * 4.0 + uTime * 2.0);
      p *= 1.0 + uAudio * (0.12 + 0.18 * band) * (0.6 + aRand.w * 0.8);
      // error: unstable jitter
      p += uInstab * 0.05 * vec3(
        sin(uTime * 37.0 + aRand.x * 90.0),
        cos(uTime * 29.0 + aRand.y * 90.0),
        sin(uTime * 41.0 + aRand.z * 90.0));
    } else {
      // Orbital ring: particle on a tilted ellipse around the sphere
      float a = aRand.y * 6.2831 + uTime * uOrbit * (0.6 + aRand.x);
      float tilt = aRand.z * 3.1416;
      vec3 ring = vec3(cos(a), 0.0, sin(a)) * uRadius * (1.25 + 0.2 * aRand.w);
      float c = cos(tilt), s = sin(tilt);
      ring = vec3(ring.x, ring.y * c - ring.z * s, ring.y * s + ring.z * c);
      p = ring;
    }

    // Spin around Y
    float ca = cos(uTime * uSpin), sa = sin(uTime * uSpin);
    p = vec3(p.x * ca + p.z * sa, p.y, -p.x * sa + p.z * ca);

    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    vDepth = clamp((-mv.z - uRadius * 0.6) / (uRadius * 1.6), 0.0, 1.0);
    vAlpha = (0.35 + 0.65 * (1.0 - vDepth)) * (0.55 + 0.45 * aRand.w) * (1.0 + uSuccess * 0.6);
    gl_PointSize = uSize * uPixel * (0.6 + aRand.w * 0.8) * (1.0 + uAudio * 0.4) / max(0.1, -mv.z * 0.1);
    gl_Position = projectionMatrix * mv;
  }
`;

const FRAG = /* glsl */`
  uniform vec3 uColor;
  uniform vec3 uAccent;
  uniform float uGlow;
  varying float vAlpha;
  varying float vDepth;

  void main() {
    vec2 uv = gl_PointCoord - 0.5;
    float d = length(uv);
    if (d > 0.5) discard;
    // soft glowing core with a hot centre
    float core = smoothstep(0.5, 0.0, d);
    float hot = smoothstep(0.18, 0.0, d);
    vec3 col = mix(uColor, uAccent, hot * 0.6) * (1.0 + uGlow * 0.8);
    gl_FragColor = vec4(col * core * 1.5, clamp(core * vAlpha * 0.7, 0.0, 1.0));
  }
`;

const RIM_VERT = /* glsl */`
  varying vec3 vN;
  varying vec3 vV;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vN = normalize(normalMatrix * normal);
    vV = normalize(-mv.xyz);
    gl_Position = projectionMatrix * mv;
  }
`;

const RIM_FRAG = /* glsl */`
  uniform vec3 uColor;
  uniform float uGlow;
  uniform float uAudio;
  varying vec3 vN;
  varying vec3 vV;
  void main() {
    // fresnel: bright edge, transparent centre = volumetric look
    float f = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), 2.2);
    float a = f * (0.5 + 0.5 * uGlow + 0.4 * uAudio);
    gl_FragColor = vec4(uColor * (1.0 + uGlow), a);
  }
`;

export class JarvisOrb {
  constructor(container, opts = {}) {
    this.container = container;
    this.count = opts.count ?? 9000;
    this.radius = 1.0;

    this.renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, premultipliedAlpha: false });
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    container.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(40, 1, 0.1, 50);
    this.camera.position.set(0, 0, 4.2);

    this._buildParticles();
    this._buildRim();

    // Target look, lerped each frame so state changes are smooth
    this.look = {
      color: new THREE.Color(0.25, 0.85, 1.0),
      accent: new THREE.Color(0.85, 1.0, 1.0),
      spin: 0.15, breath: 0.02, orbit: 0.2, instab: 0, success: 0, glow: 0,
      orbitVisible: 0.35,
    };
    this.current = {
      color: this.look.color.clone(), accent: this.look.accent.clone(),
      spin: 0.15, breath: 0.02, orbit: 0.2, instab: 0, success: 0, glow: 0,
      orbitVisible: 0.35,
    };
    this.audio = 0;
    this.time = 0;
    this._resize();
    this._onResize = () => this._resize();
    window.addEventListener('resize', this._onResize);
  }

  _buildParticles() {
    const n = this.count;
    const pos = new Float32Array(n * 3);
    const rand = new Float32Array(n * 4);
    const layer = new Float32Array(n);
    const golden = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < n; i++) {
      const isOrbit = i >= Math.floor(n * 0.82);
      // even distribution on the sphere
      const y = 1 - (i / (n - 1)) * 2;
      const r = Math.sqrt(Math.max(0, 1 - y * y));
      const th = golden * i;
      pos[i * 3] = Math.cos(th) * r;
      pos[i * 3 + 1] = y;
      pos[i * 3 + 2] = Math.sin(th) * r;
      rand[i * 4] = Math.random();
      rand[i * 4 + 1] = Math.random();
      rand[i * 4 + 2] = Math.random();
      rand[i * 4 + 3] = Math.random();
      layer[i] = isOrbit ? 1 : 0;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.setAttribute('aRand', new THREE.BufferAttribute(rand, 4));
    geo.setAttribute('aLayer', new THREE.BufferAttribute(layer, 1));
    this.uniforms = {
      uTime: { value: 0 }, uAudio: { value: 0 }, uSpin: { value: 0.15 }, uBreath: { value: 0.02 },
      uOrbit: { value: 0.2 }, uInstab: { value: 0 }, uSuccess: { value: 0 },
      uSize: { value: 2.2 }, uPixel: { value: this.renderer.getPixelRatio() }, uRadius: { value: this.radius },
      uColor: { value: new THREE.Color(0.25, 0.85, 1.0) }, uAccent: { value: new THREE.Color(0.85, 1, 1) },
      uGlow: { value: 0 },
    };
    const mat = new THREE.ShaderMaterial({
      vertexShader: VERT, fragmentShader: FRAG, uniforms: this.uniforms,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    this.points = new THREE.Points(geo, mat);
    this.scene.add(this.points);
  }

  _buildRim() {
    const geo = new THREE.SphereGeometry(this.radius * 1.02, 48, 32);
    this.rimUniforms = {
      uColor: { value: new THREE.Color(0.25, 0.85, 1.0) }, uGlow: { value: 0 }, uAudio: { value: 0 },
    };
    const mat = new THREE.ShaderMaterial({
      vertexShader: RIM_VERT, fragmentShader: RIM_FRAG, uniforms: this.rimUniforms,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.FrontSide,
    });
    this.rim = new THREE.Mesh(geo, mat);
    this.scene.add(this.rim);
  }

  _resize() {
    const w = this.container.clientWidth || 300, h = this.container.clientHeight || 300;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.uniforms.uSize.value = Math.max(2.2, Math.min(w, h) / 75);
  }

  setSize(px) {
    this.container.style.width = px + 'px';
    this.container.style.height = px + 'px';
    this._resize();
  }

  /** Called each frame: lerps the look toward the target, then draws. */
  update(dt, audioLevel) {
    this.time += dt;
    // audio: fast attack, slow release, so pulses look organic
    const target = Math.max(0, Math.min(1, audioLevel));
    this.audio += (target - this.audio) * (target > this.audio ? 0.5 : 0.12);

    const k = 1 - Math.exp(-dt * 4); // ~0.25s transitions
    const c = this.current, l = this.look;
    c.color.lerp(l.color, k); c.accent.lerp(l.accent, k);
    for (const key of ['spin', 'breath', 'orbit', 'instab', 'success', 'glow', 'orbitVisible']) {
      c[key] += (l[key] - c[key]) * k;
    }
    const u = this.uniforms;
    u.uTime.value = this.time;
    u.uAudio.value = this.audio;
    u.uSpin.value = c.spin;
    u.uBreath.value = c.breath;
    u.uOrbit.value = c.orbit;
    u.uInstab.value = c.instab;
    u.uSuccess.value = c.success;
    u.uColor.value.copy(c.color);
    u.uAccent.value.copy(c.accent);
    u.uGlow.value = c.glow;
    this.rimUniforms.uColor.value.copy(c.color);
    this.rimUniforms.uGlow.value = c.glow;
    this.rimUniforms.uAudio.value = this.audio;

    this.renderer.render(this.scene, this.camera);
  }

  /** Jump straight to the current target look (no transition). Used for tests and first frame. */
  snap() {
    const c = this.current, l = this.look;
    c.color.copy(l.color); c.accent.copy(l.accent);
    for (const key of ['spin', 'breath', 'orbit', 'instab', 'success', 'glow', 'orbitVisible']) c[key] = l[key];
  }

  /** Target look for a named visual look (see states.js). */
  setLook(look) {
    const l = this.look;
    l.color.setRGB(...look.color);
    l.accent.setRGB(...look.accent);
    l.spin = look.spin; l.breath = look.breath; l.orbit = look.orbit;
    l.instab = look.instab ?? 0; l.success = look.success ?? 0; l.glow = look.glow ?? 0;
    l.orbitVisible = look.orbitVisible ?? 0.35;
  }

  dispose() {
    window.removeEventListener('resize', this._onResize);
    this.points.geometry.dispose(); this.points.material.dispose();
    this.rim.geometry.dispose(); this.rim.material.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}
