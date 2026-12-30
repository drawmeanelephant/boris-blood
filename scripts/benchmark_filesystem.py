"""Observe the benchmark temporary filesystem without storing paths or devices."""
import os
from pathlib import Path
import plistlib
import re
import subprocess

NETWORK = frozenset(('nfs', 'nfs4', 'cifs', 'smbfs', 'smb3', 'afpfs', 'sshfs', '9p', 'ceph', 'glusterfs'))


def unescape_mount(value):
    return re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), value)


def linux_mount(path, text):
    path = os.path.realpath(path)
    matches = []
    for line in text.splitlines():
        fields = line.split()
        try:
            sep = fields.index('-')
            mount = unescape_mount(fields[4])
            if os.path.commonpath((path, mount)) == mount:
                matches.append((len(mount), fields[2], fields[sep + 1]))
        except (ValueError, IndexError):
            continue
    if not matches:
        raise ValueError('mount not found')
    deepest = max(item[0] for item in matches)
    candidates = [item for item in matches if item[0] == deepest]
    if len(candidates) != 1:
        raise ValueError('ambiguous stacked mount')
    _, device, fs = candidates[0]
    return device, fs.lower()


def darwin_df_mount(text):
    lines = text.splitlines()
    fields = lines[-1].split(None, 5)
    if len(fields) != 6:
        raise ValueError('unrecognized df output')
    return fields[0], fields[5]


def observe(path, system, *, mountinfo='/proc/self/mountinfo', sys_block='/sys/dev/block'):
    result = {'filesystem': None, 'local': None, 'rotational': None}
    try:
        path = os.path.realpath(path)
        if system == 'Linux':
            device, fs = linux_mount(path, Path(mountinfo).read_text())
            result['filesystem'] = fs
            if fs in NETWORK or fs.startswith('fuse.sshfs'):
                result['local'] = False
            else:
                block = Path(sys_block) / device
                if block.exists() and re.fullmatch(r'\d+:\d+', device):
                    block = block.resolve()
                    if (block / 'partition').exists():
                        block = block.parent
                    slaves = block / 'slaves'
                    if '/virtual/' not in str(block) and (not slaves.exists() or not any(slaves.iterdir())):
                        value = (block / 'queue/rotational').read_text().strip()
                        if value in ('0', '1'):
                            result['rotational'] = value == '1'
        elif system == 'Darwin':
            env = dict(os.environ, LC_ALL='C')
            df = subprocess.check_output(['/bin/df', '-P', path], text=True, env=env, stderr=subprocess.DEVNULL, timeout=10)
            device, mount = darwin_df_mount(df)
            if device.startswith('//') or ':' in device:
                result['local'] = False
            info = plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil', 'info', '-plist', mount], stderr=subprocess.DEVNULL, timeout=10))
            fs = info.get('FilesystemType')
            if isinstance(fs, str) and fs:
                result['filesystem'] = fs.lower()
            if info.get('Internal') is True and result['local'] is not False:
                result['local'] = True
            if info.get('SolidState') is True:
                result['rotational'] = False
            elif info.get('SolidState') is False and info.get('VirtualOrPhysical') == 'Physical':
                result['rotational'] = True
    except (OSError, ValueError, IndexError, subprocess.SubprocessError, plistlib.InvalidFileException):
        pass
    return result
