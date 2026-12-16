#!/usr/bin/env python3
"""
Pulse Director — Environment Doctor (v1.1.0)
Verifies that Python DSP libs, FFmpeg/FFprobe, Node.js, Playwright, and Chromium
are installed and ready across Linux, macOS (Intel & Apple Silicon), and Windows.
"""

import glob
import importlib
import os
import platform
import shutil
import subprocess
import sys


def find_node():
    node = shutil.which("node")
    if node:
        return node, True
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(home, ".local", "node", "bin", "node"),
        os.path.join(home, ".volta", "bin", "node"),
        os.path.join(home, ".fnm", "current", "bin", "node"),
        "/usr/local/bin/node",
        "/opt/homebrew/bin/node",
        r"C:\Program Files\nodejs\node.exe",
    ]
    nvm_bins = sorted(glob.glob(os.path.join(home, ".nvm", "versions", "node", "*", "bin", "node")))
    if nvm_bins:
        candidates.insert(0, nvm_bins[-1])
    for c in candidates:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c, False
    return None, False


def find_chromium():
    for env_key in ("CHROMIUM_PATH", "CHROME_PATH", "PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH"):
        p = os.environ.get(env_key)
        if p and os.path.isfile(p):
            return p

    for bin_name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome"):
        found = shutil.which(bin_name)
        if found:
            return found

    home = os.path.expanduser("~")
    local_app = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
    globs_to_check = [
        os.path.join(home, ".cache", "ms-playwright", "chromium-*", "chrome-linux*", "chrome"),
        os.path.join(home, ".cache", "ms-playwright", "chromium-*", "chrome-mac*", "Chromium.app", "Contents", "MacOS", "Chromium"),
        os.path.join(home, "Library", "Caches", "ms-playwright", "chromium-*", "chrome-mac*", "Chromium.app", "Contents", "MacOS", "Chromium"),
        os.path.join(local_app, "ms-playwright", "chromium-*", "chrome-win*", "chrome.exe"),
        os.path.join(home, ".hermes", "tools", "chromium-*", "chrome-linux*", "chrome"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for pattern in globs_to_check:
        matches = sorted(glob.glob(pattern))
        if matches and os.path.isfile(matches[-1]):
            return matches[-1]
    return None


def check_cmd_version(cmd, args):
    try:
        out = subprocess.check_output([cmd] + args, stderr=subprocess.STDOUT, text=True, timeout=8)
        return out.strip().splitlines()[0]
    except Exception:
        return None


def check_playwright(node_bin, repo_root):
    if not node_bin:
        return False, "Node.js not found"
    env = os.environ.copy()
    probe = r"""
const path = require('path');
const { createRequire } = require('module');
const candidates = [
  process.env.PULSE_PLAYWRIGHT_PATH,
  path.join(process.cwd(), 'package.json'),
  path.join(process.argv[1], 'package.json'),
].filter(Boolean);
for (const c of candidates) {
  try {
    const req = createRequire(c);
    const pw = req('playwright-core');
    if (pw && pw.chromium) { console.log('playwright-core via ' + c); process.exit(0); }
  } catch {}
  try {
    const req = createRequire(c);
    const pw = req('playwright');
    if (pw && pw.chromium) { console.log('playwright via ' + c); process.exit(0); }
  } catch {}
}
try {
  const pw = require('playwright-core');
  if (pw && pw.chromium) { console.log('playwright-core (global)'); process.exit(0); }
} catch {}
process.exit(1);
"""
    proc = subprocess.run([node_bin, "-e", probe, repo_root], capture_output=True, text=True, env=env)
    if proc.returncode == 0:
        return True, proc.stdout.strip()
    return False, "Not installed (run: npm install)"


def main():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    print(f"Pulse Director Doctor v1.1.0 — {platform.system()} {platform.machine()}")
    print("=" * 68)

    ok_all = True
    warnings = []
    rows = []

    rows.append(("Python 3", "OK", sys.version.split()[0]))

    for pkg, pip_name in (("numpy", "numpy"), ("scipy", "scipy"), ("PIL", "Pillow")):
        try:
            mod = importlib.import_module(pkg)
            ver = getattr(mod, "__version__", "installed")
            rows.append((f"Python: {pip_name}", "OK", ver))
        except ImportError:
            ok_all = False
            rows.append((f"Python: {pip_name}", "FAIL", f"Missing -> pip install {pip_name}"))

    for tool in ("ffmpeg", "ffprobe"):
        path = shutil.which(tool)
        if path:
            ver = check_cmd_version(path, ["-version"]) or path
            rows.append((tool, "OK", ver[:56]))
        else:
            ok_all = False
            rows.append((tool, "FAIL", f"Missing -> install {tool} via system package manager"))

    node_bin, node_in_path = find_node()
    if node_bin:
        ver = check_cmd_version(node_bin, ["-v"]) or node_bin
        if node_in_path:
            rows.append(("Node.js", "OK", f"{ver} ({node_bin})"))
        else:
            rows.append(("Node.js", "WARN", f"{ver} at {node_bin} (NOT in PATH!)"))
            warnings.append(
                f"Node.js is outside PATH. Add {os.path.dirname(node_bin)} to PATH or invoke `{node_bin} scripts/render.mjs`."
            )
    else:
        ok_all = False
        rows.append(("Node.js", "FAIL", "Missing -> install Node.js >= 18"))

    pw_ok, pw_info = check_playwright(node_bin, repo_root)
    if not pw_ok:
        ok_all = False
    rows.append(("Playwright", "OK" if pw_ok else "FAIL", pw_info))

    chrome = find_chromium()
    if chrome:
        rows.append(("Chromium/Chrome", "OK", chrome))
    else:
        ok_all = False
        rows.append(("Chromium/Chrome", "FAIL", "Missing -> npx playwright-core install chromium (or set CHROMIUM_PATH)"))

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
