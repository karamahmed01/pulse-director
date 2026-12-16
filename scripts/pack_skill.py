#!/usr/bin/env python3
"""
Pulse Director — Clean Skill Archive Bundler
Packages SKILL.md, scripts/, references/, package.json, requirements.txt, README.md,
and LICENSE into a lightweight, upload-ready .zip archive (excluding .git, node_modules,
caches, tests, and transient renders) for GitHub Releases or skill marketplaces.
"""

import argparse
import json
import os
import sys
import zipfile

INCLUDED_ROOT_FILES = (
    "SKILL.md",
    "README.md",
    "LICENSE",
    "package.json",
    "requirements.txt",
)

INCLUDED_DIRS = (
    "scripts",
    "references",
)

EXCLUDED_NAMES = {"__pycache__", ".DS_Store", "Thumbs.db", "node_modules", ".git"}


def pack_skill(repo_root, out_zip, include_examples=False, flat_root=False):
    repo_root = os.path.abspath(repo_root)
    pkg_path = os.path.join(repo_root, "package.json")
    skill_name = "pulse-director"
    if os.path.exists(pkg_path):
        with open(pkg_path, "r", encoding="utf-8") as f:
            skill_name = json.load(f).get("name", skill_name)

    os.makedirs(os.path.dirname(os.path.abspath(out_zip)), exist_ok=True)
    dirs = list(INCLUDED_DIRS) + (["examples"] if include_examples else [])
    added = []

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fname in INCLUDED_ROOT_FILES:
            full = os.path.join(repo_root, fname)
            if os.path.isfile(full):
                arcname = fname if flat_root else os.path.join(skill_name, fname)
                zf.write(full, arcname)
                added.append(arcname)

        for dname in dirs:
            base = os.path.join(repo_root, dname)
            if not os.path.isdir(base):
                continue
            for root, subdirs, files in os.walk(base):
                subdirs[:] = sorted(d for d in subdirs if d not in EXCLUDED_NAMES)
                for fn in sorted(files):
                    if fn in EXCLUDED_NAMES or fn.endswith((".pyc", ".mp4", ".wav", ".mp3")):
                        continue
                    full = os.path.join(root, fn)
                    rel = os.path.relpath(full, repo_root)
                    arcname = rel if flat_root else os.path.join(skill_name, rel)
                    zf.write(full, arcname)
                    added.append(arcname)

    return added


def main():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    version = "1.1.0"
    pkg_path = os.path.join(repo_root, "package.json")
    if os.path.exists(pkg_path):
        with open(pkg_path, "r", encoding="utf-8") as f:
            version = json.load(f).get("version", version)

    parser = argparse.ArgumentParser(description="Package Pulse Director as a clean distributable .zip")
    parser.add_argument("--out", default=os.path.join(repo_root, "dist", f"pulse-director-v{version}.zip"))
    parser.add_argument("--include-examples", action="store_true", help="Include examples/ images & case study")
    parser.add_argument("--flat", action="store_true", help="Place SKILL.md directly at ZIP root (for marketplaces expecting flat zips)")
    args = parser.parse_args()

    files = pack_skill(repo_root, args.out, include_examples=args.include_examples, flat_root=args.flat)
    size_kb = os.path.getsize(args.out) / 1024.0
    print(f"Packed {len(files)} files -> {args.out} ({size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
