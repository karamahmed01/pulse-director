#!/usr/bin/env python3
"""
Pulse Director — Multi-Archive Real Open-License Music Proposer & Downloader (v1.1.0)

Searches TWO real open-license audio archives (resilient fallback if either is busy):
  - wikimedia : Wikimedia Commons (live classical orchestras, acoustic, public domain)
  - openverse : Openverse Audio API (Jamendo, Freesound, Wikimedia CC0 / CC-BY recordings)

Strictly rejects empty licenses, NonCommercial (NC), and NoDerivatives (ND) unless --allow-nc is set.

Supports:
  - Proposing 3+ curated candidates saved to candidates.json
  - Deterministic download from a saved manifest (--from-manifest candidates.json --download 2)
  - Direct conversion to 48kHz stereo WAV (--to-wav) with clean fade-out
  - Deduplicated automatic attribution logging in CREDITS.md
"""

import argparse
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HEADERS = {"User-Agent": "PulseDirector/1.1 (https://github.com/karamahmed01/pulse-director; open-source-skill)"}
AUDIO_EXTS = (".ogg", ".oga", ".flac", ".wav", ".mp3", ".opus")


def strip_html(text):
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(cleaned)).strip()


def is_open_license(lic_str, allow_nc=False):
    """Strictly verify license string allows commercial derivative video use."""
    if not lic_str or not lic_str.strip():
        return False
    low = lic_str.strip().lower()
    if re.search(r"(^|[\s\-_/])nd($|[\s\-_/0-9])", low) or "noderiv" in low:
        return False
    if not allow_nc and (re.search(r"(^|[\s\-_/])nc($|[\s\-_/0-9])", low) or "noncommercial" in low):
        return False
    return any(
        tok in low
        for tok in ("cc0", "public domain", "pdm", "pd-", "pd ", "cc-by", "cc by", "by-sa", "by")
    ) or low == "pd"


def fetch_json(url, timeout=18):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def search_wikimedia_audio(query, limit=12, min_dur=35.0, max_dur=600.0, allow_nc=False):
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
        lic = strip_html((extmeta.get("LicenseShortName") or {}).get("value", ""))
        if not is_open_license(lic, allow_nc=allow_nc):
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
            "size_bytes": info.get("size", 0),
            "url": file_url,
            "source_page": info.get("descriptionurl", ""),
        })
    return results


def search_openverse_audio(query, limit=15, min_dur=35.0, max_dur=600.0, allow_nc=False):
    params = {
        "q": query,
        "page_size": str(min(20, max(10, limit))),
        "license_type": "modification" if allow_nc else "commercial,modification",
    }
    url = "https://api.openverse.org/v1/audio/?" + urllib.parse.urlencode(params)
    data = fetch_json(url)
    items = data.get("results") or []
    results = []
    for item in items:
        file_url = item.get("url")
        if not file_url:
            continue
        lic_code = (item.get("license") or "").upper()
        lic_ver = item.get("license_version") or ""
        lic = f"CC-{lic_code} {lic_ver}".strip() if lic_code and not lic_code.startswith(("CC", "PD")) else f"{lic_code} {lic_ver}".strip()
        if not is_open_license(lic, allow_nc=allow_nc):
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
            "size_bytes": item.get("filesize") or 0,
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

    link = entry.get("source_page") or entry.get("url", "")
    if link and link in existing_text:
        return

    with open(credits_path, "a", encoding="utf-8") as f:
        if not existing_text:
            f.write("# Film Media & Music Credits\n\n")
            f.write("All external audio and visual assets used in this project are authentic, non-AI open-license works.\n\n")
            f.write("| Type | File / Title | Creator / Performer | Source | License | Link |\n")
            f.write("|---|---|---|---|---|---|\n")
        title = entry["title"].replace("|", "/")
        artist = entry["artist"].replace("|", "/")
        src = entry.get("source", "Open Archive").replace("|", "/")
        lic = entry["license"].replace("|", "/")
        f.write(f"| Music | {title} | {artist} | {src} | {lic} | {link} |\n")


def download_file(url, dest_path):
    os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r, open(dest_path, "wb") as f:
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            f.write(chunk)


