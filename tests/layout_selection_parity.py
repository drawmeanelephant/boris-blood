"""Compare layout selectors and profile conflicts with the pinned Zig oracle."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cli_inventory as inventory

LAYOUT = 'themes/boris/layouts/{}.html'
RULE = '--layout-rule default {} ' + LAYOUT
CASE = dict(files=[('index.md', b'# Home\n'),
                   ('guides/a.md', b'---\nparent: index\n---\n# A\n'),
                   ('guides/b.md', b'---\nparent: index\n---\n# B\n'),
                   ('other.md', b'# Other\n')], omit_themes=True, omit_static=True,
            default_layout_bytes=b'<html><body>FALLBACK {{content}}</body></html>\n',
            existing_files=[(LAYOUT.format(name),
                             f'<html><body>{name.upper()} {{{{content}}}}</body></html>\n'.encode())
                            for name in ('id', 'glob', 'role', 'other')])


def rule(selector, layout):
    return RULE.format(selector, layout)


def probes(corpus):
    exact = [rule('role:satellite', 'role'), rule('glob:guides/*', 'glob'),
             rule('id:guides/a', 'id')]
    for command in ('build --quiet', 'validate'):
        for rules in (exact, list(reversed(exact)), exact[:2], exact[:1],
                      [rule('glob:*/*', 'other'), rule('glob:guides/*', 'glob')],
                      [rule('glob:guides/*', 'glob'), rule('glob:*/a', 'other')],
                      [rule('glob:guides/*', 'glob'), rule('glob:*/a', 'other'), exact[2]]):
            yield command + ' ' + ' '.join(rules), CASE
        for rules in (exact, [rule('glob:guides/*', 'glob'), rule('glob:*/a', 'other')]):
            yield command + ' --report report.json ' + ' '.join(rules), CASE
        for selector in ('glob:**', 'glob:a*', 'glob:/a', 'glob:a//b', 'glob:',
                         'role:root', 'id:', 'unknown:a'):
            yield command + ' ' + rule(selector, 'glob'), CASE
        yield command + ' --profile p.json ' + exact[0], CASE
    profile = {'format': 'boris-publication-profile', 'schema_version': 1,
               'targets': [{'name': 'default', 'output': 'dist', 'theme': 'themes/boris',
                            'layout_rules': [{'selector': 'glob:guides/*', 'layout': LAYOUT.format('glob')},
                                             {'selector': 'role:trunk', 'layout': LAYOUT.format('role')}]}]}
    case = dict(CASE, existing_files=CASE['existing_files'] + [('p.json', json.dumps(profile).encode())])
    for command in ('build --quiet', 'validate'):
        yield command + ' --profile p.json', case
        yield command + ' --report report.json --profile p.json', case
        yield command + ' --profile p.json ' + rule('glob:guides/*', 'glob'), case
    for command in ('build --quiet', 'validate'):
        yield command + ' --profile p.json --theme themes/boris', case
    metadata = json.loads((corpus / 'docs/contracts/fixtures/publication-plan/standard-site/profile.json').read_text())
    metadata['targets'] = [{'name': 'default', 'output': 'dist', 'public': True, 'theme': 'themes/boris'}]
    case = dict(CASE, existing_files=CASE['existing_files'] + [('p.json', json.dumps(metadata).encode())])
    yield 'build --quiet --profile p.json --theme themes/boris ' + rule('role:trunk', 'role'), case
    for suffix in ('', ' ' + rule('role:trunk', 'role')):
        yield 'validate --profile p.json --theme themes/boris' + suffix, case


def retired_metadata_cases(corpus):
    metadata = json.loads((corpus / 'docs/contracts/fixtures/publication-plan/standard-site/profile.json').read_text())
    metadata['targets'] = [{'name': 'default', 'output': 'dist', 'public': True, 'theme': 'themes/boris'}]
    for with_rule in (False, True):
        if with_rule:
            metadata['targets'][0]['layout_rules'] = [{'selector': 'role:trunk', 'layout': LAYOUT.format('role')}]
        case = dict(CASE, existing_files=CASE['existing_files'] + [('p.json', json.dumps(metadata).encode())])
        yield 'build --quiet --profile p.json --theme themes/boris' + (' ' + rule('role:trunk', 'role') if with_rule else ''), case


def run_sequence(binary, site, corpus):
    inventory.parity.assemble_site(str(site), CASE, str(corpus))
    rows = []
    for selector in ('id:guides/a', 'glob:guides/*', 'role:satellite'):
        rows.append(inventory.run(binary, site, 'build --quiet --incremental ' + rule(selector, 'glob')))
        assert rows[-1]['exit'] == 0
        assert b'GLOB ' in (site / 'dist/guides/a.html').read_bytes()
        assert (b'GLOB ' in (site / 'dist/guides/b.html').read_bytes()) == (selector != 'id:guides/a')
        assert b'FALLBACK ' in (site / 'dist/index.html').read_bytes()
    before = inventory.parity.snapshot(site)
    rows.append(inventory.run(binary, site, 'validate ' + rule('role:trunk', 'role')))
    assert rows[-1]['tree'] == before, 'validate changed the site tree'
    return rows


def validate_is_read_only(binary, site, corpus):
    inventory.parity.assemble_site(str(site), CASE, str(corpus))
    before = inventory.parity.snapshot(site)
    for rules in ([rule('glob:guides/*', 'glob')],
                  [rule('glob:guides/*', 'glob'), rule('glob:*/a', 'other')],
                  [rule('glob:**', 'glob')]):
        row = inventory.run(binary, site, 'validate ' + ' '.join(rules))
        assert row['tree'] == before, 'validate changed the site tree'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('corpus', 'oracle', 'candidate'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    args.oracle, args.candidate = args.oracle.resolve(), args.candidate.resolve()
    inventory.parity.verify_pin(str(args.corpus), str(Path(__file__).resolve().parents[1]))
    failures = 0
    count = 0
    for probe, case in probes(args.corpus):
        zig, blood, fields = inventory.compare_probe(args, case, probe)
        count += 1
        if fields:
            print(probe, *inventory.parity.compare_results(zig, blood), sep='\n  ')
            failures += 1
    for probe, case in retired_metadata_cases(args.corpus):
        zig, blood, fields = inventory.compare_probe(args, case, probe)
        assert fields == ['exit', 'stderr', 'tree']
        assert zig['exit'] == 0 and zig['stdout'] == zig['stderr'] == b''
        assert 'dist/.well-known/site.standard.publication' in zig['tree']
        assert 'dist/_boris/proof/standard-site.json' in zig['tree']
        assert blood['exit'] == 2 and blood['stdout'] == b''
        assert blood['stderr'].startswith(b'error: unsupported profile verification metadata\nusage: boris ')
        assert not any(path.startswith('dist/') for path in blood['tree'])
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp) / 'site'
        expected = run_sequence(args.oracle, site, args.corpus)
        shutil.rmtree(site)
        actual = run_sequence(args.candidate, site, args.corpus)
        for step, (zig, blood) in enumerate(zip(expected, actual, strict=True), 1):
            count += 1
            if zig != blood:
                print(f'warm selector switch step {step}', *inventory.parity.compare_results(zig, blood), sep='\n  ')
                failures += 1
        shutil.rmtree(site)
        validate_is_read_only(args.oracle, site, args.corpus)
        shutil.rmtree(site)
        validate_is_read_only(args.candidate, site, args.corpus)
    if failures:
        raise SystemExit(f'{failures} layout selector mismatches')
    print(f'{count} layout selector comparisons matched; 2 retired Standard.site differences verified')


if __name__ == '__main__':
    main()
