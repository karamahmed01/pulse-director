<div align="center">

# 🎬 Pulse Director

**Turn Claude Code, Codex, Cursor, or Antigravity into a beat-locked editorial film director — `0` AI images, `0` robotic TTS, `0` API keys.**

*Music is the sound design. Real media & your assets are the visuals. Code is the camera.*

[![CI](https://github.com/karamahmed01/pulse-director/actions/workflows/ci.yml/badge.svg)](https://github.com/karamahmed01/pulse-director/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)](./LICENSE)
[![Agent Skill](https://img.shields.io/badge/Standard-SKILL.md-e0562b.svg)](./skills/pulse-director/SKILL.md)
[![Zero AI Images](https://img.shields.io/badge/AI%20Images-ZERO-18140F.svg)](#how-it-works)
[![Renderer](https://img.shields.io/badge/Renderer-Chromium%20%2B%20FFmpeg-2D638A.svg)](#how-it-works)

</div>

---

## Live Showcase (`16:9` Cinema & `9:16` Vertical Reels)

Built **100% with Pulse Director** — **283 frame-snapped pulses** (*Vivaldi — Winter*, `CC0`), **85+ museum engravings**, live **12-band FFT equalizer**, **0 AI images**, **0 TTS**, **0 added SFX**. **Unmute** either player:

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

> Full dual-format breakdown & QA contact sheets: [`examples/libertion-showcase/CASE_STUDY.md`](./examples/libertion-showcase/CASE_STUDY.md).

---

## Quick Start

### 1. Install the Skill

```bash
# Universal (Claude Code, Codex, Cursor, Antigravity, OpenBot)
npx skills add karamahmed01/pulse-director
```

Or install natively as a **Claude Code Plugin**:
```text
/plugin marketplace add karamahmed01/pulse-director
/plugin install pulse-director
```

### 2. Install Local Runtime & Run the 15-Second Offline Demo

```bash
# Inside your installed skill directory (e.g. ~/.agents/skills/pulse-director) or cloned repo:
cd ~/.agents/skills/pulse-director   # or: git clone https://github.com/karamahmed01/pulse-director.git && cd pulse-director/skills/pulse-director
pip install -r requirements.txt    # or run any Python script directly via `uv run` (PEP 723)
npm install                        # installs playwright-core
npx playwright-core install chromium  # skip if Chrome/Chromium is already installed

python3 scripts/doctor.py          # verify toolchain readiness
python3 scripts/demo.py            # render a self-contained 4s beat-locked 16:9 demo MP4!
```

### 3. Prompt Your Agent

> *"Use `pulse-director` to direct a 45-second 9:16 launch film for this project. Read the repo first, interview me on the story and visual style, propose 3 real music tracks, and skip AI-generated images."*

---

## How It Works

| Stage | Script | What Happens |
|---|---|---|
| **0. Director Brief** | `SKILL.md` | Agent reads your repo silently, asks `4–5` focused story/aesthetic questions, locks `creative-brief.md` |
| **1. Environment & Music** | `doctor.py` · `fetch_music.py` | Verifies dependencies; trims your track or searches `Wikimedia` + `Openverse` (or `--url`) -> `48kHz` WAV |
| **2. Beat & FFT DSP** | `analyze_beats.py` | `2.67ms` multi-band STFT onset detection, `12-band FFT`, silence/climax map, ear-check `verify_clicks.mp3` |
| **3. Zero-AI Media** | `fetch_media.py` | Curates `CMA`, `LOC`, `Wikimedia`, `NASA`, `Openverse` & `--urls` (all media allowed by default; optional `--strict-open`) + contact sheet + `CREDITS.md` |
| **4. Deterministic Stage** | `starter-stage*.html` | Pure `window.seek(t)` HTML/CSS/JS stage with `-0.004s` epsilon snap, instant `hitRecoil`, native `9:16` / `16:9` / `1:1` / `4:5` composition |
| **5. Visual QA & Render** | `render.mjs` | Auto-injects `beats.json`, captures `--beats --safe-zones` QA sheets, pipes `--subframes 1` Chromium frames into `FFmpeg` MP4 |

---

## How Pulse Director Compares

| Feature | **Pulse Director** | Remotion Skills | FFmpeg Skills | AI Video Generators |
|---|---|---|---|---|
| **API Keys Required** | **None (100% local)** | None | None | Paid credits |
| **Built-in Beat & Silence DSP** | **`2.67ms` STFT + 12-band FFT + click track** | Manual | Manual | Weak / none |
| **Visual Authenticity** | **Real archives + creator UI/assets** | React components | Existing footage edits | Often uncanny AI artifacts |
| **Determinism & Typography** | **Pixel-exact CSS/Chromium + FFmpeg** | React + Chromium | Filtergraph | Garbled text |

<details>
<summary><strong>Standalone CLI Workflow Example (Without an Agent)</strong></summary>

```bash
# 1. Analyze music & generate ear-verification click track
python3 skills/pulse-director/scripts/analyze_beats.py --audio work/soundtrack.wav --out work/beats.json --clicks work/verify_clicks.mp3 --fps 30

# 2. Fetch real imagery + visual contact sheet + CREDITS.md (--license-mode any by default; add --strict-open for CC0/PD/CC-BY only)
python3 skills/pulse-director/scripts/fetch_media.py \
  --queries "brutalist architecture:6,orbital earth:6" \
  --sources wikimedia,nasa,loc,cma \
  --grade none --out-dir work/media --contact-sheet work/media_contact_sheet.jpg --credits work/CREDITS.md

# 3. Fast QA contact sheet with safe-zone guides
node skills/pulse-director/scripts/render.mjs --beats --html work/index.html --beats-json work/beats.json --aspect 9:16 --safe-zones

# 4. Full deterministic zero-lag MP4 + poster JPG
node skills/pulse-director/scripts/render.mjs --full --html work/index.html --audio work/soundtrack.wav --beats-json work/beats.json \
  --out work/film.mp4 --poster work/poster.jpg --aspect 16:9 --fps 30 --subframes 1 --workers 6 --profile social
```

</details>

---

## Author & License

**Ahmed Karam** — AI Engineering @ Guilin University of Electronic Technology (`GUET`)  
[GitHub](https://github.com/karamahmed01) · [LinkedIn](https://www.linkedin.com/in/karamahmed/) · `ahmedkaram.me@gmail.com` · Released under the [MIT License](./LICENSE).
