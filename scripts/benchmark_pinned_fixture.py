"""Prepare the approved pinned-content benchmark fixture from a verified export."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

import parity
from benchmark_release import manifest

ROOT = Path(__file__).resolve().parents[1]
PIN = 'b19bccc3b3acb8be20692d6c7c32750affc982be'
LEAF = 'content/guides/publishing.md'
SHARED = 'content/includes/identity.md'


def prepare(export, site, evidence):
    export, site, evidence = (Path(p).resolve() for p in (export, site, evidence))
    if site.exists() or evidence.exists() or site == evidence or site in evidence.parents or evidence in site.parents:
        raise ValueError('site and evidence must be distinct new directories')
    if export == site or export in site.parents or export == evidence or export in evidence.parents:
        raise ValueError('outputs must be outside the export')
    parity.verify_pin(str(export), str(ROOT))
    references = sum(b'{{include includes/identity.md}}' in p.read_bytes()
                     for p in (export / 'content').rglob('*.md'))
    if references < 2:
        raise ValueError('pinned shared include is not shared')
    site.mkdir(parents=True)
    for name in ('content', 'themes', 'static'):
        shutil.copytree(export / name, site / name)
    evidence.mkdir(parents=True)
    edits = {}
    for name, target in (('leaf', LEAF), ('shared', SHARED)):
        data = (site / target).read_bytes() + b'\nBenchmark edit.\n'
        (evidence / (name + '.md')).write_bytes(data)
        edits[name] = {'path': target, 'sha256': hashlib.sha256(data).hexdigest()}
    record = {'oracle_revision': PIN, 'input_manifest': manifest(site), 'edits': edits}
    (evidence / 'fixture.json').write_text(json.dumps(record, sort_keys=True, indent=2) + '\n')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('export', 'site', 'evidence'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    prepare(args.export, args.site, args.evidence)


if __name__ == '__main__':
    main()
