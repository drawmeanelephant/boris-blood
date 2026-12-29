"""Synthetic overlapping-process RSS experiment; never qualification evidence."""
import json
import platform
import re
import subprocess
import sys

CHILD = '''import resource
x = bytearray(128 * 1024 * 1024)
print("child_peak", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
'''
PARENT = '''import resource, subprocess, sys
x = bytearray(128 * 1024 * 1024)
child = subprocess.run([sys.executable, "-c", sys.argv[1]], capture_output=True, text=True, check=True)
print(child.stdout.strip())
print("parent_peak", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
'''


def interpret(parent, child, reported):
    if any(isinstance(x, bool) or not isinstance(x, int) or x <= 0 for x in (parent, child, reported)):
        raise ValueError('missing or invalid RSS metric')
    return {'parent_bytes': parent, 'child_bytes': child, 'time_bytes': reported,
            'sum_individual_peaks_bytes': parent + child,
            'time_below_sum': reported < parent + child,
            'qualification': 'pending'}


def probe():
    system = platform.system()
    if system == 'Darwin':
        flags, pattern, scale = ['-l'], r'(\d+)\s+maximum resident set size', 1
    elif system == 'Linux':
        flags, pattern, scale = ['-v'], r'Maximum resident set size \(kbytes\):\s*(\d+)', 1024
    else:
        raise ValueError('unsupported platform')
    run = subprocess.run(['/usr/bin/time', *flags, sys.executable, '-c', PARENT, CHILD],
                         capture_output=True, text=True, timeout=30, check=True)
    parent = re.search(r'parent_peak\s+(\d+)', run.stdout)
    child = re.search(r'child_peak\s+(\d+)', run.stdout)
    reported = re.search(pattern, run.stderr)
    if not all((parent, child, reported)):
        raise ValueError('missing RSS output')
    result = interpret(int(parent.group(1)) * scale, int(child.group(1)) * scale,
                       int(reported.group(1)) * scale)
    result.update({'platform': platform.platform(), 'stdout': run.stdout, 'stderr': run.stderr,
                   'note': 'Individual lifetime peaks are not a measured simultaneous tree peak; this diagnostic is not a qualifying run.'})
    return result


if __name__ == '__main__':
    print(json.dumps(probe(), indent=2))
