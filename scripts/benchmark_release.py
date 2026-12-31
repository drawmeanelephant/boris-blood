"""Collect paired benchmark evidence. See docs/RELEASE-BENCHMARK.md."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import signal
import subprocess
import stat
import sys
import tempfile
import time
import traceback

from benchmark_budget import InvalidSample, evaluate_attempts
import benchmark_filesystem
import benchmark_power
import benchmark_proc_diag

SCENARIOS = ("cold", "leaf", "shared")
RUNTIME_SETTINGS = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'TZ': 'UTC',
                    'HOME': '<private>/home', 'TMPDIR': '<private>/tmp'}
PROOF_FILES = frozenset(("artifacts.json", "checks.json", "claims.json", "touches.json", "proof-pack.json", "index.html"))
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


def verify_proof_inventory(inventory):
    if not isinstance(inventory, dict):
        raise ValueError('invalid Boris proof inventory')
    missing = PROOF_FILES - inventory.keys()
    if missing:
        raise ValueError('missing Boris proof files: ' + ', '.join(sorted(missing)))
    for name in sorted(PROOF_FILES):
        size = inventory[name].get('bytes') if isinstance(inventory[name], dict) else None
        if type(size) is not int or size <= 0:
            raise ValueError(f'empty or invalid Boris proof file: {name}')


def trees_equal(left, right):
    """Compare directory structure and regular-file bytes, rejecting symlinks."""
    left_manifest, right_manifest = manifest(left), manifest(right)
    if left_manifest.keys() != right_manifest.keys():
        return False
    left_dirs = {p.relative_to(left).as_posix() for p in left.rglob('*') if p.is_dir()}
    right_dirs = {p.relative_to(right).as_posix() for p in right.rglob('*') if p.is_dir()}
    if left_dirs != right_dirs:
        return False
    for name in left_manifest:
        with (left / name).open('rb') as a, (right / name).open('rb') as b:
            while True:
                a_chunk, b_chunk = a.read(1048576), b.read(1048576)
                if a_chunk != b_chunk:
                    return False
                if not a_chunk:
                    break
    return True


def clean_revision(repo, expected):
    """Require a clean checkout at an exact 40-hex Git commit."""
    if not re.fullmatch(r'[0-9a-f]{40}', expected):
        raise ValueError('revision must be a full lowercase Git commit SHA')
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args], text=True, stderr=subprocess.PIPE).strip()
    try:
        if git('rev-parse', '--show-toplevel') != str(repo.resolve()):
            raise ValueError('repository path must be the checkout root')
        if git('rev-parse', 'HEAD') != expected:
            raise ValueError('checkout revision mismatch')
        if git('status', '--porcelain', '--untracked-files=all'):
            raise ValueError('checkout is not clean')
        if any(line.startswith('160000 ') for line in git('ls-tree', '-r', expected).splitlines()):
            raise ValueError('Git submodules are not captured by the source export')
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f'cannot verify checkout: {exc}') from exc
    return expected


def build_command(binary, incremental):
    args = [str(binary), 'build', '--quiet', '--input', 'content', '--html-dir', 'dist']
    if incremental:
        args.append('--incremental')
    return args


def run(binary, root, incremental, log, runtime):
    args = build_command(binary, incremental)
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
    runtime.mkdir(mode=0o700)
    try:
        home, temp = runtime / 'home', runtime / 'tmp'
        home.mkdir(mode=0o700); temp.mkdir(mode=0o700)
        env = {'PATH': RUNTIME_SETTINGS['PATH'], 'LC_ALL': 'C', 'TZ': 'UTC', 'HOME': str(home), 'TMPDIR': str(temp)}
        start = time.monotonic()
        process = subprocess.Popen(command, cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        try:
            out, err = process.communicate(timeout=TIMEOUT)
            code = process.returncode
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            out, err = process.communicate()
            code = None
        elapsed = time.monotonic() - start
    finally:
        shutil.rmtree(runtime)
    log.mkdir(parents=True)
    (log / 'stdout').write_bytes(out)
    (log / 'stderr').write_bytes(err)
    match = re.search(pattern, err.decode('utf-8', errors='replace'))
    result = {'command': args, 'exit_code': code, 'wall_seconds': elapsed,
              'peak_rss_bytes': int(match.group(1)) * multiplier if match else None,
              'success': code == 0, 'timed_out': code is None, 'environment': dict(RUNTIME_SETTINGS)}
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


def input_manifest(root, proof_path=None):
    """Hash site inputs without including the compiler's output and state."""
    result = {}
    for directory, dirs, files in os.walk(root, followlinks=False):
        base = Path(directory)
        if base == root:
            dirs[:] = [name for name in dirs if name not in ('dist', '.boris')]
        for name in dirs + files:
            path = base / name
            if path.is_symlink():
                raise ValueError('symlink in input tree')
        if proof_path:
            dirs[:] = [name for name in dirs if (base / name).relative_to(root).as_posix() != proof_path]
        for name in files:
            path = base / name
            if not path.is_file():
                raise ValueError('non-regular input')
            result[path.relative_to(root).as_posix()] = {'bytes': path.stat().st_size, 'sha256': digest(path)}
    return result


