#!/usr/bin/env python3
"""Compare init behavior in disposable workspaces against a Zig oracle."""
import argparse
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

import cli_inventory

TYPES = ('docs', 'garden', 'cookbook', 'blog', 'textile', 'photo-gallery')
COUNTS = (3, 5, 4, 7, 3, 3)


def tree(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def command(binary, cwd, *args):
    return subprocess.run(['boris', 'init', *args], executable=str(binary), cwd=cwd, capture_output=True)


def compare(left, right, label):
    for field in ('returncode', 'stdout', 'stderr'):
        if getattr(left, field) != getattr(right, field):
            raise AssertionError(f'{label}: {field} differs: {getattr(left, field)!r} vs {getattr(right, field)!r}')


def compare_profiles(zig, blood, cwd, report, kind):
    # Reuse the same absolute path so diagnostics are compared byte for byte.
    site = cwd / 'site'
    starter = tree(site)
    commands = [shlex.split(line) for line in report.decode().splitlines()
                if line.strip().startswith(('boris build --profile ', 'boris validate --profile '))]
    if [cmd[1] for cmd in commands] != ['build', 'validate']:
        raise AssertionError(f'{kind}: missing next steps')
    outputs = []
    for binary in (zig, blood):
        runs = []
        for argv in commands:
            before = tree(site)
            result = subprocess.run(argv, executable=str(binary), cwd=cwd, capture_output=True, timeout=60)
            if result.returncode:
                raise AssertionError(f'{kind}: {argv} failed: {result.stderr!r}')
            if argv[1] == 'validate' and tree(site) != before:
                raise AssertionError(f'{kind}: validation changed the site')
            runs.append(result)
        dist = tree(site / 'dist')
        if 'index.html' not in dist:
            raise AssertionError(f'{kind}: missing output')
        outputs.append((runs, dist))
        shutil.rmtree(site / 'dist')
        if tree(site) != starter:
            raise AssertionError(f'{kind}: modified starter')
    for left, right in zip(outputs[0][0], outputs[1][0]):
        compare(left, right, f'{kind} {left.args}')
    left, right = (output[1] for output in outputs)
    different = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
    if different:
        raise AssertionError(f'{kind}: dist differs: {different}')
    print(f'{kind}: advertised build and validate match ({len(left)} output files)')


def compare_probe_failures(zig, blood, root):
    for case, target, error in [('inside', 'alias/site', 'AssetSymlink'),
                                ('outside', 'alias/site', 'AssetSymlink'),
                                ('drive', 'a:b', 'InvalidLayoutPath'),
                                ('backslash', r'bad\name', 'FileNotFound')]:
        results = []
        for n, binary in enumerate((zig, blood)):
            cwd = root / f'probe-{case}-{n}' / 'cwd'
            cwd.mkdir(parents=True)
            parent = (cwd.parent if case == 'outside' else cwd) / 'real'
            parent.mkdir()
            (parent / 'marker').write_bytes(b'keep')
            (cwd / 'alias').symlink_to(parent, target_is_directory=True)
            result = command(binary, cwd, target, '--quiet')
            results.append(result)
            if result.returncode != 1 or f'({error})'.encode() not in result.stderr:
                raise AssertionError(f'{case}: unexpected probe result {result.stderr!r}')
            if (cwd / target).exists() or tree(parent) != {'marker': b'keep'} or not (cwd / 'alias').is_symlink():
                raise AssertionError(f'{case}: incomplete rollback or damaged parent')
        compare(*results, f'probe {case}')
    print('symlinked parents and layout probe failures match')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('zig', type=Path)
    parser.add_argument('blood', type=Path)
    args = parser.parse_args()
    zig, blood = (p.resolve(strict=True) for p in (args.zig, args.blood))
    for binary in (zig, blood):
        if not binary.is_file():
            raise SystemExit(f'not a binary file: {binary}')
    with tempfile.TemporaryDirectory(prefix='boris-init-parity-') as tmp:
        root = Path(tmp)
        compare_probe_failures(zig, blood, root)
        docs_tree = None
        for kind, count in zip(TYPES, COUNTS):
            for quiet in (False, True):
                dirs = [root / f'{kind}-{quiet}-{n}' for n in range(2)]
                for d in dirs:
                    d.mkdir()
                argv = ['site', '--type', kind] + (['--quiet'] if quiet else [])
                results = [command(exe, d, *argv) for exe, d in zip((zig, blood), dirs)]
                compare(*results, f'{kind} quiet={quiet}')
                if results[0].returncode != 0:
                    raise AssertionError(f'{kind}: failed: {results[0].stderr!r}')
                if not quiet and f'verified: starter compiled {count} page(s)'.encode() not in results[0].stderr:
                    raise AssertionError(f'{kind}: missing verified report')
                left, right = [tree(d / 'site') for d in dirs]
                different = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
                if different or any('.boris-init-probe' in k for k in left.keys() | right.keys()):
                    raise AssertionError(f'{kind}: mismatching or leftover probe files: {different}')
                if not quiet:
                    compare_profiles(zig, blood, dirs[1], results[1].stderr, kind)
                if kind == 'docs':
                    docs_tree = left
            print(f'{kind}: quiet and verified runs match ({len(left)} files)')
        for index, argv in enumerate((['--help'], ['--bad'], ['--type'], ['--type=nope'], ['one', 'two'], ['--type', 'docs', '--type', 'blog'], ['--quiet', '--quiet'], ['site with spaces'])):
            dirs = [root / f'args-{index}-{n}' for n in range(2)]
            for d in dirs:
                d.mkdir()
            compare(*(command(exe, d, *argv) for exe, d in zip((zig, blood), dirs)), f'arguments {argv}')
        for situation in ('outside', 'marker', 'lock'):
            dirs = [root / f'{situation}-{n}' for n in range(2)]
            for d in dirs:
                (d / 'cwd').mkdir(parents=True)
                if situation == 'outside':
                    continue
                (d / 'cwd' / 'site').mkdir()
                (d / 'cwd' / 'site' / ('marker' if situation == 'marker' else '.boris-init.lock')).write_bytes(b'preserve\0this')
            argv = ['../site'] if situation == 'outside' else ['site']
            before = [tree(d / 'cwd' / 'site') for d in dirs] if situation != 'outside' else None
            results = [command(exe, d / 'cwd', *argv) for exe, d in zip((zig, blood), dirs)]
            compare(*results, situation)
            if situation == 'outside':
                if results[0].returncode != 0 or b'skipped the starter compile probe' not in results[0].stderr:
                    raise AssertionError('outside: skip was not reported')
                if tree(dirs[0] / 'site') != tree(dirs[1] / 'site'):
                    raise AssertionError('outside: trees differ')
            elif results[0].returncode != 2 or any(tree(d / 'cwd' / 'site') != t for d, t in zip(dirs, before)):
                raise AssertionError(f'{situation}: refusal changed content')
        for binary in (zig, blood):
            cwd = root / ('race-zig' if binary == zig else 'race-blood')
            cwd.mkdir()
            procs = [subprocess.Popen(['boris', 'init', 'site', '--quiet'], executable=str(binary), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
            for p in procs:
                p.communicate(timeout=60)
            if sorted(p.returncode for p in procs) != [0, 2] or tree(cwd / 'site') != docs_tree:
                raise AssertionError(f'{binary}: race failed or winner tree was changed')
        # A failed success report must not roll back the completed starter.
        for n, exe in enumerate((zig, blood)):
            d = root / f'closed-report-{n}'
            d.mkdir()
            with open('/dev/null', 'rb') as bad_stderr:
                result = subprocess.run(['boris', 'init', 'site'], executable=str(exe), cwd=d,
                                        stdout=subprocess.PIPE, stderr=bad_stderr)
            if result.returncode != 0 or tree(d / 'site') != docs_tree:
                raise AssertionError(f'{exe}: failed report discarded starter or changed exit code')
        # Review regressions: exact diagnostics and filesystem effects.
        for argv in (['--version'], ['-V'], ['--build-info']):
            dirs = [root / f'info-{len(list(root.iterdir()))}-{n}' for n in range(2)]
            for d in dirs:
                d.mkdir()
            left, right = (command(exe, d, *argv) for exe, d in zip((zig, blood), dirs))
            for field in ('returncode', 'stderr'):
                if getattr(left, field) != getattr(right, field):
                    raise AssertionError(f'info {argv}: {field} differs: {getattr(left, field)!r} vs {getattr(right, field)!r}')
            matcher = cli_inventory.build_info_match if argv == ['--build-info'] else cli_inventory.version_match
            if not matcher(left.stdout, right.stdout):
                raise AssertionError(f'info {argv}: stdout schema mismatch: {left.stdout!r} vs {right.stdout!r}')
        for argv in (['--type='], ['--type', '']):
            dirs = [root / f'info-{len(list(root.iterdir()))}-{n}' for n in range(2)]
            for d in dirs:
                d.mkdir()
            compare(*(command(exe, d, *argv) for exe, d in zip((zig, blood), dirs)), f'info {argv}')
        for label, setup, argv in (
            ('symlink-target', 'symlink', ['site', '--quiet']),
            ('long-target', 'long', ['site', '--quiet']),
            ('readonly-target', 'readonly', ['site', '--quiet']),
            ('dotdot-target', 'dotdot', ['../site']),
        ):
            dirs = [root / f'{label}-{n}' for n in range(2)]
            for d in dirs:
                (d / 'cwd').mkdir(parents=True)
                if setup == 'symlink':
                    (d / 'real').mkdir()
                    (d / 'cwd' / 'site').symlink_to(d / 'real', target_is_directory=True)
                elif setup == 'long':
                    argv = ['a' * 256, '--quiet']
                elif setup == 'readonly':
                    (d / 'cwd' / 'site').mkdir()
                    (d / 'cwd' / 'site').chmod(0o555)
            results = [command(exe, d / 'cwd', *argv) for exe, d in zip((zig, blood), dirs)]
            if setup == 'readonly':
                for d in dirs:
                    (d / 'cwd' / 'site').chmod(0o755)
            compare(*results, label)
            if setup == 'symlink' and any(any((d / 'real').iterdir()) for d in dirs):
                raise AssertionError(f'{label}: symlink destination was modified')
            if setup == 'dotdot':
                for d, result in zip(dirs, results):
                    target = d / 'site'
                    if not target.is_dir():
                        raise AssertionError(f'{label}: target missing')
                    if b'verified:' in result.stderr or b'skipped the starter compile probe' not in result.stderr:
                        raise AssertionError(f'{label}: wrong probe disposition: {result.stderr!r}')
        print('outside target, refusals, and competing initializers match')


if __name__ == '__main__':
    main()
