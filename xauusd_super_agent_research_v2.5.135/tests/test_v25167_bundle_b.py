"""v2.5.167 Bundle B — snapshot_cli degraded-input guidance (audit L3+L4).

cmd_create catches only ValueError around snapshot_data_dir, so a
--data-dir pointing at a file raises a raw NotADirectoryError
traceback from the mkdir inside (L3). cmd_list does
json.loads(manifest_path.read_text()) and then manifest.get(...)
with no guard, so one corrupt manifest — garbage JSON or a JSON
list — fails the whole list with a raw traceback (L4).

The tests run snapshot_cli.py as a subprocess, because the surface
under test is the process exit code and stdout/stderr: L3 -> exit 1,
one clean guided refusal, no Traceback, no snapshot created; L4 ->
exit 0, the damaged snapshot is still listed with unknown metadata
(created_utc null, files [], schema_version null) and the healthy
snapshots are listed beside it.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="xauusd-v25167-b-"))

GOOD_MANIFEST = {
    "format": "xauusd-data-snapshot-v1",
    "created_utc": "2026-12-23T00:00:00Z",
    "files": {},
}


def _run_cli(*argv):
    return subprocess.run(
        [sys.executable, str(ROOT / "snapshot_cli.py"), *argv],
        cwd=ROOT, capture_output=True, text=True, timeout=120)


def _snapshot_dir(data_dir, name, manifest_text):
    child = Path(data_dir) / "snapshots" / name
    child.mkdir(parents=True)
    (child / "manifest.json").write_text(manifest_text)
    return child


class SnapshotCreateDataDirFileTests(unittest.TestCase):
    def test_data_dir_is_a_file_refuses_cleanly(self):
        # L3: --data-dir pointing at a file was a raw
        # NotADirectoryError traceback from the mkdir inside
        # snapshot_data_dir.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            blocker = Path(folder) / "afile"
            blocker.write_text("x")
            proc = _run_cli("--data-dir", str(blocker),
                            "create", "--name", "x")
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Snapshot create refused", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertFalse((Path(folder) / "snapshots").exists())

    def test_healthy_create_still_works(self):
        # Guard: the OSError catch must not break the healthy path.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            proc = _run_cli("--data-dir", folder, "create", "--name", "base")
            self.assertEqual(proc.returncode, 0)
            self.assertNotIn("Traceback", proc.stderr)
            result = json.loads(proc.stdout)
            self.assertEqual(result["name"], "base")
            self.assertTrue((Path(folder) / "snapshots" / "base"
                             / "manifest.json").exists())


class SnapshotListCorruptManifestTests(unittest.TestCase):
    def _list(self, data_dir):
        proc = _run_cli("--data-dir", str(data_dir), "list")
        self.assertEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        return json.loads(proc.stdout)["snapshots"]

    def test_garbage_manifest_listed_with_unknown_metadata(self):
        # L4: a garbage-JSON manifest failed the whole list with a
        # raw JSONDecodeError traceback.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            _snapshot_dir(folder, "badjson", "not json at all {{{")
            _snapshot_dir(folder, "good", json.dumps(GOOD_MANIFEST))
            entries = self._list(folder)
            by_name = {entry["name"]: entry for entry in entries}
            self.assertEqual(by_name["badjson"]["created_utc"], None)
            self.assertEqual(by_name["badjson"]["files"], [])
            self.assertEqual(by_name["badjson"]["schema_version"], None)
            self.assertEqual(by_name["good"]["created_utc"],
                             "2026-12-23T00:00:00Z")

    def test_json_list_manifest_listed_with_unknown_metadata(self):
        # L4: a JSON-list manifest failed the whole list with a raw
        # AttributeError traceback on manifest.get.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            _snapshot_dir(folder, "badlist", "[1, 2, 3]")
            _snapshot_dir(folder, "good", json.dumps(GOOD_MANIFEST))
            entries = self._list(folder)
            by_name = {entry["name"]: entry for entry in entries}
            self.assertEqual(by_name["badlist"]["created_utc"], None)
            self.assertEqual(by_name["badlist"]["files"], [])
            self.assertEqual(by_name["badlist"]["schema_version"], None)
            self.assertEqual(by_name["good"]["created_utc"],
                             "2026-12-23T00:00:00Z")

    def test_non_dict_files_manifest_listed_with_unknown_files(self):
        # Same class as L4: a manifest whose "files" is not a dict
        # used to fail .keys() with a raw AttributeError; the entry
        # is listed with unknown files instead.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            manifest = dict(GOOD_MANIFEST, files=["scanner.db"])
            _snapshot_dir(folder, "badfiles", json.dumps(manifest))
            entries = self._list(folder)
            self.assertEqual(entries[0]["created_utc"],
                             "2026-12-23T00:00:00Z")
            self.assertEqual(entries[0]["files"], [])

    def test_healthy_list_still_works(self):
        # Guard: the manifest tolerance must not change the healthy
        # list.
        with tempfile.TemporaryDirectory(dir=TMP) as folder:
            _snapshot_dir(folder, "good", json.dumps(GOOD_MANIFEST))
            entries = self._list(folder)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["name"], "good")
            self.assertEqual(entries[0]["created_utc"],
                             "2026-12-23T00:00:00Z")
            self.assertEqual(entries[0]["files"], [])


if __name__ == "__main__":
    unittest.main()
