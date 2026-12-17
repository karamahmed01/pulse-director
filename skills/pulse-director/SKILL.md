---
name: pulse-director
description: Direct and render beat-locked, zero-AI-image, code-driven editorial films and launch videos using STFT audio beat/FFT analysis, real media archives or direct URLs, and deterministic Chromium + FFmpeg rendering. Use when asked to create a launch film, promo reel, visual essay, kinetic typography video, or music-synced MP4 without AI-generated images or TTS voiceovers.
license: MIT
compatibility: Requires Python 3.10+ (numpy, scipy, Pillow), ffmpeg, ffprobe, Node.js >=18, playwright-core, and Chromium/Chrome.
argument-hint: "[brief or audio-path] [--aspect 9:16|16:9]"
metadata:
  version: "1.2.0"
---

# Pulse Director

Act as an editorial film director and creative engineer, not a blind template filler. Invoke bundled scripts relative to this skill's directory (`${CLAUDE_SKILL_DIR}/scripts/...` or `<skill-dir>/scripts/...`) and write all project artifacts into `work/` in the active workspace.

## Non-Negotiable Rules

1. **Music IS the sound design** — use a real recorded track (creator file, direct URL, or archive); zero robotic TTS or clutter stock SFX.
2. **Zero AI images by default, full media freedom** — pair creator assets with real imagery from archives or `--urls` (all archive works allowed by default; add `--strict-open` only when strict CC0/PD/CC-BY filtering is needed) and log true attribution in `work/CREDITS.md`.
3. **Zero-lag frame-snapped beat sync** — analyze audio at `2.67ms` STFT resolution, verify by ear with `verify_clicks.mp3`, render at `--subframes 1`, and fire instant `hitRecoil` *on* the beat frame.
4. **Open visual world** — adapt typography, palette, and motion to the creator's story; never force a single aesthetic or crop across aspect ratios.
5. **Deterministic stage rendering** — author `work/index.html` exposing a pure `window.seek(t)` hook and render via `scripts/render.mjs`.

## Stage 0 — Context Discovery & Brief

1. Inspect existing workspace context silently (`README.md`, docs, brand assets, screenshots, fonts) before asking questions.
2. Ask at most **4–5 concise questions** covering only missing gaps: story contrast/arc, visual aesthetic & palette, music source (user track vs. 3+ proposals), aspect ratio & duration (`9:16`, `16:9`, `1:1`, `4:5`), and must-have assets/CTA.
3. Summarize the locked plan in `work/creative-brief.md` using `references/creative-brief-template.md` and confirm before heavy production.

## Stage 1 — Environment Check & Music Acquisition

Run the toolchain check first (if Node.js is outside `PATH`, invoke `render.mjs` with the reported `node` binary):

```bash
python3 scripts/doctor.py
```

- **Creator track**: Normalize to `48kHz` stereo WAV (`ffmpeg -y -ss <start> -t <dur> -i <in> -ar 48000 -ac 2 -af "afade=t=out:st=<fade_st>:d=<fade_d>" work/soundtrack.wav`), or pass `--url <audio-url> --to-wav work/soundtrack.wav` to `scripts/fetch_music.py`.
- **Music proposals**: Search Wikimedia Commons + Openverse (`--license-mode any` by default; pass `--strict-open` for commercial-safe CC0/PD/CC-BY only), present **3+ candidates**, then download via `--from-manifest`:

```bash
python3 scripts/fetch_music.py --query "Vivaldi strings allegro" --count 5 --out-dir work/music_candidates --credits work/CREDITS.md
python3 scripts/fetch_music.py --from-manifest work/music_candidates/candidates.json --download <N> --to-wav work/soundtrack.wav --duration <sec> --credits work/CREDITS.md
```

## Stage 2 — Beat DSP & Ear Verification Gate

```bash
python3 scripts/analyze_beats.py --audio work/soundtrack.wav --out work/beats.json --clicks work/verify_clicks.mp3 --fps 30
```

**Gate**: Ask the creator to listen to `work/verify_clicks.mp3` (even 10s) and inspect the printed energy timeline. Tune `--min-pulse-gap`, `--pulse-prominence`, or `--genre` until clicks lock tightly to the music.

## Stage 3 — Media Curation & Contact Sheet Gate

Read `references/sources-and-licensing.md`, then curate imagery via queries (`cma,loc,wikimedia,nasa,openverse`) and/or direct `--urls`:

```bash
python3 scripts/fetch_media.py --queries "brutalist concrete:6,orbital earth:6" --sources wikimedia,nasa,loc,cma --grade none --out-dir work/media --contact-sheet work/media_contact_sheet.jpg --credits work/CREDITS.md
```

**Gate**: Inspect `work/media_contact_sheet.jpg` with the creator, delete weak/off-topic frames (safe to re-run incrementally), and verify `work/CREDITS.md`.

## Stage 4 — Storyboard & Deterministic Stage (`work/index.html`)

1. Map story acts (rapid opening hook, rising turnover, biggest narrative pivot on a `silence_drop`, climax product/proof with `spectrum_12band`, resolution lockup) onto exact timestamps from `work/beats.json`.
2. **MUST read** `references/aspect-ratio-layouts.md` and `references/beat-motion-physics.md` before coding.
3. Start from `references/starter-stage.html` (`9:16`) or `references/starter-stage-16x9.html` (`16:9`):
   - Fill `100%` of the canvas natively; anchor hero visuals and **1–3 word** headlines dead-center inside safe zones over feathered contrast scrims.
   - Use pure `window.seek(t)` with `-0.004s` epsilon (`t >= ts - 0.004`) and instant `hitRecoil` on the beat frame; zero `Math.random()`, `Date.now()`, `requestAnimationFrame`, or CSS transitions.
   - Preload every image in `#preload` and serve/embed `@font-face` fonts cleanly.

## Stage 5 — Visual QA Gate & Final Render

Always run the fast `--beats` QA sheet before rendering all frames (`--beats-json` automatically injects `window.__BEATS_DATA__`):

```bash
node scripts/render.mjs --beats --html work/index.html --beats-json work/beats.json --beats-dir work/qa_beats --aspect 9:16 --safe-zones --workers 4
```

Inspect `work/qa_beats/qa_sheet_1.jpg` for safe-zone collisions, text clipping, empty areas, or console errors, and iterate until crisp. Then render the zero-lag master MP4:

```bash
node scripts/render.mjs --full --html work/index.html --audio work/soundtrack.wav --beats-json work/beats.json --out work/final-film.mp4 --poster work/final-poster.jpg --poster-time <sec> --aspect 9:16 --fps 30 --subframes 1 --workers 6 --profile social --grade none
```

Verify final frame count (`duration * fps`), `+faststart` MP4 playback, `192k AAC` stereo sync, `final-poster.jpg`, and `work/CREDITS.md`.

## Reference Routing

| When | Read |
|---|---|
| Starting Stage 0 brief | `references/creative-brief-template.md` |
| Picking media/music archives or `--license-mode` | `references/sources-and-licensing.md` |
| Planning `9:16`, `16:9`, `1:1`, or `4:5` layout | `references/aspect-ratio-layouts.md` |
| Writing `window.seek(t)` beat physics & `hitRecoil` | `references/beat-motion-physics.md` |
| Checking `beats.json` schema, grades, or CLI flags | `references/cli-reference.md` |
| Bootstrapping `work/index.html` | `references/starter-stage.html` or `references/starter-stage-16x9.html` |
