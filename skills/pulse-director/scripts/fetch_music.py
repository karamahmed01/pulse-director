#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
Pulse Director — Multi-Archive Music Proposer & Downloader (v1.2.0)

Searches TWO real audio archives or accepts direct creator-supplied HTTP(S) URLs:
  - wikimedia : Wikimedia Commons (live classical orchestras, acoustic, public domain)
  - openverse : Openverse Audio API (Jamendo, Freesound, Wikimedia recordings)

License policies (--license-mode):
  - any     (default): Allows all matching tracks & direct --url with truthful rights in CREDITS.md
  - open-nc          : Restricts to CC0 / Public Domain / CC-BY / CC-BY-NC (rejects ND & copyrighted)
  - open             : Strictly commercial-safe CC0 / Public Domain / CC-BY / CC-BY-SA only
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _common import (  # noqa: E402
    download_file,
    fetch_json,
    is_open_license,
    license_allowed,
    normalize_openverse_license,
    sanitize_md_cell,
    strip_html,
    validate_http_url,
)

AUDIO_EXTS = (".ogg", ".oga", ".flac", ".wav", ".mp3", ".opus", ".m4a")


def _pick_audio_ext(url, title="", mime=""):
    url_ext = os.path.splitext(urllib.parse.urlparse(str(url or "")).path)[1].lower()
    if url_ext in AUDIO_EXTS:
        return url_ext
    title_ext = os.path.splitext(str(title or ""))[1].lower()
    if title_ext in AUDIO_EXTS:
        return title_ext
    m = str(mime or "").lower()
    if "mpeg" in m or "mp3" in m:
        return ".mp3"
    if "flac" in m:
        return ".flac"
    if "wav" in m:
        return ".wav"
    if "opus" in m:
        return ".opus"
    if "mp4" in m or "m4a" in m or "aac" in m:
        return ".m4a"
    return ".ogg"


def _safe_audio_filename(title, url, mime="", prefix=""):
    ext = _pick_audio_ext(url, title, mime)
    stem = os.path.splitext(str(title or ""))[0]
    clean_stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", stem).strip("._")[:72] or "track"
    return f"{prefix}{clean_stem}{ext}"


def search_wikimedia_audio(query, limit=12, min_dur=35.0, max_dur=600.0, allow_nc=False, license_mode="any"):
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"{query} filetype:audio",
        "gsrlimit": str(min(12, max(6, limit))),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiextmetadatafilter": "LicenseShortName|Artist|ImageDescription",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    data = {}
    for attempt in range(2):
        data = fetch_json(url)
        if "error" not in data:
            break
        info_msg = str((data.get("error") or {}).get("info", data.get("error")))
        if ("busy" in info_msg.lower() or "ratelimit" in info_msg.lower()) and attempt == 0:
            time.sleep(1.5)
            continue
        raise RuntimeError(f"Wikimedia API error: {info_msg}")

    pages = (data.get("query") or {}).get("pages") or {}
    results = []
    for page in pages.values():
        title = page.get("title", "")
        if not title.lower().endswith(AUDIO_EXTS):
            continue
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        file_url = info.get("url")
        if not file_url:
            continue

        dur = None
        raw_dur = info.get("duration")
        if raw_dur is not None:
            try:
                dur = float(raw_dur)
            except (TypeError, ValueError):
                dur = None
        if dur is not None and (dur < min_dur or dur > max_dur):
            continue

        extmeta = info.get("extmetadata") or {}
        lic = strip_html((extmeta.get("LicenseShortName") or {}).get("value", "")) or "Wikimedia Commons — Verify Rights"
        if not license_allowed(lic, license_mode=license_mode, allow_nc=allow_nc):
            continue

        artist = strip_html((extmeta.get("Artist") or {}).get("value", "")) or "Unknown performer"
        desc = strip_html((extmeta.get("ImageDescription") or {}).get("value", ""))
        clean_title = title.replace("File:", "")

        results.append({
            "title": clean_title,
            "artist": artist[:120],
            "description": desc[:180],
            "duration_sec": round(dur, 1) if dur is not None else None,
            "license": lic,
            "source": "Wikimedia Commons",
            "mime": info.get("mime", ""),
            "size_bytes": int(info.get("size") or 0),
            "url": file_url,
            "source_page": info.get("descriptionurl", "") or file_url,
        })
    return results


