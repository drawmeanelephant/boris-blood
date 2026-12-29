"""Translate the pinned Zig oracle's generated Unicode 17 tables to Blood.

Usage: python3 scripts/generate_unicode_id_tables.py ORACLE/src/unicode_caseless_tables.zig
The source is from Boris b19bccc3 (MIT), generated from Unicode 17.0.0
CaseFolding.txt and UnicodeData.txt; see the source for their SHA-256 pins.
"""
from pathlib import Path
import hashlib
import re
import sys

raw = Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(raw).hexdigest() == "c4d94ef6cc2cb72600d9aa5ab102fb9fda0310d96dd6b3d4345ffae5309003fa"
source = raw.decode()
def section(name):
    return re.search(r'pub const ' + name + r' = \[_\].*?\{(.*?)\n\};', source, re.S).group(1)

def records(name, fields):
    body = section(name)
    pattern = r'\.\{\s*' + r',\s*'.join(r'\.' + field + r' = (0x[0-9A-Fa-f]+|\d+)' for field in fields) + r'\s*\}'
    return [int(value, 0) for row in re.findall(pattern, body) for value in row]

def scalars(name):
    return [int(value, 0) for value in re.findall(r'0x[0-9A-Fa-f]+|\b\d+\b', section(name))]

arrays = {
    'ID_FOLD_INDEX': records('case_fold_index', ['cp', 'offset', 'len']),
    'ID_FOLD_DATA': scalars('case_fold_data'),
    'ID_DECOMP_INDEX': records('canon_decomp_index', ['cp', 'offset', 'len']),
    'ID_DECOMP_DATA': scalars('canon_decomp_data'),
    'ID_CCC_RANGES': records('ccc_ranges', ['first', 'last', 'ccc']),
}
assert [len(v) for v in arrays.values()] == [4758, 1706, 6243, 3450, 1209], [len(v) for v in arrays.values()]
output = ['/// Generated from the pinned Zig Boris b19bccc3 Unicode 17 tables (MIT).',
          '/// See scripts/generate_unicode_id_tables.py for provenance.', 'namespace boris.core', '']
for name, values in arrays.items():
    output.append(f'const {name}: [u32; {len(values)}] = [')
    for i in range(0, len(values), 12):
        output.append('    ' + ', '.join(hex(v) for v in values[i:i+12]) + ',')
    output.extend([']', ''])
Path('packages/core/unicode_id_tables.blood').write_text('\n'.join(output))
