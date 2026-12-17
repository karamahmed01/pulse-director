#!/usr/bin/env python3
"""
Pulse Director — Automated Offline Unit & Integration Test Suite (v1.2.0)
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
from unittest import mock
import numpy as np
from PIL import Image
from scipy.io import wavfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SKILL_ROOT = os.path.join(REPO_ROOT, "skills", "pulse-director")
SCRIPTS_DIR = os.path.join(SKILL_ROOT, "scripts")
sys.path.insert(0, SCRIPTS_DIR)

import _common
import analyze_beats
import doctor
import fetch_media
import fetch_music
import pack_skill


def find_node_bin():
    node, _ = doctor.find_node()
    return node


class TestSkillMetadata(unittest.TestCase):
    def test_skill_frontmatter_and_conciseness(self):
        skill_md = os.path.join(SKILL_ROOT, "SKILL.md")
        readme_md = os.path.join(REPO_ROOT, "README.md")
        self.assertTrue(os.path.isfile(skill_md))
        with open(skill_md, "r", encoding="utf-8") as f:
            lines = f.readlines()
        text = "".join(lines)
        self.assertLessEqual(len(lines), 160, f"SKILL.md should stay concise (got {len(lines)} lines)")
        self.assertTrue(text.startswith("---\n"))
        fm = text.split("---", 2)[1]
        self.assertIn("name: pulse-director", fm)
        self.assertIn("description:", fm)
        self.assertIn("Use when", fm)
        self.assertIn("compatibility:", fm)
        self.assertIn("license: MIT", fm)
        self.assertIn('version: "1.2.0"', fm)

        with open(readme_md, "r", encoding="utf-8") as f:
            readme_lines = f.readlines()
        self.assertLessEqual(len(readme_lines), 135, f"README.md should stay concise (got {len(readme_lines)} lines)")

        for rel in (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"):
            p = os.path.join(REPO_ROOT, rel)
            self.assertTrue(os.path.isfile(p), f"Missing {rel}")
            with open(p, "r", encoding="utf-8") as f:
                json.load(f)


class TestLicenseGuards(unittest.TestCase):
    def test_adversarial_license_classifier(self):
        valid_open = (
            "CC0",
            "CC0 1.0",
            "Public domain",
            "PDM-owner",
            "PD-US",
            "PD",
            "CC-BY-4.0",
            "CC BY-SA 4.0",
            "Public Domain / No Known Restrictions",
            "No known copyright restrictions",
            "Copyrighted free use",
        )
        for ok in valid_open:
            self.assertTrue(_common.is_open_license(ok), f"Should allow {ok!r}")
            self.assertTrue(fetch_music.is_open_license(ok), f"Should allow {ok!r}")
            self.assertTrue(fetch_media.is_open_license(ok), f"Should allow {ok!r}")

        adversarial_bad = (
            "",
            "   ",
            "All rights reserved",
            "Copyrighted by Getty Images",
            "All rights reserved by Sony Music",
            "Restricted by copyright",
            "Fair use by Wikimedia",
            "Not in the public domain",
            "No CC0",
            "(CC-BY-NC)",
            "(CC-BY-ND)",
            "CC-BY-NC, 4.0",
            "CC-BY-ND.",
            "CC BY Non-Commercial 4.0",
            "CC BY No-Derivatives 4.0",
            "CC BY No Derivatives 4.0",
            "CC-BY-NC 4.0",
            "CC-BY-ND 3.0",
            "CC-BY-NC-ND 4.0",
            "CC BY-NC-SA 2.0",
        )
        for bad in adversarial_bad:
            self.assertFalse(_common.is_open_license(bad), f"Should reject {bad!r}")
            self.assertFalse(fetch_music.is_open_license(bad), f"Should reject {bad!r}")
            self.assertFalse(fetch_media.is_open_license(bad), f"Should reject {bad!r}")
            # Unrestricted 'any' mode MUST allow users to download any content when desired
            self.assertTrue(_common.license_allowed(bad, license_mode="any"))

        self.assertTrue(_common.is_open_license("CC-BY-NC 4.0", allow_nc=True))
        self.assertFalse(_common.is_open_license("CC-BY-NC-ND 4.0", allow_nc=True))

    def test_loc_rights_truthful_labeling(self):
        mock_payload = {
            "results": [
                {
                    "id": "http://www.loc.gov/item/123/",
                    "title": "Public Work",
                    "image_url": ["https://tile.loc.gov/storage/public.jpg"],
                    "rights_advisory": "No known restrictions on publication.",
                    "access_restricted": False,
                    "url": "https://www.loc.gov/item/123/",
                },
                {
                    "id": "http://www.loc.gov/item/456/",
                    "title": "Restricted Work",
                    "image_url": ["https://tile.loc.gov/storage/restricted.jpg"],
                    "rights": ["Copyrighted by Example Estate. All rights reserved."],
                    "access_restricted": True,
                    "url": "https://www.loc.gov/item/456/",
                },
            ]
        }
        with mock.patch.object(fetch_media, "fetch_json", return_value=mock_payload):
            all_res = fetch_media.search_loc("test", license_mode="any")
            self.assertEqual(len(all_res), 2)
            self.assertEqual(all_res[0]["license"], "Public Domain / No Known Restrictions")
            self.assertIn("Copyrighted", all_res[1]["license"])

            open_res = fetch_media.search_loc("test", license_mode="open")
            self.assertEqual(len(open_res), 1)
            self.assertEqual(open_res[0]["title"], "Public Work")


class TestSecurityAndSanitization(unittest.TestCase):
    def test_url_scheme_and_path_traversal(self):
        with self.assertRaises(ValueError):
            _common.validate_http_url("file:///etc/passwd")
        with self.assertRaises(ValueError):
            fetch_media.download_bytes("file:///etc/passwd")
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                fetch_music.download_file("file:///etc/passwd", os.path.join(td, "x.ogg"))
            with self.assertRaises(ValueError):
                _common.ensure_within_dir(td, os.path.join(td, "..", "escaped.txt"))

        safe = _common.sanitize_id("nasa_/../../../escaped")
        self.assertNotIn("/", safe)
        self.assertNotIn("..", safe)


class TestMediaHelpers(unittest.TestCase):
    def test_round_robin_interleave(self):
        out = fetch_media.interleave_lists([["a1", "a2", "a3"], ["b1", "b2"], ["c1"]])
        self.assertEqual(out, ["a1", "b1", "c1", "a2", "b2", "a3"])

    def test_credits_deduplication_and_multiline_escaping(self):
        with tempfile.TemporaryDirectory() as td:
            cpath = os.path.join(td, "CREDITS.md")
            rec = {
                "file": "001_test_01.jpg",
                "title": "Line 1\nLine 2 | Part B",
                "creator": "Artist\r\nName",
                "source": "CMA",
                "license": "CC0 1.0",
                "source_page": "https://example.org/1",
            }
            fetch_media.append_credits(cpath, [rec])
            fetch_media.append_credits(cpath, [rec])
            with open(cpath, encoding="utf-8") as f:
                lines = [ln for ln in f if "001_test_01.jpg" in ln]
            self.assertEqual(len(lines), 1)
            self.assertIn("Line 1 Line 2 / Part B", lines[0])
            self.assertIn("Artist Name", lines[0])

    def test_fetch_media_queries_exif_openverse_and_sequence(self):
        self.assertEqual(
            fetch_media.parse_queries("Apollo 11: Moon Landing,Apollo 11:4,:3", None, 6),
            [("Apollo 11: Moon Landing", 6), ("Apollo 11", 4)],
        )

        with tempfile.TemporaryDirectory() as td:
            # EXIF orientation 6 (90 CW) on 600x400 image must transpose to 400x600
            raw_jpg = os.path.join(td, "exif6.jpg")
            out_jpg = os.path.join(td, "out.jpg")
            im = Image.new("RGB", (600, 400), color=(120, 80, 40))
            exif = im.getexif()
            exif[0x0112] = 6
            im.save(raw_jpg, "JPEG", exif=exif)
            self.assertTrue(fetch_media.process_and_grade(raw_jpg, out_jpg))
            with Image.open(out_jpg) as res:
                self.assertEqual(res.size, (400, 600))

            # Incremental pruning sequence must not overwrite surviving 002_cat_01.jpg
            surv = os.path.join(td, "002_cat_01.jpg")
            Image.new("RGB", (400, 400)).save(surv, "JPEG")
            seq_start = fetch_media._next_sequence_start(td, [{"file": "002_cat_01.jpg"}])
            self.assertGreaterEqual(seq_start, 3)

        captured_urls = []

        def fake_fetch(url, **kwargs):
            captured_urls.append(url)
            return {"results": []}

        with mock.patch.object(fetch_media, "fetch_json", side_effect=fake_fetch):
            fetch_media.search_openverse("city", license_mode="any")
            fetch_media.search_openverse("city", allow_nc=True, license_mode="open-nc")
            fetch_media.search_openverse("city", allow_nc=False, license_mode="open")
        self.assertNotIn("license_type=", captured_urls[0])
        self.assertIn("license_type=modification", captured_urls[1])
        self.assertIn("license_type=commercial%2Cmodification", captured_urls[2])


class TestMusicHelpers(unittest.TestCase):
    def test_fetch_music_cli_and_filename_safety(self):
        fname = fetch_music._safe_audio_filename(
            'Track No. 1: "Live" <2024>',
            "https://api.openverse.org/v1/audio/123/stream/",
            mime="audio/mpeg",
            prefix="01_",
        )
        self.assertTrue(fname.endswith(".mp3"))
        for bad_ch in (":", '"', "<", ">"):
            self.assertNotIn(bad_ch, fname)

        # Sorting must tolerate null size fields
        items = [
            {"license": "CC-BY 4.0", "duration_sec": 60.0, "size_bytes": None or 0},
            {"license": "CC0 1.0", "duration_sec": None, "size_bytes": 0},
        ]
        items.sort(key=fetch_music._score_candidate, reverse=True)
        self.assertEqual(items[0]["license"], "CC0 1.0")

        with tempfile.TemporaryDirectory() as td:
            manifest = os.path.join(td, "candidates.json")
            with open(manifest, "w", encoding="utf-8") as f:
                json.dump([
                    {"title": "A", "artist": "X", "license": "CC0", "url": "https://example.org/a.ogg"},
                    {"title": "B", "artist": "Y", "license": "CC0", "url": "https://example.org/b.ogg"},
                ], f)
            script = os.path.join(SCRIPTS_DIR, "fetch_music.py")
            for bad_dl in ("99", "abc"):
                proc = subprocess.run(
                    [sys.executable, script, "--from-manifest", manifest, "--download", bad_dl, "--out-dir", td],
                    capture_output=True, text=True,
                )
                self.assertNotEqual(proc.returncode, 0, f"--download {bad_dl} should fail")
            proc_all = subprocess.run(
                [sys.executable, script, "--from-manifest", manifest, "--download", "all", "--to-wav", os.path.join(td, "o.wav"), "--out-dir", td],
                capture_output=True, text=True,
            )
            self.assertNotEqual(proc_all.returncode, 0)


class TestAnalyzeBeatsDSP(unittest.TestCase):
    def test_synthetic_beats_silence_drop_and_compact_json(self):
        """Synthesize a 14s 120-BPM percussive track with a clean 2.0s silence drop at 6.0-8.0s."""
        sr = 48000
        dur = 14.0
        n = int(sr * dur)
        sig = np.zeros(n, dtype=np.float32)

        for step in range(int(dur * 2)):
            t0 = step * 0.5
            if 6.0 <= t0 < 8.0:
                continue
            amp = 0.85 if t0 >= 8.0 else 0.45
            idx = int(t0 * sr)
            k_len = int(0.14 * sr)
            if idx + k_len > n:
                break
            tt = np.arange(k_len, dtype=np.float32) / sr
            kick = np.sin(2 * np.pi * 75.0 * tt) * np.exp(-tt * 22.0) * amp
            snap = np.sin(2 * np.pi * 1200.0 * tt) * np.exp(-tt * 55.0) * (amp * 0.4)
            sig[idx:idx + k_len] += kick + snap

        stereo = np.stack([sig, sig], axis=1)
        pcm = (np.clip(stereo, -0.98, 0.98) * 32767.0).astype(np.int16)

        with tempfile.TemporaryDirectory() as td:
            wav_path = os.path.join(td, "synth.wav")
            out_json = os.path.join(td, "beats.json")
            clicks_mp3 = os.path.join(td, "clicks.mp3")
            wavfile.write(wav_path, sr, pcm)

            cmd = [
                sys.executable, os.path.join(SCRIPTS_DIR, "analyze_beats.py"),
                "--audio", wav_path, "--out", out_json, "--fps", "30",
            ]
            if shutil.which("ffmpeg"):
                cmd += ["--clicks", clicks_mp3]
            else:
                cmd.append("--no-clicks")
            proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
            with open(out_json, encoding="utf-8") as f:
                data = json.load(f)
            self.assertAlmostEqual(data["duration"], 14.0, places=2)
            self.assertGreaterEqual(len(data["pulses"]), 16)
            self.assertEqual(len(data["spectrum_12band"]), 14 * 30 + 1)

            drops = data["energy_map"]["silence_drops"]
            self.assertTrue(len(drops) >= 1, f"Expected silence drop near 6-8s, got {drops}\n{proc.stdout}")
            self.assertTrue(any(d["start"] >= 5.5 and d["end"] <= 8.5 for d in drops), f"Unexpected drop: {drops}")

            climaxes = data["energy_map"]["climax_windows"]
            self.assertTrue(len(climaxes) >= 1)
            for a, b in zip(climaxes, climaxes[1:]):
                self.assertLess(a["end"], b["start"], f"Overlapping climax windows: {climaxes}")
            for cw in climaxes:
                self.assertLessEqual(cw["end"], data["duration"])

            secs = data["energy_map"]["sections"]
            self.assertTrue(len(secs) >= 2)
            for a, b in zip(secs, secs[1:]):
                self.assertLessEqual(a["end"], b["start"] + 1e-6)
                self.assertLessEqual(b["end"], data["duration"] + 1e-2)

            self.assertLess(os.path.getsize(out_json), 45_000)
            if shutil.which("ffmpeg"):
                self.assertTrue(os.path.isfile(clicks_mp3) and os.path.getsize(clicks_mp3) > 1000)

    def test_analyze_beats_edge_cases(self):
        script = os.path.join(SCRIPTS_DIR, "analyze_beats.py")
        with tempfile.TemporaryDirectory() as td:
            # 1) Pure -84 dBFS dither -> 0 pulses, no climax, est_bpm=None
            rng = np.random.default_rng(42)
            dither = rng.integers(-2, 3, size=(48000 * 4, 2), dtype=np.int16)
            p_dit = os.path.join(td, "dither.wav")
            j_dit = os.path.join(td, "dither.json")
            wavfile.write(p_dit, 48000, dither)
            subprocess.run([sys.executable, script, "--audio", p_dit, "--out", j_dit, "--no-clicks"], check=True, capture_output=True)
            with open(j_dit, encoding="utf-8") as f:
                d_dit = json.load(f)
            self.assertEqual(len(d_dit["pulses"]), 0)
            self.assertEqual(len(d_dit["strong_beats"]), 0)
            self.assertIsNone(d_dit["energy_map"]["estimated_bpm"])
            self.assertEqual(d_dit["energy_map"]["climax_windows"], [])

            # 2) Pure silence -> 0 silence drops, 0 climax windows
            p_sil = os.path.join(td, "sil.wav")
            j_sil = os.path.join(td, "sil.json")
            wavfile.write(p_sil, 48000, np.zeros((48000 * 4, 2), dtype=np.int16))
            subprocess.run([sys.executable, script, "--audio", p_sil, "--out", j_sil, "--no-clicks"], check=True, capture_output=True)
            with open(j_sil, encoding="utf-8") as f:
                d_sil = json.load(f)
            self.assertEqual(d_sil["energy_map"]["silence_drops"], [])
            self.assertEqual(d_sil["energy_map"]["climax_windows"], [])

            # 3) Single loud 2ms click on steady body -> must NOT trigger false full-track silence drop
            tt = np.arange(48000 * 6, dtype=np.float32) / 48000.0
            body = 0.12 * np.sin(2.0 * np.pi * 220.0 * tt)
            body[48000:48096] = 0.99
            p_spk = os.path.join(td, "spike.wav")
            j_spk = os.path.join(td, "spike.json")
            wavfile.write(p_spk, 48000, (np.stack([body, body], axis=1) * 32767.0).astype(np.int16))
            subprocess.run([sys.executable, script, "--audio", p_spk, "--out", j_spk, "--no-clicks"], check=True, capture_output=True)
            with open(j_spk, encoding="utf-8") as f:
                d_spk = json.load(f)
            self.assertEqual(d_spk["energy_map"]["silence_drops"], [])

            # 4) Ultra-short (< 2048 samples) WAV must succeed without STFT ValueError
            p_short = os.path.join(td, "short.wav")
            j_short = os.path.join(td, "short.json")
            wavfile.write(p_short, 48000, np.zeros((900, 2), dtype=np.int16))
            subprocess.run([sys.executable, script, "--audio", p_short, "--out", j_short, "--no-clicks"], check=True, capture_output=True)

            # 5) 96kHz 75Hz sine -> Band 0 must be > 0 (requires ffmpeg)
            if shutil.which("ffmpeg"):
                tt96 = np.arange(96000 * 2, dtype=np.float32) / 96000.0
                s75 = 0.7 * np.sin(2.0 * np.pi * 75.0 * tt96)
                p96 = os.path.join(td, "96k.wav")
                j96 = os.path.join(td, "96k.json")
                wavfile.write(p96, 96000, (np.stack([s75, s75], axis=1) * 32767.0).astype(np.int16))
                subprocess.run([sys.executable, script, "--audio", p96, "--out", j96, "--no-clicks"], check=True, capture_output=True)
                with open(j96, encoding="utf-8") as f:
                    d96 = json.load(f)
                self.assertGreater(max(row[0] for row in d96["spectrum_12band"]), 0)

                # Same-path --export-wav must succeed without truncating source
                subprocess.run(
                    [sys.executable, script, "--audio", p_spk, "--export-wav", p_spk, "--out", j_spk, "--no-clicks"],
                    check=True, capture_output=True,
                )
                self.assertGreater(os.path.getsize(p_spk), 10000)

            # 6) --fps 0 must fail cleanly
            bad_fps = subprocess.run(
                [sys.executable, script, "--audio", p_sil, "--out", j_sil, "--no-clicks", "--fps", "0"],
                capture_output=True, text=True,
            )
            self.assertNotEqual(bad_fps.returncode, 0)

            # 7) NaN must fail JSON serialization instead of emitting invalid NaN literal
            with self.assertRaises(ValueError):
                analyze_beats.write_compact_beats_json({"x": float("nan")}, os.path.join(td, "nan.json"))


class TestDoctorRenderAndPackager(unittest.TestCase):
    def test_doctor_version_sort_and_cli(self):
        nodes = ["/home/u/.nvm/versions/node/v9.11.2/bin/node", "/home/u/.nvm/versions/node/v22.14.0/bin/node"]
        self.assertEqual(sorted(nodes, key=_common.version_sort_key)[-1], nodes[1])
        chromes = ["/cache/chromium-999/chrome", "/cache/chromium-1248/chrome"]
        self.assertEqual(sorted(chromes, key=_common.version_sort_key)[-1], chromes[1])

        doc_script = os.path.join(SCRIPTS_DIR, "doctor.py")
        subprocess.run([sys.executable, doc_script, "--help"], check=True, capture_output=True)
        proc = subprocess.run([sys.executable, doc_script, "--json"], capture_output=True, text=True)
        parsed = json.loads(proc.stdout)
        self.assertIn("ready", parsed)
        self.assertIn("checks", parsed)

    def test_render_syntax_and_cli_validation(self):
        node_bin = find_node_bin()
        if not node_bin:
            self.skipTest("Node.js not available")
        render_js = os.path.join(SCRIPTS_DIR, "render.mjs")
        subprocess.run([node_bin, "--check", render_js], check=True)

        cases = [
            (["--beats", "--grade", "not-a-grade"], "Unsupported --grade"),
            (["--beats", "--beats-json", "/nonexistent/beats.json"], "not found"),
            (["--beats", "--width", "1081", "--height", "1920"], "Invalid dimensions"),
            (["--beats", "--max-qa-frames", "abc"], "Invalid --max-qa-frames"),
            (["--beats", "--jpeg-quality", "0"], "Invalid --jpeg-quality"),
            (["--beats", "--fps", "0"], "Invalid --fps"),
        ]
        for args, expected in cases:
            res = subprocess.run([node_bin, render_js] + args, capture_output=True, text=True)
            self.assertNotEqual(res.returncode, 0, f"Expected failure for {args}")
            self.assertIn(expected, res.stderr)

    def test_pack_skill_creates_clean_zip_and_no_self_inclusion(self):
        with tempfile.TemporaryDirectory() as td:
            out_zip = os.path.join(td, "pulse-director.zip")
            files = pack_skill.pack_skill(REPO_ROOT, out_zip, include_examples=False, flat_root=True)
            self.assertIn("SKILL.md", files)
            self.assertIn("scripts/_common.py", files)
            self.assertIn("scripts/analyze_beats.py", files)
            self.assertIn("references/cli-reference.md", files)
            self.assertFalse(any(n.startswith("examples/") for n in files))
            with zipfile.ZipFile(out_zip, "r") as zf:
                names = zf.namelist()
                self.assertFalse(any("node_modules" in n or ".git" in n or "__pycache__" in n for n in names))
                self.assertTrue(all("\\" not in n for n in names))

        # Self-inclusion guard when packing into scripts/
        self_zip = os.path.join(SCRIPTS_DIR, "_test_self_guard.zip")
        try:
            files = pack_skill.pack_skill(SKILL_ROOT, self_zip, flat_root=True)
            self.assertNotIn("scripts/_test_self_guard.zip", files)
        finally:
            if os.path.exists(self_zip):
                os.remove(self_zip)

    def test_offline_demo_prep(self):
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(
                [sys.executable, os.path.join(SCRIPTS_DIR, "demo.py"), "--no-render", "--out-dir", td],
                check=True, capture_output=True,
            )
            self.assertTrue(os.path.isfile(os.path.join(td, "soundtrack.wav")))
            self.assertTrue(os.path.isfile(os.path.join(td, "beats.json")))
            self.assertTrue(os.path.isfile(os.path.join(td, "index.html")))


if __name__ == "__main__":
    unittest.main()
