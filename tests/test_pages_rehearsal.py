import json
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/pages_rehearsal.py'


class PagesRehearsalTests(unittest.TestCase):
    def run_probe(self, root, output, binary):
        return subprocess.run(['python3', str(SCRIPT), '--oracle-root', str(root), '--oracle', str(binary),
                               '--candidate', str(binary), '--evidence', str(output)], capture_output=True)

    def test_existing_output_is_not_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / 'evidence'
            output.mkdir()
            sentinel = output / 'work-site'
            sentinel.mkdir()
            (sentinel / 'keep').write_text('unchanged')
            result = self.run_probe(root, output, root / 'unused')
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((sentinel / 'keep').read_text(), 'unchanged')

    def test_missing_generated_outputs_fail_even_when_both_omit_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('content', 'themes', 'static'):
                (root / name).mkdir()
            binary = root / 'fake'
            binary.write_text('#!/bin/sh\nexit 0\n')
            binary.chmod(0o755)
            output = root / 'evidence'
            result = self.run_probe(root, output, binary)
            self.assertNotEqual(result.returncode, 0)
            differences = json.loads((output / 'differences.json').read_text())
            self.assertIn('oracle/missing proof/checks.json', differences)
            self.assertIn('candidate/missing ir/graph.json', differences)


if __name__ == '__main__':
    unittest.main()
