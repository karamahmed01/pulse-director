#!/usr/bin/env node
/**
 * Pulse Director — Deterministic Parallel Chromium + FFmpeg Renderer (v1.2.0)
 *
 * Portable across Linux, macOS (Intel & Apple Silicon), and Windows.
 * Supports any aspect ratio (9:16, 16:9, 1:1, 4:5, or custom --width/--height).
 *
 * Modes:
 *   node scripts/render.mjs --beats   Capture key beat frames + numbered QA contact sheets
 *   node scripts/render.mjs --full    Render deterministic frame-exact MP4 + poster JPG
 *
 * Key flags:
 *   --html <path>             Input deterministic stage HTML (default: ./index.html)
 *   --root <dir>              Optional static server root (default: dirname of --html)
 *   --audio <path>            Audio file for --full (default: ./soundtrack.wav)
 *   --beats-json <path>       beats.json from analyze_beats.py (auto-injects window.__BEATS_DATA__
 *                             in BOTH --beats and --full modes + smart --beats sampling!)
 *   --out <path>              Output MP4 path (default: ./output.mp4)
 *   --poster <path>           Output poster JPG path (default: ./poster.jpg)
 *   --poster-time <sec>       Timestamp in seconds for poster capture (default: duration * 0.5)
 *   --beats-dir <path>        Output directory for --beats frames & QA sheets (default: ./qa_beats)
 *   --aspect <ratio>          Preset aspect: 9:16 | 16:9 | 1:1 | 4:5 (default: 9:16)
 *   --width <px>              Custom viewport width (overrides --aspect)
 *   --height <px>             Custom viewport height (overrides --aspect)
 *   --duration <sec>          Total duration (auto-inferred from --beats-json or --audio if omitted)
 *   --fps <n>                 Output frame rate (default: 30)
 *   --subframes <n>           Subframes per output frame (default: 1 = zero-lag beat lock)
 *   --workers <n>             Parallel Chromium page workers (default: 4)
 *   --profile <mode>          Encoding profile: social | master (default: social)
 *   --grade <preset>          Final FFmpeg pass: none | vintage-film | noir-35mm | warm-cinema
 *   --safe-zones              Overlay vertical Reels/TikTok UI safe-zone guides on QA sheets
 *   --no-audio                Render video-only MP4 (testing)
 */

import http from "node:http";
import fs from "node:fs";
import fsp from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const SKILL_ROOT = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(__dirname, "../../..");

const ASPECT_PRESETS = {
  "9:16": [1080, 1920],
  "16:9": [1920, 1080],
  "1:1": [1080, 1080],
  "4:5": [1080, 1350],
};

const VALID_GRADES = new Set(["none", "vintage-film", "noir-35mm", "warm-cinema"]);
const VALID_PROFILES = new Set(["social", "master"]);
const VALID_CAPTURE_FORMATS = new Set(["jpeg", "png"]);

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".htm": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".mjs": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".gif": "image/gif",
  ".woff2": "font/woff2",
  ".woff": "font/woff",
  ".ttf": "font/ttf",
  ".otf": "font/otf",
  ".wav": "audio/wav",
  ".mp3": "audio/mpeg",
  ".mp4": "video/mp4",
  ".webm": "video/webm",
};

function loadPlaywright() {
  const rawEnv = process.env.PULSE_PLAYWRIGHT_PATH;
  let envPkg = rawEnv;
  if (rawEnv && fs.existsSync(rawEnv) && fs.statSync(rawEnv).isDirectory()) {
    envPkg = path.join(rawEnv, "package.json");
  }
  const pkgCandidates = [
    envPkg,
    path.join(process.cwd(), "package.json"),
    path.join(SKILL_ROOT, "package.json"),
    path.join(REPO_ROOT, "package.json"),
  ].filter(Boolean);

  for (const pkg of pkgCandidates) {
    if (!fs.existsSync(pkg)) continue;
    const req = createRequire(pkg);
    for (const modName of ["playwright-core", "playwright"]) {
      try {
        const mod = req(modName);
        if (mod && mod.chromium) return mod;
      } catch {}
    }
  }

  const reqHere = createRequire(import.meta.url);
  for (const modName of ["playwright-core", "playwright"]) {
    try {
      const mod = reqHere(modName);
      if (mod && mod.chromium) return mod;
    } catch {}
  }

  throw new Error(
    "Could not load 'playwright-core' or 'playwright'. Run 'npm install' in the pulse-director directory, or set PULSE_PLAYWRIGHT_PATH."
  );
}

function findPythonCommand() {
  const candidates = process.platform === "win32"
    ? [["python", []], ["py", ["-3"]], ["python3", []]]
    : [["python3", []], ["python", []]];
  for (const [cmd, prefix] of candidates) {
    const res = spawnSync(cmd, [...prefix, "--version"], { encoding: "utf-8" });
    if (res.status === 0) return { cmd, prefix };
  }
  throw new Error("Python 3 executable not found (needed for QA contact-sheet generation).");
}

