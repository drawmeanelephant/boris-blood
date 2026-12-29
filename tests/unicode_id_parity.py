"""Compare portable ID collision behavior with the pinned Zig oracle.

Usage: python3 tests/unicode_id_parity.py --corpus EXPORT --oracle BIN --candidate BIN
The fixture uses ASCII source filenames so normalizing filesystems cannot alter IDs.
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile


def snapshot(path):
    return {str(p.relative_to(path)): (None if p.is_dir() else p.read_bytes())
            for p in sorted(path.rglob('*'))}


def run(binary, root, command):
    result = subprocess.run([str(binary), *command], cwd=root, capture_output=True)
    return result.returncode, result.stdout, result.stderr, snapshot(root / 'dist')


def exercise(binary, root, corpus, pair, distinct=False):
    root.mkdir()
    (root / 'content').mkdir()
    shutil.copytree(corpus / 'themes', root / 'themes')
    shutil.copytree(corpus / 'static', root / 'static')
    for filename, entity_id in pair:
        (root / 'content' / filename).write_bytes(
            ('---\nid: ' + entity_id + '\n---\n# Page\n').encode('utf-8'))
    (root / 'dist').mkdir()
    (root / 'dist' / 'last-good').write_bytes(b'last-good\n')
    before = snapshot(root / 'dist')
    validation = run(binary, root, ['validate'])
    if validation[3] != before:
        raise AssertionError(f'{binary}: validation changed output')
    if validation[0] != (0 if distinct else 1):
        raise AssertionError(f'{binary}: unexpected validation exit {validation[0]}')
    if distinct:
        return validation
    check = run(binary, root, ['check'])
    ir = run(binary, root, ['--out', 'ir', '--no-rag'])
    build = run(binary, root, ['build', '--quiet'])
    if build[0] != 1 or build[3] != before:
        raise AssertionError(f'{binary}: failed build did not preserve output: exit {build[0]}')
    return validation, check, ir, build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('corpus', 'oracle', 'candidate'):
        parser.add_argument('--' + name, required=True, type=Path)
    args = parser.parse_args()
    cases = [
        ('ascii-case', [('lower.md', 'guides/intro'), ('upper.md', 'GUIDES/INTRO')], False),
        ('case', [('lower.md', '\u00e5'), ('upper.md', '\u00c5')], False),
        ('canonical', [('nfc.md', 'caf\u00e9'), ('nfd.md', 'cafe\u0301')], False),
        ('distinct-case', [('lower.md', '\u00e5'), ('upper.md', '\u00e4')], True),
        ('distinct-accent', [('nfc.md', 'caf\u00e9'), ('nfd.md', 'caf\u00e8')], True),
        ('multi-fold', [('a.md', 'Straße'), ('b.md', 'STRASSE')], False),
        ('hangul', [('a.md', '가'), ('b.md', '가')], False),
        ('combining-order', [('a.md', 'á̧'), ('b.md', 'á̧')], False),
        ('distinct-turkic', [('a.md', 'İ'), ('b.md', 'i')], True),
    ]
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        failures = []
        for name, pair, distinct in cases:
            try:
                expected = exercise(args.oracle.resolve(), root / 'oracle', args.corpus.resolve(), pair, distinct)
                actual = exercise(args.candidate.resolve(), root / 'candidate', args.corpus.resolve(), pair, distinct)
                if expected != actual:
                    raise AssertionError(f'oracle {expected!r}, candidate {actual!r}')
                print(f'{name}: matched')
            except AssertionError as error:
                failures.append(name)
                print(f'{name}: {error}')
            finally:
                shutil.rmtree(root / 'oracle', ignore_errors=True)
                shutil.rmtree(root / 'candidate', ignore_errors=True)
        if failures:
            raise SystemExit('Differences: ' + ', '.join(failures))


if __name__ == '__main__':
    main()
