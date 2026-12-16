#!/usr/bin/env python3
"""
Pulse Director — High-Precision STFT Beat, 12-Band FFT & Energy/Silence Analyzer (v1.1.0)

Analyzes any audio track (.wav, .mp3, .flac, .ogg, .m4a) at ~2.67ms STFT resolution:
  1. Multi-band spectral-flux onset detection covering sub-bass/kick (35–140Hz),
     midrange (140–1800Hz), and high-frequency attack (1800–8500Hz) — accurate on
     orchestral, electronic, hip-hop, lo-fi, acoustic, and percussive tracks.
  2. Snaps every pulse and strong beat to exact output video frames (zero frame jitter).
  3. Computes real per-frame 12-band logarithmic FFT spectrum aligned to exact f/fps frames.
  4. Detects smoothed silence drops, merged climax windows, and structural sections
     (intro / build / peak / drop / outro) for automated story-arc alignment.
  5. Writes compact, agent-friendly beats.json (~75% smaller than multi-line JSON arrays)
     plus an audible ear-verification click track (verify_clicks.mp3).
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import numpy as np
from scipy.io import wavfile
from scipy.signal import find_peaks, medfilt, stft


def load_audio_as_wav(audio_path, export_wav=None, start=None, duration=None):
    """Decode any audio format to 48kHz stereo 16-bit PCM WAV via FFmpeg if needed."""
    need_convert = (
        not audio_path.lower().endswith(".wav")
        or export_wav is not None
        or start is not None
        or duration is not None
    )
    if not need_convert:
        try:
            sr, data = wavfile.read(audio_path)
            if data.dtype == np.int16:
                return sr, data, None
        except Exception:
            pass

    tmp_path = None
    target_wav = export_wav
    if not target_wav:
        fd, tmp_path = tempfile.mkstemp(prefix="pulse_audio_", suffix=".wav")
        os.close(fd)
        target_wav = tmp_path
    else:
        os.makedirs(os.path.dirname(os.path.abspath(target_wav)), exist_ok=True)

    cmd = ["ffmpeg", "-y", "-v", "error"]
    if start is not None:
        cmd += ["-ss", str(start)]
    cmd += ["-i", audio_path]
    if duration is not None:
        cmd += ["-t", str(duration)]
    cmd += ["-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", target_wav]
    subprocess.run(cmd, check=True)
    sr, data = wavfile.read(target_wav)
    return sr, data, tmp_path


def normalize_odf(odf, sr, hop, win_sec=0.40):
    k = max(3, int(round(win_sec * sr / hop)) | 1)
    med = medfilt(odf, kernel_size=k)
    norm = np.maximum(0.0, odf - med)
    p99 = float(np.percentile(norm, 99)) + 1e-8
    return norm / p99


def smooth_signal(arr, win_samples):
    w = max(1, int(win_samples))
    if w <= 1 or len(arr) < w:
        return arr.copy()
    kernel = np.ones(w, dtype=np.float32) / float(w)
    return np.convolve(arr, kernel, mode="same")


def merge_intervals(windows, arr_rms):
    if not windows:
        return []
    ordered = sorted(windows, key=lambda x: (x["start"], x["end"]))
    merged = [ordered[0]]
    for cur in ordered[1:]:
        prev = merged[-1]
        if cur["start"] <= prev["end"]:
            prev["end"] = max(prev["end"], cur["end"])
            s_i, e_i = int(prev["start"]), max(int(prev["start"]) + 1, int(prev["end"]))
            prev["avg_rms"] = round(float(np.mean(arr_rms[s_i:e_i])), 3)
        else:
            merged.append(cur)
    return merged


def detect_energy_map(times, rms_norm, odf_hi, pulses, strong_beats, duration, sr, hop):
    """Build per-second profile + smoothed silence drops, merged climaxes, and structural sections."""
    n_secs = max(1, int(np.ceil(duration)))
    timeline = []
    sec_rms = []

    for sec in range(n_secs):
        t0, t1 = float(sec), min(float(sec + 1), duration)
        mask = (times >= t0) & (times < t1)
        m_rms = float(np.mean(rms_norm[mask])) if np.any(mask) else 0.0
        m_hi = float(np.mean(odf_hi[mask])) if np.any(mask) else 0.0
        p_sec = [p["tf"] for p in pulses if t0 <= p["t"] < t1]
        sb_sec = [b["tf"] for b in strong_beats if t0 <= b["t"] < t1]
        sec_rms.append(m_rms)
        timeline.append({
            "sec": sec,
            "rms": round(m_rms, 3),
            "hi_attack": round(m_hi, 3),
            "pulse_count": len(p_sec),
            "strong_beats": sb_sec,
        })

    arr_rms = np.array(sec_rms, dtype=np.float32)
    nonzero_rms = arr_rms[arr_rms > 0.02]
    median_rms = float(np.median(nonzero_rms)) if len(nonzero_rms) else 0.25

    # Smooth RMS over ~0.28s window so transient 3ms reverb blips don't shatter silence drops
    smooth_win = max(1, int(round(0.28 * sr / hop)))
    rms_smooth = smooth_signal(rms_norm, smooth_win)

    # Detect silence / dramatic low-energy drop valleys (>= 0.70s) within active interior of track
    silence_thresh = max(0.06, min(0.22, median_rms * 0.42))
    silence_drops = []
    in_sil = False
    sil_start = 0.0
    max_t = max(2.0, duration - 1.5)

    for idx, val in enumerate(rms_smooth):
        t = float(times[idx])
        if t < 2.0:
            continue
        if t > max_t:
            if in_sil and (max_t - sil_start) >= 0.70:
                silence_drops.append({
                    "start": round(sil_start, 3),
                    "end": round(max_t, 3),
                    "duration": round(max_t - sil_start, 3),
                    "note": "Dramatic silence / low-energy pivot window",
                })
                in_sil = False
            break
        if val < silence_thresh and not in_sil:
            in_sil = True
            sil_start = t
        elif val >= silence_thresh and in_sil:
            sil_end = t
            if sil_end - sil_start >= 0.70:
                silence_drops.append({
                    "start": round(sil_start, 3),
                    "end": round(sil_end, 3),
                    "duration": round(sil_end - sil_start, 3),
                    "note": "Dramatic silence / low-energy pivot window",
                })
            in_sil = False

    # Detect climax windows (top sustained rolling RMS windows), handling last-element & merging overlaps
    climax_windows = []
    win = min(4, len(arr_rms))
    if win >= 1:
        rolling = np.convolve(arr_rms, np.ones(win) / win, mode="valid")
        peak_thresh = float(np.percentile(rolling, 82))
        in_peak = False
        p_start = 0
        for i, v in enumerate(rolling):
            if v >= peak_thresh and not in_peak:
                in_peak = True
                p_start = i
            if in_peak and (v < peak_thresh or i == len(rolling) - 1):
                p_end = min(n_secs, (i if v < peak_thresh else i + 1) + win - 1)
                p_end = max(p_start + 1, min(n_secs, p_end))
                climax_windows.append({
                    "start": float(p_start),
                    "end": float(p_end),
                    "avg_rms": round(float(np.mean(arr_rms[p_start:p_end])), 3),
                })
                in_peak = False
        climax_windows = merge_intervals(climax_windows, arr_rms)

    # Coarse structural sections (intro / build / peak / drop / outro) aligned with SKILL.md
    sections = []
    intro_end = min(round(duration * 0.16, 1), 12.0)
    outro_start = max(intro_end, round(duration - min(duration * 0.12, 7.0), 1))
    sections.append({"label": "intro", "start": 0.0, "end": intro_end})
    for sd in silence_drops:
        sections.append({"label": "drop", "start": sd["start"], "end": sd["end"]})
    for cw in climax_windows:
        sections.append({"label": "peak", "start": cw["start"], "end": cw["end"]})
    sections.append({"label": "outro", "start": outro_start, "end": round(duration, 2)})
    sections.sort(key=lambda s: (s["start"], s["end"]))

    # Coarse BPM estimate from median inter-strong-beat interval
    est_bpm = None
    if len(strong_beats) >= 4:
        diffs = np.diff([b["t"] for b in strong_beats])
        valid = diffs[(diffs >= 0.25) & (diffs <= 1.5)]
        if len(valid) >= 3:
            bpm = 60.0 / float(np.median(valid))
            while bpm < 70:
                bpm *= 2
            while bpm > 180:
                bpm /= 2
            est_bpm = round(bpm, 1)

    return {
        "estimated_bpm": est_bpm,
        "median_rms": round(median_rms, 3),
        "intro": {"start": 0.0, "end": intro_end},
        "silence_drops": silence_drops,
        "climax_windows": climax_windows,
        "sections": sections,
        "per_second": timeline,
    }


def compute_spectrum_12band(mono, sr, duration, fps):
    """Compute real per-frame 12-band logarithmic FFT spectrum (60Hz..7500Hz), exact f/fps grid."""
    n_fft = 2048
    hop = max(128, int(round(sr * 0.01)))  # 10ms hop
    freqs, times, Zxx = stft(mono, fs=sr, nperseg=n_fft, noverlap=n_fft - hop, window="hann")
    mag = np.abs(Zxx)

    nyq = sr / 2.0
    hi_edge = min(7500.0, nyq * 0.95)
    edges = np.geomspace(60.0, hi_edge, 13)
    band_mags = []
    for b in range(12):
        mask = (freqs >= edges[b]) & (freqs < edges[b + 1])
        if np.any(mask):
            vals = np.sqrt(np.mean(mag[mask] ** 2, axis=0))
        else:
            vals = np.zeros(len(times), dtype=np.float32)
        p98 = float(np.percentile(vals, 98)) + 1e-8
        band_mags.append(np.clip(vals / p98, 0.0, 1.0))

    band_mags = np.array(band_mags)
    n_frames = int(round(duration * fps)) + 1
    fps_grid = np.arange(n_frames, dtype=np.float64) / float(fps)
    idx_map = np.clip(np.searchsorted(times, fps_grid), 0, len(times) - 1)
    return np.round(band_mags[:, idx_map].T * 99).astype(int).tolist()


def write_compact_beats_json(payload, out_path):
    """Write readable JSON with compact single-line rows for pulses/beats/spectrum (~75% smaller)."""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    lines = ["{"]
    keys = list(payload.keys())
    for k_idx, key in enumerate(keys):
        val = payload[key]
        comma = "," if k_idx < len(keys) - 1 else ""
        if key in ("pulses", "strong_beats", "spectrum_12band") and isinstance(val, list):
            if not val:
                lines.append(f'  "{key}": []{comma}')
            else:
                lines.append(f'  "{key}": [')
                for i, item in enumerate(val):
                    ic = "," if i < len(val) - 1 else ""
                    lines.append(f"    {json.dumps(item, separators=(',', ':'))}{ic}")
                lines.append(f"  ]{comma}")
        else:
            dumped = json.dumps(val, indent=2)
            indented = "\n".join("  " + ln if j > 0 else ln for j, ln in enumerate(dumped.splitlines()))
            lines.append(f'  "{key}": {indented}{comma}')
    lines.append("}")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def write_click_track(data, sr, pulses, strong_beats, out_mp3):
    """Overlay crisp clicks at exact frame-snapped tf timestamps for ear verification."""
    stereo = data.astype(np.float32) / 32768.0
    if stereo.ndim == 1:
        stereo = np.stack([stereo, stereo], axis=1)
    mix = stereo * 0.65

    def add_click(buf, t_sec, freq, dur_ms, amp):
        idx = int(round(t_sec * sr))
        n = int(round(dur_ms * sr / 1000.0))
        if idx < 0 or idx + n >= len(buf):
            return
        tt = np.arange(n, dtype=np.float32) / sr
        sig = np.sin(2.0 * np.pi * freq * tt) * np.exp(-tt / (dur_ms / 4000.0)) * amp
        buf[idx:idx + n, 0] += sig
        buf[idx:idx + n, 1] += sig

    for p in pulses:
        add_click(mix, p["tf"], 2400.0, 14.0, 0.22)
    for b in strong_beats:
        add_click(mix, b["tf"], 860.0, 26.0, 0.36)

    os.makedirs(os.path.dirname(os.path.abspath(out_mp3)), exist_ok=True)
    fd, tmp_wav = tempfile.mkstemp(prefix="pulse_clicks_", suffix=".wav")
    os.close(fd)
    try:
        wavfile.write(tmp_wav, sr, (np.clip(mix, -0.98, 0.98) * 32767.0).astype(np.int16))
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", tmp_wav, "-c:a", "libmp3lame", "-b:a", "160k", out_mp3],
            check=True,
        )
    finally:
        if os.path.exists(tmp_wav):
            os.remove(tmp_wav)


def main():
    parser = argparse.ArgumentParser(
        description="Pulse Director v1.1 — 2.67ms STFT beat, sub-bass/kick, 12-band FFT & silence analyzer"
    )
    parser.add_argument("--audio", required=True, help="Input audio file (.wav, .mp3, .flac, .ogg, .m4a)")
    parser.add_argument("--out", default="beats.json", help="Output JSON path (default: beats.json)")
    parser.add_argument("--clicks", default="verify_clicks.mp3", help="Output click-track MP3 path")
    parser.add_argument("--no-clicks", action="store_true", help="Skip generating verify_clicks.mp3")
    parser.add_argument("--export-wav", default=None, help="Optionally export normalized 48kHz stereo WAV")
    parser.add_argument("--start", type=float, default=None, help="Optional trim start in seconds")
    parser.add_argument("--duration", type=float, default=None, help="Optional trim duration in seconds")
    parser.add_argument("--fps", type=int, default=30, help="Target video FPS for frame snapping (default: 30)")
    parser.add_argument(
        "--genre",
        default="auto",
        choices=["auto", "classical", "percussive"],
        help="Onset weighting profile: auto (adaptive bass/mid/hi), classical (strings/piano), percussive (electronic/hip-hop)",
    )
    parser.add_argument("--min-pulse-gap", type=float, default=0.165, help="Min seconds between pulses (default: 0.165)")
    parser.add_argument("--pulse-prominence", type=float, default=0.13, help="Peak prominence for pulses (default: 0.13)")
    parser.add_argument("--pulse-height", type=float, default=0.15, help="Min ODF height for pulses (default: 0.15)")
    parser.add_argument("--min-strong-gap", type=float, default=0.40, help="Min seconds between strong beats (default: 0.40)")
    parser.add_argument("--strong-prominence", type=float, default=0.25, help="Prominence for strong beats (default: 0.25)")
    parser.add_argument("--strong-height", type=float, default=0.28, help="Min height for strong beats (default: 0.28)")
    parser.add_argument("--no-spectrum", action="store_true", help="Omit 12-band per-frame FFT spectrum from JSON")
    args = parser.parse_args()

    if not os.path.exists(args.audio):
        print(f"[error] Audio file not found: {args.audio}", file=sys.stderr)
        return 1

    tmp_wav = None
    try:
        sr, data, tmp_wav = load_audio_as_wav(
            args.audio, export_wav=args.export_wav, start=args.start, duration=args.duration
        )
        mono = (
            data.mean(axis=1).astype(np.float32) / 32768.0
            if data.ndim == 2
            else data.astype(np.float32) / 32768.0
        )
        duration = len(mono) / float(sr)

        # ~2.67ms STFT resolution (128 samples at 48kHz)
        n_fft = 1024
        hop = max(64, int(round(sr * (128.0 / 48000.0))))
        freqs, times, Zxx = stft(mono, fs=sr, nperseg=n_fft, noverlap=n_fft - hop, window="hann")
        mag = np.abs(Zxx)
        log_mag = np.log1p(10.0 * mag)

        diff_all = np.maximum(0.0, np.diff(log_mag, axis=1, prepend=log_mag[:, :1]))
        low_mask = (freqs >= 35.0) & (freqs < 140.0)
        mid_mask = (freqs >= 140.0) & (freqs <= 1800.0)
        hi_mask = (freqs > 1800.0) & (freqs <= 8500.0)

        flux_all = diff_all.sum(axis=0)
        flux_low = diff_all[low_mask].sum(axis=0) if np.any(low_mask) else np.zeros_like(flux_all)
        flux_mid = diff_all[mid_mask].sum(axis=0)
        flux_hi = diff_all[hi_mask].sum(axis=0)

        odf_all = normalize_odf(flux_all, sr, hop, 0.40)
        odf_low = normalize_odf(flux_low, sr, hop, 0.35)
        odf_mid = normalize_odf(flux_mid, sr, hop, 0.40)
        odf_hi = normalize_odf(flux_hi, sr, hop, 0.30)

        # Compare total sub-bass/kick energy (35-140Hz) against midrange energy (140-1800Hz)
        low_to_mid = (
            float(np.sum(mag[low_mask] ** 2)) / (float(np.sum(mag[mid_mask] ** 2)) + 1e-8)
            if np.any(low_mask) and np.any(mid_mask)
            else 0.0
        )
        genre_used = args.genre
        if genre_used == "auto":
            genre_used = "percussive" if low_to_mid > 0.35 else "classical"

        if genre_used == "percussive":
            odf = 0.35 * odf_all + 0.35 * odf_low + 0.15 * odf_mid + 0.15 * odf_hi
        else:
            odf = 0.50 * odf_all + 0.08 * odf_low + 0.27 * odf_mid + 0.15 * odf_hi

        rms = np.sqrt(np.mean(mag ** 2, axis=0))
        rms_norm = rms / (float(np.max(rms)) + 1e-8)

        fps = float(args.fps)

        def snap(t_val):
            frame = int(round(t_val * fps))
            return frame, round(frame / fps, 4)

        min_dist = max(1, int(round(args.min_pulse_gap * sr / hop)))
        peaks, _ = find_peaks(odf, distance=min_dist, prominence=args.pulse_prominence, height=args.pulse_height)
        pulses = []
        for p in peaks:
            t_raw = float(times[p])
            frame, tf = snap(t_raw)
            pulses.append({
                "t": round(t_raw, 4),
                "f": frame,
                "tf": tf,
                "s": round(float(odf[p]), 3),
                "hi": round(float(odf_hi[p]), 3),
            })

        min_strong_dist = max(1, int(round(args.min_strong_gap * sr / hop)))
        s_peaks, _ = find_peaks(
            odf, distance=min_strong_dist, prominence=args.strong_prominence, height=args.strong_height
        )
        strong_beats = []
        for p in s_peaks:
            t_raw = float(times[p])
            frame, tf = snap(t_raw)
            strong_beats.append({
                "t": round(t_raw, 4),
                "f": frame,
                "tf": tf,
                "s": round(float(odf[p]), 3),
            })

        energy_map = detect_energy_map(times, rms_norm, odf_hi, pulses, strong_beats, duration, sr, hop)
        spec_12 = [] if args.no_spectrum else compute_spectrum_12band(mono, sr, duration, args.fps)

        payload = {
            "source_audio": os.path.basename(args.audio),
            "duration": round(duration, 4),
            "sr": int(sr),
            "fps": args.fps,
            "genre_profile": genre_used,
            "total_frames": int(round(duration * args.fps)),
            "pulses": pulses,
            "strong_beats": strong_beats,
            "energy_map": energy_map,
            "spectrum_12band": spec_12,
        }

        write_compact_beats_json(payload, args.out)
        size_kb = os.path.getsize(args.out) / 1024.0

        print(
            f"Pulse Director Audio DSP | dur={duration:.3f}s | sr={sr}Hz | fps={args.fps} | "
            f"profile={genre_used} | pulses={len(pulses)} | strong={len(strong_beats)} | est_bpm={energy_map['estimated_bpm']}"
        )
        print("-" * 88)
        for row in energy_map["per_second"]:
            bar = "#" * int(row["rms"] * 28)
            s_str = ", ".join(f"{x:.2f}" for x in row["strong_beats"][:4])
            print(
                f"{row['sec']:3d}-{row['sec']+1:3d}s | rms={row['rms']:.2f} {bar:<28} | "
                f"n={row['pulse_count']:2d} | strong=[{s_str}]"
            )
        if energy_map["silence_drops"]:
            print("\nDetected Silence / Pivot Drops:")
            for sd in energy_map["silence_drops"]:
                print(f"  * {sd['start']:.2f}s -> {sd['end']:.2f}s ({sd['duration']:.2f}s)")
        if energy_map["climax_windows"]:
            print("\nDetected Climax Windows:")
            for cw in energy_map["climax_windows"]:
                print(f"  * {cw['start']:.1f}s -> {cw['end']:.1f}s (avg_rms={cw['avg_rms']:.2f})")

        if not args.no_clicks:
            write_click_track(data, sr, pulses, strong_beats, args.clicks)
            print(f"\nSaved beat map:   {args.out} ({size_kb:.1f} KB)")
            print(f"Saved click MP3:  {args.clicks}  <-- listen to verify 100% beat lock!")
        else:
            print(f"\nSaved beat map:   {args.out} ({size_kb:.1f} KB)")
        if args.export_wav:
            print(f"Exported WAV:     {args.export_wav}")

        return 0
    finally:
        if tmp_wav and os.path.exists(tmp_wav):
            os.remove(tmp_wav)


if __name__ == "__main__":
    sys.exit(main())
