---
name: pulse-director
description: Direct and render beat-locked, zero-AI-image, code-driven editorial launch films and visual essays. Uses high-precision STFT audio beat/energy analysis, real CC0/open-license media archives, and deterministic Chromium + FFmpeg rendering so the music itself drives every cut and motion pulse.
license: MIT
metadata:
  version: "1.1.0"
---

# Pulse Director

An open-source AI Agent Skill for directing, curating, and rendering **beat-locked editorial films** entirely in code — with **zero AI-generated images**, **zero robotic TTS voiceovers**, and **zero clutter sound effects**.

You act as an **editorial film director and creative engineer**, not a blind template filler. Every film starts by understanding the creator's context, story, and chosen visual world, then lets a real piece of music drive every visual cut, recoil, silence drop, and climax down to the exact frame.

---

## Non-Negotiable Principles

Hold these five laws constant regardless of topic, brand, or visual style:

1. **Music IS the Sound Design**: Use a real recorded musical track (creator-supplied or `CC0` / Public Domain recording). Never layer synthetic TTS voiceovers or cheesy stock whoosh/boom SFX on top of the music. Tension, cuts, silence drops, and climaxes come from the music itself.
2. **Zero-Lag Frame-Snapped Beat Sync**: Analyze the audio with `2.67ms` STFT spectral-flux onset detection (`scripts/analyze_beats.py`), verify lock by ear via the generated `click track`, snap every visual event to the exact output frame boundary (`round(t * fps) / fps`), render with `--subframes 1` (zero temporal blur lag), and trigger instant **impact recoil** (`scale 1.08 -> 1.00`) *on* the beat frame rather than slow `180ms` ramp-ins.
3. **Zero AI-Generated Images**: Never generate synthetic AI imagery for the film. Use real public-domain / open-license visual archives (museums, historical prints, real photography, NASA archives, Wikimedia Commons, Openverse) combined with the creator's own authentic assets (logos, product UI screenshots, real photos). Every fetched external asset is automatically logged in `CREDITS.md`.
4. **Open Creative Direction**: Never lock the creator into a single aesthetic. Let the creator define any visual world (archival museum print, Swiss brutalist editorial, 35mm monochrome noir, NASA retro-science, modern SaaS kinetic typography, collage documentary, or a custom palette/style).
5. **Deterministic Code-to-Cinema Rendering**: Author the film as a single self-contained `HTML/CSS/JS` stage exposing `window.seek(t)` and render it frame-by-frame via parallel headless `Chromium` piped straight into `FFmpeg` (`scripts/render.mjs`) — guaranteeing zero frame drops and 100% reproducibility.

---

## Workflow Overview

```
Stage 0: Context Discovery & Director's Interview
   │
Stage 1: Environment Doctor & Music Selection (User Track or 3+ Curated Real Options)
   │
Stage 2: STFT Beat Analysis, 12-Band FFT & Energy/Silence Map (+ Click Track Verification)
   │
Stage 3: Zero-AI Real Media Curation + Media Contact Sheet Gate + Auto CREDITS.md
   │
Stage 4: Timestamped Storyboard & Deterministic HTML/CSS/JS Stage Authoring
   │
Stage 5: Beats QA Contact Sheet Gate (--safe-zones) & Final Deterministic MP4 Render
```

---

## Stage 0 — Director's Discovery Protocol (Understand Context First)

Never write HTML or download random media before understanding what the creator is actually trying to say.

### 0.1 Read Existing Workspace Context Silently First
Before asking questions, inspect any available local context in the creator's project (`README.md`, product docs, landing page copy, brand colors, logos, screenshots, or URLs the user shared). Extract:
- What the project/product/story is about and who it is for.
- What real pain point, tension, or emotional truth makes people care or share it.
- What authentic assets already exist locally (SVGs, screenshots, photos, fonts).

### 0.2 Run a Focused Director's Interview (Only Ask What Is Missing)
Ask at most **4–5 sharp, concrete questions** covering only the gaps you could not infer:

