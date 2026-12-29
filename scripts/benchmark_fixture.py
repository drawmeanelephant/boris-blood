"""Generate rehearsal fixture version 1 (seed 33); never overwrites files."""
import argparse
import hashlib
import json
from pathlib import Path

from benchmark_release import manifest

VERSION = 1
SEED = 33
PAGES = 1999


def generate(site, evidence):
    if site.exists() or evidence.exists() or site == evidence or site in evidence.parents or evidence in site.parents:
        raise ValueError('site and evidence must be distinct new directories')
    site.mkdir(parents=True)
    evidence.mkdir(parents=True)
    content = site / 'content'
    (content / 'includes').mkdir(parents=True)
    layout = site / 'themes/boris/layouts/main.html'
    layout.parent.mkdir(parents=True)
    layout.write_text('{{content}}\n', encoding='utf-8')
    shared = b'## Shared\n\nShared include version 1.\n'
    (content / 'includes/shared.md').write_bytes(shared)
    for index in range(1, PAGES + 1):
        value = hashlib.sha256(f'boris-benchmark-v{VERSION}:{SEED}:{index}'.encode()).hexdigest()[:16]
        page = f'---\ntitle: Page {index}\n---\n# Page {index}\n\nUnique {value}.\n\n{{{{include includes/shared.md}}}}\n'
        (content / f'p{index:04d}.md').write_text(page, encoding='utf-8')
    leaf = (content / 'p0001.md').read_bytes() + b'\nLeaf edit.\n'
    (evidence / 'leaf.md').write_bytes(leaf)
    (evidence / 'shared.md').write_bytes(shared + b'\nShared edit.\n')
    record = {'version': VERSION, 'seed': SEED, 'pages': PAGES,
              'input_manifest': manifest(site), 'edits': {
                  'leaf': {'path': 'content/p0001.md', 'sha256': hashlib.sha256(leaf).hexdigest()},
                  'shared': {'path': 'content/includes/shared.md', 'sha256': hashlib.sha256(shared + b'\nShared edit.\n').hexdigest()}}}
    (evidence / 'fixture.json').write_text(json.dumps(record, sort_keys=True, indent=2) + '\n')
    (evidence / 'input-manifest.json').write_text(json.dumps(record['input_manifest'], sort_keys=True, indent=2) + '\n')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    parser.add_argument('evidence', type=Path)
    args = parser.parse_args()
    generate(args.site.resolve(), args.evidence.resolve())


if __name__ == '__main__':
    main()
