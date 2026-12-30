import json
import os
import platform
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import benchmark_release as bench


class RuntimeEnvironmentTests(unittest.TestCase):
    def test_ambient_values_excluded_and_private_directories_fresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / 'fake'
            binary.write_text(f'#!{sys.executable}\n' + 'import json, os\nfrom pathlib import Path\nhome=Path(os.environ["HOME"])\nassert not list(home.iterdir())\n(home/"marker").write_text("x")\nprint(json.dumps(dict(os.environ), sort_keys=True))\n')
            binary.chmod(0o755)
            site = root / 'site'; site.mkdir()
            with mock.patch.dict(os.environ, {'SECRET_FOR_TEST': 'private-token', 'LANG': 'invalid', 'LD_PRELOAD': 'hostile', 'BLOOD_OVERRIDE': 'hostile'}, clear=False):
                for n in range(2):
                    log = root / f'log{n}'
                    result = bench.run(binary, site, bool(n), log, root / 'runtime')
                    self.assertTrue(result['success'])
                    self.assertEqual(result['environment'], bench.RUNTIME_SETTINGS)
                    output = (log / 'stdout').read_text()
                    self.assertNotIn('private-token', output)
                    env = json.loads(output)
                    extras = set(env) - set(bench.RUNTIME_SETTINGS)
                    self.assertLessEqual(extras, {'__CF_USER_TEXT_ENCODING'} if platform.system() == 'Darwin' else set())
                    self.assertEqual(env['LC_ALL'], 'C')
                    self.assertEqual(env['HOME'], str(root / 'runtime/home'))
                    self.assertFalse((root / 'runtime').exists())
                    self.assertNotIn(str(root), json.dumps(result['environment']))

if __name__ == '__main__': unittest.main()
