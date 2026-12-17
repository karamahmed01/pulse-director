#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=1.24.0", "scipy>=1.10.0", "Pillow>=10.1.0"]
# ///
"""
Pulse Director — Environment Doctor (v1.2.0)
Verifies Python DSP libs, FFmpeg/FFprobe, Node.js >= 18, Playwright, and Chromium
across Linux, macOS (Intel & Apple Silicon), and Windows.
"""

import argparse
import glob
import importlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _common import version_sort_key  # noqa: E402


def _parse_ver_tuple(ver_str):
    nums = [int(x) for x in re.findall(r"\d+", str(ver_str or ""))]
    return tuple(nums[:3]) if nums else (0,)


def find_node():
    node = shutil.which("node")
    if node:
        return node, True
    home = os.path.expanduser("~")
    is_win = platform.system() == "Windows"
    candidates = [
        os.path.join(home, ".local", "node", "bin", "node"),
        os.path.join(home, ".volta", "bin", "node.exe" if is_win else "node"),
        os.path.join(home, ".fnm", "current", "bin", "node.exe" if is_win else "node"),
        "/usr/local/bin/node",
        "/opt/homebrew/bin/node",
        r"C:\Program Files\nodejs\node.exe",
        r"C:\Program Files (x86)\nodejs\node.exe",
    ]
    nvm_bins = sorted(
        glob.glob(os.path.join(home, ".nvm", "versions", "node", "*", "bin", "node")),
        key=version_sort_key,
    )
    if is_win:
        appdata = os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming"))
        nvm_bins.extend(sorted(glob.glob(os.path.join(appdata, "nvm", "*", "node.exe")), key=version_sort_key))
    if nvm_bins:
        candidates.insert(0, nvm_bins[-1])

    for c in candidates:
        if os.path.isfile(c) and (is_win or os.access(c, os.X_OK)):
            return c, False
    return None, False


def find_chromium(playwright_exe=None):
    for env_key in ("CHROMIUM_PATH", "CHROME_PATH", "PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH"):
        p = os.environ.get(env_key)
        if p and os.path.isfile(p):
            return p

    if playwright_exe and os.path.isfile(playwright_exe):
        return playwright_exe

    for bin_name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome"):
        found = shutil.which(bin_name)
        if found:
            return found

    home = os.path.expanduser("~")
    local_app = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
    cache_roots = [
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH"),
        os.path.join(home, ".cache", "ms-playwright"),
        os.path.join(home, "Library", "Caches", "ms-playwright"),
        os.path.join(local_app, "ms-playwright"),
    ]
    patterns = []
    for root in cache_roots:
        if not root or root == "0":
            continue
        for prefix in ("chromium-*", "chromium_headless_shell-*"):
            patterns.extend([
                os.path.join(root, prefix, "chrome-linux*", "chrome"),
                os.path.join(root, prefix, "chrome-linux*", "headless_shell"),
                os.path.join(root, prefix, "chrome-mac*", "Chromium.app", "Contents", "MacOS", "Chromium"),
                os.path.join(root, prefix, "chrome-mac*", "Google Chrome for Testing.app", "Contents", "MacOS", "Google Chrome for Testing"),
                os.path.join(root, prefix, "chrome-win*", "chrome.exe"),
            ])

    patterns.extend([
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.join(home, ".hermes", "tools", "chromium-*", "chrome-linux*", "chrome"),
    ])

    for pattern in patterns:
        matches = sorted(glob.glob(pattern), key=version_sort_key)
        if matches and os.path.isfile(matches[-1]):
            return matches[-1]
    return None


def check_cmd_version(cmd, args):
    try:
        out = subprocess.check_output([cmd] + args, stderr=subprocess.STDOUT, text=True, timeout=8)
        return out.strip().splitlines()[0]
    except Exception:
        return None


