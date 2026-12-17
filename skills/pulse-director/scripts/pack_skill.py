#!/usr/bin/env python3
"""
Pulse Director — Clean Skill Archive Bundler (v1.2.0)
Packages SKILL.md, scripts/, references/, package.json, requirements.txt, and LICENSE
into a deterministic, upload-ready .zip archive (excluding .git, node_modules, caches,
tests, secrets, and transient media) for GitHub Releases or skill marketplaces.
"""

import argparse
import json
import os
import posixpath
import stat
import sys
import zipfile

INCLUDED_ROOT_FILES = (
    "SKILL.md",
    "LICENSE",
    "package.json",
    "requirements.txt",
)

INCLUDED_DIRS = (
    "scripts",
    "references",
)

EXCLUDED_NAMES = {"__pycache__", ".DS_Store", "Thumbs.db", "node_modules", ".git", ".pytest_cache"}
EXCLUDED_EXTS = (".pyc", ".pyo", ".mp4", ".mov", ".webm", ".wav", ".mp3", ".zip", ".env", ".log")
DETERMINISTIC_DT = (2026, 1, 1, 0, 0, 0)


def _resolve_roots(base_dir):
    base_dir = os.path.abspath(base_dir)
    if os.path.isfile(os.path.join(base_dir, "SKILL.md")):
        skill_root = base_dir
        parent = os.path.dirname(skill_root)
        repo_root = os.path.dirname(parent) if os.path.basename(parent) == "skills" else skill_root
        return skill_root, repo_root
    nested = os.path.join(base_dir, "skills", "pulse-director")
    if os.path.isfile(os.path.join(nested, "SKILL.md")):
        return nested, base_dir
    return base_dir, base_dir


def _write_deterministic(zf, full_path, arcname):
    arc_posix = arcname.replace(os.sep, "/")
    st = os.stat(full_path)
    is_exec = bool(st.st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH))
    mode = 0o100755 if is_exec else 0o100644
    zi = zipfile.ZipInfo(filename=arc_posix, date_time=DETERMINISTIC_DT)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = (mode & 0xFFFF) << 16
    with open(full_path, "rb") as f:
        zf.writestr(zi, f.read(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return arc_posix


def pack_skill(base_dir, out_zip, include_examples=False, flat_root=False):
    skill_root, repo_root = _resolve_roots(base_dir)
    out_zip_abs = os.path.abspath(out_zip)

    pkg_path = os.path.join(skill_root, "package.json")
    if not os.path.isfile(pkg_path):
        pkg_path = os.path.join(repo_root, "package.json")
    skill_name = "pulse-director"
    if os.path.isfile(pkg_path):
        with open(pkg_path, "r", encoding="utf-8") as f:
            skill_name = json.load(f).get("name", skill_name)

    os.makedirs(os.path.dirname(out_zip_abs), exist_ok=True)
    added = []

    def _prefix(rel_posix):
        return rel_posix if flat_root else posixpath.join(skill_name, rel_posix)

    with zipfile.ZipFile(out_zip_abs, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fname in INCLUDED_ROOT_FILES:
            full = os.path.join(skill_root, fname)
            if not os.path.isfile(full) and fname == "LICENSE":
                full = os.path.join(repo_root, fname)
            if os.path.isfile(full) and os.path.abspath(full) != out_zip_abs:
                added.append(_write_deterministic(zf, full, _prefix(fname)))

        walk_roots = [(skill_root, d) for d in INCLUDED_DIRS]
        if include_examples:
            ex_base = repo_root if os.path.isdir(os.path.join(repo_root, "examples")) else skill_root
            walk_roots.append((ex_base, "examples"))

        for root_anchor, dname in walk_roots:
            base = os.path.join(root_anchor, dname)
            if not os.path.isdir(base):
                continue
            for root, subdirs, files in os.walk(base):
                subdirs[:] = sorted(d for d in subdirs if d not in EXCLUDED_NAMES)
                for fn in sorted(files):
                    low = fn.lower()
                    if fn in EXCLUDED_NAMES or low.startswith(".env") or low.endswith(EXCLUDED_EXTS):
                        continue
                    full = os.path.join(root, fn)
                    if os.path.abspath(full) == out_zip_abs:
                        continue
                    rel = os.path.relpath(full, root_anchor).replace(os.sep, "/")
                    added.append(_write_deterministic(zf, full, _prefix(rel)))

    return added


def main():
    skill_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    _, repo_root = _resolve_roots(skill_root)
    version = "1.2.0"
    pkg_path = os.path.join(skill_root, "package.json")
    if os.path.isfile(pkg_path):
        with open(pkg_path, "r", encoding="utf-8") as f:
            version = json.load(f).get("version", version)

    parser = argparse.ArgumentParser(description="Package Pulse Director as a clean distributable .zip")
    parser.add_argument("--out", default=os.path.join(repo_root, "dist", f"pulse-director-v{version}.zip"))
    parser.add_argument("--include-examples", action="store_true", help="Include examples/ images & case study")
    parser.add_argument("--flat", action="store_true", help="Place SKILL.md directly at ZIP root (for marketplaces expecting flat zips)")
    args = parser.parse_args()

    files = pack_skill(skill_root, args.out, include_examples=args.include_examples, flat_root=args.flat)
    size_kb = os.path.getsize(args.out) / 1024.0
    print(f"Packed {len(files)} files -> {args.out} ({size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
