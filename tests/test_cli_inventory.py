"""Regression checks for the CLI inventory, independent of either compiler."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cli_inventory as cli


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.probes = [probe for group in cli.PROBES.values() for probe in group]
        commands = ["build", "validate", "watch", "check", "impact <ID>", "plan",
                    "recipe-scale", "graph", "proof verify", "init [DIR]"]
        commands.extend(f"{family} {sub}" for family, subs in cli.RETIRED.items() for sub in subs)
        self.help = ("Modes:\n  " + "\n  ".join(commands)
                     + "\n  (no command)\n  --rag\n  --quiet\nHTML artifacts").encode()

    def test_missing_command_or_flag(self):
        cli.verify_surface(self.help, self.probes, {"scan"})
        for token in ("scan", "proof", "--rag", "--build-info", "--quiet"):
            with self.subTest(token=token), self.assertRaises(cli.parity.InvalidRun):
                cli.verify_surface(self.help, [p for p in self.probes if token not in p.split()], set())
        with self.assertRaises(cli.parity.InvalidRun):
            cli.verify_surface(self.help, [p for p in self.probes if p], set())

    def test_contract_edge_cases_remain_in_inventory(self):
        valid = cli.PROBES["valid"]
        self.assertTrue({"scan", "scan --format json", "scan --format dot",
                         "scan --out ir", "build --jobs 1", "build --jobs 4",
                         "build --analysis-report analysis.json"} <= set(valid))
        self.assertIn("scan --format json", cli.PROBES["missing-parent"])
        self.assertTrue(any(p.startswith("--llms ") and "--pages-origin" in p
                            and "--pages-base-path" in p for p in valid))
        rss = cli.PROBES["rss-site"]
        self.assertTrue(any("--pages-origin" in p and "--site-url https://example.test/" in p for p in rss))
        self.assertTrue(any("--pages-origin" in p and "--site-url https://owner.github.io/project/" in p for p in rss))

    def test_retired_commands_never_run(self):
        for family in cli.RETIRED:
            with self.subTest(family=family), self.assertRaisesRegex(cli.parity.InvalidRun, "retired"):
                cli.verify_surface(self.help, self.probes + [family + " publish"], set())

    def test_new_help_entry_requires_review(self):
        for addition in (b"  preview\n", b"  --new-option\n"):
            anchor = b"  (no command)" if b"preview" in addition else b"HTML artifacts"
            with self.assertRaises(cli.parity.InvalidRun):
                cli.verify_surface(self.help.replace(anchor, addition + anchor), self.probes, set())

    def test_release_only_command_requires_review(self):
        with self.assertRaisesRegex(cli.parity.InvalidRun, "preview"):
            cli.verify_surface(self.help, self.probes, {"preview"})

    def run_pair(self, oracle, candidate, probe=""):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            args = SimpleNamespace(oracle=root / "zig", candidate=root / "blood", corpus=root)
            for path, body in ((args.oracle, oracle), (args.candidate, candidate)):
                path.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
                path.chmod(0o755)
            case = dict(files=[("index.md", b"original")], omit_themes=True, omit_static=True)
            return cli.compare_probe(args, case, probe)

    def test_same_path_fresh_site(self):
        script = """pwd >&2
test ! -e output
test "$(cat content/index.md)" = original
mv content/index.md output"""
        zig, blood, fields = self.run_pair(script, script)
        self.assertEqual((zig["exit"], blood["exit"]), (0, 0))
        self.assertEqual(fields, [])

    def test_stderr_byte_difference(self):
        zig, blood, fields = self.run_pair('printf "%s" "$PWD" >&2', 'printf "%s " "$PWD" >&2')
        self.assertEqual(blood["stderr"], zig["stderr"] + b" ")
        self.assertEqual(fields, ["stderr"])

    def test_scan_rejects_even_identical_writes(self):
        with self.assertRaisesRegex(cli.parity.InvalidRun, "oracle read-only command wrote"):
            self.run_pair("touch output", "touch output", "scan")
        with self.assertRaisesRegex(cli.parity.InvalidRun, "candidate read-only command wrote"):
            self.run_pair(":", "touch output", "scan --format json")
        with self.assertRaisesRegex(cli.parity.InvalidRun, "candidate read-only command wrote"):
            self.run_pair(":", "rm dist/last-good-sentinel", "validate")

    def test_scan_io_failure_probes_cover_formats_and_paths(self):
        probes = cli.PROBES["valid"]
        for probe in ("scan --input missing", "scan --input content/trunk-root.md",
                      "scan --input missing --textile", "scan --input missing --cooklang",
                      'scan --input missing"quoted'):
            self.assertIn(probe, probes)

    def test_version_and_build_info_matchers(self):
        self.assertTrue(cli.version_match(b"boris/2026.12.3\n", b"boris/0.1.1\n"))
        self.assertFalse(cli.version_match(b"boris/2026.12.3\n", b"boris/0.1.1"))
        self.assertFalse(cli.version_match(b"boris/2026.12.3\n", b"0.1.1\n"))
        zig_info = b'{"format": "boris-build-info", "schemaVersion": "1", "version": "boris/2026.12.3", "vcsRevision": ""}\n'
        blood_empty = b'{"format": "boris-build-info", "schemaVersion": "1", "version": "boris/0.1.1", "vcsRevision": ""}\n'
        blood_sha = (
            b'{"format": "boris-build-info", "schemaVersion": "1", '
            b'"version": "boris/0.1.1", "vcsRevision": "0dd0f6d0711606497356914286f134852afcfe09"}\n'
        )
        blood_bad_sha = b'{"format": "boris-build-info", "schemaVersion": "1", "version": "boris/0.1.1", "vcsRevision": "not-a-sha"}\n'
        blood_extra = b'{"format": "boris-build-info", "schemaVersion": "1", "version": "boris/0.1.1", "vcsRevision": "", "extra": 1}\n'
        self.assertTrue(cli.build_info_match(zig_info, blood_empty))
        self.assertTrue(cli.build_info_match(zig_info, blood_sha))
        self.assertFalse(cli.build_info_match(zig_info, blood_bad_sha))
        self.assertFalse(cli.build_info_match(zig_info, blood_extra))

    def test_reviewed_gaps_and_drift(self):
        reviewed = cli.MATRIX.read_text()
        argv = ["inventory", "--oracle", ".", "--candidate", ".", "--corpus", "."]
        for mode, observed, status in (([], reviewed, 0), (["--strict"], reviewed, 1),
                                       ([], reviewed.replace("match", "tree", 1), 1),
                                       ([], reviewed.rsplit("\n", 2)[0], 1)):
            with patch.object(sys, "argv", argv + mode), patch.object(
                    cli, "inventory", return_value=(observed, 1)), contextlib.redirect_stdout(
                    io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(), status)


if __name__ == "__main__":
    unittest.main()
