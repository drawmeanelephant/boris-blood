"""Collect paired benchmark evidence. See docs/RELEASE-BENCHMARK.md."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

from benchmark_budget import InvalidSample, evaluate_attempts

SCENARIOS = ("cold", "leaf", "shared")
TIMEOUT = 120


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(root):
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"missing or invalid output tree: {root}")
    result = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError(f"symlink in tree: {path}")
        if path.is_file():
            result[path.relative_to(root).as_posix()] = {"bytes": path.stat().st_size, "sha256": digest(path)}
    if not result:
        raise ValueError(f"empty tree: {root}")
    return result


def run(binary, root, incremental, log):
    args = [str(binary), 'build', '--quiet', '--input', 'content', '--html-dir', 'dist']
    if incremental:
        args.append('--incremental')
    # Both supported time implementations report a process maximum. Child-tree
    # RSS accounting is not established, so these samples cannot qualify yet.
    system = platform.system()
    if system == 'Darwin':
        command = ['/usr/bin/time', '-l'] + args
        pattern, multiplier = r'(\d+)\s+maximum resident set size', 1
    elif system == 'Linux':
        command = ['/usr/bin/time', '-v'] + args
        pattern, multiplier = r'Maximum resident set size \(kbytes\):\s*(\d+)', 1024
    else:
        raise ValueError(f"unsupported platform: {system}")
    start = time.monotonic()
    try:
        p = subprocess.run(command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT)
        elapsed = time.monotonic() - start
        out, err, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as exc:
        elapsed = time.monotonic() - start
        out, err, code = exc.stdout or b'', exc.stderr or b'', None
    log.mkdir(parents=True)
    (log / 'stdout').write_bytes(out)
    (log / 'stderr').write_bytes(err)
    match = re.search(pattern, err.decode('utf-8', errors='replace'))
    result = {'command': args, 'exit_code': code, 'wall_seconds': elapsed,
              'peak_rss_bytes': int(match.group(1)) * multiplier if match else None,
              'success': code == 0, 'timed_out': code is None}
    (log / 'process.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def prepare(source, dest):
    shutil.copytree(source, dest, symlinks=True)
    # Avoid deleting anything supplied by the caller; the copy is private.
    for name in ('dist', '.boris'):
        p = dest / name
        if p.is_symlink() or p.is_file():
            p.unlink()
        elif p.exists():
            shutil.rmtree(p)


def edit(root, relative, replacement):
    path = root / relative
    if path.is_symlink() or not path.is_file() or root.resolve() not in path.resolve().parents:
        raise ValueError('edit path must be a regular file inside fixture')
    path.write_bytes(replacement)


def collect(args):
    source = args.fixture.resolve()
    if (source / 'dist').exists() or (source / '.boris').exists():
        raise ValueError('fixture must not contain dist or .boris state')
    source_manifest = manifest(source)
    edits = {'leaf': (args.leaf, args.leaf_bytes.read_bytes()),
             'shared': (args.shared, args.shared_bytes.read_bytes())}
    for scenario, (name, content) in edits.items():
        path = source / name
        if path.is_symlink() or not path.is_file() or source not in path.resolve().parents or path.read_bytes() == content:
            raise ValueError(f'{scenario}: edit must replace an existing fixture file with different bytes')
    binaries = {'zig': args.zig.resolve(), 'blood': args.blood.resolve()}
    archive = args.archive.resolve()
    if archive == source or source in archive.parents:
        raise ValueError('archive must be outside fixture')
    archive.mkdir(parents=True, exist_ok=False)
    metadata = {'mode': 'rehearsal', 'qualification': 'pending', 'platform': platform.platform(),
                'machine': platform.machine(), 'candidate_sha': args.candidate_sha,
                'oracle_revision': args.oracle_revision, 'blood_toolchain': args.blood_toolchain,
                'zig_toolchain': args.zig_toolchain, 'host_details': args.host_details,
                'fixture_manifest': source_manifest, 'edits': {s: {'path': p, 'sha256': hashlib.sha256(b).hexdigest()} for s, (p, b) in edits.items()},
                'binaries': {k: {'path': str(v), 'sha256': digest(v)} for k, v in binaries.items()},
                'rss_method': '/usr/bin/time maximum resident set size; child-tree accounting unverified',
                'timeout_seconds': TIMEOUT, 'limits': {'wall_seconds_ratio': 2.0, 'peak_rss_bytes_ratio': 2.0}}
    (archive / 'metadata.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
    verdicts = {}
    with tempfile.TemporaryDirectory(prefix='boris-bench-') as temp:
        tmp = Path(temp)
        for scenario in SCENARIOS:
            samples = []
            # Warm-up pair followed by ten alternating timed pairs.
            for i in range(-1, 10):
                order = ('zig', 'blood') if i < 0 or i % 2 == 0 else ('blood', 'zig')
                measurements, trees = {}, {}
                for engine in order:
                    root = tmp / engine
                    if root.exists():
                        shutil.rmtree(root)
                    prepare(source, root)
                    log = archive / scenario / ('warmup' if i < 0 else f'pair-{i+1:02d}') / engine
                    if scenario != 'cold':
                        primed = run(binaries[engine], root, True, log / 'prime')
                        if not primed['success']:
                            raise ValueError(f'{scenario} {engine}: prime failed')
                        edit(root, *edits[scenario])
                    result = run(binaries[engine], root, scenario != 'cold', log / 'measured')
                    if not result['success']:
                        raise ValueError(f'{scenario} {engine}: build failed or timed out')
                    trees[engine] = manifest(root / 'dist')
                    (log / 'output-manifest.json').write_text(json.dumps(trees[engine], indent=2, sort_keys=True) + '\n')
                    if scenario != 'cold':
                        clean = tmp / 'clean'
                        if clean.exists(): shutil.rmtree(clean)
                        prepare(source, clean)
                        edit(clean, *edits[scenario])
                        clean_result = run(binaries[engine], clean, True, log / 'clean')
                        clean_tree = manifest(clean / 'dist') if clean_result['success'] else None
                        (log / 'clean-manifest.json').write_text(json.dumps(clean_tree, indent=2, sort_keys=True) + '\n')
                        if not clean_result['success'] or clean_tree != trees[engine]:
                            raise ValueError(f'{scenario} {engine}: clean rebuild mismatch')
                    measurements[engine] = {'engine': engine, 'success': True, 'parity': True,
                        'wall_seconds': result['wall_seconds'], 'peak_rss_bytes': result['peak_rss_bytes']}
                if trees['zig'] != trees['blood']:
                    raise ValueError(f'{scenario}: output mismatch')
                if i >= 0:
                    samples.append([measurements[e] for e in order])
                    (archive / scenario / 'samples.json').write_text(json.dumps(samples, indent=2) + '\n')
            result = evaluate_attempts([samples])
            verdicts[scenario] = result
            (archive / scenario / 'samples.json').write_text(json.dumps(samples, indent=2) + '\n')
            (archive / scenario / 'verdict.json').write_text(json.dumps(result, indent=2) + '\n')
    return verdicts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for option in ('fixture', 'zig', 'blood', 'archive', 'leaf-bytes', 'shared-bytes'):
        p.add_argument('--' + option, type=Path, required=True)
    for option in ('leaf', 'shared', 'candidate-sha', 'oracle-revision', 'blood-toolchain', 'zig-toolchain', 'host-details'):
        p.add_argument('--' + option, required=True)
    args = p.parse_args()
    try:
        verdicts = collect(args)
        print(json.dumps({'qualification': 'pending', 'scenario_verdicts': verdicts}, indent=2))
        return 0
    except (OSError, ValueError, InvalidSample) as exc:
        print(f'benchmark failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
