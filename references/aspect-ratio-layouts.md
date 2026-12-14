# Multi-Aspect Composition & Widescreen Re-Composition Guide

Never lazily crop a `9:16` vertical film into `16:9` or slap blurred pillarboxes on the sides. Pulse Director **re-composes the stage natively** for each canvas geometry while reusing the exact same `beats.json` pulse schedule, `12-band FFT` spectrum, and real media library.

---

## Aspect Ratio Geometry Comparison

| Aspect Ratio | Resolution | Primary Platforms | Background Wall Grid | Satellite Framing | Multi-Card / UI Spread |
|---|---|---|---|---|---|
| **`9:16` Vertical** | `1080x1920` | Instagram Reels, TikTok, YouTube Shorts | `6` layered tiles (`2` cols × `3` rows) edge-to-edge | `1` floating satellite offsetting the center hero | Vertically stacked cards + `2`-col chip/tile grids |
| **`16:9` Fullscreen Cinema** | `1920x1080` | YouTube, LinkedIn, X/Twitter, GitHub README, Keynotes | `10` layered tiles (`5` top row + `5` bottom row) edge-to-edge | **Dual symmetrical flanking satellites** (left & right of center hero) | **2-column split spreads** & **`4`-column horizontal grids** |
| **`1:1` Square** | `1080x1080` | LinkedIn Feed, Instagram Carousel, Portfolio | `6–9` balanced tiles (`3×2` or `3×3`) | Compact corner accents around centered hero | `2`-col balanced card layout |
| **`4:5` Portrait** | `1080x1350` | Instagram Feed, LinkedIn Mobile | `6` layered tiles (`2×3` compact) | Single offset accent | Stacked compact cards |

---

## Proven `16:9` Fullscreen Cinema Rules (Distilled from Libertion 16:9 Edition)

When directing a `1920x1080` widescreen film, apply these six architectural adaptations:

1. **10-Tile Edge-to-Edge Background Wall (`activeSlot = pi % 11`)**:
   - Place `5` overlapping tiles along the top half (`y ≈ -20px`, `h ≈ 565px`) and `5` along the bottom half (`y ≈ 535px`, `h ≈ 575px`), spanning `x = -25px .. 1950px`.
   - On every musical pulse `pi`, highlight and recoil the active slot (`opacity: 0.86`, `scale: 1 + pr * 1.4`) while the remaining `9` hold steady at `0.62` — creating continuous cinema motion across the full 16:9 frame with zero dead sidebars.
2. **Tri-Focal Center + Dual Flanking Satellites**:
   - Anchor the hero print/visual dead-center at `(960, 540)` (`~760×850px`).
   - Flank it with symmetrical left (`left: ~115px`) and right (`left: ~1375px`) satellites (`~430×550px`) with opposite tilt (`-3.5deg` vs `+3.5deg`) and **counter-phase vertical drift** (`-driftY * 0.5` vs `+driftY * 0.5`).
3. **Horizontal Split-Stage Storytelling**:
   - Pair giant kinetic words on the left (`left: 26%`) against hero artwork on the right (`left: 890px`).
   - Expand `2×2` grids into sweeping **`4`-column horizontal gallery strips** (`grid-template-columns: repeat(4, 1fr)`).
   - For reality/problem collision acts, split into **2 balanced horizontal columns** (e.g., giant hero anchor card on the left + two stacked proof/alert cards on the right), unified dead-center by an impact stamp.
4. **Wide Product / Proof Cards (`1400px` Stage Span)**:
   - Center showcase cards horizontally (`left: 260px; right: 260px; top: 50%; transform: translateY(-50%)`).
   - Lay out metric chips, payment tiles, or feature pills in crisp `4`-column horizontal rows so viewers scan left-to-right naturally.
   - Stretch the live `12-band FFT` equalizer cleanly across the full card width.
5. **Wide Elliptical Contrast Scrim & Typography Scale**:
   - Widen the dead-center feathered radial scrim to `~1400×460px` (`radial-gradient(ellipse at 50% 50%, ...)`).
   - Keep floating headlines ultra-minimal (`1–3` words) at `~130–145px`, centered vertically at `top: 50%` so every beat hit lands cleanly on desktop monitors, laptops, and mobile landscape views alike.
6. **Exact Same Audio DSP & Beat Schedule**:
   - Reuse the identical `work/beats.json` and `work/soundtrack.wav` across `9:16` and `16:9` builds — every cut, recoil, silence drop, and FFT bar stays 100% locked across both editions!

---

## Starter Templates

- Vertical (`9:16`, `1080x1920`): [references/starter-stage.html](./starter-stage.html)
- Fullscreen Cinema (`16:9`, `1920x1080`): [references/starter-stage-16x9.html](./starter-stage-16x9.html)
