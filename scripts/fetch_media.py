#!/usr/bin/env python3
"""
Pulse Director — Zero-AI Multi-Source Real Media Fetcher & Grader

Fetches authentic, non-AI, open-license imagery from 5 real public archives:
  - cma       : Cleveland Museum of Art Open Access API (CC0)
  - aic       : Art Institute of Chicago API (Public Domain / CC0)
  - wikimedia : Wikimedia Commons API (CC0 / PD / CC-BY)
  - nasa      : NASA Image and Video Library API (Public Domain)
  - openverse : Openverse Open-Licensed Media API (CC0 / PDM / CC-BY)

Features:
  - Style-agnostic: preserves original photography/color by default (--grade none),
    or applies optional unified batch grading (sepia, noir, warm-film, cyanotype, muted-editorial).
  - Generates a numbered visual contact sheet (media_contact_sheet.jpg) for fast review.
  - Automatically logs every downloaded asset's title, creator, source, license, and link
    into CREDITS.md and media_manifest.json.
"""

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

HEADERS = {"User-Agent": "PulseDirector/1.0 (https://github.com/karamahmed01/pulse-director; open-source-skill)"}
RASTER_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def strip_html(text):
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(cleaned)).strip()


def fetch_json(url, timeout=20):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def download_bytes(url, timeout=25):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def search_cma(query, limit=16):
    url = (
        "https://openaccess-api.clevelandart.org/api/artworks/"
        f"?q={urllib.parse.quote(query)}&cc0=1&has_image=1&limit={limit}"
    )
    items = (fetch_json(url).get("data") or [])
    out = []
    for item in items:
        img_url = ((item.get("images") or {}).get("web") or {}).get("url")
        if not img_url:
            continue
        creators = [c.get("description", "") for c in (item.get("creators") or []) if c.get("description")]
        out.append({
            "id": f"cma_{item.get('id')}",
            "title": item.get("title") or "Untitled",
            "creator": ", ".join(creators[:2]) or "Cleveland Museum of Art Archive",
            "source": "Cleveland Museum of Art",
            "license": "CC0 1.0",
            "image_url": img_url,
            "source_page": item.get("url") or img_url,
        })
    return out


def search_aic(query, limit=16):
    params = {
        "q": query,
        "limit": str(limit),
        "fields": "id,title,artist_display,image_id,is_public_domain",
        "query[term][is_public_domain]": "true",
    }
    url = "https://api.artic.edu/api/v1/artworks/search?" + urllib.parse.urlencode(params)
    data = fetch_json(url)
    iiif = ((data.get("config") or {}).get("iiif_url")) or "https://www.artic.edu/iiif/2"
    out = []
    for item in data.get("data") or []:
        img_id = item.get("image_id")
        if not img_id or not item.get("is_public_domain"):
            continue
        out.append({
            "id": f"aic_{item.get('id')}",
            "title": item.get("title") or "Untitled",
            "creator": (item.get("artist_display") or "Art Institute of Chicago").splitlines()[0],
            "source": "Art Institute of Chicago",
            "license": "CC0 / Public Domain",
            "image_url": f"{iiif}/{img_id}/full/1200,/0/default.jpg",
            "source_page": f"https://www.artic.edu/artworks/{item.get('id')}",
        })
    return out


def search_wikimedia(query, limit=20):
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"{query} filetype:bitmap",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "1280",
    }
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    pages = ((fetch_json(url).get("query") or {}).get("pages") or {})
    out = []
    for pid, page in pages.items():
        title = page.get("title", "")
        if not title.lower().endswith(RASTER_EXTS):
            continue
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        img_url = info.get("thumburl") or info.get("url")
        if not img_url:
            continue
        ext = info.get("extmetadata") or {}
        lic = strip_html((ext.get("LicenseShortName") or {}).get("value", ""))
        lic_low = lic.lower()
        if lic and not any(k in lic_low for k in ("cc0", "public domain", "pd", "cc-by", "cc by")):
            continue
        artist = strip_html((ext.get("Artist") or {}).get("value", "")) or "Wikimedia Commons contributor"
        out.append({
            "id": f"wm_{pid}",
            "title": title.replace("File:", ""),
            "creator": artist[:100],
            "source": "Wikimedia Commons",
            "license": lic or "Open License (check page)",
            "image_url": img_url,
            "source_page": info.get("descriptionurl") or img_url,
        })
    return out


def search_nasa(query, limit=16):
    params = {"q": query, "media_type": "image", "page_size": str(limit)}
    url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode(params)
    items = ((fetch_json(url).get("collection") or {}).get("items") or [])
    out = []
    for item in items:
        meta_list = item.get("data") or []
        links = item.get("links") or []
        if not meta_list or not links:
            continue
        meta = meta_list[0]
        img_url = None
        for lk in links:
            if lk.get("rel") == "preview" and lk.get("href"):
                img_url = lk["href"]
                break
        if not img_url:
            continue
        nasa_id = meta.get("nasa_id") or "nasa"
        out.append({
            "id": f"nasa_{nasa_id}",
            "title": meta.get("title") or nasa_id,
            "creator": meta.get("center") or "NASA",
            "source": "NASA Image Library",
            "license": "Public Domain (NASA)",
            "image_url": img_url,
            "source_page": f"https://images.nasa.gov/details/{urllib.parse.quote(nasa_id)}",
        })
    return out


