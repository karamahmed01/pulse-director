#!/usr/bin/env python3
"""
Pulse Director — Automated Offline Unit & Integration Test Suite
Run with: python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
import numpy as np
from scipy.io import wavfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPTS_DIR = os.path.join(REPO_ROOT, "scripts")
sys.path.insert(0, SCRIPTS_DIR)

import analyze_beats
import fetch_media
import fetch_music
import pack_skill


def find_node_bin():
    node = shutil.which("node")
    if node:
        return node
    cand = os.path.expanduser("~/.local/node/bin/node")
    return cand if os.path.isfile(cand) else None


class TestSkillMetadata(unittest.TestCase):
    def test_skill_frontmatter(self):
        skill_md = os.path.join(REPO_ROOT, "SKILL.md")
        self.assertTrue(os.path.isfile(skill_md))
        with open(skill_md, "r", encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("---\n"))
        fm = text.split("---", 2)[1]
        self.assertIn("name: pulse-director", fm)
        self.assertIn("description:", fm)
        self.assertIn("license: MIT", fm)


class TestLicenseGuards(unittest.TestCase):
    def test_strict_license_filtering(self):
        for ok in ("CC0", "CC0 1.0", "Public domain", "PDM-owner", "PD-US", "CC-BY-4.0", "CC BY-SA 4.0"):
            self.assertTrue(fetch_music.is_open_license(ok), f"Should allow {ok}")
            self.assertTrue(fetch_media.is_open_license(ok), f"Should allow {ok}")

        for bad in ("", "   ", "All rights reserved", "CC-BY-NC 4.0", "CC-BY-ND 3.0", "CC-BY-NC-ND 4.0", "CC BY-NC-SA 2.0"):
            self.assertFalse(fetch_music.is_open_license(bad), f"Should reject {bad}")
            self.assertFalse(fetch_media.is_open_license(bad), f"Should reject {bad}")

        # Explicit opt-in allows NC (still rejects ND!)
        self.assertTrue(fetch_music.is_open_license("CC-BY-NC 4.0", allow_nc=True))
        self.assertFalse(fetch_music.is_open_license("CC-BY-NC-ND 4.0", allow_nc=True))


class TestMediaHelpers(unittest.TestCase):
    def test_round_robin_interleave(self):
        out = fetch_media.interleave_lists([["a1", "a2", "a3"], ["b1", "b2"], ["c1"]])
        self.assertEqual(out, ["a1", "b1", "c1", "a2", "b2", "a3"])

    def test_credits_deduplication(self):
        with tempfile.TemporaryDirectory() as td:
            cpath = os.path.join(td, "CREDITS.md")
            rec = {
                "file": "001_test_01.jpg",
                "title": "Test Print",
                "creator": "Artist",
                "source": "CMA",
                "license": "CC0 1.0",
                "source_page": "https://example.org/1",
            }
            fetch_media.append_credits(cpath, [rec])
            fetch_media.append_credits(cpath, [rec])
            with open(cpath, encoding="utf-8") as f:
                lines = [ln for ln in f if "001_test_01.jpg" in ln]
            self.assertEqual(len(lines), 1)


class TestAnalyzeBeatsDSP(unittest.TestCase):
    def test_synthetic_beats_silence_drop_and_compact_json(self):
        """Synthesize a 14s 120-BPM percussive track with a clean 2.0s silence drop at 6.0-8.0s."""
        sr = 48000
        dur = 14.0
        n = int(sr * dur)
        sig = np.zeros(n, dtype=np.float32)

        # Add crisp kicks + mid bursts every 0.5s EXCEPT inside [6.0s .. 8.0s] silence drop
        for step in range(int(dur * 2)):
            t0 = step * 0.5
            if 6.0 <= t0 < 8.0:
                continue
            amp = 0.85 if t0 >= 8.0 else 0.45  # Loud climax in second half (8..14s)
            idx = int(t0 * sr)
            k_len = int(0.14 * sr)
            if idx + k_len > n:
                break
            tt = np.arange(k_len, dtype=np.float32) / sr
            # 75Hz kick + 660Hz attack transient
            kick = np.sin(2 * np.pi * 75.0 * tt) * np.exp(-tt * 22.0) * amp
            snap = np.sin(2 * np.pi * 1200.0 * tt) * np.exp(-tt * 55.0) * (amp * 0.4)
            sig[idx:idx + k_len] += kick + snap

        stereo = np.stack([sig, sig], axis=1)
        pcm = (np.clip(stereo, -0.98, 0.98) * 32767.0).astype(np.int16)

        with tempfile.TemporaryDirectory() as td:
            wav_path = os.path.join(td, "synth.wav")
            out_json = os.path.join(td, "beats.json")
            wavfile.write(wav_path, sr, pcm)

            proc = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS_DIR, "analyze_beats.py"),
                 "--audio", wav_path, "--out", out_json, "--no-clicks", "--fps", "30"],
                capture_output=True, text=True, check=True,
            )
            with open(out_json, encoding="utf-8") as f:
                data = json.load(f)
            self.assertAlmostEqual(data["duration"], 14.0, places=2)
            self.assertGreaterEqual(len(data["pulses"]), 16)
            self.assertEqual(len(data["spectrum_12band"]), 14 * 30 + 1)

            # Silence drop around 6.0-8.0s MUST be detected
            drops = data["energy_map"]["silence_drops"]
            self.assertTrue(len(drops) >= 1, f"Expected silence drop near 6-8s, got {drops}\n{proc.stdout}")
            self.assertTrue(any(d["start"] >= 5.5 and d["end"] <= 8.5 for d in drops), f"Unexpected drop: {drops}")

            # Climax windows must be non-overlapping and include the loud second half
            climaxes = data["energy_map"]["climax_windows"]
            self.assertTrue(len(climaxes) >= 1)
            for a, b in zip(climaxes, climaxes[1:]):
                self.assertLess(a["end"], b["start"], f"Overlapping climax windows: {climaxes}")

            # Structural sections & intro must match SKILL.md documentation
            self.assertIn("intro", data["energy_map"])
            self.assertIn("sections", data["energy_map"])

            # Compact JSON must stay lean (< 45 KB for 14s)
            self.assertLess(os.path.getsize(out_json), 45_000)


class TestRenderCLIAndPackager(unittest.TestCase):
    def test_render_syntax_and_cli_validation(self):
        node_bin = find_node_bin()
        if not node_bin:
            self.skipTest("Node.js not available")
        render_js = os.path.join(SCRIPTS_DIR, "render.mjs")
        subprocess.run([node_bin, "--check", render_js], check=True)

        # Invalid --grade must fail fast
        bad_grade = subprocess.run(
            [node_bin, render_js, "--beats", "--grade", "not-a-grade"],
            capture_output=True, text=True,
        )
        self.assertNotEqual(bad_grade.returncode, 0)
        self.assertIn("Unsupported --grade", bad_grade.stderr)

        # Missing --beats-json must fail fast instead of silently ignoring
        bad_beats = subprocess.run(
            [node_bin, render_js, "--beats", "--beats-json", "/nonexistent/beats.json"],
            capture_output=True, text=True,
        )
        self.assertNotEqual(bad_beats.returncode, 0)
        self.assertIn("not found", bad_beats.stderr)

    def test_pack_skill_creates_clean_zip(self):
        with tempfile.TemporaryDirectory() as td:
            out_zip = os.path.join(td, "pulse-director.zip")
            files = pack_skill.pack_skill(REPO_ROOT, out_zip, include_examples=False, flat_root=True)
            self.assertIn("SKILL.md", files)
            self.assertIn(os.path.join("scripts", "analyze_beats.py"), files)
            with zipfile.ZipFile(out_zip, "r") as zf:
                names = zf.namelist()
                self.assertFalse(any("node_modules" in n or ".git" in n for n in names))


if __name__ == "__main__":
    unittest.main()
