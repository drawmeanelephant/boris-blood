#!/usr/bin/env python3
"""Record repeated concurrent-failure behavior against a pinned Zig executable."""
import argparse
import base64
from collections import Counter
import hashlib
import json
import platform
from pathlib import Path
import subprocess
import tempfile


def output_tree(root):
    # Include directories and every byte outside the input and layout, including
    # any leftover staging trees; comparisons below use bytes, not digests.
    tree = {}
    for p in sorted(root.rglob('*')):
        rel = p.relative_to(root)
        if rel.parts[0] == 'content' or rel.as_posix() == 'layout.html':
            continue
        if p.is_symlink():
            tree[rel.as_posix()] = ('symlink', str(p.readlink()).encode())
        elif p.is_dir():
            tree[rel.as_posix()] = ('dir', b'')
        elif p.is_file():
            tree[rel.as_posix()] = ('file', p.read_bytes())
    return tree


def snapshot(tree):
    return [{'path': path, 'type': kind, 'size': len(data),
             'sha256': hashlib.sha256(data).hexdigest()}
            for path, (kind, data) in sorted(tree.items())]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--oracle', required=True)
    ap.add_argument('--candidate', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--trials', type=int, default=30)
    args = ap.parse_args()
    if args.trials < 1:
        ap.error('--trials must be positive')
    report = {'platform': platform.platform(), 'machine': platform.machine(),
              'trials': args.trials, 'executables': {}, 'scenarios': []}
    for label, binary in [('oracle', args.oracle), ('candidate', args.candidate)]:
        executable = str(Path(binary).resolve())
        version = subprocess.run([executable, '--version'], capture_output=True, check=True)
        report['executables'][label] = {
            'version_base64': base64.b64encode(version.stdout).decode(),
            'sha256': hashlib.sha256(Path(executable).read_bytes()).hexdigest(),
        }
        for incremental in (False, True):
            for quiet in (False, True):
                for jobs in (1, 4):
                    with tempfile.TemporaryDirectory(prefix='boris-jobs-failure-') as temp:
                        root = Path(temp)
                        (root / 'content').mkdir()
                        (root / 'layout.html').write_text('{{content}}')
                        for name in 'abcdef':
                            (root / 'content' / f'{name}.md').write_text(f'# {name.upper()}\n\nValid.\n')
                        command = [executable, 'build', '--input', 'content', '--html-dir', 'dist',
                                   '--html-layout', 'layout.html', '--target-profile', 'default=xhtml',
                                   '--jobs', str(jobs)]
                        if incremental:
                            command.append('--incremental')
                        if quiet:
                            command.append('--quiet')
                        initial = subprocess.run(command, cwd=root, capture_output=True, check=False)
                        if initial.returncode != 0:
                            raise RuntimeError(f'{label} initial build failed: {initial.stderr!r}')
                        (root / 'dist' / 'sentinel.bin').write_bytes(b'prior\x00tree\n')
                        before = output_tree(root)
                        for name in 'bcd':
                            (root / 'content' / f'{name}.md').write_text(f'# {name.upper()}\n\n<div>raw</div>\n')
                        variants = Counter()
                        for _ in range(args.trials):
                            result = subprocess.run(command, cwd=root, capture_output=True, check=False)
                            if result.returncode != 1:
                                raise AssertionError((label, jobs, incremental, quiet, result.returncode, result.stderr))
                            if output_tree(root) != before:
                                raise AssertionError((label, jobs, incremental, quiet, 'output tree changed'))
                            variants[(result.returncode, result.stdout, result.stderr)] += 1
                        if label == 'candidate' and len(variants) != 1:
                            raise AssertionError((label, jobs, incremental, quiet, 'diagnostics changed'))
                        observations = [
                            {'count': count, 'exit': code,
                             'stdout_base64': base64.b64encode(stdout).decode(),
                             'stderr_base64': base64.b64encode(stderr).decode(),
                             'stderr_text': stderr.decode('utf-8', errors='backslashreplace')}
                            for (code, stdout, stderr), count in sorted(variants.items())
                        ]
                        report['scenarios'].append({'implementation': label, 'jobs': jobs,
                                                    'incremental': incremental, 'quiet': quiet,
                                                    'output_unchanged': True,
                                                    'prior_output': snapshot(before),
                                                    'observations': observations})
                        print(label, f'jobs={jobs}', f'incremental={incremental}',
                              f'quiet={quiet}', f'variants={len(variants)}', flush=True)
    Path(args.out).write_text(json.dumps(report, indent=2, ensure_ascii=True) + '\n')


if __name__ == '__main__':
    main()
