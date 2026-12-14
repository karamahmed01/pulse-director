#!/usr/bin/env python3
"""
Pulse Director — Real Open-License Music Proposer & Downloader
Searches Wikimedia Commons for authentic recorded CC0 / Public Domain / CC-BY
audio recordings (orchestral, acoustic, solo instrument, percussive, archival),
presents 3+ curated options so the creator or agent can pick, optionally downloads
and converts the chosen track to 48kHz stereo WAV, and logs attribution in CREDITS.md.
"""

import argparse
import html
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

HEADERS = {"User-Agent": "PulseDirector/1.0 (https://github.com/karamahmed01/pulse-director; open-source-skill)"}
AUDIO_EXTS = (".ogg", ".oga", ".flac", ".wav", ".mp3", ".opus")
ALLOWED_LICENSES = ("cc0", "public domain", "pd", "cc-by", "cc by")


def strip_html(text):
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(cleaned)).strip()


def fetch_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def search_wikimedia_audio(query, limit=25, min_dur=35.0, max_dur=600.0):
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"{query} filetype:audio",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata|metadata",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    data = fetch_json(url)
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

        # Parse duration from metadata if available
        dur = None
        for m in info.get("metadata") or []:
            if m.get("name") in ("length", "duration"):
                try:
                    dur = float(m.get("value"))
                    break
                except (TypeError, ValueError):
                    pass

        if dur is not None and (dur < min_dur or dur > max_dur):
            continue

        extmeta = info.get("extmetadata") or {}
        lic = strip_html((extmeta.get("LicenseShortName") or {}).get("value", ""))
        lic_low = lic.lower()
        if lic and not any(tok in lic_low for tok in ALLOWED_LICENSES):
            continue

        artist = strip_html((extmeta.get("Artist") or {}).get("value", "")) or "Unknown performer"
        desc = strip_html((extmeta.get("ImageDescription") or {}).get("value", ""))
        clean_title = title.replace("File:", "")

        results.append({
            "title": clean_title,
            "artist": artist[:120],
            "description": desc[:180],
            "duration_sec": round(dur, 1) if dur is not None else None,
            "license": lic or "Check Wikimedia page",
            "mime": info.get("mime", ""),
            "size_bytes": info.get("size", 0),
            "url": file_url,
            "source_page": info.get("descriptionurl", ""),
        })

    # Prefer recordings with known duration and CC0 / Public Domain licenses
    def score(item):
        lic_low = item["license"].lower()
        lic_pts = 3 if ("cc0" in lic_low or "public domain" in lic_low or lic_low.startswith("pd")) else 1
        dur_pts = 2 if item["duration_sec"] is not None else 0
        return (lic_pts, dur_pts, item["size_bytes"])

    results.sort(key=score, reverse=True)
    return results


def append_credit(credits_path, entry):
    os.makedirs(os.path.dirname(os.path.abspath(credits_path)), exist_ok=True)
    exists = os.path.exists(credits_path)
    with open(credits_path, "a", encoding="utf-8") as f:
        if not exists:
            f.write("# Film Media & Music Credits\n\n")
            f.write("All external audio and visual assets used in this project are authentic, non-AI open-license works.\n\n")
            f.write("| Type | Title | Creator / Performer | Source | License | Link |\n")
            f.write("|---|---|---|---|---|---|\n")
        title = entry["title"].replace("|", "/")
        artist = entry["artist"].replace("|", "/")
        lic = entry["license"].replace("|", "/")
        link = entry.get("source_page") or entry.get("url", "")
        f.write(f"| Music | {title} | {artist} | Wikimedia Commons | {lic} | {link} |\n")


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
        description="Pulse Director — Search, propose, and download real CC0/PD music from Wikimedia Commons"
    )
    parser.add_argument("--query", required=True, help="Search query (e.g. 'Vivaldi winter allegro' or 'piano etude')")
    parser.add_argument("--count", type=int, default=5, help="Number of candidates to show (default: 5)")
    parser.add_argument("--min-dur", type=float, default=35.0, help="Minimum track duration in seconds (default: 35)")
    parser.add_argument("--max-dur", type=float, default=600.0, help="Maximum track duration in seconds (default: 600)")
    parser.add_argument("--out-dir", default="work/music_candidates", help="Output directory for candidates/downloads")
    parser.add_argument("--download", default=None, help="1-based index to download (e.g. '1' or 'all')")
    parser.add_argument("--to-wav", default=None, help="Convert downloaded track directly to 48kHz stereo WAV path")
    parser.add_argument("--start", type=float, default=0.0, help="Optional trim start in seconds when using --to-wav")
    parser.add_argument("--duration", type=float, default=None, help="Optional trim duration in seconds when using --to-wav")
    parser.add_argument("--credits", default="work/CREDITS.md", help="Path to CREDITS.md (updated on download)")
    args = parser.parse_args()

    print(f"Searching Wikimedia Commons audio for: {args.query!r} ...")
    try:
        candidates = search_wikimedia_audio(
            args.query, limit=max(25, args.count * 4), min_dur=args.min_dur, max_dur=args.max_dur
        )
    except Exception as e:
        print(f"[error] Search failed: {e}", file=sys.stderr)
        return 1

    shown = candidates[: args.count]
    if not shown:
        print("No matching open-license audio tracks found. Try broader keywords (e.g., composer, instrument, genre).")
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
        print(f"    Performer: {c['artist']} | Duration: {dur_str} | License: {c['license']}")
        print(f"    Page:      {c['source_page']}")
    print("=" * 88)
    print(f"Saved candidate list: {manifest_path}")

    if args.download:
        targets = list(range(1, len(shown) + 1)) if args.download.lower() == "all" else [int(args.download)]
        for idx in targets:
            if idx < 1 or idx > len(shown):
                print(f"[warn] Invalid candidate index: {idx}", file=sys.stderr)
                continue
            item = shown[idx - 1]
            ext = os.path.splitext(item["title"])[1] or ".ogg"
            safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", item["title"])[:80]
            if not safe_name.endswith(ext):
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