1. **Core Story & Emotional Turn**: What contrast or arc should the viewer feel? (e.g., *myth vs. reality*, *chaos vs. clarity*, *old world vs. breakthrough*, *problem shock -> proof -> emotional payoff*).
2. **Visual World & Aesthetic**: What look and feel do you envision? Leave this completely open — offer a few contrasting references only as inspiration (e.g., *aged museum archive*, *bold Swiss editorial*, *high-contrast 35mm B&W*, *NASA/retro-technical*, *clean modern typography*, or *full-color documentary*), and ask for any brand colors or fonts.
3. **Music Track**: Do you already have a music file (`.wav`/`.mp3`/`.flac`) you want to cut to, or should I search and propose **3+ curated real `CC0` / Public Domain recordings** so you (or we together) can choose the best energy and mood?
4. **Format & Runtime**: Which canvas aspect ratio (`9:16` vertical Reels/TikTok, `16:9` widescreen YouTube/X, `1:1` square, `4:5` feed) and target duration (e.g., `30s`, `45s`, `60s`, `70s`)?
5. **Creator Assets & Must-Have Moments**: Any logos, UI cards, screenshots, real photos, key stats, or exact final tagline/CTA that must appear?

### 0.3 Lock the Creative Brief
Summarize the agreed direction in a short `creative-brief.md` using [references/creative-brief-template.md](references/creative-brief-template.md) and confirm with the creator before starting heavy production.

---

## Skill Path Convention (`<SKILL_DIR>`)

Let `<SKILL_DIR>` be the directory containing this `SKILL.md` file (for example `~/.agents/skills/pulse-director` or `~/.claude/skills/pulse-director`). Always invoke bundled scripts from `<SKILL_DIR>/scripts/...` while writing project outputs into `work/` inside the creator's active workspace:

```bash
SKILL_DIR="<path-to-directory-containing-this-SKILL.md>"
```

---

## Stage 1 — Environment Check & Music Acquisition

### 1.1 Verify Local Toolchain
Run the built-in environment doctor first so missing dependencies are surfaced immediately:

```bash
python3 "$SKILL_DIR/scripts/doctor.py"
```

Fix any missing dependency (`numpy`, `scipy`, `Pillow`, `ffmpeg`, `node`, `playwright-core`, or Chromium) before proceeding. If `doctor.py` warns that `Node.js` is outside `PATH`, invoke `render.mjs` with the reported `node` binary path.

### 1.2 Acquire or Propose Real Music
- **If the creator supplied a track**: Trim/normalize it cleanly to a `48kHz` stereo WAV matching the target duration (adding a smooth `0.4s–1.0s` fade-out at the end if cut mid-piece):
  ```bash
  ffmpeg -y -ss <start_sec> -t <duration_sec> -i <input_audio> -ar 48000 -ac 2 -af "afade=t=out:st=<fade_start>:d=<fade_dur>" work/soundtrack.wav
  ```
- **If the creator wants music proposals**: Use `scripts/fetch_music.py` to search `Wikimedia Commons` for real open-license recordings (strictly filtering out missing licenses, `NC`, and `ND` unless `--allow-nc` is requested), and present **3 or more distinct candidates** (title, performer/source, duration, license, why it fits):
  ```bash
  python3 "$SKILL_DIR/scripts/fetch_music.py" --query "Vivaldi strings allegro" --count 5 --out-dir work/music_candidates --credits work/CREDITS.md
  ```
  Wait for the creator to pick one (or explain your selection if they asked you to choose), then download deterministically from the saved manifest:
  ```bash
  python3 "$SKILL_DIR/scripts/fetch_music.py" --from-manifest work/music_candidates/candidates.json --download <N> --to-wav work/soundtrack.wav --duration <sec> --credits work/CREDITS.md
  ```

---

## Stage 2 — Beat Extraction, Energy Map & Ear Verification

Run `scripts/analyze_beats.py` on the prepared `work/soundtrack.wav`:

