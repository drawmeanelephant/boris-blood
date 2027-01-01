"""Stage workflow dispatch evidence outside the measured Git checkout."""
import base64
import os
from pathlib import Path
import sys


def stage_verdict(output, path, encoded):
    if bool(path) == bool(encoded):
        raise ValueError('provide exactly one qualification verdict path or base64 input')
    if encoded:
        data = base64.b64decode(encoded, validate=True)
    else:
        source = Path(path)
        if (source.is_absolute() or source.is_symlink() or not source.is_file()
                or not source.resolve().is_relative_to(Path.cwd())):
            raise ValueError('expected a repository-relative verdict file')
        data = source.read_bytes()
    with output.open('xb') as f:
        f.write(data)


if __name__ == '__main__':
    stage_verdict(Path(sys.argv[1]), os.environ.get('QUALIFICATION_VERDICT_PATH'),
                  os.environ.get('QUALIFICATION_VERDICT_BASE64'))