function findChromiumExecutable(playwrightMod) {
  for (const envKey of ["CHROMIUM_PATH", "CHROME_PATH", "PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH"]) {
    const p = process.env[envKey];
    if (p && fs.existsSync(p)) return p;
  }

  try {
    const bundled = playwrightMod.chromium.executablePath();
    if (bundled && fs.existsSync(bundled)) return bundled;
  } catch {}

  const binNames = ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome"];
  const whichCmd = process.platform === "win32" ? "where" : "which";
  for (const name of binNames) {
    const res = spawnSync(whichCmd, [name], { encoding: "utf-8" });
    if (res.status === 0 && res.stdout.trim()) {
      const first = res.stdout.trim().split(/\r?\n/)[0].trim();
      if (fs.existsSync(first)) return first;
    }
  }

  const home = os.homedir();
  const localApp = process.env.LOCALAPPDATA || path.join(home, "AppData", "Local");
  const staticPaths = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
  ];
  for (const p of staticPaths) {
    if (fs.existsSync(p)) return p;
  }

  const scanDirs = [
    process.env.PLAYWRIGHT_BROWSERS_PATH && process.env.PLAYWRIGHT_BROWSERS_PATH !== "0"
      ? process.env.PLAYWRIGHT_BROWSERS_PATH
      : null,
    path.join(home, ".cache", "ms-playwright"),
    path.join(home, "Library", "Caches", "ms-playwright"),
    path.join(localApp, "ms-playwright"),
    path.join(home, ".hermes", "tools"),
  ].filter(Boolean);
  const cmpVersionDesc = (a, b) => {
    const ka = (String(a).match(/\d+/g) || []).map(Number);
    const kb = (String(b).match(/\d+/g) || []).map(Number);
    for (let i = 0; i < Math.max(ka.length, kb.length); i++) {
      const diff = (kb[i] || 0) - (ka[i] || 0);
      if (diff !== 0) return diff;
    }
    return String(b).localeCompare(String(a));
  };
  for (const dir of scanDirs) {
    if (!fs.existsSync(dir)) continue;
    for (const entry of fs.readdirSync(dir).sort(cmpVersionDesc)) {
      if (!entry.startsWith("chromium")) continue;
      for (const rel of [
        path.join(entry, "chrome-linux64", "chrome"),
        path.join(entry, "chrome-linux", "chrome"),
        path.join(entry, "chrome-linux", "headless_shell"),
        path.join(entry, "chrome-mac-arm64", "Chromium.app", "Contents", "MacOS", "Chromium"),
        path.join(entry, "chrome-mac", "Chromium.app", "Contents", "MacOS", "Chromium"),
        path.join(entry, "chrome-mac-arm64", "Google Chrome for Testing.app", "Contents", "MacOS", "Google Chrome for Testing"),
        path.join(entry, "chrome-mac", "Google Chrome for Testing.app", "Contents", "MacOS", "Google Chrome for Testing"),
        path.join(entry, "chrome-win64", "chrome.exe"),
        path.join(entry, "chrome-win", "chrome.exe"),
      ]) {
        const full = path.join(dir, rel);
        if (fs.existsSync(full)) return full;
      }
    }
  }

  return null;
}

function probeMediaDuration(mediaPath) {
  if (!fs.existsSync(mediaPath)) return null;
  const proc = spawnSync(
    "ffprobe",
    ["-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", mediaPath],
    { encoding: "utf-8" }
  );
  if (proc.status !== 0) return null;
  const val = Number(proc.stdout.trim());
  return Number.isFinite(val) && val > 0 ? +val.toFixed(4) : null;
}