def check_inputs(root, expected, proof_path, log, stage):
    observed = input_manifest(root, proof_path)
    (log / 'post-input-manifest.json').write_text(json.dumps(observed, indent=2, sort_keys=True) + '\n')
    if observed != expected:
        changed = sorted(name for name in observed.keys() | expected.keys() if observed.get(name) != expected.get(name))
        (log / 'input-differences.json').write_text(json.dumps(changed, indent=2) + '\n')
        raise ValueError(f'{stage}: input tree changed; inspect input-differences.json')


def edit(root, relative, replacement):
    path = root / relative
    if path.is_symlink() or not path.is_file() or root.resolve() not in path.resolve().parents:
        raise ValueError('edit path must be a regular file inside fixture')
    path.write_bytes(replacement)


def host_observation():
    """Record observable host facts; they do not prove approved isolation."""
    info = {'system': platform.system(), 'machine': platform.machine(),
            'kernel': platform.release(), 'cpu': None, 'ram_bytes': None,
            'logical_cpu_ids': None, 'physical_cores_allocated': None}
    try:
        if info['system'] == 'Darwin':
            info['cpu'] = subprocess.check_output(['sysctl', '-n', 'machdep.cpu.brand_string'], text=True).strip()
            info['ram_bytes'] = int(subprocess.check_output(['sysctl', '-n', 'hw.memsize'], text=True).strip())
            info['physical_cores_allocated'] = int(subprocess.check_output(['sysctl', '-n', 'hw.physicalcpu'], text=True).strip())
        elif info['system'] == 'Linux':
            cpuinfo = Path('/proc/cpuinfo').read_text()
            match = re.search(r'^model name\s*:\s*(.+)$', cpuinfo, re.M)
            info['cpu'] = match.group(1) if match else None
            info['logical_cpu_ids'] = sorted(os.sched_getaffinity(0))
            cores = set()
            for section in cpuinfo.strip().split('\n\n'):
                fields = dict(line.split(':', 1) for line in section.splitlines() if ':' in line)
                fields = {key.strip(): value.strip() for key, value in fields.items()}
                if fields.get('processor', '').isdigit() and int(fields['processor']) in info['logical_cpu_ids'] and 'physical id' in fields and 'core id' in fields:
                    cores.add((fields['physical id'], fields['core id']))
            info['physical_cores_allocated'] = len(cores) or None
            mem = re.search(r'^MemTotal:\s*(\d+)\s+kB', Path('/proc/meminfo').read_text(), re.M)
            info['ram_bytes'] = int(mem.group(1)) * 1024 if mem else None
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    info['power'] = benchmark_power.observe(info['system'], info['logical_cpu_ids'])
    info['approved_host_verified'] = False
    return info