```bash
python3 "$SKILL_DIR/scripts/analyze_beats.py" \
  --audio work/soundtrack.wav \
  --out work/beats.json \
  --clicks work/verify_clicks.mp3 \
  --fps 30
```

This produces:
- `work/beats.json`:
  - `pulses`: All rhythmic onsets with raw time `t`, exact frame index `f`, and frame-snapped timestamp `tf`.
  - `strong_beats`: High-prominence structural downbeats/hits.
  - `spectrum_12band`: Real per-frame 12-band logarithmic FFT spectrum (`0..99`) ready to drive live audio-reactive bars, waves, or pulses.
  - `energy_map`: Automatic structural segmentation detecting `intro`, `sections`, `silence_drops` (dramatic low-RMS cliffs), and `climax` peaks.
- `work/verify_clicks.mp3`: The original track overlaid with crisp clicks at the exact frame-snapped `tf` timestamps (high clicks for pulses, low clicks for strong beats).

**Verification Gate**: Encourage the creator to listen to `work/verify_clicks.mp3` (even 10 seconds) or inspect the energy timeline printout. If the track is sparse or extra dense, tune `--min-pulse-gap`, `--pulse-prominence`, or `--strong-prominence` and re-run until the clicks feel locked to the music.

---

## Stage 3 — Zero-AI Real Media Curation (Contact Sheet Gate)

Translate the scenes from `creative-brief.md` into focused search queries and fetch real, high-resolution, open-license imagery using `scripts/fetch_media.py`.

See [references/sources-and-licensing.md](references/sources-and-licensing.md) for which sources best fit each visual world (`cma`, `loc`, `wikimedia`, `nasa`, `openverse`).

```bash
python3 "$SKILL_DIR/scripts/fetch_media.py" \
  --queries "architecture brutalist concrete:6,retro computer terminal:6,orbital earth satellite:6" \
  --sources wikimedia,nasa,loc,cma \
  --grade none \
  --max-dim 1080 \
  --out-dir work/media \
  --contact-sheet work/media_contact_sheet.jpg \
  --credits work/CREDITS.md
```

- Use `--grade none` to preserve original photography/color, or pick an optional unified color treatment matching the creator's aesthetic (`sepia`, `noir`, `warm-film`, `cyanotype`, `muted-editorial`).
- **Contact Sheet Gate**: Inspect `work/media_contact_sheet.jpg` yourself (if vision tools are available) and show it to the creator. Remove or replace any off-topic, cluttered, low-aesthetic, or badly cropped images before authoring the film.
- Check `work/CREDITS.md` to confirm every external asset has proper title, author, source, and license metadata.

---

## Stage 4 — Storyboard & Deterministic Stage Authoring

### 4.1 Timestamped Storyboard
Before writing the full stage HTML, map the story acts directly onto the real timestamps from `work/beats.json` (`energy_map` + `strong_beats` + `silence_drops`):
- **Hook (`0.0s` to first major phrase)**: Rapid visual cuts locked to the opening pulses — stop the scroll in the first `2–3` seconds.
- **Act progression**: Pair rising energy with faster visual turnover or escalating motion.
- **Dramatic Pivot**: Place the biggest narrative contrast or reveal *immediately* on a detected `silence_drop` or major structural hit.
- **Climax / Proof**: Let the loudest musical section drive crisp product/idea reveals, kinetic data cards, or live 12-band FFT visualizers.
- **Resolution & Lockup**: Leave clean breathing room on the final musical phrase for the emotional landing and brand/creator lockup.

### 4.2 Author the Deterministic Stage (`work/index.html`)
Build the stage starting from the matching aspect-ratio starter — [references/starter-stage.html](references/starter-stage.html) for `9:16` vertical or [references/starter-stage-16x9.html](references/starter-stage-16x9.html) for `16:9` fullscreen cinema — and follow every layout and physics rule in [references/aspect-ratio-layouts.md](references/aspect-ratio-layouts.md) and [references/beat-motion-physics.md](references/beat-motion-physics.md):

