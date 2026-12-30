#!/usr/bin/env python3
"""Compare serial and bounded page workers with a pinned Boris oracle."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile


def late_failure(binaries):
    with tempfile.TemporaryDirectory(prefix='boris-late-jobs-') as temp:
        root = Path(temp)
        (root / 'content').mkdir()
        (root / 'layout.html').write_text('{{content}}')
        def run(binary, incremental):
            cmd = [binary, 'build', '--input', 'content', '--html-dir', 'dist',
                   '--html-layout', 'layout.html', '--target-profile', 'default=xhtml', '--jobs', '4']
            if incremental:
                cmd.append('--incremental')
            result = subprocess.run(cmd, cwd=root, capture_output=True, check=False)
            dist = root / 'dist'
            tree = {str(p.relative_to(dist)): p.read_bytes() for p in dist.rglob('*') if p.is_file()}
            return result.returncode, result.stdout, result.stderr, tree
        for incremental in (False, True):
            observations = []
            for binary in binaries:
                shutil.rmtree(root / 'dist', ignore_errors=True)
                for i in range(9):
                    (root / 'content' / f'{i}.md').write_text(f'# Page {i}\n')
                success = run(binary, incremental)
                assert success[0] == 0
                if incremental:
                    warm = run(binary, incremental)
                    assert warm[0] == 0
                (root / 'dist' / 'sentinel').write_bytes(b'last-good\x00')
                before = {str(p.relative_to(root / 'dist')): p.read_bytes()
                          for p in (root / 'dist').rglob('*') if p.is_file()}
                (root / 'content' / '8.md').write_text('# Bad\n\n<div>raw</div>\n')
                failures = [run(binary, incremental) for _ in range(3)]
                assert all(f[0] == 1 and f[3] == before for f in failures)
                assert all(f == failures[0] for f in failures)
                assert not (root / 'dist.boris-stage').exists()
                observations.append((success, warm if incremental else None, failures[0]))
            assert observations[0] == observations[1], (incremental, observations)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--oracle', required=True)
    parser.add_argument('--candidate', required=True)
    args = parser.parse_args()
    binaries = [str(Path(x).resolve()) for x in (args.oracle, args.candidate)]
    late_failure(binaries)
    with tempfile.TemporaryDirectory(prefix='boris-jobs-') as temp:
        root = Path(temp)
        (root / 'content').mkdir()
        (root / 'layout.html').write_text('{{content}}')
        for name in 'abcd':
            (root / 'content' / f'{name}.md').write_text(f'# {name.upper()}\n\nBody {name}.\n')

        def run(binary, jobs, incremental=False, xhtml=False, quiet=True):
            command = [binary, 'build', '--input', 'content', '--html-dir', 'dist',
                       '--html-layout', 'layout.html', '--jobs', str(jobs)]
            if quiet:
                command.append('--quiet')
            if incremental:
                command.append('--incremental')
            if xhtml:
                command += ['--target-profile', 'default=xhtml']
            result = subprocess.run(command, cwd=root, capture_output=True, check=False)
            dist = root / 'dist'
            tree = {str(p.relative_to(dist)): p.read_bytes()
                    for p in dist.rglob('*') if p.is_file()} if dist.exists() else {}
            return result.returncode, result.stdout, result.stderr, tree

        snapshots = {}
        for binary in binaries:
            for jobs in (1, 4):
                shutil.rmtree(root / 'dist', ignore_errors=True)
                snapshots[binary, jobs, 'clean'] = run(binary, jobs)
                shutil.rmtree(root / 'dist', ignore_errors=True)
                assert run(binary, jobs, incremental=True)[0] == 0
                snapshots[binary, jobs, 'warm'] = run(binary, jobs, incremental=True)
        for stage in ('clean', 'warm'):
            for binary in binaries:
                assert snapshots[binary, 1, stage] == snapshots[binary, 4, stage], (binary, stage)
            assert snapshots[binaries[0], 4, stage] == snapshots[binaries[1], 4, stage], stage

        (root / 'content' / 'b.md').write_text('# Bad\n\n<div>raw</div>\n')
        errors = {}
        for binary in binaries:
            for jobs in (1, 4):
                shutil.rmtree(root / 'dist', ignore_errors=True)
                (root / 'dist').mkdir()
                (root / 'dist' / 'sentinel').write_bytes(b'prior')
                errors[binary, jobs] = run(binary, jobs, xhtml=True)
                assert errors[binary, jobs][0] == 1
                assert errors[binary, jobs][3] == {'sentinel': b'prior'}
        for binary in binaries:
            assert errors[binary, 1] == errors[binary, 4], binary
        assert errors[binaries[0], 4] == errors[binaries[1], 4]
        # Multiple Zig workers can report multiple errors in completion order.
        # Capture each serial oracle diagnostic, then require the exact ordered
        # claimed-batch stream, excluding the unclaimed fifth page.
        (root / 'content' / 'b.md').write_text('# B\n')
        (root / 'content' / 'c.md').write_text('# Also bad\n\n<div>raw</div>\n')
        c_error = run(binaries[0], 1, xhtml=True)[2]
        (root / 'content' / 'c.md').write_text('# C\n')
        (root / 'content' / 'd.md').write_text('# Also bad\n\n<div>raw</div>\n')
        d_error = run(binaries[0], 1, xhtml=True)[2]
        (root / 'content' / 'b.md').write_text('# Bad\n\n<div>raw</div>\n')
        (root / 'content' / 'c.md').write_text('# Also bad\n\n<div>raw</div>\n')
        (root / 'content' / 'e.md').write_text('# Unclaimed\n\n<div>raw</div>\n')
        expected = errors[binaries[0], 1][2] + c_error + d_error
        observed = []
        for _ in range(5):
            result = run(binaries[1], 4, xhtml=True)
            assert result[0] == 1 and result[3] == {'sentinel': b'prior'}
            observed.append(result[2])
        assert all(err == observed[0] for err in observed)
        assert observed[0] == expected
        assert b'e.md' not in observed[0]
        for incremental in (False, True):
            for quiet in (False, True):
                for jobs in (1, 4):
                    shutil.rmtree(root / 'dist', ignore_errors=True)
                    for name in 'abcde':
                        (root / 'content' / f'{name}.md').write_text(f'# {name.upper()}\n')
                    assert run(binaries[1], jobs, incremental=incremental, xhtml=True)[0] == 0
                    prior = run(binaries[1], jobs, incremental=incremental, xhtml=True)[3]
                    for name in 'bcde':
                        (root / 'content' / f'{name}.md').write_text('# Bad\n\n<div>raw</div>\n')
                    got = run(binaries[1], jobs, incremental=incremental, xhtml=True, quiet=quiet)
                    progress = b'' if quiet else (b'  cached dist/a.html\n' if incremental else b'  wrote dist/a.html\n')
                    wanted = (progress + errors[binaries[0], 1][2]) if jobs == 1 else expected
                    assert got == (1, b'', wanted, prior), (incremental, quiet, jobs, got[:3], wanted)
        print('jobs parity: clean, warm, exact ordered failures and publication passed')


if __name__ == '__main__':
    main()