def screen_host(info):
    """Reject observable contradictions; a match never proves eligibility."""
    system, machine, cpu, ram = (info.get(k) for k in ('system', 'machine', 'cpu', 'ram_bytes'))
    reasons = []
    if system == 'Darwin':
        if machine and machine != 'arm64': reasons.append('macOS architecture is not arm64')
        if cpu and cpu not in ('Apple M2', 'Apple M4'): reasons.append('macOS CPU is neither Apple M2 nor the approved M4 model')
        if ram and ram != 16 * 1024 ** 3: reasons.append('macOS RAM is not 16 GiB')
    elif system == 'Linux':
        if machine and machine not in ('x86_64', 'amd64'): reasons.append('Linux architecture is not x86-64')
        if cpu and ('intel' not in cpu.lower() or 'xeon' not in cpu.lower()):
            reasons.append('Linux CPU is not Intel Xeon')
        cores = info.get('physical_cores_allocated')
        if cores is not None and cores != 4: reasons.append('Linux allocation is not four physical cores')
        # MemTotal excludes reserved memory; it cannot establish installed RAM.
    else:
        reasons.append('unsupported operating system')
    storage = info.get('build_filesystem') or {}
    if not isinstance(storage, dict):
        reasons.append('invalid build filesystem observation')
        storage = {}
    filesystem = storage.get('filesystem')
    if filesystem and system == 'Darwin' and filesystem != 'apfs': reasons.append('macOS build filesystem is not APFS')
    if filesystem and system == 'Linux' and filesystem != 'ext4': reasons.append('Linux build filesystem is not ext4')
    if storage.get('local') is False: reasons.append('build filesystem is network-backed')
    if storage.get('rotational') is True: reasons.append('build storage is rotational')
    power = info.get('power')
    if power is not None:
        if not isinstance(power, dict):
            reasons.append('invalid power observation')
        else:
            power_source = power.get('power_source')
            if power_source is not None and power_source not in ('ac', 'battery'):
                reasons.append('invalid power source observation')
            elif power_source == 'battery':
                reasons.append('host is running on battery power')
            low_power = power.get('low_power_mode')
            if low_power is not None and type(low_power) is not bool:
                reasons.append('invalid low power mode observation')
            elif low_power is True:
                reasons.append('low power mode is enabled')
            governors = power.get('cpu_governors')
            if governors is not None:
                if not isinstance(governors, list) or not governors or not all(isinstance(g, str) and g for g in governors):
                    reasons.append('invalid CPU governor observation')
                else:
                    if len(set(governors)) > 1:
                        reasons.append('allocated CPUs have mixed frequency governors')
                    if system == 'Linux' and any(g != 'performance' for g in governors):
                        reasons.append('Linux CPU scaling governor is not performance')
    return {'status': 'ineligible' if reasons else 'unverified', 'reasons': reasons,
            'unverified': ['specific approved host identity', 'dedicated host and core allocation', 'installed RAM where not observable',
                           'filesystem and local SSD', 'power settings and competing workload']}


def validate_fixture_pin(pin, input_manifest, edits):
    if pin['input_manifest'] != input_manifest:
        raise ValueError('fixture does not match pinned input manifest')
    actual = {name: {'path': path, 'sha256': hashlib.sha256(data).hexdigest()}
              for name, (path, data) in edits.items()}
    if pin['edits'] != actual:
        raise ValueError('edits do not match pinned fixture')