- **Deterministic API**: Expose `window.seek(t)` as a pure function of time `t` in seconds (no `Date.now()`, no `Math.random()`, no CSS `transition` or wall-clock `requestAnimationFrame` drift).
- **Native Aspect Re-Composition**: Never crop `9:16` into `16:9` or add blurred pillarboxes. Fill `100%` of the canvas natively (`6`-tile wall for `9:16`, `10`-tile wall + dual flanking satellites + horizontal multi-column spreads for `16:9`) — zero empty dead space.
- **Dead-Center Safe Anchor & Minimal Copy**: Keep hero subjects and typography inside platform safe zones. Use **1–3 word** kinetic anchors over feathered contrast scrims instead of long paragraphs or clunky subtitle boxes.
- **Zero-Lag Beat Physics**:
  - Snap trigger checks with a `-0.004s` epsilon (`t >= ts - 0.004`) so floating-point rounding never misses the exact frame.
  - Fire `hitRecoil(t, ts, amp)` (`amp * Math.exp(-dt * 22)`) ON the beat frame — peak energy happens at `dt = 0`, decaying sharply into a crisp settle.
  - Preload every referenced image in a hidden preload container so `render.mjs` decodes all images before capturing frame 0.
  - Embed or serve local fonts (`@font-face`) so typography renders identically on every worker with zero FOUT.

---

## Stage 5 — Beats QA Gate & Final Deterministic Render

### 5.1 Fast Visual QA Pass (`--beats`)
Never jump straight to a multi-minute full render. Capture key beat frames first and inspect the generated contact sheets (passing `--beats-json work/beats.json` automatically injects `window.__BEATS_DATA__` into your HTML stage so you never have to paste large FFT arrays into `index.html`):

```bash
node "$SKILL_DIR/scripts/render.mjs" --beats \
  --html work/index.html \
  --beats-json work/beats.json \
  --beats-dir work/qa_beats \
  --aspect 9:16 \
  --safe-zones \
  --workers 4
```

Inspect `work/qa_beats/qa_sheet_1.jpg` (and subsequent sheets) for:
- Text clipping, overlap, or safe-zone collisions (cyan/pink guides on `9:16` reels).
- Empty dead zones or unbalanced framing.
- Unloaded fonts or broken images (check zero console errors in script output).
- Clean pacing across act transitions.

Iterate on `work/index.html` until every sheet looks crisp and intentional.

### 5.2 Full Deterministic Render (`--full`)
Render the final video with `--subframes 1` (zero temporal lag so beat cuts stay razor sharp). Passing `--beats-json work/beats.json` automatically injects `window.__BEATS_DATA__` and infers the exact duration:

```bash
node "$SKILL_DIR/scripts/render.mjs" --full \
  --html work/index.html \
  --audio work/soundtrack.wav \
  --beats-json work/beats.json \
  --out work/final-film.mp4 \
  --poster work/final-poster.jpg \
  --poster-time <best_hero_timestamp> \
  --aspect 9:16 \
  --fps 30 \
  --subframes 1 \
  --workers 6 \
  --profile social \
  --grade none
```

Optional `--grade` presets for the final single-pass FFmpeg finish:
- `none` (default): Clean, untouched color straight from Chromium (`bt709`, `yuv420p`).
- `vintage-film`: Subtle organic grain, warm sepia patina, and gentle vignette.
- `noir-35mm`: Crisp monochrome contrast with fine 35mm film grain and subtle vignette.
- `warm-cinema`: Gentle golden highlight warmth, subtle shadow depth, and fine film grain.

### 5.3 Final Delivery Checklist
Before handing the finished film to the creator, confirm:
- Output `MP4` matches exact expected frame count (`duration * fps`) with `+faststart` enabled.
- Audio duration matches video duration with clean `192k AAC` stereo.
- Crisp poster image (`final-poster.jpg`) is saved alongside the video.
- `CREDITS.md` lists every external musical recording and visual asset used, with licenses and links.
