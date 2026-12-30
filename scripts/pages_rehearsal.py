#!/usr/bin/env python3
"""Compare a pinned Pages profile offline; preserve raw results on mismatch."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

PROFILE = {
    'format': 'boris-publication-profile', 'schema_version': 1, 'input': 'content',
    'site': {'url': 'https://drawmeanelephant.github.io/boris'},
    'publication': {'target': 'github-pages', 'base_url': 'https://drawmeanelephant.github.io/boris',
                    'origin': 'https://drawmeanelephant.github.io', 'base_path': '/boris'},
    'targets': [{'name': 'public', 'output': 'dist', 'public': True, 'theme': 'themes/boris',
                 'static': {'dir': 'static'}, 'sitemap': {'path': 'sitemap.xml'},
                 'head': {'enabled': True, 'base_url': 'https://drawmeanelephant.github.io/boris',
                          'defaults': {'description': 'Boris is a graph-native publication compiler: Markdown in, validated Trunk/Satellite graph out, static HTML and other contracted targets.',
                                       'image': {'source': 'static', 'path': 'og-card.png', 'alt': 'Boris: a graph-native publication compiler'},
                                       'twitter_card': 'summary_large_image'}}}]
}


def snapshot(root):
    result = {}
    for p in sorted(root.rglob('*')):
        rel = str(p.relative_to(root))
        if p.is_symlink():
            result[rel] = 'symlink:' + str(p.readlink())
        elif p.is_dir():
            result[rel + '/'] = 'directory'
        elif p.is_file():
            result[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return result


def execute(binary, root, evidence):
    evidence.mkdir()
    for name, args in [('plan', ['plan', '--profile', '.boris-pages-profile.json']),
                       ('build', ['build', '--profile', '.boris-pages-profile.json', '--quiet']),
                       ('proof', ['proof', 'verify', '--html-dir', 'dist']),
                       ('ir', ['--out', 'ir', '--no-rag']),
                       ('diagnostics', ['validate', '--profile', '.boris-pages-profile.json'])]:
        proc = subprocess.run([str(binary), *args], cwd=root, capture_output=True, timeout=120)
        (evidence / (name + '.stdout')).write_bytes(proc.stdout)
        (evidence / (name + '.stderr')).write_bytes(proc.stderr)
        (evidence / (name + '.exit')).write_text(str(proc.returncode) + '\n')
    for name in ('dist', 'ir'):
        path = root / name
        if path.exists():
            shutil.copytree(path, evidence / name, symlinks=True)
    return snapshot(evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--oracle-root', required=True, type=Path)
    parser.add_argument('--oracle', required=True, type=Path)
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--evidence', required=True, type=Path)
    a = parser.parse_args()
    output = a.evidence.resolve()
    output.mkdir(parents=True, exist_ok=False)
    results = []
    temporary = tempfile.TemporaryDirectory(prefix='boris-pages-rehearsal-')
    for label, binary in [('oracle', a.oracle.resolve()), ('candidate', a.candidate.resolve())]:
        site = Path(temporary.name) / 'work-site'
        if site.exists():
            shutil.rmtree(site)
        site.mkdir()
        for name in ('content', 'themes', 'static'):
            shutil.copytree(a.oracle_root / name, site / name, symlinks=True)
        (site / '.boris-pages-profile.json').write_text(json.dumps(PROFILE, indent=2) + '\n')
        results.append(execute(binary, site, output / label))
    first, second = results
    differences = [key for key in sorted(set(first) | set(second)) if first.get(key) != second.get(key)]
    for label in ('oracle', 'candidate'):
        for name in ('plan', 'build', 'proof', 'ir', 'diagnostics'):
            if (output / label / (name + '.exit')).read_text() != '0\n':
                differences.append(label + '/' + name + '.exit nonzero')
    expected_proof = ('artifacts.json', 'checks.json', 'claims.json', 'index.html',
                      'proof-pack.json', 'touches.json')
    expected_ir = ('build-report.json', 'completion.json', 'graph.json', 'manifest.json')
    for label in ('oracle', 'candidate'):
        for name in expected_proof:
            if not (output / label / 'dist' / '_boris' / 'proof' / name).is_file():
                differences.append(label + '/missing proof/' + name)
        for name in expected_ir:
            if not (output / label / 'ir' / name).is_file():
                differences.append(label + '/missing ir/' + name)
    original = output / 'oracle' / 'dist'
    proof = original / '_boris' / 'proof' / 'checks.json'
    if proof.is_file():
        with tempfile.TemporaryDirectory(prefix='boris-proof-corruption-') as tmp:
            disposable = Path(tmp) / 'dist'
            shutil.copytree(original, disposable, symlinks=True)
            changed = disposable / '_boris' / 'proof' / 'checks.json'
            changed.write_bytes(changed.read_bytes() + b'\ncorruption\n')
            if snapshot(original) == snapshot(disposable):
                differences.append('proof corruption was not detected')
            else:
                print('proof corruption detected by tree comparison')
                (output / 'corruption-control.txt').write_text('corrupted checks.json detected by tree comparison\n')
    else:
        differences.append('proof corruption control unavailable')
    (output / 'differences.json').write_text(json.dumps(differences, indent=2) + '\n')
    if differences:
        raise SystemExit('Pages comparison failed: ' + ', '.join(differences[:20]))
    print('Pages profile, generated proof, IR and diagnostics match')


if __name__ == '__main__':
    main()