def search_openverse(query, limit=16):
    params = {"q": query, "page_size": str(min(20, limit)), "license_type": "commercial,modification"}
    url = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(params)
    results = fetch_json(url).get("results") or []
    out = []
    for item in results:
        img_url = item.get("url")
        if not img_url:
            continue
        out.append({
            "id": f"ov_{item.get('id')}",
            "title": item.get("title") or "Untitled",
            "creator": item.get("creator") or "Openverse contributor",
            "source": f"Openverse ({item.get('source', 'archive')})",
            "license": (item.get("license") or "open").upper(),
            "image_url": img_url,
            "source_page": item.get("foreign_landing_url") or img_url,
        })
    return out


SEARCHERS = {
    "cma": search_cma,
    "aic": search_aic,
    "wikimedia": search_wikimedia,
    "nasa": search_nasa,
    "openverse": search_openverse,
}


def process_and_grade(in_path, out_path, grade="none", max_dim=1080):
    img = Image.open(in_path).convert("RGB")
    w, h = img.size
    if w < 300 or h < 300:
        return False
    if max(w / h, h / w) > 2.6:
        return False

    scale = min(1.0, max_dim / float(max(w, h)))
    if scale < 1.0:
        img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)

    if grade == "sepia":
        gray = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)
        img = ImageOps.colorize(gray, black="#1B1610", mid="#8B7E67", white="#DDD3BC")
        img = ImageEnhance.Contrast(img).enhance(1.10)
    elif grade == "noir":
        gray = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=2)
        img = ImageEnhance.Contrast(gray.convert("RGB")).enhance(1.22)
    elif grade == "warm-film":
        img = ImageEnhance.Color(img).enhance(0.88)
        img = ImageEnhance.Contrast(img).enhance(1.08)
        r, g, b = img.split()
        r = r.point(lambda x: min(255, int(x * 1.05)))
        b = b.point(lambda x: int(x * 0.93))
        img = Image.merge("RGB", (r, g, b))
    elif grade == "cyanotype":
        gray = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)
        img = ImageOps.colorize(gray, black="#0A1B2E", mid="#2D638A", white="#E8EFF5")
    elif grade == "muted-editorial":
        img = ImageEnhance.Color(img).enhance(0.70)
        img = ImageEnhance.Contrast(img).enhance(1.12)

    img.save(out_path, "JPEG", quality=90, optimize=True)
    return True


def build_media_contact_sheet(records, out_dir, sheet_path):
    if not records:
        return None
    cols = 4
    rows = (len(records) + cols - 1) // cols
    cell_w, cell_h, gap, header_h = 340, 340, 16, 56
    w = cols * cell_w + (cols + 1) * gap
    h = header_h + rows * cell_h + (rows + 1) * gap

    sheet = Image.new("RGB", (w, h), (15, 17, 22))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Bold.ttf", 16)
        font_h = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Bold.ttf", 22)
    except Exception:
        font = ImageFont.load_default()
        font_h = font

    draw.rectangle([0, 0, w, header_h], fill=(22, 25, 34))
    draw.text((gap, 16), f"PULSE DIRECTOR — CURATED REAL MEDIA ({len(records)} assets | ZERO AI)", fill=(244, 241, 234), font=font_h)

    for idx, rec in enumerate(records):
        r, c = divmod(idx, cols)
        x = gap + c * (cell_w + gap)
        y = header_h + gap + r * (cell_h + gap)
        img_path = os.path.join(out_dir, rec["file"])
        if not os.path.exists(img_path):
            continue
        im = ImageOps.fit(Image.open(img_path).convert("RGB"), (cell_w, cell_h), method=Image.Resampling.LANCZOS)
        sheet.paste(im, (x, y))
        draw.rectangle([x, y + cell_h - 46, x + cell_w, y + cell_h], fill=(12, 14, 18))
        label = f"#{idx + 1:02d} {rec['file'][:28]}"
        sub = f"{rec['source'][:22]} | {rec['license'][:16]}"
        draw.text((x + 8, y + cell_h - 42), label, fill=(255, 255, 255), font=font)
        draw.text((x + 8, y + cell_h - 22), sub, fill=(180, 190, 205), font=font)

    os.makedirs(os.path.dirname(os.path.abspath(sheet_path)), exist_ok=True)
    sheet.save(sheet_path, "JPEG", quality=90, optimize=True)
    return sheet_path


def append_credits(credits_path, records):
    if not records:
        return
    os.makedirs(os.path.dirname(os.path.abspath(credits_path)), exist_ok=True)
    exists = os.path.exists(credits_path)
    with open(credits_path, "a", encoding="utf-8") as f:
        if not exists:
            f.write("# Film Media & Music Credits\n\n")
            f.write("All external audio and visual assets used in this project are authentic, non-AI open-license works.\n\n")
            f.write("| Type | File / Title | Creator / Archive | Source | License | Link |\n")
            f.write("|---|---|---|---|---|---|\n")
        for rec in records:
            title = f"`{rec['file']}` — {rec['title'][:55]}".replace("|", "/")
            creator = rec["creator"][:60].replace("|", "/")
            src = rec["source"].replace("|", "/")
            lic = rec["license"].replace("|", "/")
            link = rec["source_page"]
            f.write(f"| Image | {title} | {creator} | {src} | {lic} | {link} |\n")


