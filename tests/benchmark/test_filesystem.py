import json
from pathlib import Path
import plistlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import benchmark_filesystem as fs
import benchmark_release as release
import benchmark_gate as gate


class FilesystemTests(unittest.TestCase):
    def test_linux_nested_mount_and_escapes(self):
        lines = ('1 0 8:1 / / rw - ext4 /dev/a rw\n'
                 '2 1 8:2 / /fixture/bench\\040area rw - xfs /dev/b rw\n'
                 '3 2 0:44 / /fixture/bench\\040area/nested rw - nfs host:/share rw\n')
        self.assertEqual(fs.linux_mount('/fixture/bench area/nested/test', lines), ('0:44', 'nfs'))
        self.assertEqual(fs.linux_mount('/fixture/bench area/other', lines), ('8:2', 'xfs'))
        self.assertEqual(fs.linux_mount('/fixture/bench area2', lines), ('8:1', 'ext4'))
        self.assertEqual(fs.unescape_mount(r'/a\134b\040c'), '/a\\b c')
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            fs.linux_mount('/fixture/bench area/other', lines + '4 1 8:3 / /fixture/bench\\040area rw - ext4 /dev/c rw\n')

    def test_linux_alternate_root_and_rotational(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            area = root / 'different tmp'; area.mkdir()
            mountinfo = root / 'mountinfo'
            mountinfo.write_text('1 0 8:9 / ' + str(area).replace(' ', r'\040') + ' rw - ext4 /dev/x rw\n')
            block = root / 'block' / '8:9' / 'queue'; block.mkdir(parents=True)
            (block / 'rotational').write_text('1\n')
            result = fs.observe(area, 'Linux', mountinfo=mountinfo, sys_block=root / 'block')
            self.assertEqual(result, {'filesystem': 'ext4', 'local': None, 'rotational': True})
            self.assertNotIn(str(area), json.dumps(result))
            (block.parent / 'slaves').mkdir()
            (block.parent / 'slaves/device').touch()
            self.assertIsNone(fs.observe(area, 'Linux', mountinfo=mountinfo, sys_block=root / 'block')['rotational'])
            (block.parent / 'slaves/device').unlink()
            (block / 'rotational').unlink()
            self.assertIsNone(fs.observe(area, 'Linux', mountinfo=mountinfo, sys_block=root / 'block')['rotational'])
            virtual = root / 'virtual/block/device/queue'
            virtual.mkdir(parents=True)
            (virtual / 'rotational').write_text('0')
            shutil.rmtree(block.parent)
            (root / 'block/8:9').symlink_to(virtual.parent, target_is_directory=True)
            self.assertIsNone(fs.observe(area, 'Linux', mountinfo=mountinfo, sys_block=root / 'block')['rotational'])

    def test_macos_df_spaces_and_storage(self):
        self.assertEqual(fs.darwin_df_mount('header\n/dev/disk 100 10 90 10% /Volumes/My Drive\n'), ('/dev/disk', '/Volumes/My Drive'))
        payload = plistlib.dumps({'FilesystemType': 'apfs', 'Internal': True, 'SolidState': True})
        with mock.patch.object(fs.subprocess, 'check_output', side_effect=['header\n/dev/disk 100 10 90 10% /Volumes/My Drive\n', payload]):
            result = fs.observe('/some path', 'Darwin')
        self.assertEqual(result, {'filesystem': 'apfs', 'local': True, 'rotational': False})
        self.assertNotIn('some path', json.dumps(result))
        for info, expected in (({'SolidState': False}, None),
                               ({'SolidState': False, 'VirtualOrPhysical': 'Physical'}, True)):
            with mock.patch.object(fs.subprocess, 'check_output', side_effect=['h\n/dev/disk 100 10 90 10% /\n', plistlib.dumps(info)]):
                self.assertEqual(fs.observe('/path', 'Darwin')['rotational'], expected)

    def test_storage_is_descriptive_but_malformed_observations_fail(self):
        for system, name in [('Darwin', 'hfs'), ('Linux', 'xfs')]:
            for storage in ({'filesystem': name}, {'local': False}, {'rotational': True}):
                self.assertEqual(release.screen_host({'system': system, 'build_filesystem': storage})['status'], 'unverified')
            self.assertEqual(release.screen_host({'system': system, 'build_filesystem': {}})['status'], 'unverified')
            self.assertEqual(release.screen_host({'system': system, 'build_filesystem': 'invalid'})['status'], 'ineligible')
            self.assertEqual(release.screen_host({'system': system, 'build_filesystem': {'filesystem': 'apfs' if system == 'Darwin' else 'ext4', 'local': True, 'rotational': False}})['status'], 'unverified')

    def test_suite_screen_is_recomputed(self):
        data = {'fixtures': {'pinned': {'cold': {'verdict': 'pass'}}}, 'host_screen': {'status': 'ineligible', 'reasons': ['invalid build filesystem observation']}}
        with mock.patch.object(gate, 'validate_suite', return_value=data):
            result = gate.suite_verdict({'linux-x86_64': {'pinned': 'a', 'generated': 'b'}}, 'sha')
        self.assertEqual(result['verdict'], 'fail')
        self.assertEqual(result['platforms']['linux-x86_64']['host_screen']['status'], 'ineligible')
        self.assertEqual(result['qualification'], 'pending')

if __name__ == '__main__':
    unittest.main()
