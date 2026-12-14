<div align="center">

# 🎬 Pulse Director

**An Open-Source AI Agent Skill for Beat-Locked, Zero-AI-Image, Code-Rendered Editorial Films.**

*Music is the sound design. Real archives are the visuals. Code is the camera.*

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)](./LICENSE)
[![Agent Skill](https://img.shields.io/badge/Standard-SKILL.md-e0562b.svg)](./SKILL.md)
[![Zero AI Images](https://img.shields.io/badge/AI%20Images-ZERO-18140F.svg)](#core-principles)
[![Deterministic Render](https://img.shields.io/badge/Renderer-Chromium%20%2B%20FFmpeg-2D638A.svg)](#pipeline-architecture)

</div>

---

## Live Production Showcase (`16:9` Fullscreen Cinema & `9:16` Vertical Reels)

Built **100% with the Pulse Director workflow** — **283 frame-snapped musical pulses** (*Vivaldi — Winter*, live `CC0` orchestra), **85+ real public-domain museum engravings**, live **12-band FFT equalizer**, **0 AI images**, **0 TTS**, **0 added SFX**:

<div align="center">

| `16:9` Fullscreen Cinema (`1920×1080`) | `9:16` Vertical Reels (`1080×1920`) |
| :---: | :---: |
| <img src="./examples/libertion-showcase/preview-16x9.gif" alt="Libertion 16:9 Beat-Locked Cinema Preview" width="540" /> | <img src="./examples/libertion-showcase/preview-9x16.gif" alt="Libertion 9:16 Beat-Locked Reels Preview" width="180" /> |
| [**▶ Watch / Download Full 70s `1080p` (with Vivaldi Audio)**](https://github.com/karamahmed01/pulse-director/releases/download/v1.0.0/libertion-launch-16x9-1080p-70s.mp4) | [**▶ Watch / Download Full 70s `1080p` (with Vivaldi Audio)**](https://github.com/karamahmed01/pulse-director/releases/download/v1.0.0/libertion-launch-9x16-1080p-70s.mp4) |

</div>

<p align="center">
  <em>Silent animated highlight loops above — click either <strong>1080p</strong> link (or visit <a href="https://github.com/karamahmed01/pulse-director/releases/tag/v1.0.0">Release v1.0.0</a>) to watch the full 70-second films with synced Vivaldi stereo audio, or read the <a href="./examples/libertion-showcase/CASE_STUDY.md">complete dual-format Case Study</a>.</em>
</p>

---

**Pulse Director** turns any compatible AI coding agent (`Claude Code`, `Codex`, `Cursor`, `Antigravity`, `OpenBot`) into a **creative film director + deterministic video pipeline**.

Instead of generating uncanny AI video clips or dumping text over stock templates, Pulse Director interviews the creator to understand their story and visual world, analyzes a real musical recording at `2.67ms` resolution, curates **100% real open-license imagery** from public archives (or the creator's own assets), and renders frame-exact `MP4` films through parallel headless `Chromium` + `FFmpeg`.

---

## Why Pulse Director Exists

Most AI video workflows suffer from the same four flaws:
- **Uncanny AI slop** that viewers instantly scroll past.
- **Robotic TTS voiceovers & cheesy stock whooshes** fighting the mood.
- **Off-beat animations** that lag `180–250ms` behind the actual musical hit.
- **Zero creative context** — generic templates that ignore what the creator is really building.

Pulse Director fixes all four at the architectural level:

### Core Principles

1. **Director First, Code Second**: Before writing a line of code, the agent reads existing workspace context (`README.md`, product docs, assets) and runs a short `4–5` question **Director's Discovery Interview** to understand the emotional story, open visual direction, and target audience.
2. **Music IS the Sound Design**: Real recorded music drives every cut, recoil, silence drop, and climax — **zero TTS**, **zero stock SFX**. Bring your own `.wav`/`.mp3`, or let Pulse Director search and propose `3+` real `CC0` / Public Domain recordings so you (or the agent) can pick.
3. **Zero-Lag Frame-Snapped Beat Sync**: `2.67ms` STFT spectral-flux analysis snaps every pulse to the exact output frame (`round(t * fps) / fps`), verifies sync by ear with an overlaid `click track`, extracts a real `12-band FFT` spectrum + automatic **Energy & Silence Map**, renders with `--subframes 1`, and fires instant **impact recoil** (`scale 1.08 -> 1.00`) right *on* the beat frame.
4. **Zero AI-Generated Images**: Pulls authentic open-license photography, prints, space imagery, and archives from **5 real sources** (`Cleveland Museum of Art`, `Art Institute of Chicago`, `Wikimedia Commons`, `NASA`, `Openverse`) combined with the creator's own screenshots/logos — with a numbered **Media Contact Sheet** and automatic **`CREDITS.md`**.
5. **Open Visual World**: No forced aesthetic. Direct an aged archival museum film, a bold Swiss brutalist launch, a 35mm monochrome documentary, a NASA retro-science piece, or a clean modern SaaS showcase in any aspect ratio (`9:16`, `16:9`, `1:1`, `4:5`).

---

## Pipeline Architecture

```mermaid
flowchart LR
    A["Stage 0: Context Discovery\n(Read Repo + Director Interview)"] --> B["Stage 1: Real Music\n(User Track or 3+ CC0 Proposals)"]
    B --> C["Stage 2: Audio DSP\n(2.67ms STFT + 12-Band FFT\n+ Silence/Climax Map + Click Track)"]
    C --> D["Stage 3: Zero-AI Media\n(CMA, AIC, Wikimedia, NASA, Openverse\n+ Contact Sheet + Auto CREDITS.md)"]
    D --> E["Stage 4: Stage Authoring\n(Deterministic HTML/CSS/JS\nwindow.seek(t) + hitRecoil)"]
    E --> F["Stage 5: Visual QA & Render\n(Chromium --beats Safe-Zones\n-> Parallel --full FFmpeg MP4)"]
```

---

## Quick Install (Works with Any `SKILL.md` AI Agent)

### 1. Install the Skill

**Universal (`npx skills`)**:
```bash
npx skills add karamahmed01/pulse-director
```

**Manual (Claude Code / Codex / Cursor / Antigravity / OpenBot)**:
```bash
# Clone into your agent's skills directory (example: ~/.claude/skills or ~/.agents/skills)
git clone https://github.com/karamahmed01/pulse-director.git ~/.agents/skills/pulse-director
```

### 2. Install Lightweight Local Dependencies

```bash
cd pulse-director
pip install -r requirements.txt
npm install
npx playwright-core install chromium   # skip if Chrome/Chromium is already installed
```

### 3. Run the Environment Doctor

```bash
python3 scripts/doctor.py
```

---

## CLI Toolkit Included

Every stage of the pipeline is backed by a clean, reusable script your agent (or you directly) can run on any project:

| Script | Purpose |
|---|---|
| `scripts/doctor.py` | Verifies Python DSP libs, FFmpeg/FFprobe, Node.js, Playwright, and Chromium |
| `scripts/fetch_music.py` | Searches Wikimedia Commons and proposes `3+` real `CC0`/PD recordings, downloads, converts to `48kHz` WAV, and logs `CREDITS.md` |
| `scripts/analyze_beats.py` | `2.67ms` STFT pulse/strong-beat extractor, `12-band` real FFT spectrum, automatic **Energy & Silence Map**, and audible `verify_clicks.mp3` |
| `scripts/fetch_media.py` | Zero-AI image curator across `cma`, `aic`, `wikimedia`, `nasa`, `openverse` with optional grading, numbered contact sheet, and auto `CREDITS.md` |
| `scripts/render.mjs` | Deterministic parallel `Chromium` + `FFmpeg` renderer supporting `9:16`, `16:9`, `1:1`, `4:5`, `--beats` QA sheets (`--safe-zones`), `--full` MP4, poster capture, and optional film grades |

### Quick CLI Example

```bash
# 1. Analyze any music track & generate ear-verification click track
python3 scripts/analyze_beats.py --audio work/soundtrack.wav --out work/beats.json --clicks work/verify_clicks.mp3 --fps 30

# 2. Fetch real non-AI imagery + visual contact sheet + CREDITS.md
python3 scripts/fetch_media.py \
  --queries "brutalist architecture:6,orbital earth:6,vintage newspaper:6" \
  --sources wikimedia,nasa,aic \
  --grade none \
  --out-dir work/media \
  --contact-sheet work/media_contact_sheet.jpg \
  --credits work/CREDITS.md

# 3. Fast QA contact sheet on real strong beats (with Reels/TikTok safe zones)
node scripts/render.mjs --beats --html work/index.html --beats-json work/beats.json --aspect 9:16 --safe-zones

# 4. Full deterministic zero-lag MP4 + poster JPG (9:16 or 16:9)
node scripts/render.mjs --full \
  --html work/index.html \
  --audio work/soundtrack.wav \
  --out work/film.mp4 \
  --poster work/poster.jpg \
  --duration 60.0 \
  --aspect 16:9 \
  --fps 30 \
  --subframes 1 \
  --workers 6 \
  --profile social
```

---

## How to Prompt Your AI Agent

Once installed, simply tell your agent:

> *"Use `pulse-director` to direct a 45-second 9:16 launch film for this project. Read the repo first, interview me on the story and vibe, propose 3 real music tracks, and keep it 100% zero-AI images."*

Or bring your own music and custom aesthetic:

> *"Use `pulse-director` with `./assets/track.mp3` to build a 16:9 Swiss-editorial documentary reel using real NASA and Wikimedia photography."*

---

## Frame-by-Frame QA Contact Sheet (`16:9` Cinema)

<p align="center">
  <img src="./examples/libertion-showcase/contact-sheet-16x9.jpg" alt="Libertion 16:9 Widescreen Cinema Contact Sheet" width="840" />
</p>

---

## Repository Structure

```text
pulse-director/
├── SKILL.md                          # Core AI Agent Skill specification
├── README.md                         # Overview, live showcase, architecture & quick start
├── package.json                      # playwright-core & npm scripts
├── requirements.txt                  # numpy, scipy, Pillow
├── scripts/
│   ├── doctor.py                     # Toolchain readiness checker
│   ├── analyze_beats.py              # STFT beat/FFT/silence analyzer + click track
│   ├── fetch_music.py                # Real open-license music proposer & downloader
│   ├── fetch_media.py                # Zero-AI 5-archive media curator + contact sheet
│   └── render.mjs                    # Deterministic Chromium + FFmpeg renderer
├── references/
│   ├── creative-brief-template.md    # Structured brief after Director's Interview
│   ├── beat-motion-physics.md        # Zero-lag hitRecoil & determinism laws
│   ├── aspect-ratio-layouts.md       # Native 9:16 vs 16:9 fullscreen composition rules
│   ├── starter-stage.html            # Style-agnostic 9:16 deterministic stage
│   ├── starter-stage-16x9.html       # Style-agnostic 16:9 fullscreen cinema stage
│   └── sources-and-licensing.md      # Open archive & licensing reference
└── examples/
    └── libertion-showcase/           # 70s 16:9 & 9:16 case study, animated previews, posters & QA sheets
```

---

## Author

**Ahmed Karam** — AI Engineering Student & Systems Builder (Guilin University of Electronic Technology)

- GitHub: [@karamahmed01](https://github.com/karamahmed01)
- LinkedIn: [linkedin.com/in/karamahmed](https://www.linkedin.com/in/karamahmed/)
- Email: `ahmedkaram.me@gmail.com`

---

## Contributing & License

Pull requests for additional open-access archives, audio analysis heuristics, or FFmpeg finishing presets are welcome!

Released under the [MIT License](./LICENSE).
