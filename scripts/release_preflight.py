"""Screen a release host before collection or package transfer, without qualifying it."""
import argparse
import json
from pathlib import Path
import platform
import tempfile


def benchmark_screen():
    import benchmark_filesystem
    import benchmark_release

    host = benchmark_release.host_observation()
    with tempfile.TemporaryDirectory(prefix='boris-bench-') as tmp:
        host['build_filesystem'] = benchmark_filesystem.observe(Path(tmp), host['system'])
    return host, benchmark_release.screen_host(host)


def package_screen():
    from verify_package import RELEASE_PLATFORMS, check_zig_paths

    host = {'system': platform.system(), 'machine': platform.machine()}
    reasons = []
    if (host['system'].lower(), host['machine'].lower()) not in RELEASE_PLATFORMS:
        reasons.append('unsupported release platform')
    try:
        check_zig_paths()
    except RuntimeError as exc:
        reasons.append(str(exc))
    return host, {
        'status': 'ineligible' if reasons else 'unverified',
        'reasons': reasons,
        'unverified': ['clean host provisioning', 'Zig outside PATH', 'absolute-path helpers'],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('role', choices=('benchmark', 'package'))
    args = parser.parse_args(argv)
    host, screen = benchmark_screen() if args.role == 'benchmark' else package_screen()
    print(json.dumps({'role': args.role, 'qualification': 'pending',
                      'observed_host': host, 'host_screen': screen}, indent=2))
    return 1 if screen['status'] == 'ineligible' else 0


if __name__ == '__main__':
    raise SystemExit(main())
