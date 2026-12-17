#!/usr/bin/env python3
"""
Shared utilities for Pulse Director scripts:
  - Strict, truthful open-license classification & flexible license-mode gating
  - Hardened HTTP/HTTPS-only JSON & media downloads with redirect validation,
    retry/backoff on 429/5xx, and streaming byte caps
  - Path traversal containment, filename/ID sanitization, Markdown cell escaping,
    and numeric version sorting
"""

import html
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

HEADERS = {
    "User-Agent": "PulseDirector/1.2 (https://github.com/karamahmed01/pulse-director; open-source-skill)"
}

_OPENVERSE_LICENSE_MAP = {
    "cc0": "CC0",
    "pdm": "PDM",
    "by": "CC-BY",
    "by-sa": "CC-BY-SA",
    "by-nc": "CC-BY-NC",
    "by-nd": "CC-BY-ND",
    "by-nc-sa": "CC-BY-NC-SA",
    "by-nc-nd": "CC-BY-NC-ND",
}


def strip_html(text):
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", str(text))
    return re.sub(r"\s+", " ", html.unescape(cleaned)).strip()


def sanitize_md_cell(val, max_len=None):
    """Flatten newlines/whitespace and escape pipes for single-line Markdown table cells."""
    text = re.sub(r"\s+", " ", str(val or "")).strip().replace("|", "/")
    if max_len is not None and len(text) > max_len:
        return text[:max_len]
    return text


def sanitize_id(raw_id, max_len=48):
    """Sanitize external archive IDs into safe filename tokens."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(raw_id or "")).strip("_")
    return cleaned[:max_len] or "item"


def ensure_within_dir(base_dir, target_path):
    """Verify target_path stays strictly inside base_dir after symlink resolution."""
    real_base = os.path.realpath(base_dir)
    real_target = os.path.realpath(target_path)
    if os.path.commonpath([real_base, real_target]) != real_base:
        raise ValueError(f"Path escapes target directory: {target_path}")
    return real_target


def version_sort_key(path_str):
    """Sort key extracting numeric components so v22.14.0 > v9.11.2 and chromium-1248 > chromium-999."""
    nums = [int(x) for x in re.findall(r"\d+", str(path_str))]
    return (tuple(nums), str(path_str))


def normalize_openverse_license(code, version=""):
    raw = str(code or "").strip().lower()
    ver = str(version or "").strip()
    mapped = _OPENVERSE_LICENSE_MAP.get(raw)
    if mapped:
        return f"{mapped} {ver}".strip()
    up = raw.upper()
    if up and not up.startswith(("CC", "PD")):
        return f"CC-{up} {ver}".strip()
    return f"{up} {ver}".strip()


def is_open_license(lic_str, allow_nc=False):
    """Strictly verify whether a license string permits commercial (or NC if allow_nc) derivative use."""
    if not lic_str or not str(lic_str).strip():
        return False
    low = re.sub(r"\s+", " ", str(lic_str).strip().lower())

    # Reject explicit restrictions, negations, and copyright claims
    if re.search(
        r"\b(?:not\s+in\s+the\s+public\s+domain|no\s+cc0|all\s+rights\s+reserved|fair\s+use|restricted|verify\s+rights)\b",
        low,
    ):
        return False
    if not re.search(r"\bno\s+known\s+copyright\s+restrictions\b", low) and re.search(
        r"\bcopyright(?:ed)?\b(?!\s+free\s+use)", low
    ):
        return False

    # Always reject NoDerivatives (ND)
    if re.search(r"(?:^|[^a-z0-9])nd(?:$|[^a-z0-9])", low) or re.search(r"no[\s\-]*deriv", low):
        return False

    # Reject NonCommercial (NC) unless explicitly opted in
    if not allow_nc and (
        re.search(r"(?:^|[^a-z0-9])nc(?:$|[^a-z0-9])", low) or re.search(r"non[\s\-]*commercial", low)
    ):
        return False

    # Explicit positive open-license tokens (never bare "by")
    if re.search(
        r"(?:^|[^a-z0-9])(?:cc0|pdm|public\s+domain|no\s+known(?:\s+copyright)?\s+restrictions|copyrighted\s+free\s+use)(?:$|[^a-z0-9])",
        low,
    ):
        return True
    if re.search(r"^pd(?:$|[\s\-_/])", low) or re.search(r"(?:^|[^a-z0-9])pd-[a-z0-9]+", low):
        return True
    if re.search(r"(?:^|[^a-z0-9])cc[\s\-]+by(?:[\s\-]+(?:nc|sa))*(?:$|[^a-z0-9])", low):
        return True
    if re.search(r"(?:^|[^a-z0-9])by-sa(?:$|[^a-z0-9])", low):
        return True
    if allow_nc and re.search(r"(?:^|[^a-z0-9])by-nc(?:-sa)?(?:$|[^a-z0-9])", low):
        return True
    return False


def license_allowed(lic_str, license_mode="any", allow_nc=False):
    """Apply user-selected license policy ('any' = unrestricted, 'open-nc', or strict 'open')."""
    if license_mode == "any":
        return True
    if license_mode == "open-nc" or allow_nc:
        return is_open_license(lic_str, allow_nc=True)
    return is_open_license(lic_str, allow_nc=False)


def validate_http_url(url):
    """Allow strictly http:// or https:// URLs (blocks file://, ftp://, data:, etc.)."""
    parsed = urllib.parse.urlparse(str(url or "").strip())
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Unsupported or invalid URL scheme (HTTP/HTTPS required): {url}")
    return url


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_http_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SafeRedirectHandler)


def _read_bounded(resp, max_bytes, url):
    chunks = []
    total = 0
    while True:
        chunk = resp.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValueError(f"Download exceeded {max_bytes // (1024 * 1024)} MB cap: {url}")
        chunks.append(chunk)
    return b"".join(chunks)


def _open_with_retries(url, timeout, retries=3):
    validate_http_url(url)
    last_err = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            return _OPENER.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 502, 503, 504) and attempt < retries - 1:
                retry_after = e.headers.get("Retry-After") if e.headers else None
                delay = 0.8 * (attempt + 1)
                if retry_after and retry_after.strip().isdigit():
                    delay = min(8.0, max(0.5, float(retry_after.strip())))
                time.sleep(delay)
                continue
            raise
        except urllib.error.URLError as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(0.8 * (attempt + 1))
                continue
            raise
    raise last_err


def fetch_json(url, timeout=18, max_bytes=20 * 1024 * 1024, retries=3):
    with _open_with_retries(url, timeout=timeout, retries=retries) as r:
        raw = _read_bounded(r, max_bytes=max_bytes, url=url)
    return json.loads(raw.decode("utf-8", errors="replace"))


def download_bytes(url, timeout=20, max_bytes=50 * 1024 * 1024, retries=3):
    with _open_with_retries(url, timeout=timeout, retries=retries) as r:
        return _read_bounded(r, max_bytes=max_bytes, url=url)


def download_file(url, dest_path, timeout=60, max_bytes=250 * 1024 * 1024, retries=3):
    dest_dir = os.path.dirname(os.path.abspath(dest_path))
    os.makedirs(dest_dir, exist_ok=True)
    tmp_path = None
    try:
        with _open_with_retries(url, timeout=timeout, retries=retries) as r:
            fd, tmp_path = tempfile.mkstemp(prefix=".tmp_dl_", dir=dest_dir)
            total = 0
            with os.fdopen(fd, "wb") as f:
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError(f"Download exceeded {max_bytes // (1024 * 1024)} MB cap: {url}")
                    f.write(chunk)
        os.replace(tmp_path, dest_path)
        tmp_path = None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
