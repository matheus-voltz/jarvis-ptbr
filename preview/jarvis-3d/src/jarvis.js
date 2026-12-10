// Public API and window behaviour. This is the only module the app needs to import.
//
//   import { createJarvis } from './src/jarvis.js';
//   const jarvis = createJarvis(document.getElementById('orb'));
//   jarvis.setState('listening');
//   jarvis.setState('thinking');
//   jarvis.setState('speaking');   // pass the TTS <audio> element once: jarvis.attachTts(el)
//   jarvis.setState('idle');
//
// Other calls: setAudioLevel(v), startMicrophone(), attachTts(el), setSize(px),
// minimize(), expand(), toggleMinimized(), resetPosition().

import { JarvisOrb } from './orb.js';
import { STATES } from './states.js';
import { JarvisAudio } from './audio.js';

const SIZE_FULL = 300;
const SIZE_MINI = 96;
const POS_KEY = 'jarvis-orb-position';

export function createJarvis(mountEl, options = {}) {
  // Outer wrapper: fixed, borderless, transparent; this is what you drag.
  const wrap = document.createElement('div');
  wrap.className = 'jarvis-wrap';
  wrap.style.cssText = 'position:fixed;left:0;top:0;background:transparent;border:0;touch-action:none;cursor:grab;user-select:none;';
  mountEl.replaceWith(wrap);
  const stage = document.createElement('div');
  stage.style.cssText = `width:${SIZE_FULL}px;height:${SIZE_FULL}px;`;
  wrap.appendChild(stage);

  const orb = new JarvisOrb(stage, options);
  const audio = new JarvisAudio();
  let state = 'idle';
  let externalLevel = 0;
  let mini = false;
  let size = SIZE_FULL;

  // ---- drag anywhere on the orb; position is remembered ----
  restorePosition();
  let drag = null;
  wrap.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    drag = { dx: e.clientX - wrap.offsetLeft, dy: e.clientY - wrap.offsetTop };
    wrap.setPointerCapture(e.pointerId);
    wrap.style.cursor = 'grabbing';
  });
  wrap.addEventListener('pointermove', (e) => {
    if (!drag) return;
    wrap.style.left = (e.clientX - drag.dx) + 'px';
    wrap.style.top = (e.clientY - drag.dy) + 'px';
  });
  const endDrag = () => {
    if (!drag) return;
    drag = null;
    wrap.style.cursor = 'grab';
    savePosition();
  };
  wrap.addEventListener('pointerup', endDrag);
  wrap.addEventListener('pointercancel', endDrag);
  // double-click toggles mini / full size
  wrap.addEventListener('dblclick', () => toggleMinimized());

  // ---- animation loop ----
  let prev = performance.now();
  function frame(now) {
    const dt = Math.min(0.05, (now - prev) / 1000);
    prev = now;
    const level = Math.max(externalLevel, audio.level());
    orb.update(dt, level);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  // ---- public API ----
  function applyLook(name) {
    const look = STATES[name];
    if (look) orb.setLook(look);
  }
  applyLook('idle');

  function setState(name, { instant = false } = {}) {
    if (!STATES[name]) throw new Error(`Unknown state: ${name}`);
    state = name;
    applyLook(name);
    if (instant) orb.snap();
    wrap.dataset.state = name;
  }

  function setAudioLevel(v) {
    externalLevel = Math.max(0, Math.min(1, Number(v) || 0));
  }

  async function startMicrophone() {
    await audio.startMic();
  }

  function attachTts(el) {
    audio.attachTtsElement(el);
  }

  function setSize(px) {
    size = Math.max(48, Math.min(800, Math.round(px)));
    stage.style.width = size + 'px';
    stage.style.height = size + 'px';
    orb.setSize(size);
  }

  function minimize() {
    if (mini) return;
    mini = true;
    setSize(SIZE_MINI);
  }

  function expand() {
    if (!mini) return;
    mini = false;
    setSize(SIZE_FULL);
  }

  function toggleMinimized() {
    mini ? expand() : minimize();
  }

  function resetPosition() {
    wrap.style.left = '24px';
    wrap.style.top = '24px';
    savePosition();
  }

  function savePosition() {
    try {
      localStorage.setItem(POS_KEY, JSON.stringify({ x: wrap.offsetLeft, y: wrap.offsetTop }));
    } catch (_) { /* storage disabled */ }
  }

  function restorePosition() {
    try {
      const pos = JSON.parse(localStorage.getItem(POS_KEY) || 'null');
      if (pos) { wrap.style.left = pos.x + 'px'; wrap.style.top = pos.y + 'px'; return; }
    } catch (_) { /* ignore */ }
    // default: centred on screen
    wrap.style.left = Math.max(0, (window.innerWidth - SIZE_FULL) / 2) + 'px';
    wrap.style.top = Math.max(0, (window.innerHeight - SIZE_FULL) / 2) + 'px';
  }

  return {
    setState, setAudioLevel, startMicrophone, attachTts,
    setSize, minimize, expand, toggleMinimized, resetPosition,
    get state() { return state; },
    get minimized() { return mini; },
    destroy() { orb.dispose(); wrap.remove(); },
  };
}
