# Beat Motion Physics & Zero-Lag Engineering Rules

Every visual event in a Pulse Director film must feel **physically struck by the music**, never floating loosely behind it. These rules encode the exact math proven in production.

---

## 1. Why Conventional Animation Feels "Off-Beat"

Most web animations fail beat sync for three reasons:
1. **Ramp-in Lag**: Starting an ease-in opacity/scale ramp *at* the beat timestamp means the visual peak arrives `150–250ms` **after** the viewer already heard the hit. Human perception notices audio-visual lag above `~35ms`.
2. **Temporal Motion-Blur Smear (`tmix`)**: Averaging 3 subframes across hard beat cuts creates muddy ghosting right on the impact frame and shifts perceived impact by half a frame.
3. **Sub-Frame Rounding Jitter**: Triggering `t >= 12.341` when `30fps` samples frames at `12.333` and `12.367` can delay a cut by an entire `33ms` frame unless timestamps are snapped and epsilon-buffered.

---

## 2. The Four Zero-Lag Laws

### Law 1 — Frame-Snapped Timestamps + Epsilon Guard
`scripts/analyze_beats.py` snaps every detected onset `t` to the exact nearest output frame boundary:

```python
f = int(round(t * fps))
tf = round(f / fps, 4)
```

In your stage's `window.seek(t)`, always compare with a `-0.004s` epsilon:

```js
const isActive = t >= ts - 0.004;
```

This guarantees that frame `f` (whose floating-point timestamp might be `12.3333333...`) ALWAYS triggers an event snapped to `12.3333`.

### Law 2 — Instant Impact Recoil (`hitRecoil`)
Instead of easing *in* from `0 -> 1` after the beat, appear **immediately at full visibility (`opacity: 1`) on the exact beat frame at overshoot scale (`1.0 + amp`)**, then decay exponentially back to rest (`1.0`):

```js
function hitRecoil(t, hitTime, amp = 0.08, decay = 22.0) {
  const dt = t - hitTime;
  if (dt < -0.004 || dt > 0.35) return 0;
  return amp * Math.exp(-Math.max(0, dt) * decay);
}
```

Recommended recoil amplitudes:
- **Subtle background collage card**: `amp = 0.04–0.055`, `decay = 22`
- **Hero image or product card**: `amp = 0.08–0.11`, `decay = 22`
- **Bold kinetic word (`1–3` words)**: `amp = 0.12–0.16`, `decay = 20`
- **Stamp / shock slam**: `amp = 0.25–0.34`, `decay = 18` + damped screen shake:

```js
function impactShake(t, hitTime, maxPx = 16, dur = 0.28) {
  const dt = t - hitTime;
  if (dt < -0.004 || dt > dur) return [0, 0];
  const d = Math.max(0, dt);
  const amp = Math.exp(-d * 14) * maxPx;
  return [Math.sin(d * 95) * amp, Math.cos(d * 80) * amp * 0.7];
}
```

### Law 3 — Continuous Pulse Turnover (Zero Dead Holds)
Never leave a scene frozen for `3–4` seconds while the music keeps pulsing. Bind a `pulseIndex` helper to the current act's pulse array so every musical pulse swaps a layer, shifts focus, highlights a card, or fires a recoil:

```js
function pulseIndex(pulses, t) {
  let idx = -1;
  for (let i = 0; i < pulses.length; i++) {
    if (t >= pulses[i] - 0.004) idx = i;
    else break;
  }
  return idx;
}

function lastPulseRecoil(pulses, t, amp = 0.05) {
  const i = pulseIndex(pulses, t);
  return i < 0 ? 0 : hitRecoil(t, pulses[i], amp);
}

function globalBeatPulse(strongBeats, t) {
  let maxP = 0;
  for (let i = 0; i < strongBeats.length; i++) {
    const dt = t - strongBeats[i];
    if (dt >= -0.004 && dt < 0.22) {
      const p = Math.exp(-Math.max(0, dt) * 20.0);
      if (p > maxP) maxP = p;
    }
  }
  return maxP;
}
```

### Law 4 — Real 12-Band FFT Audio Reactivity
When rendering equalizers, waveforms, glowing rings, or reactive typography, read the real per-frame `spectrum_12band` array from `beats.json` rather than faking `Math.sin(t * 10)`:

```js
function getSpectrumBands(spec, t, fps = 30) {
  const idx = Math.max(0, Math.min(spec.length - 1, Math.round(t * fps)));
  return spec[idx]; // 12 integers in [0..99], geometrically spaced 60Hz..7500Hz
}
```

---

## 3. Pure Determinism Checklist

Your `window.seek(t)` function is called out-of-order across multiple parallel Chromium workers (`worker 0` renders frame `0`, `worker 1` renders frame `1`, etc.). Therefore:

- **NEVER** depend on state from the previous frame (`prevX`, `counter++`, `requestAnimationFrame` loops).
- **NEVER** use CSS `transition:` or `@keyframes` for beat-synced elements — compute every `opacity`, `transform`, `strokeDashoffset`, and `src` directly from `t`.
- **NEVER** use `Math.random()` — use deterministic hashes of frame index `fIdx = Math.floor(t * 15)` for organic dust, flicker, or jitter.
- **ALWAYS** preload every image used during the film in a hidden preload block so `img.src` swaps are instantaneous in memory with zero network stalls.
- **ALWAYS** render with `--subframes 1` for beat-locked hard cuts.
