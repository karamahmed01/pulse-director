# Pulse Director CLI & JSON Reference

Offloaded technical specifications for scripts in `skills/pulse-director/scripts/`.

## `work/beats.json` Schema (`analyze_beats.py`)

- `source_audio`, `duration` (seconds), `sr` (`48000`), `fps`, `genre_profile` (`classical` | `percussive`), `total_frames`.
- `pulses`: Array of `{ "t": raw_sec, "f": frame_idx, "tf": snapped_sec, "s": score, "hi": hi_score }`.
- `strong_beats`: High-prominence structural downbeats `{ "t", "f", "tf", "s" }`.
- `energy_map`:
  - `estimated_bpm`: Autocorrelation BPM (or `null` on non-rhythmic/silent audio).
  - `median_rms`, `intro`: `{ "start": 0.0, "end": sec }`.
  - `silence_drops`: Low-RMS pivot windows (`>= 0.70s`) inside active track bounds.
  - `climax_windows`: High-energy sustained spans clamped to `duration`.
  - `sections`: Non-overlapping chronological sequence of `intro` / `build` / `drop` / `peak` / `outro`.
  - `per_second`: Per-second `{ sec, rms, hi_attack, pulse_count, strong_beats }`.
- `spectrum_12band`: `(total_frames + 1) x 12` matrix of `0..99` integers (`60Hz..7500Hz` log bands), automatically injected as `window.__BEATS_DATA__` by `render.mjs --beats-json`.

## Color Grading & Film Finishing Presets

- **`fetch_media.py --grade`** (batch image treatment): `none` (default), `sepia`, `noir`, `warm-film`, `cyanotype`, `muted-editorial`.
- **`render.mjs --grade`** (final single-pass FFmpeg pass):
  - `none` (default): Clean untouched `bt709`, `yuv420p`.
  - `vintage-film`: Organic grain, subtle sepia balance, gentle vignette.
  - `noir-35mm`: High-contrast monochrome with 35mm film grain and vignette.
  - `warm-cinema`: Golden highlight warmth, shadow depth, fine grain.

## Useful Flags

- **Unrestricted vs Strict Licensing (`fetch_media.py` / `fetch_music.py`)**: `--license-mode any` (default, allow all content & log true rights), `--license-mode open-nc`, or `--strict-open` (`--license-mode open`).
- **Direct URLs**: `fetch_media.py --urls "https://..."` and `fetch_music.py --url "https://..."`.
- **Machine-Readable Environment Check**: `python3 scripts/doctor.py --json`.
- **Self-Contained Offline Demo**: `python3 scripts/demo.py [--out-dir work/demo] [--no-render]`.
