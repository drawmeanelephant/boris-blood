"""Rehearsal-only Darwin process-denial canaries, not qualification evidence."""
import json
import platform
import subprocess
import sys

PROFILE = '(version 1) (allow default) (deny process-fork)'
PROGRAMS = {
    'fork': '''import os, sys
try:
    child = os.fork()
except PermissionError:
    print('denied')
else:
    if child == 0: os._exit(0)
    os.waitpid(child, 0)
    sys.exit(2)
''',
    'spawn': '''import os, sys
try:
    child = os.posix_spawn('/usr/bin/true', ['/usr/bin/true'], os.environ)
except PermissionError:
    print('denied')
else:
    os.waitpid(child, 0)
    sys.exit(2)
''',
    'thread': '''import threading
thread = threading.Thread(target=lambda: print('thread-ok'))
thread.start()
thread.join()
''',
}


def probe():
    result = {'qualification': 'pending', 'platform': platform.system(), 'canaries': {}}
    if result['platform'] != 'Darwin':
        result['reason'] = 'Darwin sandbox canaries unavailable on this platform'
        return result
    for name, program in PROGRAMS.items():
        try:
            process = subprocess.run(['/usr/bin/sandbox-exec', '-p', PROFILE, sys.executable, '-c', program],
                                     capture_output=True, text=True, timeout=10)
            expected = 'thread-ok' if name == 'thread' else 'denied'
            result['canaries'][name] = {'passed': process.returncode == 0 and process.stdout.strip() == expected,
                                        'exit_code': process.returncode, 'stdout': process.stdout, 'stderr': process.stderr}
        except (OSError, subprocess.TimeoutExpired) as exc:
            result['canaries'][name] = {'passed': False, 'error': str(exc)}
    result['reason'] = 'undocumented deprecated sandbox interface; canaries do not establish qualification'
    return result


if __name__ == '__main__':
    print(json.dumps(probe(), indent=2))
