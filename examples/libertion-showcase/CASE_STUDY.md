# Case Study — Libertion Launch Film ("Myth Meets Reality", 70s)

> Built entirely with the workflow encoded into **Pulse Director**: **0 AI images**, **0 TTS voiceovers**, **0 stock SFX**, **0 video editors** — just real live Vivaldi, authentic public-domain museum prints, and deterministic code, natively composed for **both `16:9` Fullscreen Cinema (`1920x1080`) and `9:16` Vertical (`1080x1920`)**.

<table>
  <tr>
    <th width="66%"><code>16:9</code> Fullscreen Cinema (<code>1920×1080</code>)</th>
    <th width="34%"><code>9:16</code> Vertical Reels (<code>1080×1920</code>)</th>
  </tr>
  <tr>
    <td align="center" valign="top">

https://github.com/user-attachments/assets/ada1fbfd-92b1-4512-8717-13f8700f64e8

    </td>
    <td align="center" valign="top">

https://github.com/user-attachments/assets/8eaeb884-9572-4c11-898e-2dc4e59696c6

    </td>
  </tr>
  <tr>
    <td align="center"><a href="https://github.com/karamahmed01/pulse-director/releases/download/v1.0.0/libertion-launch-16x9-1080p-70s.mp4">Download <code>1920×1080</code> Master</a></td>
    <td align="center"><a href="https://github.com/karamahmed01/pulse-director/releases/download/v1.0.0/libertion-launch-9x16-1080p-70s.mp4">Download <code>1080×1920</code> Master</a></td>
  </tr>
</table>

---

## Dual-Format Engineering Specs

| Metric | `16:9` Fullscreen Cinema Edition | `9:16` Vertical Reels Edition |
|---|---|---|
| Canvas Resolution | `1920x1080` (`16:9` YouTube / LinkedIn / Keynote) | `1080x1920` (`9:16` Reels / TikTok / Shorts) |
| Runtime & Frame Rate | `70.000s` @ `30fps` (`2,100` exact frames, `--subframes 1`) | `70.000s` @ `30fps` (`2,100` exact frames, `--subframes 1`) |
| Soundtrack | *Vivaldi — Winter* (live Modena Chamber Orchestra, `CC0`) | Identical `48kHz` stereo master |
| Frame-Snapped Pulses | `283` pulses (`2.67ms` STFT spectral flux) | Identical `beats.json` schedule |
| Real Audio Equalizer | `12-band` geometric FFT (`90Hz–7500Hz`) full-width | `12-band` geometric FFT (`90Hz–7500Hz`) |
| Background Wall | **`10`-tile edge-to-edge wall** (`5` top + `5` bottom, `activeSlot = pi % 11`) | `6`-tile full-canvas wall (`2×3`, `activeSlot = pi % 7`) |
| Satellite Composition | **Dual symmetrical flanking satellites** (counter-phase drift) | Single floating satellite |
| Reality & Proof Spread | **2-column crisis spread** + **`4`-column horizontal grids** | Vertically stacked cards + `2`-col grids |
| AI Images / TTS / SFX | **`0` / `0` / `0`** | **`0` / `0` / `0`** |

---

## Narrative Architecture ("Myth Meets Reality")

Instead of a generic SaaS explainer, the director aligned a 6-act visual story directly onto the real energy shifts and silence drop of Vivaldi's *Winter*:

1. **Act 1 (`0.0s – 11.4s`) — Rapid Hook**: `12` archival engraving slaps locked to the opening staccato violin pulses, expanding on `16:9` into a horizontal word-vs-art split (`walls.`) and a sweeping `4`-column gallery strip.
2. **Act 2–3 (`11.4s – 45.0s`) — The Myth Escalates**: Full-canvas moving museum wall cycling on every musical pulse, anchored dead-center by `1–3` word serif typography (`CRETE.`, `TRAPPED.`, `BOUND IN WAX.`, `TOO CLOSE.`, `MELTED.`, `FRAGILE.`) over a wide elliptical contrast scrim.
3. **Breathless Silence (`45.0s – 47.5s`) — The Pivot**: The orchestra drops abruptly to near-silence — the stage cuts to pure stillness (`Sound familiar?`) right on the detected silence valley.
4. **Act 4 (`47.5s – 54.2s`) — Reality Collision**: The music returns violently at `20:00` peak hour — archival newspaper prints collide with a 2-column modern VPN crisis spread (`20:00` clock vs. `Instagram Music Blocked` + `Ordinary VPN Dropped`) slammed dead-center by `WAX WINGS · MELTED` with damped camera shake.
5. **Act 5 (`54.2s – 63.6s`) — Full-Orchestra Proof**: On the loudest tutti section, wide `1400px` Libertion proof cards reveal `44` TLS servers, `11` global regions, `4`-column payment tiles, and a live real `12-band FFT` equalizer firing beat-by-beat.
6. **Act 6 (`63.6s – 70.0s`) — Emotional Resolution**: Four corner home/bridge etchings fade smoothly into the wings brand lockup on the final orchestral chord.

---

## Visual QA Contact Sheets (`render.mjs --beats`)

### `16:9` Fullscreen Cinema Contact Sheet
![Libertion 16:9 Cinema QA Contact Sheet](./contact-sheet-16x9.jpg)

### `9:16` Vertical Reels Contact Sheet
![Libertion 9:16 Vertical QA Contact Sheet](./contact-sheet.jpg)
