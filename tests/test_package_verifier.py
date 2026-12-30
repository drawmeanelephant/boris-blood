import importlib.util
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('verify_package', Path(__file__).resolve().parents[1] / 'scripts/verify_package.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


class PackageVerificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.archive = self.root / 'package.tar.gz'
        self.baseline = self.root / 'baseline.json'
        self.baseline.write_text('{}')

    def tearDown(self):
        self.tmp.cleanup()

    def tar(self, name, content):
        with tarfile.open(self.archive, 'w:gz') as tar:
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
        return v.digest(self.archive.read_bytes())

    @patch.object(v.shutil, 'which', return_value='/opt/bin/zig')
    def test_native_zig_rejected_before_read(self, _):
        with self.assertRaisesRegex(RuntimeError, 'native PATH'):
            v.verify(self.archive, 'x', self.baseline)

    @patch.object(v.shutil, 'which', return_value=None)
    def test_modified_transfer_rejected(self, _):
        self.archive.write_bytes(b'changed')
        with self.assertRaisesRegex(RuntimeError, 'checksum mismatch'):
            v.verify(self.archive, v.digest(b'original'), self.baseline)

    @patch.object(v.shutil, 'which', return_value=None)
    def test_path_escape_rejected(self, _):
        checksum = self.tar('../escape', b'bad')
        with self.assertRaisesRegex(RuntimeError, 'unsafe archive'):
            v.verify(self.archive, checksum, self.baseline)

    @patch.object(v.shutil, 'which', return_value=None)
    def test_packaged_inventory_rejected(self, _):
        payload = json.dumps({'files_sha256': {'boris': 'incorrect'}}).encode()
        checksum = self.tar('package/provenance.json', payload)
        with self.assertRaisesRegex(RuntimeError, 'inventory mismatch'):
            v.verify(self.archive, checksum, self.baseline)


if __name__ == '__main__':
    unittest.main()
