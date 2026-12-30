"""Observe benchmark host power settings without storing volatile or device IDs."""
import os
from pathlib import Path
import re
import subprocess


def darwin_power_source(text):
    match = re.search(r"Now drawing from '([^']+)'", text)
    if not match:
        return None
    source = match.group(1)
    if source == 'AC Power':
        return 'ac'
    if source == 'Battery Power':
        return 'battery'
    return None


def darwin_low_power_mode(text):
    match = re.search(r'^\s*lowpowermode\s+([01])\s*$', text, re.M)
    if not match:
        return None
    return match.group(1) == '1'


def linux_cpu_governors(logical_cpu_ids=None, *, sys_cpu='/sys/devices/system/cpu'):
    root = Path(sys_cpu)
    if not root.is_dir():
        return None
    if logical_cpu_ids is not None:
        if not logical_cpu_ids:
            return None
        cpu_dirs = [root / f'cpu{cpu_id}' for cpu_id in logical_cpu_ids]
    else:
        cpu_dirs = sorted(
            (p for p in root.iterdir() if p.is_dir() and re.fullmatch(r'cpu\d+', p.name)),
            key=lambda p: int(p.name[3:]),
        )
        if not cpu_dirs:
            return None
    governors = set()
    for cpu_dir in cpu_dirs:
        gov_file = cpu_dir / 'cpufreq/scaling_governor'
        try:
            value = gov_file.read_text().strip()
        except OSError:
            return None
        if not value:
            return None
        governors.add(value)
    return sorted(governors)


def linux_power_source(*, sys_power_supply='/sys/class/power_supply'):
    root = Path(sys_power_supply)
    if not root.is_dir():
        return None
    mains_online = False
    mains_offline = False
    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        try:
            kind = (entry / 'type').read_text().strip().lower()
        except OSError:
            continue
        if kind == 'battery':
            try:
                status = (entry / 'status').read_text().strip().lower()
            except OSError:
                continue
            if status == 'discharging':
                return 'battery'
        elif kind == 'mains':
            try:
                online = (entry / 'online').read_text().strip()
            except OSError:
                continue
            if online == '1':
                mains_online = True
            elif online == '0':
                mains_offline = True
    if mains_online:
        return 'ac'
    if mains_offline:
        return 'battery'
    return None


def observe(system, logical_cpu_ids=None, *, sys_cpu='/sys/devices/system/cpu',
            sys_power_supply='/sys/class/power_supply'):
    result = {'power_source': None, 'low_power_mode': None, 'cpu_governors': None}
    if system == 'Darwin':
        env = dict(os.environ, LC_ALL='C')
        try:
            batt = subprocess.check_output(
                ['/usr/bin/pmset', '-g', 'batt'], text=True, env=env,
                stderr=subprocess.DEVNULL, timeout=10,
            )
            result['power_source'] = darwin_power_source(batt)
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            settings = subprocess.check_output(
                ['/usr/bin/pmset', '-g'], text=True, env=env,
                stderr=subprocess.DEVNULL, timeout=10,
            )
            result['low_power_mode'] = darwin_low_power_mode(settings)
        except (OSError, subprocess.SubprocessError):
            pass
    elif system == 'Linux':
        result['power_source'] = linux_power_source(sys_power_supply=sys_power_supply)
        result['cpu_governors'] = linux_cpu_governors(logical_cpu_ids, sys_cpu=sys_cpu)
    return result
