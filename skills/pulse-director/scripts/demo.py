#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.24.0", "scipy>=1.10.0", "Pillow>=10.1.0"]
# ///
"""
Pulse Director — 15-Second Offline Demo (v1.2.0)
Synthesizes a 4-second 120-BPM percussive track with a dramatic silence drop,
runs STFT beat/FFT analysis, prepares the 16:9 starter stage, and (unless
--no-render is passed) executes QA beats capture + full deterministic MP4 render.
"""

import argparse
import os
import shutil
import subprocess
import sys
import numpy as np
from scipy.io import wavfile

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import doctor  # noqa: E402


def synthesize_demo_wav(wav_path, dur=4.0, sr=48000):
    n = int(sr * dur)
    sig = np.zeros(n, dtype=np.float32)

    # 120 BPM kicks & hi-snaps with a dramatic 0.7s silence drop at [1.5s .. 2.25s]
    beat_times = [0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 2.25, 2.5, 2.75, 3.0, 3.25, 3.5, 3.75]
    for t0 in beat_times:
        is_strong = abs((t0 * 2.0) - round(t0 * 2.0)) < 1e-4
        amp = 0.85 if t0 >= 2.25 else (0.60 if is_strong else 0.35)
        idx = int(t0 * sr)
        k_len = min(int(0.18 * sr), n - idx)
        if k_len <= 0:
            continue
        tt = np.arange(k_len, dtype=np.float32) / sr
        kick = np.sin(2.0 * np.pi * 68.0 * tt) * np.exp(-tt * 20.0) * amp
        snap = np.sin(2.0 * np.pi * 1450.0 * tt) * np.exp(-tt * 65.0) * (amp * 0.45)
        pad = np.sin(2.0 * np.pi * (220.0 if t0 < 2.25 else 330.0) * tt) * np.exp(-tt * 8.0) * (amp * 0.18)
        sig[idx : idx + k_len] += kick + snap + pad

    stereo = np.stack([sig, sig], axis=1)
    pcm = (np.clip(stereo, -0.98, 0.98) * 32767.0).astype(np.int16)
    os.makedirs(os.path.dirname(os.path.abspath(wav_path)), exist_ok=True)
    wavfile.write(wav_path, sr, pcm)


def main():
    parser = argparse.ArgumentParser(description="Pulse Director v1.2 — Offline self-contained demo")
    parser.add_argument("--out-dir", default="work/demo", help="Output workspace directory (default: work/demo)")
    parser.add_argument("--no-render", action="store_true", help="Prepare audio, beats.json & stage HTML without Chromium render")
    args = parser.parse_args()

    skill_root = os.path.abspath(os.path.join(_SCRIPT_DIR, ".."))
    out_dir = os.path.abspath(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)

    wav_path = os.path.join(out_dir, "soundtrack.wav")
    beats_path = os.path.join(out_dir, "beats.json")
    clicks_path = os.path.join(out_dir, "verify_clicks.mp3")
    html_path = os.path.join(out_dir, "index.html")
    starter_src = os.path.join(skill_root, "references", "starter-stage-16x9.html")

    print("[demo] 1/4 Synthesizing 4.0s 120-BPM stereo demo WAV...")
    synthesize_demo_wav(wav_path)
    shutil.copy2(starter_src, html_path)

    print("[demo] 2/4 Running STFT beat + 12-band FFT analysis...")
    analyze_cmd = [
        sys.executable,
        os.path.join(_SCRIPT_DIR, "analyze_beats.py"),
        "--audio", wav_path,
        "--out", beats_path,
        "--fps", "30",
    ]
    if shutil.which("ffmpeg"):
        analyze_cmd += ["--clicks", clicks_path]
    else:
        analyze_cmd.append("--no-clicks")
    subprocess.run(analyze_cmd, check=True)

    if args.no_render:
        print(f"\n[demo] Offline prep complete -> {out_dir}")
        print(f"  WAV:   {wav_path}")
        print(f"  Beats: {beats_path}")
        print(f"  Stage: {html_path}")
        return 0

    node_bin, _ = doctor.find_node()
    if not node_bin:
        print("[error] Node.js >= 18 not found; run doctor.py or pass --no-render.", file=sys.stderr)
        return 1
    render_mjs = os.path.join(_SCRIPT_DIR, "render.mjs")

    print("[demo] 3/4 Capturing QA beat frames (--beats --safe-zones)...")
    subprocess.run([
        node_bin, render_mjs, "--beats",
        "--html", html_path,
        "--beats-json", beats_path,
        "--beats-dir", os.path.join(out_dir, "qa_beats"),
        "--aspect", "16:9",
        "--safe-zones",
        "--workers", "2",
    ], check=True)

    print("[demo] 4/4 Rendering deterministic 16:9 demo MP4 (--full --subframes 1)...")
    mp4_path = os.path.join(out_dir, "demo-film.mp4")
    poster_path = os.path.join(out_dir, "demo-poster.jpg")
    subprocess.run([
        node_bin, render_mjs, "--full",
        "--html", html_path,
        "--audio", wav_path,
        "--beats-json", beats_path,
        "--out", mp4_path,
        "--poster", poster_path,
        "--poster-time", "2.5",
        "--aspect", "16:9",
        "--fps", "30",
        "--subframes", "1",
        "--workers", "2",
        "--profile", "social",
    ], check=True)

    print("\n=== DEMO COMPLETE ===")
    print(f"MP4 Video: {mp4_path}")
    print(f"Poster:    {poster_path}")
    print(f"QA Sheet:  {os.path.join(out_dir, 'qa_beats', 'qa_sheet_1.jpg')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
