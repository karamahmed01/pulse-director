#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.24.0", "scipy>=1.10.0"]
# ///
"""
Pulse Director — High-Precision STFT Beat, 12-Band FFT & Energy/Silence Analyzer (v1.2.0)

Analyzes any audio track (.wav, .mp3, .flac, .ogg, .m4a) at ~2.67ms STFT resolution:
  1. Multi-band spectral-flux onset detection covering sub-bass/kick (35–140Hz),
     midrange (140–1800Hz), and high-frequency attack (1800–8500Hz) with active
     noise-floor gating so quiet/dither silence never triggers fake beats.
  2. Snaps every pulse and strong beat to exact output video frames (zero frame jitter).
  3. Computes real per-frame 12-band logarithmic FFT spectrum (60Hz..7500Hz) aligned
     to nearest f/fps frames across any input sample rate.
  4. Detects smoothed silence drops, clamped climax windows, non-overlapping sections
     (intro / build / peak / drop / outro), and autocorrelation BPM.
  5. Writes compact, RFC-8259 strict beats.json plus audible click track (verify_clicks.mp3).
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import numpy as np
from scipy.io import wavfile
from scipy.signal import find_peaks, medfilt, stft


def _require_ffmpeg():
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg executable not found in PATH. Install FFmpeg to decode/export audio.")
    return ffmpeg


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
            if data.dtype == np.int16 and sr == 48000 and data.ndim in (1, 2):
                return sr, data, None
        except Exception:
            pass

    ffmpeg = _require_ffmpeg()
    tmp_path = None
    in_place_tmp = None
    target_wav = export_wav

    if not target_wav:
        fd, tmp_path = tempfile.mkstemp(prefix="pulse_audio_", suffix=".wav")
        os.close(fd)
        target_wav = tmp_path
    else:
        export_abs = os.path.abspath(export_wav)
        os.makedirs(os.path.dirname(export_abs), exist_ok=True)
        if export_abs == os.path.abspath(audio_path):
            fd, in_place_tmp = tempfile.mkstemp(
                prefix=".pulse_inplace_", suffix=".wav", dir=os.path.dirname(export_abs)
            )
            os.close(fd)
            target_wav = in_place_tmp

    try:
        cmd = [ffmpeg, "-y", "-v", "error"]
        if start is not None:
            cmd += ["-ss", str(start)]
        cmd += ["-i", audio_path]
        if duration is not None:
            cmd += ["-t", str(duration)]
        cmd += ["-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", target_wav]
        subprocess.run(cmd, check=True)
        if in_place_tmp:
            os.replace(in_place_tmp, export_wav)
            in_place_tmp = None
            target_wav = export_wav
        sr, data = wavfile.read(target_wav)
        return sr, data, tmp_path
    finally:
        if in_place_tmp and os.path.exists(in_place_tmp):
            os.remove(in_place_tmp)


def normalize_odf(odf, sr, hop, win_sec=0.40, min_p99=1e-4):
    if len(odf) == 0:
        return odf.copy()
    k = max(3, int(round(win_sec * sr / hop)) | 1)
    k = min(k, len(odf) if len(odf) % 2 == 1 else max(1, len(odf) - 1))
    if k >= 3:
        med = medfilt(odf, kernel_size=k)
        norm = np.maximum(0.0, odf - med)
    else:
        norm = np.maximum(0.0, odf)
    p99 = max(float(np.percentile(norm, 99)), float(min_p99))
    return norm / p99


def smooth_signal(arr, win_samples):
    w = max(1, int(win_samples))
    if w <= 1 or len(arr) < w:
        return arr.copy()
    kernel = np.ones(w, dtype=np.float32) / float(w)
    return np.convolve(arr, kernel, mode="same")


def merge_intervals(windows, arr_rms, max_end=None):
    if not windows:
        return []
    ordered = sorted(windows, key=lambda x: (x["start"], x["end"]))
    merged = [dict(ordered[0])]
    for cur in ordered[1:]:
        prev = merged[-1]
        if cur["start"] <= prev["end"]:
            prev["end"] = max(prev["end"], cur["end"])
            if max_end is not None:
                prev["end"] = min(prev["end"], max_end)
            s_i = max(0, int(prev["start"]))
            e_i = max(s_i + 1, min(len(arr_rms), int(np.ceil(prev["end"]))))
            prev["avg_rms"] = round(float(np.mean(arr_rms[s_i:e_i])), 3)
        else:
            merged.append(dict(cur))
    if max_end is not None:
        for w in merged:
            w["end"] = min(w["end"], max_end)
    return [w for w in merged if w["end"] > w["start"]]


def estimate_bpm(odf, strong_beats, sr, hop):
    """Estimate tempo via ODF autocorrelation (60–190 BPM), falling back to strong-beat intervals."""
    if len(odf) > 0 and float(np.max(odf)) > 0.1 and len(odf) >= int(round(3.0 * sr / hop)):
        lag_min = max(1, int(round((60.0 / 190.0) * sr / hop)))
        lag_max = min(len(odf) - 1, int(round((60.0 / 60.0) * sr / hop)))
        if lag_max > lag_min + 2:
            centered = odf - float(np.mean(odf))
            norm_sq = float(np.dot(centered, centered))
            if norm_sq > 1e-8:
                n_fft = 1 << int(np.ceil(np.log2(len(centered) * 2)))
                spec = np.fft.rfft(centered, n=n_fft)
                ac = np.fft.irfft(spec * np.conj(spec), n=n_fft)[: len(centered)]
                ac /= norm_sq
                sub = ac[lag_min : lag_max + 1]
                best_lag = lag_min + int(np.argmax(sub))
                if float(sub[best_lag - lag_min]) > 0.08:
                    bpm = 60.0 * sr / (best_lag * hop)
                    return round(float(bpm), 1)

    if len(strong_beats) >= 4:
        diffs = np.diff([b["t"] for b in strong_beats])
        valid = diffs[(diffs >= 0.25) & (diffs <= 2.2)]
        if len(valid) >= 3:
            bpm = 60.0 / float(np.median(valid))
            while bpm < 70:
                bpm *= 2
            while bpm > 180:
                bpm /= 2
            return round(bpm, 1)
    return None


def _build_sections(duration, intro_end, outro_start, silence_drops, climax_windows):
    """Build non-overlapping chronological sections (intro / build / peak / drop / outro)."""
    dur_end = round(float(duration), 2)
    if dur_end <= 0.0:
        return []
    intro_end = min(dur_end, max(0.0, round(float(intro_end), 2)))
    outro_start = min(dur_end, max(intro_end, round(float(outro_start), 2)))

    sections = []
    if intro_end > 0.0:
        sections.append({"label": "intro", "start": 0.0, "end": intro_end})

    # Collect interior events clipped to [intro_end, outro_start]
    events = []
    for sd in silence_drops:
        s = max(intro_end, round(sd["start"], 2))
        e = min(outro_start, round(sd["end"], 2))
        if e - s >= 0.15:
            events.append({"label": "drop", "start": s, "end": e, "prio": 2})
    for cw in climax_windows:
        s = max(intro_end, round(cw["start"], 2))
        e = min(outro_start, round(cw["end"], 2))
        if e - s >= 0.15:
            events.append({"label": "peak", "start": s, "end": e, "prio": 1})

    # Resolve overlaps cleanly (drops take priority over peaks)
    events.sort(key=lambda x: (-x["prio"], x["start"]))
    placed = []
    for ev in events:
        pieces = [(ev["start"], ev["end"])]
        for existing in placed:
            next_pieces = []
            for ps, pe in pieces:
                if pe <= existing["start"] or ps >= existing["end"]:
                    next_pieces.append((ps, pe))
                else:
                    if ps < existing["start"]:
                        next_pieces.append((ps, existing["start"]))
                    if pe > existing["end"]:
                        next_pieces.append((existing["end"], pe))
            pieces = next_pieces
        for ps, pe in pieces:
            if pe - ps >= 0.15:
                placed.append({"label": ev["label"], "start": round(ps, 2), "end": round(pe, 2)})

    placed.sort(key=lambda x: x["start"])
    cursor = intro_end
    for ev in placed:
        if ev["start"] - cursor >= 0.15:
            sections.append({"label": "build", "start": round(cursor, 2), "end": ev["start"]})
        elif ev["start"] > cursor:
            ev["start"] = round(cursor, 2)
        sections.append(ev)
        cursor = ev["end"]

    if outro_start - cursor >= 0.15:
        sections.append({"label": "build", "start": round(cursor, 2), "end": outro_start})
    elif outro_start > cursor and sections and sections[-1]["label"] != "intro":
        sections[-1]["end"] = outro_start

    if dur_end > outro_start:
        sections.append({"label": "outro", "start": outro_start, "end": dur_end})

    return [s for s in sections if s["end"] > s["start"]]


def detect_energy_map(times, rms_norm, odf, odf_hi, pulses, strong_beats, duration, sr, hop):
    """Build per-second profile + smoothed silence drops, clamped climaxes, and non-overlapping sections."""
    dur_round = round(float(duration), 2)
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
    has_signal = len(nonzero_rms) > 0
    median_rms = float(np.median(nonzero_rms)) if has_signal else 0.0

    # Smooth RMS over ~0.28s window so transient 3ms reverb blips don't shatter silence drops
    smooth_win = max(1, int(round(0.28 * sr / hop)))
    rms_smooth = smooth_signal(rms_norm, smooth_win)

    silence_drops = []
    if has_signal and duration > 3.5:
        silence_thresh = max(0.06, min(0.22, median_rms * 0.42))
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

    # Detect climax windows only when active audio energy is present; clamp end <= duration
    climax_windows = []
    win = min(4, len(arr_rms))
    if has_signal and win >= 1:
        rolling = np.convolve(arr_rms, np.ones(win) / win, mode="valid")
        if float(np.max(rolling)) > 0.12:
            peak_thresh = max(0.08, float(np.percentile(rolling, 82)))
            in_peak = False
            p_start = 0
            for i, v in enumerate(rolling):
                if v >= peak_thresh and not in_peak:
                    in_peak = True
                    p_start = i
                if in_peak and (v < peak_thresh or i == len(rolling) - 1):
                    p_end = min(n_secs, (i if v < peak_thresh else i + 1) + win - 1)
                    p_end = max(p_start + 1, min(n_secs, p_end))
                    c_start = float(p_start)
                    c_end = min(dur_round, float(p_end))
                    if c_end > c_start:
                        climax_windows.append({
                            "start": c_start,
                            "end": c_end,
                            "avg_rms": round(float(np.mean(arr_rms[p_start:p_end])), 3),
                        })
                    in_peak = False
            climax_windows = merge_intervals(climax_windows, arr_rms, max_end=dur_round)

    intro_end = min(dur_round, min(round(duration * 0.16, 1), 12.0))
    outro_start = max(intro_end, min(dur_round, round(duration - min(duration * 0.12, 7.0), 1)))
    sections = _build_sections(duration, intro_end, outro_start, silence_drops, climax_windows)
    est_bpm = estimate_bpm(odf, strong_beats, sr, hop) if has_signal else None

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
    """Compute real per-frame 12-band logarithmic FFT spectrum (60Hz..7500Hz), nearest-aligned to f/fps."""
    if len(mono) == 0 or duration <= 0:
        return []
    target_fft = max(2048, int(2 ** np.ceil(np.log2(max(1.0, sr / 20.0)))))
    nperseg = min(len(mono), target_fft)
    hop = max(128, int(round(sr * 0.01)))
    step = min(hop, max(1, nperseg // 2))
    noverlap = max(0, nperseg - step)

    freqs, times, Zxx = stft(mono, fs=sr, nperseg=nperseg, noverlap=noverlap, window="hann")
    mag = np.abs(Zxx)

    nyq = sr / 2.0
    hi_edge = min(7500.0, nyq * 0.95)
    edges = np.geomspace(min(60.0, hi_edge * 0.5), hi_edge, 13)
    band_mags = []
    for b in range(12):
        mask = (freqs >= edges[b]) & (freqs < edges[b + 1])
        if np.any(mask):
            vals = np.sqrt(np.mean(mag[mask] ** 2, axis=0))
        else:
            vals = np.zeros(len(times), dtype=np.float32)
        p98 = max(float(np.percentile(vals, 98)), 1e-5)
        band_mags.append(np.clip(vals / p98, 0.0, 1.0))

    band_mags = np.array(band_mags)
    n_frames = int(round(duration * fps)) + 1
    fps_grid = np.arange(n_frames, dtype=np.float64) / float(fps)
    if len(times) > 1:
        dt_stft = float(times[1] - times[0])
        idx_map = np.clip(
            np.round((fps_grid - float(times[0])) / max(dt_stft, 1e-9)).astype(int),
            0,
            len(times) - 1,
        )
    else:
        idx_map = np.zeros(len(fps_grid), dtype=int)
    return np.round(band_mags[:, idx_map].T * 99).astype(int).tolist()


def write_compact_beats_json(payload, out_path):
    """Write RFC-8259 strict JSON with compact single-line rows for pulses/beats/spectrum."""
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
                    lines.append(f"    {json.dumps(item, separators=(',', ':'), allow_nan=False)}{ic}")
                lines.append(f"  ]{comma}")
        else:
            dumped = json.dumps(val, indent=2, allow_nan=False)
            indented = "\n".join("  " + ln if j > 0 else ln for j, ln in enumerate(dumped.splitlines()))
            lines.append(f'  "{key}": {indented}{comma}')
    lines.append("}")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def write_click_track(data, sr, pulses, strong_beats, out_mp3):
    """Overlay crisp clicks at exact frame-snapped tf timestamps for ear verification."""
    ffmpeg = _require_ffmpeg()
    stereo = data.astype(np.float32) / 32768.0
    if stereo.ndim == 1:
        stereo = np.stack([stereo, stereo], axis=1)
    elif stereo.shape[1] > 2:
        stereo = stereo[:, :2]
    mix = stereo * 0.65

    def add_click(buf, t_sec, freq, dur_ms, amp):
        idx = int(round(t_sec * sr))
        if idx < 0 or idx >= len(buf):
            return
        n = min(int(round(dur_ms * sr / 1000.0)), len(buf) - idx)
        if n <= 0:
            return
        tt = np.arange(n, dtype=np.float32) / sr
        sig = np.sin(2.0 * np.pi * freq * tt) * np.exp(-tt / (dur_ms / 4000.0)) * amp
        buf[idx : idx + n, 0] += sig
        buf[idx : idx + n, 1] += sig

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
            [ffmpeg, "-y", "-v", "error", "-i", tmp_wav, "-c:a", "libmp3lame", "-b:a", "160k", out_mp3],
            check=True,
        )
    finally:
        if os.path.exists(tmp_wav):
            os.remove(tmp_wav)


def main():
    parser = argparse.ArgumentParser(
        description="Pulse Director v1.2 — 2.67ms STFT beat, sub-bass/kick, 12-band FFT & silence analyzer"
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
    if args.fps <= 0:
        print(f"[error] --fps must be > 0 (got {args.fps})", file=sys.stderr)
        return 1
    if args.start is not None and args.start < 0:
        print(f"[error] --start must be >= 0 (got {args.start})", file=sys.stderr)
        return 1
    if args.duration is not None and args.duration <= 0:
        print(f"[error] --duration must be > 0 (got {args.duration})", file=sys.stderr)
        return 1
    if args.min_pulse_gap <= 0 or args.min_strong_gap <= 0:
        print("[error] --min-pulse-gap and --min-strong-gap must be > 0", file=sys.stderr)
        return 1

    tmp_wav = None
    try:
        sr, data, tmp_wav = load_audio_as_wav(
            args.audio, export_wav=args.export_wav, start=args.start, duration=args.duration
        )
        mono = (
            data.mean(axis=1).astype(np.float32) / 32768.0
            if data.ndim >= 2
            else data.astype(np.float32) / 32768.0
        )
        if len(mono) == 0:
            print("[error] Audio stream is empty (0 samples).", file=sys.stderr)
            return 1
        duration = len(mono) / float(sr)

        # ~2.67ms STFT resolution (128 samples at 48kHz), safe for short buffers
        hop = max(64, int(round(sr * (128.0 / 48000.0))))
        nperseg = min(1024, len(mono))
        step = min(hop, max(1, nperseg // 2))
        noverlap = max(0, nperseg - step)
        freqs, times, Zxx = stft(mono, fs=sr, nperseg=nperseg, noverlap=noverlap, window="hann")
        mag = np.abs(Zxx)

        # Gate frames near digital noise floor (~ -55 dBFS) so dither never inflates flux
        spec_rms = np.sqrt(np.sum(mag ** 2, axis=0))
        active_mask = spec_rms > 0.0018

        log_mag = np.log1p(10.0 * mag)
        diff_all = np.maximum(0.0, np.diff(log_mag, axis=1, prepend=log_mag[:, :1]))
        diff_all[:, ~active_mask] = 0.0

        low_mask = (freqs >= 35.0) & (freqs < 140.0)
        mid_mask = (freqs >= 140.0) & (freqs <= 1800.0)
        hi_mask = (freqs > 1800.0) & (freqs <= 8500.0)

        hi_active = (np.sqrt(np.sum(mag[hi_mask] ** 2, axis=0)) > 0.001) if np.any(hi_mask) else np.zeros_like(active_mask)
        low_active = (np.sqrt(np.sum(mag[low_mask] ** 2, axis=0)) > 0.001) if np.any(low_mask) else np.zeros_like(active_mask)

        flux_all = diff_all.sum(axis=0)
        flux_low = (diff_all[low_mask].sum(axis=0) * low_active) if np.any(low_mask) else np.zeros_like(flux_all)
        flux_mid = diff_all[mid_mask].sum(axis=0) if np.any(mid_mask) else np.zeros_like(flux_all)
        flux_hi = (diff_all[hi_mask].sum(axis=0) * hi_active) if np.any(hi_mask) else np.zeros_like(flux_all)

        odf_all = normalize_odf(flux_all, sr, step, 0.40, min_p99=0.10)
        odf_low = normalize_odf(flux_low, sr, step, 0.35, min_p99=0.05)
        odf_mid = normalize_odf(flux_mid, sr, step, 0.40, min_p99=0.05)
        odf_hi = normalize_odf(flux_hi, sr, step, 0.30, min_p99=0.05)

        # Classify percussive vs tonal using low-to-mid flux/energy contrast
        low_e = float(np.sum(mag[low_mask] ** 2)) if np.any(low_mask) else 0.0
        mid_e = float(np.sum(mag[mid_mask] ** 2)) if np.any(mid_mask) else 0.0
        low_to_mid = low_e / (mid_e + 1e-8) if (low_e > 0 and mid_e > 0) else 0.0
        low_flux_ratio = float(np.mean(flux_low)) / (float(np.mean(flux_mid)) + 1e-6)
        genre_used = args.genre
        if genre_used == "auto":
            genre_used = "percussive" if (low_to_mid > 0.35 and low_flux_ratio > 0.12) else "classical"

        if genre_used == "percussive":
            odf = 0.35 * odf_all + 0.35 * odf_low + 0.15 * odf_mid + 0.15 * odf_hi
        else:
            odf = 0.50 * odf_all + 0.08 * odf_low + 0.27 * odf_mid + 0.15 * odf_hi

        rms = np.sqrt(np.mean(mag ** 2, axis=0))
        rms_ref = max(float(np.percentile(rms, 98)), 1e-4)
        rms_norm = np.clip(rms / rms_ref, 0.0, 1.0)
        rms_norm[~active_mask] = 0.0

        fps = float(args.fps)

        def snap(t_val):
            frame = int(round(t_val * fps))
            return frame, round(frame / fps, 4)

        min_dist = max(1, int(round(args.min_pulse_gap * sr / step)))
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

        min_strong_dist = max(1, int(round(args.min_strong_gap * sr / step)))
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

        energy_map = detect_energy_map(times, rms_norm, odf, odf_hi, pulses, strong_beats, duration, sr, step)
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
    except Exception as e:
        print(f"[error] {e}", file=sys.stderr)
        return 1
    finally:
        if tmp_wav and os.path.exists(tmp_wav):
            os.remove(tmp_wav)


if __name__ == "__main__":
    sys.exit(main())