function parseArgs(argv) {
  const opts = {
    mode: null,
    html: path.resolve("index.html"),
    root: null,
    audio: path.resolve("soundtrack.wav"),
    beatsJson: null,
    out: path.resolve("output.mp4"),
    poster: path.resolve("poster.jpg"),
    beatsDir: path.resolve("qa_beats"),
    aspect: "9:16",
    width: null,
    height: null,
    duration: null,
    posterTime: null,
    fps: 30,
    subframes: 1,
    workers: 4,
    captureFormat: "jpeg",
    jpegQuality: 95,
    profile: "social",
    grade: "none",
    noAudio: false,
    safeZones: false,
    maxQaFrames: 36,
    interval: 0.5,
  };

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    const next = () => {
      if (i + 1 >= argv.length) throw new Error(`Missing value for flag ${arg}`);
      return argv[++i];
    };

    if (arg === "--help" || arg === "-h") {
      console.log(`Pulse Director Renderer v1.2.0
Usage:
  node scripts/render.mjs --beats --html work/index.html [--beats-json work/beats.json] [--aspect 9:16] [--safe-zones]
  node scripts/render.mjs --full  --html work/index.html --audio work/soundtrack.wav [--beats-json work/beats.json] --out work/film.mp4 --fps 30 --subframes 1
`);
      process.exit(0);
    } else if (arg === "--beats") opts.mode = "beats";
    else if (arg === "--full") opts.mode = "full";
    else if (arg === "--no-audio") opts.noAudio = true;
    else if (arg === "--safe-zones") opts.safeZones = true;
    else if (arg === "--html") opts.html = path.resolve(next());
    else if (arg === "--root") opts.root = path.resolve(next());
    else if (arg === "--audio") opts.audio = path.resolve(next());
    else if (arg === "--beats-json") opts.beatsJson = path.resolve(next());
    else if (arg === "--out") opts.out = path.resolve(next());
    else if (arg === "--poster") opts.poster = path.resolve(next());
    else if (arg === "--beats-dir") opts.beatsDir = path.resolve(next());
    else if (arg === "--aspect") opts.aspect = next();
    else if (arg === "--width") opts.width = Number(next());
    else if (arg === "--height") opts.height = Number(next());
    else if (arg === "--duration") opts.duration = Number(next());
    else if (arg === "--poster-time") opts.posterTime = Number(next());
    else if (arg === "--fps") opts.fps = Number(next());
    else if (arg === "--subframes") opts.subframes = Number(next());
    else if (arg === "--workers") opts.workers = Number(next());
    else if (arg === "--capture-format") opts.captureFormat = next().toLowerCase();
    else if (arg === "--jpeg-quality") opts.jpegQuality = Number(next());
    else if (arg === "--profile") opts.profile = next().toLowerCase();
    else if (arg === "--grade") opts.grade = next().toLowerCase();
    else if (arg === "--max-qa-frames") opts.maxQaFrames = Number(next());
    else if (arg === "--interval") opts.interval = Number(next());
    else if (arg.startsWith("--") && arg.includes("=")) {
      const eq = arg.indexOf("=");
      argv.splice(i + 1, 0, arg.slice(eq + 1));
      argv[i] = arg.slice(0, eq);
      i--;
    } else {
      throw new Error(`Unknown flag: ${arg}`);
    }
  }

  if (!opts.mode) {
    console.error("Usage: node scripts/render.mjs --beats | --full [options] (use --help for details)");
    process.exit(1);
  }
  if (!VALID_PROFILES.has(opts.profile)) {
    throw new Error(`Unsupported --profile '${opts.profile}'. Choose: social | master.`);
  }
  if (!VALID_GRADES.has(opts.grade)) {
    throw new Error(`Unsupported --grade '${opts.grade}'. Choose: none | vintage-film | noir-35mm | warm-cinema.`);
  }
  if (!VALID_CAPTURE_FORMATS.has(opts.captureFormat)) {
    throw new Error(`Unsupported --capture-format '${opts.captureFormat}'. Choose: jpeg | png.`);
  }
  if (!Number.isFinite(opts.fps) || opts.fps <= 0) throw new Error(`Invalid --fps: ${opts.fps}`);
  if (!Number.isFinite(opts.subframes) || opts.subframes < 1) throw new Error(`Invalid --subframes: ${opts.subframes}`);
  if (!Number.isFinite(opts.workers) || opts.workers < 1) throw new Error(`Invalid --workers: ${opts.workers}`);
  if (!Number.isFinite(opts.jpegQuality) || opts.jpegQuality < 1 || opts.jpegQuality > 100) {
    throw new Error(`Invalid --jpeg-quality: ${opts.jpegQuality} (expected 1..100)`);
  }
  if (!Number.isFinite(opts.maxQaFrames) || opts.maxQaFrames < 1) {
    throw new Error(`Invalid --max-qa-frames: ${opts.maxQaFrames}`);
  }
  if (!Number.isFinite(opts.interval) || opts.interval <= 0) {
    throw new Error(`Invalid --interval: ${opts.interval}`);
  }
  if (opts.posterTime !== null && !Number.isFinite(opts.posterTime)) {
    throw new Error(`Invalid --poster-time: ${opts.posterTime}`);
  }
  opts.subframes = Math.round(opts.subframes);
  opts.workers = Math.max(1, Math.round(opts.workers));
  opts.jpegQuality = Math.round(opts.jpegQuality);
  opts.maxQaFrames = Math.max(4, Math.round(opts.maxQaFrames));

  if (!opts.width || !opts.height) {
    const preset = ASPECT_PRESETS[opts.aspect];
    if (!preset) {
      throw new Error(`Unsupported --aspect '${opts.aspect}'. Use 9:16, 16:9, 1:1, 4:5, or pass --width & --height.`);
    }
    opts.width = opts.width || preset[0];
    opts.height = opts.height || preset[1];
  }
  if (
    !Number.isInteger(opts.width) ||
    !Number.isInteger(opts.height) ||
    opts.width < 16 ||
    opts.height < 16 ||
    opts.width % 2 !== 0 ||
    opts.height % 2 !== 0
  ) {
    throw new Error(`Invalid dimensions (must be even integers >= 16 for yuv420p): ${opts.width}x${opts.height}`);
  }

  if (opts.beatsJson) {
    if (!fs.existsSync(opts.beatsJson)) {
      throw new Error(`--beats-json file not found: ${opts.beatsJson}`);
    }
    const bd = JSON.parse(fs.readFileSync(opts.beatsJson, "utf-8"));
    opts._beatsData = bd;
    if (opts.duration === null && typeof bd.duration === "number" && bd.duration > 0) {
      opts.duration = bd.duration;
    }
  }

  if (opts.duration === null && opts.mode === "full" && !opts.noAudio && fs.existsSync(opts.audio)) {
    const audioDur = probeMediaDuration(opts.audio);
    if (audioDur) {
      opts.duration = audioDur;
      console.log(`[info] Auto-detected duration ${audioDur.toFixed(3)}s from ${path.basename(opts.audio)}`);
    }
  }
  if (opts.duration === null) opts.duration = 30.0;
  if (!Number.isFinite(opts.duration) || opts.duration <= 0) {
    throw new Error(`Invalid --duration: ${opts.duration}`);
  }
  if (opts.posterTime === null) opts.posterTime = +(opts.duration * 0.5).toFixed(2);
  opts.posterTime = Math.max(0, Math.min(opts.duration, opts.posterTime));

  return opts;
}

function resolveStaticRootAndUrlPath(opts) {
  const htmlAbs = path.resolve(opts.html);
  const rootDir = opts.root ? path.resolve(opts.root) : path.dirname(htmlAbs);
  const rel = path.relative(rootDir, htmlAbs);
  if (rel.startsWith("..") || path.isAbsolute(rel)) {
    throw new Error(`--html (${htmlAbs}) must be inside --root (${rootDir})`);
  }
  const urlPath = rel.split(path.sep).map(encodeURIComponent).join("/");
  return { rootDir, urlPath };
}

