import tempfile
import unittest
from pathlib import Path

from clearnest.engine import CleanupTarget, ScanResult, clean_results, format_size, scan_target


class EngineTests(unittest.TestCase):
    def test_scan_and_clean_nested_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "cache"
            nested = root / "nested"
            nested.mkdir(parents=True)
            (root / "one.tmp").write_bytes(b"1234")
            (nested / "two.tmp").write_bytes(b"123456")
            target = CleanupTarget("test", "Test", "Test cache", root)

            scan = scan_target(target)
            self.assertEqual(len(scan.entries), 2)
            self.assertEqual(scan.total_size, 10)

            cleaned = clean_results([scan])
            self.assertEqual(cleaned.deleted_files, 2)
            self.assertEqual(cleaned.freed_bytes, 10)
            self.assertEqual(cleaned.failed, [])
            self.assertFalse((root / "one.tmp").exists())
            self.assertFalse(nested.exists())

    def test_missing_directory_is_empty_result(self):
        with tempfile.TemporaryDirectory() as temp:
            target = CleanupTarget("missing", "Missing", "", Path(temp) / "nope")
            result = scan_target(target)
            self.assertIsInstance(result, ScanResult)
            self.assertEqual(result.entries, [])

    def test_target_patterns_only_include_matching_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "cache"
            root.mkdir()
            (root / "thumbcache_32.db").write_bytes(b"cache")
            (root / "settings.dat").write_bytes(b"keep")
            target = CleanupTarget("filtered", "Filtered", "", root, ("thumbcache_*.db",))

            result = scan_target(target)
            self.assertEqual([entry.path.name for entry in result.entries], ["thumbcache_32.db"])
            clean_results([result])
            self.assertTrue((root / "settings.dat").exists())

    def test_refuses_dangerously_broad_root(self):
        root = Path(Path.cwd().anchor)
        target = CleanupTarget("root", "Root", "", root)
        self.assertEqual(scan_target(target).entries, [])

    def test_format_size(self):
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(1536), "1.5 KB")


if __name__ == "__main__":
    unittest.main()
