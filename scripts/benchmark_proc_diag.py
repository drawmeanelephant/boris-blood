"""Untimed Darwin/Linux process-event diagnostic runner and archive validator.

Wraps scripts/benchmark_darwin_proc.c and scripts/benchmark_linux_proc.c for
rehearsal archives. An observed-no-child record is diagnostic evidence only and
never qualifies process-tree peak RSS on its own.
"""
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess

SCRIPTS_DIR = Path(__file__).resolve().parent
DIAGNOSTIC_SOURCES = {
    'Darwin': SCRIPTS_DIR / 'benchmark_darwin_proc.c',
    'Linux': SCRIPTS_DIR / 'benchmark_linux_proc.c',
}
SCENARIOS = ('cold', 'leaf', 'shared')
ENGINES = ('zig', 'blood')


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_for_system(system):
    source = DIAGNOSTIC_SOURCES.get(system)
    if source is None:
        raise ValueError(f'unsupported platform for process diagnostic: {system}')
    if not source.is_file():
        raise ValueError(f'missing process diagnostic source: {source}')
    return source


def compile_diagnostic(system, output_path):
    source = source_for_system(system)
    output_path = Path(output_path)
    try:
        proc = subprocess.run(
            ['cc', '-Wall', '-Wextra', '-Werror', str(source), '-o', str(output_path)],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f'failed to compile process diagnostic: {exc}') from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise ValueError(f'failed to compile process diagnostic: {detail}')
    return output_path


def run_diagnostic(helper_binary, command, root, runtime, runtime_settings, timeout=120, delay_ms=0):
    runtime = Path(runtime)
    runtime.mkdir(mode=0o700)
    try:
        home, temp = runtime / 'home', runtime / 'tmp'
        home.mkdir(mode=0o700)
        temp.mkdir(mode=0o700)
        env = {
            'PATH': runtime_settings['PATH'],
            'LC_ALL': runtime_settings['LC_ALL'],
            'TZ': runtime_settings['TZ'],
            'HOME': str(home),
            'TMPDIR': str(temp),
        }
        proc = subprocess.run(
            [str(helper_binary), str(timeout), str(delay_ms), '--', *command],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout + 15,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f'process diagnostic execution failed: {exc}') from exc
    finally:
        shutil.rmtree(runtime)
    try:
        record = json.loads(proc.stdout)
    except ValueError as exc:
        raise ValueError(f'process diagnostic emitted invalid JSON: {exc}') from exc
    if not isinstance(record, dict):
        raise ValueError('process diagnostic output must be a JSON object')
    return proc.returncode, record


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_nonneg_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def validate_record(record, *, expected_system, expected_command, timeout_seconds=120):
    """Fail-closed validation for a single process-event diagnostic JSON record."""
    if not isinstance(record, dict):
        raise ValueError('process diagnostic record must be a JSON object')
    if record.get('qualification') != 'pending':
        raise ValueError('process diagnostic qualification must remain pending')
    if record.get('diagnostic') != 'observed-no-child':
        reason = record.get('reason') or 'no reason recorded'
        raise ValueError(f'process diagnostic rejected: {record.get("diagnostic")!r} ({reason})')
    if record.get('failure_stage') != 'complete':
        raise ValueError('process diagnostic failure_stage is not complete')
    if record.get('system') != expected_system:
        raise ValueError('process diagnostic system mismatch')
    for key in ('kernel', 'kernel_version', 'reason'):
        val = record.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f'process diagnostic missing {key}')
    if record.get('command') != expected_command:
        raise ValueError('process diagnostic command mismatch')
    if record.get('exit_observed') is not True:
        raise ValueError('process diagnostic did not observe exit')
    if record.get('reaped') is not True:
        raise ValueError('process diagnostic did not reap leader')
    if record.get('cleanup_attempted') is not False:
        raise ValueError('process diagnostic attempted cleanup on passing record')
    if record.get('wait_status') != 0:
        raise ValueError('process diagnostic wait_status is nonzero')
    if not _is_int(record.get('timeout_seconds')) or record['timeout_seconds'] != timeout_seconds:
        raise ValueError('process diagnostic timeout_seconds mismatch')
    if not _is_int(record.get('flags')) or record['flags'] <= 0:
        raise ValueError('process diagnostic flags invalid')
    if not _is_int(record.get('maxrss_bytes')) or record['maxrss_bytes'] <= 0:
        raise ValueError('process diagnostic maxrss_bytes invalid')
    if not _is_int(record.get('delay_ms')) or not (0 <= record['delay_ms'] <= 1000):
        raise ValueError('process diagnostic delay_ms invalid')
    for key in ('spawn_begin_to_exit_event_seconds', 'suspended_setup_seconds'):
        if not _is_nonneg_number(record.get(key)):
            raise ValueError(f'process diagnostic {key} invalid')
    return {
        'diagnostic': record['diagnostic'],
        'maxrss_bytes': record['maxrss_bytes'],
        'flags': record['flags'],
    }


def validate_archive_diagnostics(archive, metadata, build_command_fn):
    """Validate all archived per-scenario, per-engine process-event diagnostics."""
    archive = Path(archive)
    source_sha = metadata.get('process_diagnostics_source_sha256')
    if not isinstance(source_sha, str) or not re.fullmatch(r'[0-9a-f]{64}', source_sha):
        raise ValueError('invalid process_diagnostics_source_sha256')
    digests = metadata.get('process_diagnostics_sha256')
    if not isinstance(digests, dict) or set(digests) != set(SCENARIOS):
        raise ValueError('incomplete process_diagnostics_sha256')
    expected_system = metadata['observed_host']['system']
    timeout_seconds = metadata['timeout_seconds']
    summary = {}
    for scenario in SCENARIOS:
        scenario_digests = digests.get(scenario)
        if not isinstance(scenario_digests, dict) or set(scenario_digests) != set(ENGINES):
            raise ValueError(f'incomplete process_diagnostics_sha256 for {scenario}')
        summary[scenario] = {}
        for engine in ENGINES:
            record_path = archive / 'process-diagnostics' / scenario / f'{engine}.json'
            if not record_path.is_file() or record_path.is_symlink():
                raise ValueError(f'missing process diagnostic record: {scenario}/{engine}')
            expected_sha = scenario_digests.get(engine)
            if not isinstance(expected_sha, str) or _digest(record_path) != expected_sha:
                raise ValueError(f'process diagnostic record changed: {scenario}/{engine}')
            record = json.loads(record_path.read_text())
            expected_cmd = build_command_fn(metadata['binaries'][engine]['path'], scenario != 'cold')
            summary[scenario][engine] = validate_record(
                record,
                expected_system=expected_system,
                expected_command=expected_cmd,
                timeout_seconds=timeout_seconds,
            )
    return summary
