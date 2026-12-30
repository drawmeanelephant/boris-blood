import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import benchmark_gate as gate


class SuiteBuildTests(unittest.TestCase):
    def test_suite_build_records_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for engine in ('zig', 'blood'):
                p = root / 'builds' / engine
                p.mkdir(parents=True)
                (p / 'build.json').write_text(engine)
            meta = {'build_records': True, 'candidate_sha': 'a' * 40, 'oracle_revision': 'b' * 40,
                    'blood_toolchain': 'blood 0.0.25', 'zig_toolchain': '0.17.1',
                    'build_record_sha256': {e: gate.digest(root / 'builds' / e / 'build.json') for e in ('zig', 'blood')},
                    'binaries': {e: {'sha256': 'c' * 64} for e in ('zig', 'blood')}}
            env = {'PATH': '/bin', 'LC_ALL': 'C', 'HOME': 'temporary empty directory', 'TMPDIR': 'temporary directory'}
            def record(engine):
                return {'source_revision': meta['candidate_sha' if engine == 'blood' else 'oracle_revision'],
                        'source_tree': 'd'*40, 'source_tar_sha256': 'e'*64, 'artifact_sha256': 'c'*64,
                        'build_tool_sha256': 'f'*64, 'tool_version': meta[engine+'_toolchain'],
                        'argv': ['/usr/bin/'+engine] + (['build','boris.main','--release'] if engine=='blood' else ['build','-Doptimize=ReleaseSafe']),
                        'artifact_path': 'out/boris', 'environment': env}
            good = {e: record(e) for e in ('zig','blood')}
            def run(records, metadata=meta):
                with mock.patch.object(gate, 'verify', side_effect=lambda p, *_: records[p.name]):
                    return gate.suite_build_records(root, metadata)
            self.assertEqual(run(good), good)
            explicit = copy.deepcopy(good)
            explicit['blood']['argv'].extend(['-o', 'out/boris'])
            self.assertEqual(run(explicit), explicit)
            explicit['blood']['argv'][-1] = 'other'
            with self.assertRaisesRegex(ValueError, 'command mismatch'):
                run(explicit)
            swapped = {'blood': good['zig'], 'zig': good['blood']}
            with self.assertRaisesRegex(ValueError, 'command mismatch'):
                run(swapped)
            missing = copy.deepcopy(meta)
            missing['build_records'] = False
            with self.assertRaisesRegex(ValueError, 'requires both'): run(good, missing)
            for engine, key, value in [('blood','argv',['/usr/bin/blood','build','boris.main']),
                                       ('zig','argv',['/usr/bin/zig','build','-Doptimize=ReleaseFast']),
                                       ('zig','argv',['/usr/bin/blood','build','-Doptimize=ReleaseSafe']),
                                       ('blood','tool_version','different'),
                                       ('zig','source_tree','bad'),
                                       ('blood','artifact_sha256','a'*64),
                                       ('zig','environment',{'LC_ALL':'C'})]:
                changed = copy.deepcopy(good); changed[engine][key] = value
                with self.subTest(engine=engine,key=key,value=value), self.assertRaises(ValueError): run(changed)
            changed = copy.deepcopy(meta); changed['build_record_sha256']['blood'] = '0'*64
            with self.assertRaisesRegex(ValueError, 'changed'): run(good, changed)
            with self.assertRaises((KeyError, OSError)):
                (root / 'builds/zig/build.json').unlink(); run(good)

if __name__ == '__main__': unittest.main()
