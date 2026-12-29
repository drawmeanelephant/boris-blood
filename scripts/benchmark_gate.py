"""Report release qualification status; rehearsal archives cannot qualify."""
import argparse
import json
from pathlib import Path
import sys


def verdict(archives, candidate_sha):
    result = {'candidate_sha': candidate_sha, 'platforms': {}}
    for name in ('linux-x86_64', 'macos-arm64'):
        path = archives.get(name)
        if path is None:
            result['platforms'][name] = {'verdict': 'pending', 'reason': 'missing archive'}
            continue
        try:
            metadata = json.loads((Path(path) / 'metadata.json').read_text())
            if metadata['candidate_sha'] != candidate_sha:
                result['platforms'][name] = {'verdict': 'fail', 'reason': 'candidate SHA mismatch'}
            else:
                # No current collector verifies all approved host, input,
                # toolchain, child-RSS and proof requirements. Fail closed.
                result['platforms'][name] = {'verdict': 'pending', 'reason': 'qualification evidence not implemented; rehearsal cannot qualify'}
        except (OSError, ValueError, KeyError, TypeError):
            result['platforms'][name] = {'verdict': 'fail', 'reason': 'invalid archive metadata'}
    states = [p['verdict'] for p in result['platforms'].values()]
    result['verdict'] = 'fail' if 'fail' in states else 'pending'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate-sha', required=True)
    parser.add_argument('--linux', type=Path)
    parser.add_argument('--macos', type=Path)
    args = parser.parse_args()
    result = verdict({'linux-x86_64': args.linux, 'macos-arm64': args.macos}, args.candidate_sha)
    print(json.dumps(result, indent=2))
    return 1  # No qualification-capable collection is implemented yet.


if __name__ == '__main__':
    sys.exit(main())