def search_openverse_audio(query, limit=15, min_dur=35.0, max_dur=600.0, allow_nc=False, license_mode="any"):
    params = {
        "q": query,
        "page_size": str(min(20, max(10, limit))),
    }
    if license_mode == "open-nc" or (license_mode == "open" and allow_nc):
        params["license_type"] = "modification"
    elif license_mode == "open":
        params["license_type"] = "commercial,modification"

    url = "https://api.openverse.org/v1/audio/?" + urllib.parse.urlencode(params)
    data = fetch_json(url)
    items = data.get("results") or []
    results = []
    for item in items:
        file_url = item.get("url")
        if not file_url:
            continue
        lic = normalize_openverse_license(item.get("license"), item.get("license_version")) or "Openverse — Verify Rights"
        if not license_allowed(lic, license_mode=license_mode, allow_nc=allow_nc):
            continue

        dur_ms = item.get("duration")
        dur = round(float(dur_ms) / 1000.0, 1) if isinstance(dur_ms, (int, float)) and dur_ms > 0 else None
        if dur is not None and (dur < min_dur or dur > max_dur):
            continue

        results.append({
            "title": (item.get("title") or "Untitled Audio").strip(),
            "artist": (item.get("creator") or "Openverse contributor")[:120],
            "description": "",
            "duration_sec": dur,
            "license": lic,
            "source": f"Openverse ({item.get('source', 'archive')})",
            "mime": item.get("filetype", ""),
            "size_bytes": int(item.get("filesize") or 0),
            "url": file_url,
            "source_page": item.get("foreign_landing_url") or file_url,
        })
    return results


MUSIC_SEARCHERS = {
    "wikimedia": search_wikimedia_audio,
    "openverse": search_openverse_audio,
}


def append_credit(credits_path, entry):
    os.makedirs(os.path.dirname(os.path.abspath(credits_path)), exist_ok=True)
    existing_text = ""
    if os.path.exists(credits_path):
        with open(credits_path, "r", encoding="utf-8") as f:
            existing_text = f.read()

    link = sanitize_md_cell(entry.get("source_page") or entry.get("url", ""))
    if link and link in existing_text:
        return

    with open(credits_path, "a", encoding="utf-8") as f:
        if not existing_text:
            f.write("# Film Media & Music Credits\n\n")
            f.write("External audio and visual assets logged below with verified source metadata and license status.\n\n")
            f.write("| Type | File / Title | Creator / Performer | Source | License | Link |\n")
            f.write("|---|---|---|---|---|---|\n")
        title = sanitize_md_cell(entry.get("title", "Untitled"))
        artist = sanitize_md_cell(entry.get("artist", "Unknown"))
        src = sanitize_md_cell(entry.get("source", "Archive"))
        lic = sanitize_md_cell(entry.get("license", "Verify Rights"))
        f.write(f"| Music | {title} | {artist} | {src} | {lic} | {link} |\n")


def _probe_duration(path):
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    try:
        val = float(proc.stdout.strip())
        return val if val > 0 else None
    except ValueError:
        return None


def convert_to_wav(in_path, out_wav, start=0.0, duration=None, fade_out=0.8):
    if start is not None and start < 0:
        raise ValueError(f"--start must be >= 0 (got {start})")
    if duration is not None and duration <= 0:
        raise ValueError(f"--duration must be > 0 (got {duration})")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg executable not found in PATH. Install FFmpeg to convert audio.")

    out_abs = os.path.abspath(out_wav)
    out_dir = os.path.dirname(out_abs)
    os.makedirs(out_dir, exist_ok=True)

    actual_dur = _probe_duration(in_path)
    effective_dur = duration
    if duration is not None and actual_dur is not None:
        effective_dur = min(duration, max(0.0, actual_dur - (start or 0.0)))

    target = out_wav
    tmp_out = None
    if out_abs == os.path.abspath(in_path):
        fd, tmp_out = tempfile.mkstemp(prefix=".tmp_wav_", suffix=".wav", dir=out_dir)
        os.close(fd)
        target = tmp_out

    try:
        cmd = [ffmpeg, "-y", "-v", "error", "-ss", str(start or 0.0), "-i", in_path]
        if duration is not None:
            cmd += ["-t", str(duration)]
            if fade_out > 0 and effective_dur is not None and effective_dur > fade_out + 0.5:
                fade_st = round(effective_dur - fade_out, 3)
                cmd += ["-af", f"afade=t=out:st={fade_st}:d={fade_out}"]
        cmd += ["-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", target]
        subprocess.run(cmd, check=True)
        if tmp_out:
            os.replace(tmp_out, out_wav)
            tmp_out = None
    finally:
        if tmp_out and os.path.exists(tmp_out):
            os.remove(tmp_out)


