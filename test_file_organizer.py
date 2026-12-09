import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from file_organizer import categorize_file, organize


class OrganizerTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.source = Path(root.name) / "source"
        self.destination = Path(root.name) / "destination"
        self.source.mkdir()

    def put(self, root, name, contents):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
        return path

    def run_organizer(self, apply=False):
        return organize(self.source, self.destination, apply, emit=lambda _: None)

    def test_case_insensitive_categories(self):
        self.assertEqual(categorize_file("PHOTO.JPG"), "images")
        self.assertEqual(categorize_file("voice.flac"), "audio")
        self.assertEqual(categorize_file("no-extension"), "other")

    def test_preview_leaves_both_folders_unmodified(self):
        original = self.put(self.source, "inbox/example.pdf", b"demo")
        self.assertEqual(self.run_organizer()["planned"], 1)
        self.assertFalse(self.destination.exists())
        self.assertEqual(original.read_bytes(), b"demo")

    def test_distinct_folders_keep_both_files_and_metadata(self):
        original = self.put(self.source, "first/photo.jpg", b"a")
        os.utime(original, (100, 100))
        self.put(self.source, "second/photo.jpg", b"b")
        self.assertEqual(self.run_organizer(True)["copied"], 2)
        first = self.destination / "images/first/photo.jpg"
        self.assertEqual(first.read_bytes(), b"a")
        self.assertEqual(first.stat().st_mtime_ns, original.stat().st_mtime_ns)
        self.assertEqual((self.destination / "images/second/photo.jpg").read_bytes(), b"b")
        self.assertEqual(original.read_bytes(), b"a")

    def test_no_overwrite_and_duplicate_reruns_are_stable(self):
        existing = self.put(self.destination, "documents/report.pdf", b"same size old")
        self.put(self.source, "report.pdf", b"same size new")
        self.assertEqual(self.run_organizer(True)["copied"], 1)
        self.assertEqual(self.run_organizer(True)["unchanged"], 1)
        self.assertEqual(existing.read_bytes(), b"same size old")
        self.assertEqual(existing.with_name("report (2).pdf").read_bytes(), b"same size new")
        self.assertEqual(len(list(existing.parent.iterdir())), 2)

    def test_preview_file_reservations_match_apply(self):
        self.put(self.destination, "documents/report (2).pdf", b"occupied")
        self.put(self.source, "report (2).pdf", b"first")
        self.put(self.source, "report (2) (2).pdf", b"second")
        seen = []
        counts = organize(self.source, self.destination, emit=seen.append)
        self.assertEqual(counts["planned"], 2)
        self.assertEqual(len({line.split(" -> ")[1] for line in seen}), 2)
        self.assertEqual(self.run_organizer(True)["copied"], 2)

    def test_rejects_same_and_nested_paths(self):
        for destination in (self.source, self.source / "nested", self.source.parent):
            with self.subTest(destination=destination), self.assertRaises(ValueError):
                organize(self.source, destination)

    def test_skips_source_links_and_refuses_destination_links(self):
        outside = self.put(self.source.parent, "outside/file.pdf", b"protected")
        self.destination.mkdir()
        try:
            (self.source / "link.pdf").symlink_to(outside)
            (self.destination / "documents").symlink_to(outside.parent, target_is_directory=True)
        except OSError:
            self.skipTest("Symbolic links are not allowed on this platform")
        self.put(self.source, "file.pdf", b"demo")
        result = self.run_organizer(True)
        self.assertEqual((result["skipped"], result["errors"]), (1, 1))
        self.assertEqual(outside.read_bytes(), b"protected")
        self.assertEqual(list(outside.parent.iterdir()), [outside])

    def test_failed_copy_leaves_original_and_removes_partial_output(self):
        original = self.put(self.source, "report.pdf", b"demo")

        def fail(_, output):
            output.write(b"partial")
            raise OSError("simulated write failure")

        with patch("file_organizer.shutil.copyfileobj", side_effect=fail):
            self.assertEqual(self.run_organizer(True)["errors"], 1)
        self.assertTrue(original.is_file())
        self.assertFalse((self.destination / "documents/report.pdf").exists())

    def test_cli_preview_apply_and_invalid_folder(self):
        self.put(self.source, "a.mp3", b"sample")
        command = [sys.executable, str(Path(__file__).with_name("file_organizer.py")),
                   str(self.source), str(self.destination)]
        preview = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertIn("Preview only", preview.stdout)
        self.assertFalse(self.destination.exists())
        copy = subprocess.run(command + ["--apply"], capture_output=True, text=True, check=True)
        self.assertIn("1 copied", copy.stdout)
        bad = subprocess.run(command[:3] + [str(self.source)], capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("non-nested folders", bad.stderr)


if __name__ == "__main__":
    unittest.main()