def check_playwright(node_bin, skill_root):
    if not node_bin:
        return False, "Node.js not found", None
    repo_root = os.path.abspath(os.path.join(skill_root, "..", ".."))
    probe = r"""
const fs = require('fs');
const path = require('path');
const { createRequire } = require('module');
const rawEnv = process.env.PULSE_PLAYWRIGHT_PATH;
const envPkg = rawEnv && fs.existsSync(rawEnv) && fs.statSync(rawEnv).isDirectory()
  ? path.join(rawEnv, 'package.json')
  : rawEnv;
const candidates = [
  envPkg,
  path.join(process.cwd(), 'package.json'),
  path.join(process.argv[1], 'package.json'),
  path.join(process.argv[2], 'package.json'),
].filter(Boolean);
for (const c of candidates) {
  if (!fs.existsSync(c)) continue;
  const req = createRequire(c);
  for (const name of ['playwright-core', 'playwright']) {
    try {
      const pw = req(name);
      if (pw && pw.chromium) {
        let exe = null;
        try { exe = pw.chromium.executablePath(); } catch {}
        console.log(JSON.stringify({ ok: true, info: name + ' via ' + c, executablePath: exe }));
        process.exit(0);
      }
    } catch {}
  }
}
for (const name of ['playwright-core', 'playwright']) {
  try {
    const pw = require(name);
    if (pw && pw.chromium) {
      let exe = null;
      try { exe = pw.chromium.executablePath(); } catch {}
      console.log(JSON.stringify({ ok: true, info: name + ' (global)', executablePath: exe }));
      process.exit(0);
    }
  } catch {}
}
process.exit(1);
"""
    try:
        proc = subprocess.run(
            [node_bin, "-e", probe, skill_root, repo_root],
            capture_output=True,
            text=True,
            env=os.environ.copy(),
            timeout=10,
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        return False, f"Playwright check failed: {e}", None

    if proc.returncode == 0 and proc.stdout.strip():
        try:
            data = json.loads(proc.stdout.strip().splitlines()[-1])
            return bool(data.get("ok")), data.get("info", "installed"), data.get("executablePath")
        except Exception:
            return True, proc.stdout.strip(), None
    return False, "Not installed (run: npm install)", None


def run_checks(skill_root=None):
    skill_root = skill_root or os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    ok_all = True
    warnings = []
    rows = []

    rows.append(("Python 3", "OK", sys.version.split()[0]))

    min_py_pkgs = (
        ("numpy", "numpy", (1, 24)),
        ("scipy", "scipy", (1, 10)),
        ("PIL", "Pillow", (10, 1)),
    )
    for pkg, pip_name, min_ver in min_py_pkgs:
        try:
            mod = importlib.import_module(pkg)
            ver = getattr(mod, "__version__", "0.0")
            if _parse_ver_tuple(ver) < min_ver:
                ok_all = False
                req_s = ".".join(map(str, min_ver))
                rows.append((f"Python: {pip_name}", "FAIL", f"{ver} (< {req_s} required -> pip install -U {pip_name})"))
            else:
                rows.append((f"Python: {pip_name}", "OK", ver))
        except ImportError:
            ok_all = False
            rows.append((f"Python: {pip_name}", "FAIL", f"Missing -> pip install {pip_name}"))

    for tool in ("ffmpeg", "ffprobe"):
        tool_path = shutil.which(tool)
        if tool_path:
            ver = check_cmd_version(tool_path, ["-version"]) or tool_path
            rows.append((tool, "OK", ver[:56]))
        else:
            ok_all = False
            rows.append((tool, "FAIL", f"Missing -> install {tool} via system package manager"))

    node_bin, node_in_path = find_node()
    if node_bin:
        ver = check_cmd_version(node_bin, ["-v"]) or "0"
        if _parse_ver_tuple(ver) < (18,):
            ok_all = False
            rows.append(("Node.js", "FAIL", f"{ver} (< v18 required) at {node_bin}"))
        elif node_in_path:
            rows.append(("Node.js", "OK", f"{ver} ({node_bin})"))
        else:
            rows.append(("Node.js", "WARN", f"{ver} at {node_bin} (NOT in PATH!)"))
            warnings.append(
                f"Node.js is outside PATH. Add {os.path.dirname(node_bin)} to PATH or invoke `{node_bin} scripts/render.mjs`."
            )
    else:
        ok_all = False
        rows.append(("Node.js", "FAIL", "Missing -> install Node.js >= 18"))

    pw_ok, pw_info, pw_exe = check_playwright(node_bin, skill_root)
    if not pw_ok:
        ok_all = False
    rows.append(("Playwright", "OK" if pw_ok else "FAIL", pw_info))

    chrome = find_chromium(playwright_exe=pw_exe)
    if chrome:
        rows.append(("Chromium/Chrome", "OK", chrome))
    else:
        ok_all = False
        rows.append(("Chromium/Chrome", "FAIL", "Missing -> npx playwright-core install chromium (or set CHROMIUM_PATH)"))

    return ok_all, rows, warnings


def main():
    parser = argparse.ArgumentParser(
        description="Pulse Director v1.2 — Verify Python DSP libs, FFmpeg/FFprobe, Node.js >= 18, Playwright & Chromium"
    )
    parser.add_argument("--json", action="store_true", help="Output structured JSON report for automation")
    args = parser.parse_args()

    ok_all, rows, warnings = run_checks()
    if args.json:
        payload = {
            "ready": ok_all,
            "platform": f"{platform.system()} {platform.machine()}",
            "checks": [{"name": n, "status": s, "detail": d} for n, s, d in rows],
            "warnings": warnings,
        }
        print(json.dumps(payload, indent=2))
        return 0 if ok_all else 1

    print(f"Pulse Director Doctor v1.2.0 — {platform.system()} {platform.machine()}")
    print("=" * 68)
    for label, status, detail in rows:
        tag = f"[{status:^4s}]"
        print(f"{tag} {label:<18} {detail}")
    print("=" * 68)
    for w in warnings:
        print(f"NOTE: {w}")
    if ok_all:
        print("Environment is READY for Pulse Director.")
        return 0
    print("Some dependencies are missing. Fix [FAIL] items above, then re-run doctor.py.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
