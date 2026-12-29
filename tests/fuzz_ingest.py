#!/usr/bin/env python3
"""Replay bounded byte-ingestion regressions against the Blood CLI."""
import argparse
from pathlib import Path
import random
import subprocess
import tempfile

SEED = 0xB0B15F027


def failure(binary, site, data):
    (site / 'content/page.md').write_bytes(data)
    try:
        result = subprocess.run([str(binary), 'validate', '--input', 'content', '--html-layout', 'layout.html'],
                                cwd=site, capture_output=True, timeout=15)
    except subprocess.TimeoutExpired:
        return 'timed out'
    if result.returncode not in (0, 1):
        return f'unexpected exit {result.returncode}'
    try:
        data.decode('utf-8')
    except UnicodeDecodeError:
        if result.returncode != 1 or b'EINVALIDUTF8' not in result.stderr:
            return 'invalid UTF-8 not rejected'
    return None


def minimize(binary, site, data, reason):
    # Deterministic deletion reduction; only retain the same failure category.
    size = max(1, len(data) // 2)
    while size:
        index = 0
        while index < len(data):
            candidate = data[:index] + data[index + size:]
            if failure(binary, site, candidate) == reason:
                data = candidate
            else:
                index += size
        size //= 2
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('--replay', type=Path)
    parser.add_argument('--failure-dir', type=Path, default=Path('tests/fixtures/fuzz-failures'))
    args = parser.parse_args()
    binary = args.binary.resolve()
    rng = random.Random(SEED)
    cases = [bytes(rng.randrange(256) for _ in range(rng.randrange(513))) for _ in range(256)]
    cases.append(b'\xff\xfe<Aside>')
    if args.replay: cases = [args.replay.read_bytes()]
    with tempfile.TemporaryDirectory(prefix='boris-fuzz-') as tmp:
        site = Path(tmp)
        (site / 'content').mkdir()
        (site / 'layout.html').write_text('{{content}}')
        for index, data in enumerate(cases):
            reason = failure(binary, site, data)
            if reason:
                minimized = minimize(binary, site, data, reason)
                args.failure_dir.mkdir(parents=True, exist_ok=True)
                fixture = args.failure_dir / f'ingest-{SEED:x}-{index}.bin'
                fixture.write_bytes(minimized)
                raise SystemExit(f'{reason}; minimized fixture {fixture}; replay: python3 tests/fuzz_ingest.py {binary} --replay {fixture}')
    print(f'byte ingestion properties passed: {len(cases)} cases, seed {SEED:#x}')


if __name__ == '__main__': main()
