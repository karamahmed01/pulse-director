#!/usr/bin/env python3
"""
Pulse Director — High-Precision STFT Beat, 12-Band FFT & Energy/Silence Analyzer

Analyzes any audio track (.wav, .mp3, .flac, .ogg, .m4a) at ~2.67ms STFT resolution:
  1. Extracts frame-snapped rhythmic pulses and strong beats (zero frame jitter).
  2. Computes a real per-frame 12-band logarithmic FFT spectrum (90Hz..7500Hz).
  3. Detects structural energy dynamics, silence drops, and climax windows so the
     director can align story turns to the music's real emotional arcs.
  4. Generates an audible ear-verification click track (verify_clicks.mp3) locked to
     the exact frame-snapped timestamps viewers will see.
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


def detect_energy_map(times, rms_norm, odf_hi, pulses, strong_beats, duration):
    """Build per-second energy profile + detect silence drops and climax peaks."""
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
    median_rms = float(np.median(arr_rms)) if len(arr_rms) else 0.25

    # Detect silence drops: contiguous >= 0.75s valleys with low RMS after music has started
    silence_thresh = max(0.06, min(0.18, median_rms * 0.38))
    silence_drops = []
    in_sil = False
    sil_start = 0.0
    for idx, val in enumerate(rms_norm):
        t = float(times[idx])
        if t < 2.0 or t > duration - 1.5:
            continue
        if val < silence_thresh and not in_sil:
            in_sil = True
            sil_start = t
        elif (val >= silence_thresh or idx == len(rms_norm) - 1) and in_sil:
            sil_end = t
            if sil_end - sil_start >= 0.75:
                silence_drops.append({
                    "start": round(sil_start, 3),
                    "end": round(sil_end, 3),
                    "duration": round(sil_end - sil_start, 3),
                    "note": "Dramatic silence / low-energy pivot window",
                })
            in_sil = False

    # Detect climax windows: top sustained 4-second rolling RMS windows
    climax_windows = []
    win = min(4, len(arr_rms))
    if win >= 1:
        rolling = np.convolve(arr_rms, np.ones(win) / win, mode="valid")
        peak_thresh = float(np.percentile(rolling, 85))
        in_peak = False
        p_start = 0
        for i, v in enumerate(rolling):
            if v >= peak_thresh and not in_peak:
                in_peak = True
                p_start = i
            elif (v < peak_thresh or i == len(rolling) - 1) and in_peak:
                p_end = min(n_secs, i + win)
                climax_windows.append({
                    "start": float(p_start),
                    "end": float(p_end),
                    "avg_rms": round(float(np.mean(arr_rms[p_start:p_end])), 3),
                })
                in_peak = False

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
        "silence_drops": silence_drops,
        "climax_windows": climax_windows,
        "per_second": timeline,
    }


def compute_spectrum_12band(mono, sr, duration, fps):
    """Compute real per-frame 12-band logarithmic FFT spectrum (90Hz..7500Hz), values 0..99."""
    n_fft = 2048
    hop = max(128, int(round(sr * 0.01)))  # 10ms hop
    freqs, times, Zxx = stft(mono, fs=sr, nperseg=n_fft, noverlap=n_fft - hop, window="hann")
    mag = np.abs(Zxx)

    nyq = sr / 2.0
    hi_edge = min(7500.0, nyq * 0.95)
    edges = np.geomspace(90.0, hi_edge, 13)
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
    fps_grid = np.linspace(0.0, duration, n_frames)
    idx_map = np.clip(np.searchsorted(times, fps_grid), 0, len(times) - 1)
    spec = np.round(band_mags[:, idx_map].T * 99).astype(int).tolist()
    return spec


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
        description="Pulse Director — 2.67ms STFT beat, 12-band FFT, and energy/silence analyzer"
    )
    parser.add_argument("--audio", required=True, help="Input audio file (.wav, .mp3, .flac, .ogg, .m4a)")
    parser.add_argument("--out", default="beats.json", help="Output JSON path (default: beats.json)")
    parser.add_argument("--clicks", default="verify_clicks.mp3", help="Output click-track MP3 path")
    parser.add_argument("--no-clicks", action="store_true", help="Skip generating verify_clicks.mp3")
    parser.add_argument("--export-wav", default=None, help="Optionally export normalized 48kHz stereo WAV")
    parser.add_argument("--start", type=float, default=None, help="Optional trim start in seconds")
    parser.add_argument("--duration", type=float, default=None, help="Optional trim duration in seconds")
    parser.add_argument("--fps", type=int, default=30, help="Target video FPS for frame snapping (default: 30)")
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
        mid_mask = (freqs >= 120.0) & (freqs <= 1800.0)
        hi_mask = (freqs > 1800.0) & (freqs <= 8500.0)

        flux_all = diff_all.sum(axis=0)
        flux_mid = diff_all[mid_mask].sum(axis=0)
        flux_hi = diff_all[hi_mask].sum(axis=0)

        odf_all = normalize_odf(flux_all, sr, hop, 0.40)
        odf_mid = normalize_odf(flux_mid, sr, hop, 0.40)
        odf_hi = normalize_odf(flux_hi, sr, hop, 0.30)
        odf = 0.55 * odf_all + 0.30 * odf_mid + 0.15 * odf_hi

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

        energy_map = detect_energy_map(times, rms_norm, odf_hi, pulses, strong_beats, duration)
        spec_12 = [] if args.no_spectrum else compute_spectrum_12band(mono, sr, duration, args.fps)

        payload = {
            "source_audio": os.path.basename(args.audio),
            "duration": round(duration, 4),
            "sr": int(sr),
            "fps": args.fps,
            "total_frames": int(round(duration * args.fps)),
            "pulses": pulses,
            "strong_beats": strong_beats,
            "energy_map": energy_map,
            "spectrum_12band": spec_12,
        }

        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

        print(
            f"Pulse Director Audio DSP | dur={duration:.3f}s | sr={sr}Hz | fps={args.fps} | "
            f"pulses={len(pulses)} | strong={len(strong_beats)} | est_bpm={energy_map['estimated_bpm']}"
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
            print(f"\nSaved beat map:   {args.out}")
            print(f"Saved click MP3:  {args.clicks}  <-- listen to verify 100% beat lock!")
        else:
            print(f"\nSaved beat map:   {args.out}")
        if args.export_wav:
            print(f"Exported WAV:     {args.export_wav}")

        return 0
    finally:
        if tmp_wav and os.path.exists(tmp_wav):
            os.remove(tmp_wav)


if __name__ == "__main__":
    sys.exit(main())