function startStaticServer(rootDir) {
  const realRoot = fs.realpathSync(path.resolve(rootDir));
  const norm = (p) => (process.platform === "win32" ? p.toLowerCase() : p);
  const realRootNorm = norm(realRoot);
  const rootPrefixNorm = realRootNorm.endsWith(path.sep) ? realRootNorm : realRootNorm + path.sep;
  const isInsideRoot = (candidate) => {
    const c = norm(candidate);
    return c === realRootNorm || c.startsWith(rootPrefixNorm);
  };

  return new Promise((resolve, reject) => {
    const server = http.createServer((req, res) => {
      try {
        const reqUrl = new URL(req.url || "/", "http://127.0.0.1");
        let relPath = decodeURIComponent(reqUrl.pathname).replace(/^\/+/, "");
        if (!relPath) relPath = "index.html";
        const absPath = path.resolve(realRoot, relPath);
        if (!isInsideRoot(absPath)) {
          res.writeHead(403);
          res.end("Forbidden");
          return;
        }
        fs.realpath(absPath, (rpErr, realPath) => {
          if (rpErr || !isInsideRoot(realPath)) {
            res.writeHead(rpErr ? (relPath === "favicon.ico" ? 204 : 404) : 403);
            res.end();
            return;
          }
          fs.stat(realPath, (err, stat) => {
            if (err || !stat.isFile()) {
              res.writeHead(relPath === "favicon.ico" ? 204 : 404);
              res.end();
              return;
            }
            const ext = path.extname(realPath).toLowerCase();
            res.writeHead(200, {
              "Content-Type": MIME_TYPES[ext] || "application/octet-stream",
              "Content-Length": stat.size,
              "Cache-Control": "no-store",
              "Access-Control-Allow-Origin": "*",
            });
            if (req.method === "HEAD") {
              res.end();
              return;
            }
            const stream = fs.createReadStream(realPath);
            stream.on("error", () => {
              if (!res.headersSent) res.writeHead(500);
              res.end();
            });
            stream.pipe(res);
          });
        });
      } catch (e) {
        res.writeHead(500);
        res.end(String(e));
      }
    });
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => resolve({ server, port: server.address().port }));
  });
}

async function launchBrowser(playwrightMod) {
  const executablePath = findChromiumExecutable(playwrightMod);
  if (!executablePath) {
    throw new Error(
      "Chromium/Chrome executable not found. Install via 'npx playwright-core install chromium' or set CHROMIUM_PATH."
    );
  }
  return playwrightMod.chromium.launch({
    executablePath,
    headless: true,
    args: [
      "--no-sandbox",
      "--disable-setuid-sandbox",
      "--disable-dev-shm-usage",
      "--font-render-hinting=none",
      "--disable-lcd-text",
      "--force-color-profile=srgb",
      "--disable-background-timer-throttling",
      "--disable-renderer-backgrounding",
      "--disable-backgrounding-occluded-windows",
      "--autoplay-policy=no-user-gesture-required",
      "--hide-scrollbars",
    ],
  });
}