def _score_candidate(item):
    lic_low = str(item.get("license", "")).lower()
    lic_pts = 3 if ("cc0" in lic_low or "public domain" in lic_low or lic_low.startswith("pd")) else 1
    dur_pts = 2 if item.get("duration_sec") is not None else 0
    return (lic_pts, dur_pts, int(item.get("size_bytes") or 0))


def _resolve_license_mode(args):
    mode = args.license_mode
    if args.strict_open:
        mode = "open"
    if args.allow_nc and mode == "open":
        mode = "open-nc"
    return mode


def main():
    parser = argparse.ArgumentParser(
        description="Pulse Director v1.2 — Search, propose, and download music or direct audio URLs"
    )
    parser.add_argument("--query", default=None, help="Search query (e.g. 'Vivaldi winter allegro' or 'piano classical')")
    parser.add_argument("--url", default=None, help="Direct HTTP(S) audio URL to download directly (skips search)")
    parser.add_argument("--sources", default="wikimedia,openverse", help="Comma-separated sources: wikimedia,openverse")
    parser.add_argument("--from-manifest", default=None, help="Load saved candidates.json instead of re-querying API")
    parser.add_argument("--count", type=int, default=5, help="Number of candidates to show (default: 5)")
    parser.add_argument("--min-dur", type=float, default=35.0, help="Minimum track duration in seconds (default: 35)")
    parser.add_argument("--max-dur", type=float, default=600.0, help="Maximum track duration in seconds (default: 600)")
    parser.add_argument(
        "--license-mode",
        default="any",
        choices=["any", "open-nc", "open"],
        help="License filter: any (default, download any track & log rights), open-nc, or open",
    )
    parser.add_argument("--strict-open", action="store_true", help="Shortcut for --license-mode open")
    parser.add_argument("--allow-nc", action="store_true", help="When filtering open licenses, allow NonCommercial (CC-BY-NC)")
    parser.add_argument("--out-dir", default="work/music_candidates", help="Output directory for candidates/downloads")
    parser.add_argument("--download", default=None, help="1-based index to download (e.g. '1' or 'all')")
    parser.add_argument("--to-wav", default=None, help="Convert downloaded track directly to 48kHz stereo WAV path")
    parser.add_argument("--start", type=float, default=0.0, help="Optional trim start in seconds when using --to-wav")
    parser.add_argument("--duration", type=float, default=None, help="Optional trim duration in seconds when using --to-wav")
    parser.add_argument("--credits", default="work/CREDITS.md", help="Path to CREDITS.md (updated on download)")
    args = parser.parse_args()

    if args.start < 0:
        print(f"[error] --start must be >= 0 (got {args.start})", file=sys.stderr)
        return 1
    if args.duration is not None and args.duration <= 0:
        print(f"[error] --duration must be > 0 (got {args.duration})", file=sys.stderr)
        return 1

    if args.url:
        try:
            validate_http_url(args.url)
            parsed_u = urllib.parse.urlparse(args.url)
            base_title = os.path.basename(parsed_u.path) or "direct_audio"
            entry = {
                "title": base_title,
                "artist": parsed_u.netloc or "Creator-Provided Source",
                "description": "",
                "duration_sec": None,
                "license": "Creator-Provided URL — Verify Rights",
                "source": "Direct URL",
                "mime": "",
                "size_bytes": 0,
                "url": args.url,
                "source_page": args.url,
            }
            fname = _safe_audio_filename(base_title, args.url, prefix="00_")
            dest = os.path.join(args.out_dir, fname)
            print(f"Downloading direct audio URL -> {dest} ...")
            download_file(args.url, dest)
            append_credit(args.credits, entry)
            print(f"Logged credit -> {args.credits}")
            if args.to_wav:
                convert_to_wav(dest, args.to_wav, start=args.start, duration=args.duration)
                print(f"Converted to 48kHz stereo WAV -> {args.to_wav}")
            return 0
        except Exception as e:
            print(f"[error] Direct audio download failed: {e}", file=sys.stderr)
            return 1

    if not args.from_manifest and not args.query:
        print("[error] Provide --query, --from-manifest, or --url", file=sys.stderr)
        return 1

    license_mode = _resolve_license_mode(args)

    if args.from_manifest:
        if not os.path.exists(args.from_manifest):
            print(f"[error] Manifest not found: {args.from_manifest}", file=sys.stderr)
            return 1
        with open(args.from_manifest, "r", encoding="utf-8") as f:
            shown = json.load(f)
        print(f"Loaded {len(shown)} saved candidates from {args.from_manifest}")
    else:
        requested = [s.strip().lower() for s in args.sources.split(",") if s.strip()]
        unknown = [s for s in requested if s not in MUSIC_SEARCHERS]
        if unknown:
            print(f"[warn] Ignoring unknown source(s): {', '.join(unknown)}", file=sys.stderr)
        sources = [s for s in requested if s in MUSIC_SEARCHERS]
        if not sources:
            print(f"[error] No valid sources. Choose from: {', '.join(MUSIC_SEARCHERS.keys())}", file=sys.stderr)
            return 1

        print(f"Searching audio for: {args.query!r} (sources={sources}, license_mode={license_mode}) ...")
        per_source = []
        seen_urls = set()
        for src in sources:
            try:
                found = MUSIC_SEARCHERS[src](
                    args.query,
                    limit=max(12, args.count * 2),
                    min_dur=args.min_dur,
                    max_dur=args.max_dur,
                    allow_nc=args.allow_nc,
                    license_mode=license_mode,
                )
                unique = []
                for item in found:
                    if item["url"] not in seen_urls:
                        seen_urls.add(item["url"])
                        unique.append(item)
                unique.sort(key=_score_candidate, reverse=True)
                if unique:
                    per_source.append(unique)
            except Exception as e:
                print(f"  [warn] {src} search skipped: {e}", file=sys.stderr)

        # Round-robin interleave across archives so neither dominates
        candidates = []
        max_len = max((len(lst) for lst in per_source), default=0)
        for i in range(max_len):
            for lst in per_source:
                if i < len(lst):
                    candidates.append(lst[i])

        shown = candidates[: args.count]
        if not shown:
            print("No matching audio tracks found. Try broader keywords (composer, instrument, genre).", file=sys.stderr)
            return 1

        os.makedirs(args.out_dir, exist_ok=True)
        manifest_path = os.path.join(args.out_dir, "candidates.json")
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(shown, f, indent=2, ensure_ascii=False)

        print(f"\nFound {len(shown)} music candidates:")
        print("=" * 88)
        for i, c in enumerate(shown, 1):
            dur_str = f"{c['duration_sec']:.1f}s" if c["duration_sec"] is not None else "unknown dur"
            print(f"[{i}] {c['title']}")
            print(f"    Performer: {c['artist']} | Source: {c['source']} | Dur: {dur_str} | License: {c['license']}")
            print(f"    Page:      {c['source_page']}")
        print("=" * 88)
        print(f"Saved candidate list: {manifest_path}")
        print(f"Tip: download deterministically via --from-manifest {manifest_path} --download <N> --to-wav work/soundtrack.wav")

    if args.download is not None:
        if not shown:
            print("[error] Candidate list is empty.", file=sys.stderr)
            return 1
        dl_arg = str(args.download).strip()
        if dl_arg.lower() == "all":
            targets = list(range(1, len(shown) + 1))
            if args.to_wav and len(targets) > 1:
                print("[error] --to-wav requires a single candidate index, not 'all'.", file=sys.stderr)
                return 1
        else:
            try:
                idx_val = int(dl_arg)
            except ValueError:
                print(f"[error] --download must be an integer index or 'all' (got {dl_arg!r}).", file=sys.stderr)
                return 1
            if idx_val < 1 or idx_val > len(shown):
                print(f"[error] Invalid candidate index: {idx_val} (valid range: 1..{len(shown)}).", file=sys.stderr)
                return 1
            targets = [idx_val]

        for idx in targets:
            item = shown[idx - 1]
            fname = _safe_audio_filename(item.get("title", "track"), item["url"], item.get("mime", ""), prefix=f"{idx:02d}_")
            dest = os.path.join(args.out_dir, fname)
            print(f"\nDownloading [{idx}] -> {dest} ...")
            try:
                download_file(item["url"], dest)
                append_credit(args.credits, item)
                print(f"Logged credit -> {args.credits}")
                if args.to_wav and len(targets) == 1:
                    convert_to_wav(dest, args.to_wav, start=args.start, duration=args.duration)
                    print(f"Converted to 48kHz stereo WAV -> {args.to_wav}")
            except Exception as e:
                print(f"[error] Download/conversion failed for [{idx}]: {e}", file=sys.stderr)
                return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