def _collect(args):
    source = args.fixture.resolve()
    candidate_repo = getattr(args, 'candidate_repo', None)
    oracle_repo = getattr(args, 'oracle_repo', None)
    if bool(candidate_repo) != bool(oracle_repo):
        raise ValueError('candidate and oracle checkout paths must be supplied together')
    if candidate_repo:
        clean_revision(candidate_repo, args.candidate_sha)
        clean_revision(oracle_repo, args.oracle_revision)
    require_proof = getattr(args, 'require_boris_proof', False)
    collect_proc_diag = bool(getattr(args, 'collect_proc_diagnostics', False))
    if collect_proc_diag:
        benchmark_proc_diag.source_for_system(platform.system())
    proof_path = getattr(args, 'proof_path', None)
    if require_proof:
        if proof_path and proof_path != 'dist/_boris/proof':
            raise ValueError('Boris proof inventory must be at dist/_boris/proof')
        proof_path = 'dist/_boris/proof'
    if proof_path and (Path(proof_path).is_absolute() or '..' in Path(proof_path).parts or Path(proof_path).as_posix() != proof_path or proof_path == '.'):
        raise ValueError('proof path must be relative to the site')
    if (source / 'dist').exists() or (source / '.boris').exists():
        raise ValueError('fixture must not contain dist or .boris state')
    source_manifest = manifest(source)
    if proof_path and Path(proof_path).parts[0] not in ('dist', '.boris'):
        proof_input = source / proof_path
        if proof_input.exists() or any((source / parent).is_file() for parent in Path(proof_path).parents if str(parent) != '.'):
            raise ValueError('external proof path overlaps fixture input')
    expected = getattr(args, 'expected_input_manifest', None)
    if expected and json.loads(expected.read_text()) != source_manifest:
        raise ValueError('fixture does not match pinned input manifest')
    edits = {'leaf': (args.leaf, args.leaf_bytes.read_bytes()),
             'shared': (args.shared, args.shared_bytes.read_bytes())}
    fixture_pin = getattr(args, 'expected_fixture', None)
    if fixture_pin:
        validate_fixture_pin(json.loads(fixture_pin.read_text()), source_manifest, edits)
    if edits['leaf'][0] == edits['shared'][0]:
        raise ValueError('leaf and shared edits must use different paths')
    for scenario, (name, content) in edits.items():
        path = source / name
        if path.is_symlink() or not path.is_file() or source not in path.resolve().parents or path.read_bytes() == content:
            raise ValueError(f'{scenario}: edit must replace an existing fixture file with different bytes')
    binaries = {'zig': args.zig.resolve(), 'blood': args.blood.resolve()}
    build_paths = {'zig': getattr(args, 'oracle_build_record', None), 'blood': getattr(args, 'candidate_build_record', None)}
    if bool(build_paths['zig']) != bool(build_paths['blood']):
        raise ValueError('both build records must be provided together')
    if build_paths['zig']:
        from benchmark_build import verify
        verify(build_paths['zig'], args.oracle_revision, binaries['zig'], oracle_repo)
        verify(build_paths['blood'], args.candidate_sha, binaries['blood'], candidate_repo)
    archive = args.archive.resolve()
    if archive == source or source in archive.parents:
        raise ValueError('archive must be outside fixture')
    archive.mkdir(parents=True, exist_ok=False)
    write_collection_status(archive, 'incomplete', 'collection interrupted before completion')
    shutil.copytree(source, archive / 'input-bytes')
    if manifest(archive / 'input-bytes') != source_manifest:
        raise ValueError('fixture changed while archiving')
    (archive / 'edit-bytes').mkdir()
    for scenario, (_, data) in edits.items():
        (archive / 'edit-bytes' / scenario).write_bytes(data)
    if fixture_pin:
        shutil.copyfile(fixture_pin, archive / 'fixture-pin.json')
    if build_paths['zig']:
        for engine in ('zig', 'blood'):
            shutil.copytree(build_paths[engine], archive / 'builds' / engine)
    observed_host = host_observation()
    metadata = {'mode': 'rehearsal', 'qualification': 'pending', 'collection_status': 'incomplete', 'platform': platform.platform(),
                'machine': platform.machine(), 'observed_host': observed_host, 'host_screen': screen_host(observed_host), 'candidate_sha': args.candidate_sha,
                'runtime_environment': dict(RUNTIME_SETTINGS),
                'oracle_revision': args.oracle_revision, 'blood_toolchain': args.blood_toolchain,
                'zig_toolchain': args.zig_toolchain, 'host_details': args.host_details,
                'build_records': bool(build_paths['zig']),
                'build_record_sha256': {engine: digest(archive / 'builds' / engine / 'build.json') for engine in ('zig', 'blood')} if build_paths['zig'] else None,
                'fixture_pin_sha256': digest(fixture_pin) if fixture_pin else None,
                'fixture_manifest': source_manifest, 'edits': {s: {'path': p, 'sha256': hashlib.sha256(b).hexdigest()} for s, (p, b) in edits.items()},
                'binaries': {k: {'path': str(v), 'sha256': digest(v)} for k, v in binaries.items()},
                'rss_method': '/usr/bin/time maximum resident set size; child-tree accounting unverified',
                'process_diagnostics': collect_proc_diag,
                'process_diagnostics_source_sha256': None,
                'process_diagnostics_sha256': None,
                'checkouts': {'candidate': str(candidate_repo.resolve()), 'oracle': str(oracle_repo.resolve())} if candidate_repo else None,
                'proof_path': proof_path, 'require_boris_proof': require_proof, 'timeout_seconds': TIMEOUT, 'limits': {'wall_seconds_ratio': 2.0, 'peak_rss_bytes_ratio': 2.0}}
    (archive / 'metadata.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
    verdicts = {}
    with tempfile.TemporaryDirectory(prefix='boris-bench-') as temp:
        tmp = Path(temp)
        observed_host['build_filesystem'] = benchmark_filesystem.observe(tmp, observed_host['system'])
        metadata['host_screen'] = screen_host(observed_host)
        (archive / 'metadata.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
        for scenario in SCENARIOS:
            attempts = []
            retry_reason = None
            for attempt in range(2):
                set_dir = archive / scenario / f'set-{attempt + 1:02d}'
                samples = []
                # Warm-up pair followed by ten alternating timed pairs.
                for i in range(-1, 10):
                    order = ('zig', 'blood') if i < 0 or i % 2 == 0 else ('blood', 'zig')
                    measurements, trees, proofs = {}, {}, {}
                    for engine in order:
                        label = 'warmup' if i < 0 else f'pair-{i+1:02d}'
                        write_collection_status(archive, 'incomplete', f'collection interrupted during {scenario} set-{attempt+1:02d} {label} {engine}; inspect its retained logs')
                        root = tmp / engine
                        if root.exists():
                            shutil.rmtree(root)
                        prepare(source, root)
                        log = set_dir / ('warmup' if i < 0 else f'pair-{i+1:02d}') / engine
                        if scenario != 'cold':
                            primed = run(binaries[engine], root, True, log / 'prime', tmp / 'runtime')
                            if not primed['success']:
                                raise ValueError(f'{scenario} {engine}: prime failed')
                            check_inputs(root, source_manifest, proof_path, log / 'prime', f'{scenario} {engine} prime')
                            edit(root, *edits[scenario])
                        expected_input = dict(source_manifest)
                        if scenario != 'cold':
                            edit_path, edit_data = edits[scenario]
                            expected_input[edit_path] = {'bytes': len(edit_data), 'sha256': hashlib.sha256(edit_data).hexdigest()}
                        actual_input = input_manifest(root, proof_path)
                        if actual_input != expected_input:
                            raise ValueError(f'{scenario}: prepared input differs from expected edit')
                        log.mkdir(parents=True, exist_ok=True)
                        (log / 'input-manifest.json').write_text(json.dumps(actual_input, sort_keys=True) + '\n')
                        result = run(binaries[engine], root, scenario != 'cold', log / 'measured', tmp / 'runtime')
                        if not result['success']:
                            raise ValueError(f'{scenario} {engine}: build failed or timed out')
                        check_inputs(root, expected_input, proof_path, log / 'measured', f'{scenario} {engine} measured')
                        trees[engine] = manifest(root / 'dist')
                        shutil.copytree(root / 'dist', log / 'output-bytes')
                        if proof_path:
                            proofs[engine] = manifest(root / proof_path)
                            if require_proof:
                                verify_proof_inventory(proofs[engine])
                            shutil.copytree(root / proof_path, log / 'proof-bytes')
                            (log / 'proof-manifest.json').write_text(json.dumps(proofs[engine], indent=2, sort_keys=True) + '\n')
                        (log / 'output-manifest.json').write_text(json.dumps(trees[engine], indent=2, sort_keys=True) + '\n')
                        if scenario != 'cold':
                            clean = tmp / 'clean'
                            if clean.exists(): shutil.rmtree(clean)
                            prepare(source, clean)
                            edit(clean, *edits[scenario])
                            clean_result = run(binaries[engine], clean, True, log / 'clean', tmp / 'runtime')
                            if clean_result['success']:
                                check_inputs(clean, expected_input, proof_path, log / 'clean', f'{scenario} {engine} clean')
                            clean_tree = manifest(clean / 'dist') if clean_result['success'] else None
                            if clean_tree is not None:
                                shutil.copytree(clean / 'dist', log / 'clean-output-bytes')
                            (log / 'clean-manifest.json').write_text(json.dumps(clean_tree, indent=2, sort_keys=True) + '\n')
                            clean_proof = manifest(clean / proof_path) if clean_result['success'] and proof_path else None
                            if proof_path:
                                if clean_proof is not None:
                                    shutil.copytree(clean / proof_path, log / 'clean-proof-bytes')
                                (log / 'clean-proof-manifest.json').write_text(json.dumps(clean_proof, indent=2, sort_keys=True) + '\n')
                            if not clean_result['success'] or not trees_equal(clean / 'dist', root / 'dist') or (proof_path and not trees_equal(clean / proof_path, root / proof_path)):
                                raise ValueError(f'{scenario} {engine}: clean rebuild mismatch')
                        measurements[engine] = {'engine': engine, 'success': True, 'parity': True,
                            'wall_seconds': result['wall_seconds'], 'peak_rss_bytes': result['peak_rss_bytes']}
                    if not trees_equal(tmp / 'zig' / 'dist', tmp / 'blood' / 'dist') or (proof_path and not trees_equal(tmp / 'zig' / proof_path, tmp / 'blood' / proof_path)):
                        raise ValueError(f'{scenario}: output mismatch')
                    if i >= 0:
                        samples.append([measurements[e] for e in order])
                        (set_dir / 'samples.json').write_text(json.dumps(samples, indent=2) + '\n')
                attempts.append(samples)
                result = evaluate_attempts(attempts, retry_reason)
                (archive / scenario / 'verdict.json').write_text(json.dumps(result, indent=2) + '\n')
                if result['verdict'] != 'inconclusive' or attempt == 1:
                    break
                retry = getattr(args, 'retry', None)
                retry_reason = retry(scenario) if retry else None
                if not retry_reason or not retry_reason.strip():
                    break
            verdicts[scenario] = result
        if collect_proc_diag:
            source_path = benchmark_proc_diag.source_for_system(observed_host['system'])
            helper = benchmark_proc_diag.compile_diagnostic(observed_host['system'], tmp / 'benchmark-proc-diag')
            diag_digests = {}
            for scenario in SCENARIOS:
                diag_digests[scenario] = {}
                for engine in ('zig', 'blood'):
                    write_collection_status(archive, 'incomplete', f'collection interrupted during process-diagnostic {scenario} {engine}')
                    root = tmp / f'diag-{engine}'
                    if root.exists():
                        shutil.rmtree(root)
                    prepare(source, root)
                    if scenario != 'cold':
                        prime_log = tmp / 'diag-prime-log'
                        if prime_log.exists():
                            shutil.rmtree(prime_log)
                        primed = run(binaries[engine], root, True, prime_log, tmp / 'runtime')
                        if not primed['success']:
                            raise ValueError(f'process diagnostic {scenario} {engine}: prime failed')
                        edit(root, *edits[scenario])
                    expected_cmd = build_command(binaries[engine], scenario != 'cold')
                    code, record = benchmark_proc_diag.run_diagnostic(
                        helper, expected_cmd, root, tmp / 'runtime', RUNTIME_SETTINGS, timeout=TIMEOUT,
                    )
                    diag_path = archive / 'process-diagnostics' / scenario / f'{engine}.json'
                    diag_path.parent.mkdir(parents=True, exist_ok=True)
                    diag_path.write_text(json.dumps(record, indent=2, sort_keys=True) + '\n')
                    diag_digests[scenario][engine] = digest(diag_path)
                    if code != 0:
                        raise ValueError(f'process diagnostic {scenario} {engine}: {record.get("reason", "rejected")}')
                    benchmark_proc_diag.validate_record(
                        record,
                        expected_system=observed_host['system'],
                        expected_command=expected_cmd,
                        timeout_seconds=TIMEOUT,
                    )
            metadata['process_diagnostics_source_sha256'] = digest(source_path)
            metadata['process_diagnostics_sha256'] = diag_digests
    if (manifest(source) != source_manifest
            or (fixture_pin and digest(fixture_pin) != metadata['fixture_pin_sha256'])
            or any(digest(path) != metadata['binaries'][engine]['sha256'] for engine, path in binaries.items())):
        raise ValueError('fixture or executable changed during collection')
    if benchmark_power.observe(observed_host['system'], observed_host['logical_cpu_ids']) != observed_host['power']:
        raise ValueError('host power settings changed during collection')
    if candidate_repo:
        clean_revision(candidate_repo, args.candidate_sha)
        clean_revision(oracle_repo, args.oracle_revision)
    if build_paths['zig']:
        verify(archive / 'builds/zig', args.oracle_revision, binaries['zig'], oracle_repo)
        verify(archive / 'builds/blood', args.candidate_sha, binaries['blood'], candidate_repo)
    metadata['collection_status'] = 'complete'
    (archive / 'metadata.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
    write_collection_status(archive, 'complete', 'collection completed; qualification remains pending')
    return verdicts


def write_collection_status(archive, status, reason):
    target = archive / 'collection-status.json'
    temporary = archive / '.collection-status.tmp'
    temporary.write_text(json.dumps({'status': status, 'reason': reason, 'qualification': 'pending'}, indent=2) + '\n')
    os.replace(temporary, target)


@contextmanager
def collector_lock():
    """Serialize cooperating collectors for this account, independent of TMPDIR."""
    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    directory = home / '.boris-benchmark-lock'
    try:
        directory.mkdir(mode=0o700)
    except FileExistsError:
        pass
    directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory_fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('benchmark lock directory is not private')
        fd = os.open('collector.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=directory_fd)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1:
                raise ValueError('benchmark lock file is not private')
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError('another benchmark collector is running for this user') from exc
            yield
        finally:
            os.close(fd)
    finally:
        os.close(directory_fd)


def collect(args):
    with collector_lock():
        return collect_locked(args)


def collect_locked(args):
    archive = args.archive.resolve()
    existed = archive.exists()
    try:
        return _collect(args)
    except BaseException as exc:
        if not existed and (archive / 'collection-status.json').is_file():
            try:
                previous = json.loads((archive / 'collection-status.json').read_text())['reason']
                write_collection_status(archive, 'failed', f'{previous}\n{type(exc).__name__}: {exc}\n{traceback.format_exc()}')
            except OSError:
                pass
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for option in ('fixture', 'zig', 'blood', 'archive', 'leaf-bytes', 'shared-bytes'):
        p.add_argument('--' + option, type=Path, required=True)
    for option in ('leaf', 'shared', 'candidate-sha', 'oracle-revision', 'blood-toolchain', 'zig-toolchain', 'host-details'):
        p.add_argument('--' + option, required=True)
    p.add_argument('--candidate-build-record', type=Path)
    p.add_argument('--oracle-build-record', type=Path)
    p.add_argument('--expected-fixture', type=Path, help='pin input manifest and both edit payloads')
    p.add_argument('--candidate-repo', type=Path)
    p.add_argument('--oracle-repo', type=Path)
    p.add_argument('--expected-input-manifest', type=Path, help='require an exact JSON input manifest')
    p.add_argument('--require-boris-proof', action='store_true', help='require six standard Boris proof files in dist')
    p.add_argument('--collect-proc-diagnostics', action='store_true', help='run untimed Darwin/Linux process-event diagnostics per scenario and engine')
    p.add_argument('--proof-path', help='relative proof output directory to compare')
    p.add_argument('--interactive-retry', action='store_true', help='ask for load investigation before a noisy-set retry')
    args = p.parse_args()
    if args.interactive_retry:
        args.retry = lambda scenario: input(f'{scenario} noisy; investigate load, then enter retry reason (empty to stop): ')
    try:
        verdicts = collect(args)
        print(json.dumps({'qualification': 'pending', 'scenario_verdicts': verdicts}, indent=2))
        return 0
    except (OSError, ValueError, InvalidSample) as exc:
        print(f'benchmark failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