async function createWorkerPage(context, pageUrl, workerIdx, errorCollector, beatsData = null) {
  const page = await context.newPage();
  await page.addInitScript((bd) => {
    window.__CAPTURE__ = true;
    if (bd && !window.__BEATS_DATA__) {
      window.__BEATS_DATA__ = bd;
    }
  }, beatsData);

  page.on("pageerror", (err) => errorCollector.push(`[worker ${workerIdx} pageerror] ${err.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") errorCollector.push(`[worker ${workerIdx} console.error] ${msg.text()}`);
  });

  await page.goto(pageUrl, { waitUntil: "networkidle", timeout: 30000 });
  const info = await page.evaluate(async () => {
    if (document.fonts) {
      await Promise.all(Array.from(document.fonts).map((f) => f.load().catch(() => {})));
      if (document.fonts.ready) await document.fonts.ready;
    }
    const imgs = Array.from(document.querySelectorAll("img"));
    await Promise.all(
      imgs.map((img) => {
        if (img.complete) return img.decode ? img.decode().catch(() => {}) : Promise.resolve();
        return new Promise((res) => {
          img.addEventListener("load", res, { once: true });
          img.addEventListener("error", res, { once: true });
        });
      })
    );
    const hooks = [
      ["seek", typeof window.seek === "function"],
      ["renderAt", typeof window.renderAt === "function"],
      ["__seek", typeof window.__seek === "function"],
      ["seekTo", typeof window.seekTo === "function"],
      ["setTime", typeof window.setTime === "function"],
      ["renderFrame", typeof window.renderFrame === "function"],
    ];
    const activeHook = hooks.find(([, ok]) => ok)?.[0] || "css-animations-fallback";
    return {
      activeHook,
      beatsInjected: Boolean(window.__BEATS_DATA__),
      width: window.innerWidth,
      height: window.innerHeight,
    };
  });

  const cdp = await context.newCDPSession(page);
  return { page, cdp, info };
}

async function seekPage(page, timeSec) {
  await page.evaluate(async (t) => {
    let called = false;
    let res;
    if (typeof window.seek === "function") { res = window.seek(t); called = true; }
    else if (typeof window.renderAt === "function") { res = window.renderAt(t); called = true; }
    else if (typeof window.__seek === "function") { res = window.__seek(t); called = true; }
    else if (typeof window.seekTo === "function") { res = window.seekTo(t); called = true; }
    else if (typeof window.setTime === "function") { res = window.setTime(t); called = true; }
    else if (typeof window.renderFrame === "function") { res = window.renderFrame(t); called = true; }
    if (res && typeof res.then === "function") await res;
    if (!called && typeof document.getAnimations === "function") {
      for (const anim of document.getAnimations()) {
        anim.pause();
        anim.currentTime = t * 1000;
      }
    }
    await new Promise((resolve) => requestAnimationFrame(() => resolve()));
  }, timeSec);
}

async function captureFrameBuffer(cdp, format = "png", quality = 95) {
  const params = format === "jpeg" ? { format: "jpeg", quality, fromSurface: true } : { format: "png", fromSurface: true };
  const { data } = await cdp.send("Page.captureScreenshot", params);
  return Buffer.from(data, "base64");
}

function buildContactSheets(beatsDir, timestamps, width, height, safeZones = false) {
  const py = findPythonCommand();
  const tsTmpPath = path.join(os.tmpdir(), `pulse_qa_ts_${process.pid}_${Date.now()}.json`);
  fs.writeFileSync(tsTmpPath, JSON.stringify(timestamps), "utf-8");
  const pyScript = `
import os, sys, json, math
from PIL import Image, ImageDraw, ImageFont

beats_dir = sys.argv[1]
safe_zones = sys.argv[2] == "1"
vw, vh = int(sys.argv[3]), int(sys.argv[4])
with open(sys.argv[5], "r", encoding="utf-8") as f:
    timestamps = json.load(f)

def load_font(size):
    for p in [
        "/usr/share/fonts/noto/NotoSansMono-Bold.ttf",
        "/usr/share/fonts/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        r"C:\\Windows\\Fonts\\arialbd.ttf",
    ]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()

font_badge = load_font(18)
font_title = load_font(24)

target_long = 540 if vh >= vw else 480
scale = target_long / max(vw, vh)
cell_w = max(180, int(round(vw * scale)))
cell_h = max(180, int(round(vh * scale)))
cols = 6 if vh > vw else 4
per_sheet = cols * 4
gap, header_h = 14, 52

sheets = []
n_sheets = max(1, math.ceil(len(timestamps) / per_sheet))
for s_idx in range(n_sheets):
    chunk = list(range(s_idx * per_sheet, min(len(timestamps), (s_idx + 1) * per_sheet)))
    rows = max(1, math.ceil(len(chunk) / cols))
    w = cols * cell_w + (cols + 1) * gap
    h = header_h + rows * cell_h + (rows + 1) * gap
    sheet = Image.new("RGB", (w, h), (11, 13, 18))
    draw = ImageDraw.Draw(sheet)
    draw.rectangle([0, 0, w, header_h], fill=(17, 20, 28))
    draw.line([(0, header_h - 1), (w, header_h - 1)], fill=(224, 86, 43), width=2)
    t_a, t_b = timestamps[chunk[0]], timestamps[chunk[-1]]
    title = f"PULSE DIRECTOR QA SHEET {s_idx + 1}/{n_sheets} ({t_a:.2f}s - {t_b:.2f}s | {vw}x{vh})"
    draw.text((gap, 14), title, fill=(244, 241, 234), font=font_title)

    for slot, idx in enumerate(chunk):
        r, c = divmod(slot, cols)
        x = gap + c * (cell_w + gap)
        y = header_h + gap + r * (cell_h + gap)
        png_path = os.path.join(beats_dir, f"frame_{idx:03d}.png")
        if not os.path.exists(png_path):
            continue
        with Image.open(png_path) as raw_im:
            im = raw_im.convert("RGB").resize((cell_w, cell_h), Image.Resampling.LANCZOS)
        sheet.paste(im, (x, y))
        if safe_zones and vh > vw:
            sy_top = y + int(0.13 * cell_h)
            sy_bot = y + int(0.80 * cell_h)
            sx_r = x + int(0.87 * cell_w)
            draw.line([(x, sy_top), (x + cell_w, sy_top)], fill=(0, 220, 255), width=1)
            draw.line([(x, sy_bot), (x + cell_w, sy_bot)], fill=(0, 220, 255), width=1)
            draw.rectangle([sx_r, y + cell_h // 2, x + cell_w - 1, sy_bot], outline=(255, 80, 120), width=1)
        elif safe_zones:
            # Broadcast 5% action-safe & 10% title-safe margins for landscape/square
            ax, ay = int(0.05 * cell_w), int(0.05 * cell_h)
            tx, ty = int(0.10 * cell_w), int(0.10 * cell_h)
            draw.rectangle([x + ax, y + ay, x + cell_w - ax, y + cell_h - ay], outline=(0, 220, 255), width=1)
            draw.rectangle([x + tx, y + ty, x + cell_w - tx, y + cell_h - ty], outline=(255, 190, 60), width=1)
        draw.rectangle([x - 1, y - 1, x + cell_w, y + cell_h], outline=(48, 54, 68), width=1)
        label = f"#{idx:02d} {timestamps[idx]:.2f}s"
        bbox = draw.textbbox((0, 0), label, font=font_badge)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        bx1 = min(x + cell_w - 6, x + 6 + tw + 16)
        by1 = y + 6 + th + 12
        draw.rectangle([x + 6, y + 6, bx1, by1], fill=(10, 12, 16), outline=(224, 86, 43), width=1)
        draw.text((x + 14 - bbox[0], y + 12 - bbox[1]), label, fill=(255, 255, 255), font=font_badge)

    out_path = os.path.join(beats_dir, f"qa_sheet_{s_idx + 1}.jpg")
    sheet.save(out_path, "JPEG", quality=92, optimize=True)
    sheets.append({"path": out_path, "width": w, "height": h, "bytes": os.path.getsize(out_path)})

print(json.dumps({"sheets": sheets}))
`;
  try {
    const proc = spawnSync(
      py.cmd,
      [...py.prefix, "-", beatsDir, safeZones ? "1" : "0", String(width), String(height), tsTmpPath],
      { input: pyScript, encoding: "utf-8" }
    );
    if (proc.status !== 0) {
      throw new Error(`Contact sheet generation failed:\n${proc.stderr || proc.stdout}`);
    }
    return JSON.parse(proc.stdout.trim());
  } finally {
    try { fs.unlinkSync(tsTmpPath); } catch {}
  }
}

function pickQaTimestamps(opts) {
  if (opts._beatsData) {
    const bd = opts._beatsData;
    const raw = [0.0];
    for (const b of bd.strong_beats || []) raw.push(b.tf);
    for (const sd of (bd.energy_map && bd.energy_map.silence_drops) || []) {
      raw.push(+(sd.start + 0.2).toFixed(3));
      raw.push(+(sd.end).toFixed(3));
    }
    raw.push(Math.max(0, +(opts.duration - 0.1).toFixed(3)));
    const unique = [...new Set(raw.map((t) => Math.max(0, Math.min(opts.duration, Number(t)))))].sort((a, b) => a - b);
    if (unique.length <= opts.maxQaFrames) return unique;
    const picked = [unique[0]];
    const step = (unique.length - 1) / (opts.maxQaFrames - 1);
    for (let i = 1; i < opts.maxQaFrames - 1; i++) {
      picked.push(unique[Math.round(i * step)]);
    }
    picked.push(unique[unique.length - 1]);
    return picked;
  }

  const count = Math.min(opts.maxQaFrames, Math.max(2, Math.floor(opts.duration / opts.interval) + 1));
  return Array.from({ length: count }, (_, i) =>
    +((i / Math.max(1, count - 1)) * opts.duration).toFixed(3)
  );
}

function getGradeFilter(grade) {
  if (grade === "vintage-film") {
    return "noise=alls=7:allf=t+u,colorbalance=rs=0.04:gs=0.01:bs=-0.04,vignette=PI/5";
  }
  if (grade === "noir-35mm") {
    return "hue=s=0,eq=contrast=1.14:brightness=-0.02,noise=alls=9:allf=t+u,vignette=PI/4.5";
  }
  if (grade === "warm-cinema") {
    return "colorbalance=rs=0.03:gs=0.01:bs=-0.02:rh=0.02:bh=-0.02,noise=alls=4:allf=t+u";
  }
  return null;
}

function probeVideo(mp4Path) {
  const proc = spawnSync(
    "ffprobe",
    [
      "-v", "error",
      "-count_frames",
      "-show_entries", "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,r_frame_rate,nb_read_frames,pix_fmt,sample_rate,channels,duration",
      "-of", "json",
      mp4Path,
    ],
    { encoding: "utf-8" }
  );
  if (proc.error) throw new Error(`ffprobe executable failed: ${proc.error.message}`);
  if (proc.status !== 0) throw new Error(`ffprobe failed: ${proc.stderr}`);
  return JSON.parse(proc.stdout);
}

async function runBeatsMode(opts, playwrightMod) {
  const tStart = Date.now();
  if (!fs.existsSync(opts.html)) throw new Error(`HTML file not found: ${opts.html}`);
  await fsp.mkdir(opts.beatsDir, { recursive: true });
  for (const fn of await fsp.readdir(opts.beatsDir)) {
    if (/^frame_\d+\.png$/i.test(fn) || /^qa_sheet_\d+\.jpg$/i.test(fn)) {
      await fsp.unlink(path.join(opts.beatsDir, fn)).catch(() => {});
    }
  }

  const { rootDir, urlPath } = resolveStaticRootAndUrlPath(opts);
  const { server, port } = await startStaticServer(rootDir);
  const pageUrl = `http://127.0.0.1:${port}/${urlPath}?capture=1`;
  const errors = [];
  let browser;
  try {
    browser = await launchBrowser(playwrightMod);
    const context = await browser.newContext({
      viewport: { width: opts.width, height: opts.height },
      deviceScaleFactor: 1,
    });
    const numWorkers = Math.min(opts.workers, 4);
    const workers = [];
    for (let w = 0; w < numWorkers; w++) {
      workers.push(await createWorkerPage(context, pageUrl, w, errors, opts._beatsData || null));
    }
    const sampleTimes = pickQaTimestamps(opts);
    console.log(
      `[beats] ${opts.width}x${opts.height} | hook=${workers[0].info.activeHook} | beatsInjected=${workers[0].info.beatsInjected} | sampling ${sampleTimes.length} frames...`
    );

    let nextIdx = 0;
    async function workerLoop(worker) {
      while (true) {
        const idx = nextIdx++;
        if (idx >= sampleTimes.length) break;
        await seekPage(worker.page, sampleTimes[idx]);
        const buf = await captureFrameBuffer(worker.cdp, "png");
        await fsp.writeFile(path.join(opts.beatsDir, `frame_${String(idx).padStart(3, "0")}.png`), buf);
      }
    }
    await Promise.all(workers.map((w) => workerLoop(w)));
    await browser.close();
    browser = null;

    const { sheets } = buildContactSheets(opts.beatsDir, sampleTimes, opts.width, opts.height, opts.safeZones);
    const elapsed = ((Date.now() - tStart) / 1000).toFixed(2);
    console.log("\n=== BEATS QA SUMMARY ===");
    console.log(`Captured:   ${sampleTimes.length} PNGs in ${elapsed}s`);
    for (const s of sheets) {
      console.log(`QA Sheet:   ${s.path} (${s.width}x${s.height}, ${(s.bytes / 1024).toFixed(1)} KB)`);
    }
    if (errors.length) {
      console.warn(`Page warnings/errors (${errors.length}):`);
      for (const e of errors.slice(0, 10)) console.warn("  " + e);
    }
  } finally {
    if (browser) await browser.close().catch(() => {});
    server.close();
  }
}

async function runFullMode(opts, playwrightMod) {
  const tStart = Date.now();
  if (!fs.existsSync(opts.html)) throw new Error(`HTML file not found: ${opts.html}`);
  if (!opts.noAudio && !fs.existsSync(opts.audio)) {
    throw new Error(`Audio file not found: ${opts.audio} (pass --no-audio to test without audio)`);
  }

  await fsp.mkdir(path.dirname(opts.out), { recursive: true });
  await fsp.mkdir(path.dirname(opts.poster), { recursive: true });

  const totalOutFrames = Math.round(opts.duration * opts.fps);
  const subframes = opts.subframes;
  const totalSubframes = totalOutFrames * subframes;
  const pipeRate = opts.fps * subframes;
  const dt = 1 / opts.fps;

  const timestamps = new Float64Array(totalSubframes);
  for (let f = 0; f < totalOutFrames; f++) {
    const tCenter = f / opts.fps;
    for (let s = 0; s < subframes; s++) {
      let offset = 0;
      if (subframes === 3) offset = (s - 1) * (dt / 3);
      else if (subframes > 1) offset = (s / (subframes - 1) - 0.5) * ((2 * dt) / 3);
      timestamps[f * subframes + s] = Math.max(0, Math.min(opts.duration, tCenter + offset));
    }
  }

  const { rootDir, urlPath } = resolveStaticRootAndUrlPath(opts);
  const { server, port } = await startStaticServer(rootDir);
  const pageUrl = `http://127.0.0.1:${port}/${urlPath}?capture=1`;
  const errors = [];
  let browser;
  let ffmpegProc;

  try {
    browser = await launchBrowser(playwrightMod);
    const context = await browser.newContext({
      viewport: { width: opts.width, height: opts.height },
      deviceScaleFactor: 1,
    });
    const workers = [];
    for (let w = 0; w < opts.workers; w++) {
      workers.push(await createWorkerPage(context, pageUrl, w, errors, opts._beatsData || null));
    }

    console.log(
      `[full] ${opts.width}x${opts.height} | ${opts.duration}s @ ${opts.fps}fps x ${subframes} subf (${totalSubframes} caps) | workers=${opts.workers} | beatsInjected=${workers[0].info.beatsInjected} | profile=${opts.profile} | grade=${opts.grade}`
    );

    await seekPage(workers[0].page, opts.posterTime);
    const posterBuf = await captureFrameBuffer(workers[0].cdp, "jpeg", 96);
    await fsp.writeFile(opts.poster, posterBuf);
    console.log(`[full] Poster saved: ${opts.poster} (@ t=${opts.posterTime.toFixed(2)}s)`);

    const vfParts = [];
    if (subframes === 3) {
      vfParts.push(`tmix=frames=3:weights='1 2 1'`, `select='eq(mod(n\\,3)\\,2)'`, `setpts=N/${opts.fps}/TB`);
    } else if (subframes > 1) {
      vfParts.push(`tmix=frames=${subframes}`, `select='eq(mod(n\\,${subframes})\\,${subframes - 1})'`, `setpts=N/${opts.fps}/TB`);
    } else {
      vfParts.push(`setpts=N/${opts.fps}/TB`);
    }

    const gradeFilter = getGradeFilter(opts.grade);
    if (gradeFilter) vfParts.push(gradeFilter);

    vfParts.push(
      opts.captureFormat === "jpeg"
        ? "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p"
        : "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
    );

    const ffArgs = [
      "-y", "-hide_banner", "-loglevel", "warning",
      "-f", "image2pipe",
      "-vcodec", opts.captureFormat === "jpeg" ? "mjpeg" : "png",
      "-framerate", String(pipeRate),
      "-i", "-",
    ];
    if (!opts.noAudio) ffArgs.push("-i", opts.audio);
    ffArgs.push("-vf", vfParts.join(","), "-r", String(opts.fps));
    if (!opts.noAudio) ffArgs.push("-map", "0:v:0", "-map", "1:a:0");

    const isSocial = opts.profile === "social";
    ffArgs.push(
      "-c:v", "libx264",
      "-preset", isSocial ? "medium" : "fast",
      "-crf", isSocial ? "22" : "17",
      ...(isSocial ? ["-maxrate", "7M", "-bufsize", "14M"] : []),
      "-pix_fmt", "yuv420p",
      "-color_range", "tv",
      "-colorspace", "bt709",
      "-color_primaries", "bt709",
      "-color_trc", "bt709"
    );
    if (!opts.noAudio) ffArgs.push("-c:a", "aac", "-b:a", "192k", "-shortest");
    ffArgs.push("-movflags", "+faststart", opts.out);

    const maxWindow = Math.max(opts.workers * 2, 4);
    const readyBuffers = new Map();
    let nextToDispatch = 0;
    let nextToWrite = 0;
    let flushing = false;
    let fatalError = null;
    const waiters = [];
    const wakeWaiters = () => { while (waiters.length) waiters.shift()(); };
    const waitForWindow = () => new Promise((resolve) => waiters.push(resolve));

    ffmpegProc = spawn("ffmpeg", ffArgs, { stdio: ["pipe", "inherit", "pipe"] });
    let ffmpegStderr = "";
    ffmpegProc.stderr.on("data", (chunk) => { ffmpegStderr += chunk.toString(); });
    ffmpegProc.stdin.on("error", (err) => {
      if (!fatalError) fatalError = err;
      wakeWaiters();
    });
    const ffmpegDone = new Promise((resolve, reject) => {
      ffmpegProc.on("error", (err) => {
        if (!fatalError) fatalError = err;
        wakeWaiters();
        reject(err);
      });
      ffmpegProc.on("close", (code) => {
        if (code === 0) resolve();
        else {
          const err = new Error(`FFmpeg exited with code ${code}\n${ffmpegStderr}`);
          if (!fatalError) fatalError = err;
          wakeWaiters();
          reject(err);
        }
      });
    });
    ffmpegDone.catch(() => {});

    async function flushOrdered() {
      if (flushing || fatalError) return;
      flushing = true;
      try {
        while (!fatalError && readyBuffers.has(nextToWrite)) {
          const buf = readyBuffers.get(nextToWrite);
          readyBuffers.delete(nextToWrite);
          if (!ffmpegProc.stdin.write(buf)) {
            await new Promise((resolve, reject) => {
              const cleanup = () => {
                ffmpegProc.stdin.off("drain", onDrain);
                ffmpegProc.stdin.off("error", onErr);
                ffmpegProc.stdin.off("close", onClose);
                ffmpegProc.off("close", onProcClose);
              };
              const onDrain = () => { cleanup(); resolve(); };
              const onErr = (e) => { cleanup(); reject(e); };
              const onClose = () => { cleanup(); reject(new Error("FFmpeg stdin closed unexpectedly")); };
              const onProcClose = (code) => { cleanup(); reject(new Error(`FFmpeg exited mid-stream (code ${code})\n${ffmpegStderr}`)); };
              ffmpegProc.stdin.once("drain", onDrain);
              ffmpegProc.stdin.once("error", onErr);
              ffmpegProc.stdin.once("close", onClose);
              ffmpegProc.once("close", onProcClose);
            });
          }
          nextToWrite++;
          wakeWaiters();
          if (nextToWrite % 150 === 0 || nextToWrite === totalSubframes) {
            const elapsed = (Date.now() - tStart) / 1000;
            const rate = nextToWrite / Math.max(0.01, elapsed);
            const pct = ((nextToWrite / totalSubframes) * 100).toFixed(1);
            const eta = ((totalSubframes - nextToWrite) / Math.max(0.1, rate)).toFixed(1);
            console.log(`[full] ${nextToWrite}/${totalSubframes} (${pct}%) | ${rate.toFixed(1)} fps | ETA ${eta}s`);
          }
        }
      } catch (e) {
        if (!fatalError) fatalError = e;
        wakeWaiters();
      } finally {
        flushing = false;
      }
    }

    async function workerLoop(worker) {
      try {
        while (!fatalError) {
          while (!fatalError && nextToDispatch - nextToWrite >= maxWindow) await waitForWindow();
          if (fatalError) break;
          const idx = nextToDispatch++;
          if (idx >= totalSubframes) break;
          await seekPage(worker.page, timestamps[idx]);
          const buf = await captureFrameBuffer(worker.cdp, opts.captureFormat, opts.jpegQuality);
          readyBuffers.set(idx, buf);
          flushOrdered();
        }
      } catch (e) {
        if (!fatalError) fatalError = e;
        wakeWaiters();
        throw e;
      }
    }

    await Promise.all(workers.map((w) => workerLoop(w)));
    while (!fatalError && (flushing || nextToWrite < totalSubframes)) {
      await flushOrdered();
      if (flushing || nextToWrite < totalSubframes) await new Promise((r) => setTimeout(r, 10));
    }
    if (fatalError) {
      ffmpegProc.stdin.end();
      await ffmpegDone.catch(() => {});
      throw fatalError;
    }

    ffmpegProc.stdin.end();
    await ffmpegDone;
    await browser.close();
    browser = null;

    const probe = probeVideo(opts.out);
    const vStream = (probe.streams || []).find((s) => s.codec_type === "video");
    if (!vStream) throw new Error(`No video stream found in output MP4: ${opts.out}`);
    const aStream = (probe.streams || []).find((s) => s.codec_type === "audio");
    const elapsedSec = ((Date.now() - tStart) / 1000).toFixed(2);
    const sizeMB = (Number(probe.format.size) / (1024 * 1024)).toFixed(2);
    const actualFrames = Number(vStream.nb_read_frames);

    console.log("\n=== FULL RENDER SUMMARY ===");
    console.log(`MP4 Output:   ${opts.out} (${sizeMB} MB)`);
    console.log(`Poster JPG:   ${opts.poster}`);
    console.log(
      `Video Stream: ${vStream.codec_name} ${vStream.width}x${vStream.height} @ ${vStream.r_frame_rate} fps | frames=${actualFrames} (expected ${totalOutFrames})`
    );
    if (aStream) {
      console.log(`Audio Stream: ${aStream.codec_name} ${aStream.sample_rate}Hz ${aStream.channels}ch | dur=${Number(aStream.duration).toFixed(3)}s`);
    }
    console.log(`Elapsed:      ${elapsedSec}s`);

    const allowedDiff = opts.noAudio ? 0 : 2;
    if (Math.abs(actualFrames - totalOutFrames) > allowedDiff) {
      throw new Error(`Frame count mismatch: got ${actualFrames}, expected ${totalOutFrames}`);
    } else if (actualFrames !== totalOutFrames) {
      console.warn(
        `[note] Output trimmed by ${totalOutFrames - actualFrames} frame(s) to match audio duration (-shortest).`
      );
    }
  } finally {
    if (ffmpegProc && !ffmpegProc.killed) {
      try { ffmpegProc.kill("SIGKILL"); } catch {}
    }
    if (browser) await browser.close().catch(() => {});
    server.close();
  }
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const playwrightMod = loadPlaywright();
  if (opts.mode === "beats") await runBeatsMode(opts, playwrightMod);
  else if (opts.mode === "full") await runFullMode(opts, playwrightMod);
}

main().catch((err) => {
  console.error("\n[render.mjs ERROR]", err?.stack || err);
  process.exit(1);
});