def convert_to_wav(in_path, out_wav, start=0.0, duration=None, fade_out=0.8):
    os.makedirs(os.path.dirname(os.path.abspath(out_wav)), exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", str(start), "-i", in_path]
    if duration is not None:
        cmd += ["-t", str(duration)]
        if fade_out > 0 and duration > fade_out + 0.5:
            fade_st = round(duration - fade_out, 3)
            cmd += ["-af", f"afade=t=out:st={fade_st}:d={fade_out}"]
    cmd += ["-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", out_wav]
    subprocess.run(cmd, check=True)


def main():
    parser = argparse.ArgumentParser(
        description="Pulse Director v1.1 — Search, propose, and download real open-license music"
    )
    parser.add_argument("--query", default=None, help="Search query (e.g. 'Vivaldi winter allegro' or 'piano classical')")
    parser.add_argument("--sources", default="wikimedia,openverse", help="Comma-separated sources: wikimedia,openverse")
    parser.add_argument("--from-manifest", default=None, help="Load saved candidates.json instead of re-querying API")
    parser.add_argument("--count", type=int, default=5, help="Number of candidates to show (default: 5)")
    parser.add_argument("--min-dur", type=float, default=35.0, help="Minimum track duration in seconds (default: 35)")
    parser.add_argument("--max-dur", type=float, default=600.0, help="Maximum track duration in seconds (default: 600)")
    parser.add_argument("--allow-nc", action="store_true", help="Allow NonCommercial (CC-BY-NC) tracks")
    parser.add_argument("--out-dir", default="work/music_candidates", help="Output directory for candidates/downloads")
    parser.add_argument("--download", default=None, help="1-based index to download (e.g. '1' or 'all')")
    parser.add_argument("--to-wav", default=None, help="Convert downloaded track directly to 48kHz stereo WAV path")
    parser.add_argument("--start", type=float, default=0.0, help="Optional trim start in seconds when using --to-wav")
    parser.add_argument("--duration", type=float, default=None, help="Optional trim duration in seconds when using --to-wav")
    parser.add_argument("--credits", default="work/CREDITS.md", help="Path to CREDITS.md (updated on download)")
    args = parser.parse_args()

    if not args.from_manifest and not args.query:
        print("[error] Provide --query or --from-manifest", file=sys.stderr)
        return 1

    if args.from_manifest:
        if not os.path.exists(args.from_manifest):
            print(f"[error] Manifest not found: {args.from_manifest}", file=sys.stderr)
            return 1
        with open(args.from_manifest, "r", encoding="utf-8") as f:
            shown = json.load(f)
        print(f"Loaded {len(shown)} saved candidates from {args.from_manifest}")
    else:
        sources = [s.strip().lower() for s in args.sources.split(",") if s.strip().lower() in MUSIC_SEARCHERS]
        if not sources:
            print(f"[error] No valid sources. Choose from: {', '.join(MUSIC_SEARCHERS.keys())}", file=sys.stderr)
            return 1

        print(f"Searching real open-license audio for: {args.query!r} (sources={sources}) ...")
        candidates = []
        seen_urls = set()
        for src in sources:
            try:
                found = MUSIC_SEARCHERS[src](
                    args.query,
                    limit=max(12, args.count * 2),
                    min_dur=args.min_dur,
                    max_dur=args.max_dur,
                    allow_nc=args.allow_nc,
                )
                for item in found:
                    if item["url"] not in seen_urls:
                        seen_urls.add(item["url"])
                        candidates.append(item)
            except Exception as e:
                print(f"  [warn] {src} search skipped: {e}", file=sys.stderr)

        def score(item):
            lic_low = item["license"].lower()
            lic_pts = 3 if ("cc0" in lic_low or "public domain" in lic_low or lic_low.startswith("pd")) else 1
            dur_pts = 2 if item["duration_sec"] is not None else 0
            return (lic_pts, dur_pts, item["size_bytes"])

        candidates.sort(key=score, reverse=True)
        shown = candidates[: args.count]
        if not shown:
            print("No matching open-license audio tracks found. Try broader keywords (composer, instrument, genre).")
            return 1

        os.makedirs(args.out_dir, exist_ok=True)
        manifest_path = os.path.join(args.out_dir, "candidates.json")
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(shown, f, indent=2, ensure_ascii=False)

        print(f"\nFound {len(shown)} real open-license music candidates:")
        print("=" * 88)
        for i, c in enumerate(shown, 1):
            dur_str = f"{c['duration_sec']:.1f}s" if c["duration_sec"] is not None else "unknown dur"
            print(f"[{i}] {c['title']}")
            print(f"    Performer: {c['artist']} | Source: {c['source']} | Dur: {dur_str} | License: {c['license']}")
            print(f"    Page:      {c['source_page']}")
        print("=" * 88)
        print(f"Saved candidate list: {manifest_path}")
        print(f"Tip: download deterministically via --from-manifest {manifest_path} --download <N> --to-wav work/soundtrack.wav")

    if args.download:
        targets = list(range(1, len(shown) + 1)) if args.download.lower() == "all" else [int(args.download)]
        for idx in targets:
            if idx < 1 or idx > len(shown):
                print(f"[warn] Invalid candidate index: {idx}", file=sys.stderr)
                continue
            item = shown[idx - 1]
            url_ext = os.path.splitext(urllib.parse.urlparse(item["url"]).path)[1]
            ext = url_ext if url_ext.lower() in AUDIO_EXTS else (os.path.splitext(item["title"])[1] or ".ogg")
            safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", item["title"])[:80]
            if not safe_name.lower().endswith(ext.lower()):
                safe_name += ext
            dest = os.path.join(args.out_dir, f"{idx:02d}_{safe_name}")
            print(f"\nDownloading [{idx}] -> {dest} ...")
            download_file(item["url"], dest)
            append_credit(args.credits, item)
            print(f"Logged credit -> {args.credits}")

            if args.to_wav and len(targets) == 1:
                convert_to_wav(dest, args.to_wav, start=args.start, duration=args.duration)
                print(f"Converted to 48kHz stereo WAV -> {args.to_wav}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
