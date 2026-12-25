# -*- coding: utf-8 -*-
"""Pack the minimal AI authoring kit into dist/ParamCard_AI_Kit.zip.

usage: python pack_ai_kit.py [--out path.zip]

The kit is what you send to another machine: another AI unzips it, reads
AI_CARD_AUTHORING.md, writes cards/<ID>.json + detail/<ID>.json and runs
`python validate_card.py` (stdlib only, no pip installs needed).
"""
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
# Samples/detail live in the shared work folder <app>\data when present (merged dev+installed layout);
# inside the kit they are still shipped at the kit root as cards/ + detail/ + empty out/.
DATA = os.path.join(HERE, 'data') if os.path.isdir(os.path.join(HERE, 'data', 'cards')) else HERE

FILES = [
    'AI_CARD_AUTHORING.md',
    'AI_PROMPT.md',
    'README.md',
    'LICENSE',
    'validate_card.py',
    'server.py',
    'start.bat',
    'schema/equipment-card.v1.schema.json',
]
DIRS_HERE = ['web']                             # every file inside (skip __pycache__ / *.pyc)
DIRS_DATA = ['cards', 'detail']                 # read from DATA, packed as cards/ detail/
DIRS_PY = ['core']                              # only *.py (skip __pycache__)
EMPTY_DIRS = ['out']


def _iter_dir(base_root, rel, only_py=False):
    base = os.path.join(base_root, rel)
    for root, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d != '__pycache__')
        for fn in sorted(files):
            if only_py and not fn.endswith('.py'):
                continue
            if fn.endswith('.pyc'):
                continue
            full = os.path.join(root, fn)
            yield os.path.relpath(full, base_root).replace('\\', '/')


def main(argv):
    out = os.path.join(HERE, 'dist', 'ParamCard_AI_Kit.zip')
    if '--out' in argv:
        out = os.path.abspath(argv[argv.index('--out') + 1])
    os.makedirs(os.path.dirname(out), exist_ok=True)

    missing = [f for f in FILES if not os.path.exists(os.path.join(HERE, f))]
    missing += [d for d in DIRS_DATA if not os.path.isdir(os.path.join(DATA, d))]
    if missing:
        print('[FAIL] missing files: %s' % ', '.join(missing))
        return 1

    entries = []
    for f in FILES:
        entries.append((f, os.path.join(HERE, f)))
    for d in DIRS_HERE:
        entries += [(rel, os.path.join(HERE, rel)) for rel in _iter_dir(HERE, d)]
    for d in DIRS_DATA:
        entries += [(rel, os.path.join(DATA, rel)) for rel in _iter_dir(DATA, d)]
    for d in DIRS_PY:
        entries += [(rel, os.path.join(HERE, rel)) for rel in _iter_dir(HERE, d, only_py=True)]

    n = 0
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel, full in entries:
            z.write(full, 'ParamCard_AI_Kit/' + rel)
            n += 1
        for d in EMPTY_DIRS:
            z.writestr('ParamCard_AI_Kit/%s/' % d, '')
            n += 1
    size = os.path.getsize(out)
    print('[ OK ] %s  (%d entries, %.1f KB)' % (out, n, size / 1024.0))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
