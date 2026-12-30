import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import benchmark_release as release

CHILD = '''
import sys, types
sys.path.insert(0, sys.argv[1])
import benchmark_release as b
b.pwd.getpwuid = lambda uid: types.SimpleNamespace(pw_dir=sys.argv[2])
with b.collector_lock():
 print('locked', flush=True)
 sys.stdin.read(1)
'''


class CollectorLockTests(unittest.TestCase):
    def test_real_process_contention_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            home = root / 'home'; home.mkdir()
            a = root / 'a'; a.mkdir()
            b = root / 'b'; b.mkdir()
            env1 = dict(os.environ, TMPDIR=str(a), HOME=str(a))
            env2 = dict(os.environ, TMPDIR=str(b), HOME=str(b))
            def child(env):
                return subprocess.Popen([sys.executable, '-B', '-c', CHILD, str(SCRIPTS), str(home)],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
            first = child(env1)
            try:
                self.assertEqual(first.stdout.readline().strip(), 'locked')
                second = child(env2)
                _, stderr = second.communicate(timeout=15)
                self.assertNotEqual(second.returncode, 0)
                self.assertIn('another benchmark collector', stderr)
                archive = root / 'archive'; archive.mkdir()
                status = archive / 'collection-status.json'; status.write_text('unchanged')
                with mock.patch.object(release.pwd, 'getpwuid', return_value=type('Account', (), {'pw_dir': str(home)})()), mock.patch.object(release, '_collect') as work:
                    with self.assertRaisesRegex(ValueError, 'another benchmark collector'):
                        release.collect(type('Args', (), {'archive': archive})())
                    work.assert_not_called()
                    self.assertEqual(status.read_text(), 'unchanged')
                first.stdin.write('x'); first.stdin.flush()
                self.assertEqual(first.wait(timeout=15), 0)
                third = child(env2)
                self.assertEqual(third.stdout.readline().strip(), 'locked')
                third.kill(); third.communicate(timeout=15)
                fourth = child(env1)
                self.assertEqual(fourth.stdout.readline().strip(), 'locked')
                fourth.stdin.write('x'); fourth.stdin.flush()
                self.assertEqual(fourth.wait(timeout=15), 0)
                fourth.stdout.close(); fourth.stderr.close(); fourth.stdin.close()
                third.stdout.close(); third.stderr.close(); third.stdin.close()
            finally:
                if first.poll() is None:
                    first.kill(); first.wait()
                first.stdin.close(); first.stdout.close(); first.stderr.close()

    def test_lock_releases_after_exception(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(release.pwd, 'getpwuid', return_value=type('Account', (), {'pw_dir': tmp})()):
            with self.assertRaisesRegex(RuntimeError, 'stop'):
                with release.collector_lock():
                    raise RuntimeError('stop')
            with release.collector_lock():
                pass

    def test_rejects_nonprivate_and_symlink_lock_paths(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(release.pwd, 'getpwuid', return_value=type('Account', (), {'pw_dir': tmp})()):
            directory = Path(tmp) / '.boris-benchmark-lock'
            directory.mkdir(mode=0o755)
            directory.chmod(0o755)
            with self.assertRaisesRegex(ValueError, 'not private'):
                with release.collector_lock(): pass
            directory.chmod(0o700)
            (directory / 'collector.lock').symlink_to(Path(tmp) / 'outside')
            with self.assertRaises(OSError):
                with release.collector_lock(): pass
            self.assertFalse((Path(tmp) / 'outside').exists())

if __name__ == '__main__': unittest.main()
