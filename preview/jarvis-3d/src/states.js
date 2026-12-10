// Assistant states -> visual looks. Each look is a target the renderer lerps to.
// Colours are linear RGB (0..1). Adding a state means adding one entry here.

export const STATES = {
  idle: {
    color: [0.25, 0.85, 1.0], accent: [0.85, 1.0, 1.0],
    spin: 0.15, breath: 0.02, orbit: 0.2, glow: 0.0, orbitVisible: 0.35,
  },
  listening: {
    // particles react to the microphone level (audio drives the look)
    color: [0.3, 0.9, 1.0], accent: [0.9, 1.0, 1.0],
    spin: 0.25, breath: 0.03, orbit: 0.3, glow: 0.2, orbitVisible: 0.5,
  },
  thinking: {
    // fast orbits and more complex motion
    color: [0.35, 0.8, 1.0], accent: [0.8, 0.95, 1.0],
    spin: 0.7, breath: 0.035, orbit: 2.4, glow: 0.25, orbitVisible: 1.0,
  },
  speaking: {
    // pulses in sync with the TTS audio level
    color: [0.4, 0.9, 1.0], accent: [1.0, 1.0, 1.0],
    spin: 0.3, breath: 0.03, orbit: 0.6, glow: 0.4, orbitVisible: 0.6,
  },
  executing: {
    color: [0.62, 0.36, 1.0], accent: [0.9, 0.8, 1.0],
    spin: 0.5, breath: 0.03, orbit: 1.2, glow: 0.3, orbitVisible: 1.0,
  },
  warning: {
    color: [1.0, 0.55, 0.15], accent: [1.0, 0.85, 0.5],
    spin: 0.35, breath: 0.05, orbit: 0.5, glow: 0.6, orbitVisible: 0.5,
  },
  error: {
    color: [1.0, 0.2, 0.2], accent: [1.0, 0.6, 0.5],
    spin: 0.4, breath: 0.02, orbit: 0.8, glow: 0.5, instab: 1.0, orbitVisible: 0.4,
  },
  success: {
    color: [0.3, 1.0, 0.8], accent: [0.8, 1.0, 0.95],
    spin: 0.3, breath: 0.03, orbit: 0.4, glow: 0.7, success: 1.0, orbitVisible: 0.5,
  },
};