def parse_queries(queries_arg, single_query, single_count):
    parsed = []
    if queries_arg:
        for chunk in queries_arg.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            if ":" in chunk:
                q, cnt = chunk.rsplit(":", 1)
                parsed.append((q.strip(), max(1, int(cnt.strip()))))
            else:
                parsed.append((chunk, single_count))
    elif single_query:
        parsed.append((single_query.strip(), single_count))
    return parsed


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:24] or "media"


def main():
    parser = argparse.ArgumentParser(
        description="Pulse Director — Zero-AI multi-source real media fetcher with contact sheet & CREDITS.md"
    )
    parser.add_argument("--query", default=None, help="Single search query")
    parser.add_argument("--count", type=int, default=6, help="Images per query (default: 6)")
    parser.add_argument("--queries", default=None, help="Comma-separated 'query:count' list (e.g. 'brutalist:4,earth orbit:4')")
    parser.add_argument("--sources", default="cma,wikimedia,nasa", help="Comma-separated sources: cma,aic,wikimedia,nasa,openverse")
    parser.add_argument(
        "--grade",
        default="none",
        choices=["none", "sepia", "noir", "warm-film", "cyanotype", "muted-editorial"],
        help="Optional unified batch color grade (default: none = keep original colors)",
    )
    parser.add_argument("--max-dim", type=int, default=1080, help="Max image dimension in px (default: 1080)")
    parser.add_argument("--out-dir", default="work/media", help="Output directory for processed images")
    parser.add_argument("--raw-dir", default=None, help="Optional directory to keep raw originals (default: <out-dir>/_raw)")
    parser.add_argument("--contact-sheet", default="work/media_contact_sheet.jpg", help="Output numbered contact sheet JPG")
    parser.add_argument("--credits", default="work/CREDITS.md", help="Output attribution Markdown file")
    args = parser.parse_args()

    query_list = parse_queries(args.queries, args.query, args.count)
    if not query_list:
        print("[error] Provide --query or --queries", file=sys.stderr)
        return 1

    sources = [s.strip().lower() for s in args.sources.split(",") if s.strip().lower() in SEARCHERS]
    if not sources:
        print(f"[error] No valid sources specified. Choose from: {', '.join(SEARCHERS.keys())}", file=sys.stderr)
        return 1

    raw_dir = args.raw_dir or os.path.join(args.out_dir, "_raw")
    os.makedirs(args.out_dir, exist_ok=True)
    os.makedirs(raw_dir, exist_ok=True)

    saved = []
    seen_ids = set()

    for query, target_count in query_list:
        slug = slugify(query)
        print(f"\n[query] '{query}' (target={target_count}, sources={sources})")
        pool = []
        for src in sources:
            try:
                found = SEARCHERS[src](query, limit=max(12, target_count * 2))
                pool.extend(found)
            except Exception as e:
                print(f"  [warn] {src} search failed for '{query}': {e}")

        got = 0
        for item in pool:
            if got >= target_count:
                break
            if item["id"] in seen_ids:
                continue
            seen_ids.add(item["id"])
            try:
                blob = download_bytes(item["image_url"])
                if len(blob) < 12000:
                    continue
                raw_path = os.path.join(raw_dir, f"{slug}_{got + 1:02d}_{item['id']}.img")
                with open(raw_path, "wb") as f:
                    f.write(blob)

                out_name = f"{len(saved) + 1:02d}_{slug}_{got + 1:02d}.jpg"
                out_path = os.path.join(args.out_dir, out_name)
                if process_and_grade(raw_path, out_path, grade=args.grade, max_dim=args.max_dim):
                    got += 1
                    rec = {
                        "file": out_name,
                        "query": query,
                        "title": item["title"],
                        "creator": item["creator"],
                        "source": item["source"],
                        "license": item["license"],
                        "source_page": item["source_page"],
                    }
                    saved.append(rec)
                    print(f"  [ok] {out_name} <- [{item['source']}] {item['title'][:52]}")
            except Exception:
                continue
            time.sleep(0.06)

    manifest_path = os.path.join(args.out_dir, "media_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(saved, f, indent=2, ensure_ascii=False)

    append_credits(args.credits, saved)
    sheet = build_media_contact_sheet(saved, args.out_dir, args.contact_sheet) if saved else None

    print("\n=== MEDIA CURATION SUMMARY ===")
    print(f"Saved images:   {len(saved)} real open-license assets -> {args.out_dir}")
    print(f"Manifest:       {manifest_path}")
    print(f"Credits:        {args.credits}")
    if sheet:
        print(f"Contact sheet:  {sheet}  <-- review & prune off-vibe images before authoring!")
    return 0 if saved else 1


if __name__ == "__main__":
    sys.exit(main())
