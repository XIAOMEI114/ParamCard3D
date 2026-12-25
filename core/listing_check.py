# -*- coding: utf-8 -*-
"""Read-back self check for a generated PDMS Dblisting (.txt).

Why: build_listing() produces lines from cards + detail in memory. This module parses the
finished text back (independently of the generator's element list) and verifies:
  * structure: INPUT BEGIN/FINISH, every NEW has a matching END, allowed parent/child types
  * names: unique across the whole listing; named elements have a /NAME
  * DESC: printable ASCII without single quotes, 1..100 chars (PDMS 12.1 limits)
  * dimensions: XLEN/YLEN/ZLEN/DIAM/HEIG/RADI/RINS/ROUT/DTOP/DBOT are numbers and in range
  * counts: element counts equal the generator summary (expect={'elements','by_type'})
  * when cards are given: EQUIPMENT/STRU origin POS equals card pdms.pos_mm, and every
    card NOZZLE's equipment-local POS equals t2p(pos_local_m) within 0.01 mm

Every issue is a Finding with an L-1xx rule code (see core/rules.py).

    check_listing(lines, cards=None, expect=None) -> dict
    check_file(path, cards=None, expect=None)     -> dict
    result = {'ok': bool, 'counts': {TYPE: n}, 'elements': n, 'issues': [Finding], 'summary': str}
"""
import math
import re

from .rules import finding
from .export_pdms import PDMS_EQUIP_KEYWORDS

ELEMENT_TYPES = (
    'SITE', 'ZONE', 'DATUM', 'EQUIPMENT', 'SUBEQUIPMENT', 'NOZZLE',
    'BOX', 'CYLINDER', 'CONE', 'CTORUS',
    'STRU', 'FRMW', 'SCTN', 'PANEL', 'PLOOP', 'PAVERT',
)
ANON_TYPES = {'PLOOP', 'PAVERT'}
ALLOWED_PARENTS = {
    'SITE': {None},
    'ZONE': {'SITE'},
    'DATUM': {'ZONE', 'SITE'},
    'EQUIPMENT': {'SITE', 'ZONE'},
    'SUBEQUIPMENT': {'EQUIPMENT'},
    'NOZZLE': {'EQUIPMENT'},
    'BOX': {'SUBEQUIPMENT'},
    'CYLINDER': {'SUBEQUIPMENT'},
    'CONE': {'SUBEQUIPMENT'},
    'CTORUS': {'SUBEQUIPMENT'},
    'STRU': {'SITE', 'ZONE'},
    'FRMW': {'STRU'},
    'SCTN': {'FRMW'},
    'PANEL': {'FRMW'},
    'PLOOP': {'PANEL'},
    'PAVERT': {'PLOOP'},
}
POSITIVE_ATTRS = {'XLEN', 'YLEN', 'ZLEN', 'DIAM', 'HEIG', 'RADI', 'ROUT'}
NONNEG_ATTRS = {'DTOP', 'DBOT', 'RINS'}
PLAIN_NUM_ATTRS = {'GRADE', 'FIRE', 'NUMBER', 'TEMP', 'PRES', 'USRWEIGHT', 'TPAR', 'TARE'}
DESC_MAX = 100
POS_TOL_MM = 0.01
_NUM_RE = re.compile(r'^-?\d+(?:\.\d+)?$')


def _num(s):
    """Numeric attribute value; PDMS structure attributes may carry a 'mm' suffix (HEIG 500mm)."""
    if isinstance(s, str) and s.endswith('mm'):
        s = s[:-2]
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def _parse_pos(rest):
    """'E -5600 N 0 U 0' or 'E 0mm N 0mm U 0mm' / 'W 650mm S 650mm U 0mm' -> (E, N, U) or None."""
    toks = rest.split()
    if len(toks) != 6:
        return None
    vals = {'E': 0.0, 'N': 0.0, 'U': 0.0}
    sign = {'E': ('E', 1.0), 'W': ('E', -1.0), 'N': ('N', 1.0), 'S': ('N', -1.0),
            'U': ('U', 1.0), 'D': ('U', -1.0)}
    for i in (0, 2, 4):
        d = toks[i]
        v = toks[i + 1]
        if v.endswith('mm'):
            v = v[:-2]
        if d not in sign or not _NUM_RE.match(v):
            return None
        key, sg = sign[d]
        vals[key] += sg * float(v)
    return (vals['E'], vals['N'], vals['U'])


def _close(a, b, tol=POS_TOL_MM):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def check_listing(lines, cards=None, expect=None):
    """Parse and verify generated listing lines. Returns a result dict (see module doc)."""
    issues = []

    def issue(code, msg):
        issues.append(finding(code, msg))

    counts = {}
    stack = []                      # open blocks: {'type','name','line','pos'}
    elements = []                   # every NEW block (named or anonymous): type/name/parent/line/pos
    by_name = {}
    input_started = False
    input_finished = False
    allowed_kw = set(PDMS_EQUIP_KEYWORDS) | {'INPUT'}

    for no, raw in enumerate(lines, 1):
        ln = raw.rstrip('\r\n')
        if not ln.strip():
            continue
        toks = ln.split()
        kw = toks[0]

        if ln == 'INPUT BEGIN':
            if input_started or input_finished:
                issue('L-102', 'line %d: duplicate INPUT BEGIN' % no)
            input_started = True
            continue
        if ln == 'INPUT FINISH':
            if not input_started:
                issue('L-102', 'line %d: INPUT FINISH without INPUT BEGIN' % no)
            # the generator does not emit END for SITE; accept SITE as the only open block here
            if len(stack) == 1 and stack[0]['type'] == 'SITE':
                stack.pop()
            if stack:
                issue('L-102', 'line %d: INPUT FINISH with unclosed block(s): %s'
                      % (no, ', '.join('/%s (%s, line %d)' % (b['name'] or '?', b['type'], b['line']) for b in stack)))
                stack = []
            input_finished = True
            continue
        if kw not in allowed_kw:
            issue('L-101', 'line %d: unknown keyword "%s": %s' % (no, kw, ln[:80]))
            continue
        if not input_started:
            issue('L-102', 'line %d: content before INPUT BEGIN' % no)

        if kw == 'NEW':
            if len(toks) < 2:
                issue('L-101', 'line %d: NEW without element type' % no)
                continue
            typ = toks[1]
            if typ not in ELEMENT_TYPES:
                issue('L-101', 'line %d: unknown element type "%s"' % (no, typ))
                continue
            name = None
            if len(toks) == 3:
                if typ in ANON_TYPES:
                    issue('L-101', 'line %d: NEW %s takes no name (got %s)' % (no, typ, toks[2]))
                elif toks[2].startswith('/') and len(toks[2]) > 1:
                    name = toks[2][1:]
                else:
                    issue('L-105', 'line %d: NEW %s name must look like /NAME (got %r)' % (no, typ, toks[2]))
            elif len(toks) > 3:
                issue('L-101', 'line %d: malformed NEW line: %s' % (no, ln[:80]))
                continue
            elif typ not in ANON_TYPES:
                issue('L-105', 'line %d: NEW %s has no element name' % (no, typ))
            parent = stack[-1] if stack else None
            parent_type = parent['type'] if parent else None
            if parent_type not in ALLOWED_PARENTS[typ]:
                issue('L-103', 'line %d: %s /%s cannot be a child of %s (allowed: %s)'
                      % (no, typ, name or '?', parent_type or '<top>',
                         ', '.join(sorted(x or '<top>' for x in ALLOWED_PARENTS[typ]))))
            if name is not None:
                if name in by_name:
                    issue('L-104', 'line %d: duplicate element name "/%s" (first at line %d)'
                          % (no, name, by_name[name]['line']))
                else:
                    by_name[name] = {'type': typ, 'line': no, 'parent': parent_type, 'pos': None}
            el = {'type': typ, 'name': name, 'parent': parent_type, 'line': no, 'pos': None}
            elements.append(el)
            if name is not None:
                el = by_name[name]   # same dict so POS updates both views
            stack.append({'type': typ, 'name': name, 'line': no, 'el': el})
            counts[typ] = counts.get(typ, 0) + 1
            continue

        if kw == 'END':
            if len(toks) != 1:
                issue('L-101', 'line %d: END takes no arguments' % no)
            if not stack:
                issue('L-102', 'line %d: END without a matching NEW' % no)
            else:
                stack.pop()
            continue

        if not stack:
            issue('L-102', 'line %d: attribute "%s" outside any element' % (no, kw))
            continue
        cur = stack[-1]
        if kw == 'POS':
            p = _parse_pos(ln[4:])
            if p is None:
                issue('L-111', 'line %d: cannot parse POS "%s"' % (no, ln))
            else:
                cur['el']['pos'] = p
                if cur['name'] is not None:
                    by_name[cur['name']]['pos'] = p
            continue
        if kw == 'DESC':
            m = re.match(r"^DESC '(.*)'$", ln)
            if not m:
                issue('L-107', 'line %d: malformed DESC line: %s' % (no, ln[:80]))
            else:
                txt = m.group(1)
                if not txt:
                    issue('L-107', 'line %d: DESC is empty' % no)
                elif len(txt) > DESC_MAX:
                    issue('L-107', 'line %d: DESC has %d chars (> %d)' % (no, len(txt), DESC_MAX))
                elif "'" in txt or any(ord(c) < 32 or ord(c) > 126 for c in txt):
                    issue('L-107', 'line %d: DESC contains non-printable-ASCII or a single quote' % no)
            continue
        if kw in POSITIVE_ATTRS or kw in NONNEG_ATTRS:
            if len(toks) != 2:
                issue('L-111', 'line %d: %s needs one numeric value: %s' % (no, kw, ln[:80]))
                continue
            v = _num(toks[1])
            if v is None or math.isnan(v) or math.isinf(v):
                issue('L-111', 'line %d: %s "%s" is not a number' % (no, kw, toks[1]))
            elif kw in POSITIVE_ATTRS and v <= 0:
                issue('L-106', 'line %d: %s %s must be > 0' % (no, kw, toks[1]))
            elif kw in NONNEG_ATTRS and v < 0:
                issue('L-106', 'line %d: %s %s must be >= 0' % (no, kw, toks[1]))
            continue
        if kw in PLAIN_NUM_ATTRS:
            if len(toks) != 2 or _num(toks[1]) is None:
                issue('L-111', 'line %d: %s "%s" is not a number' % (no, kw, ' '.join(toks[1:])[:40]))
            continue
        # ORI / FUNC / PURP / BUIL / SHOP / SJUS / GTYP / DRNS / DRNE / POSS / POSE / SPRE:
        # accepted as-is (not needed for the read-back invariants above)

    if not input_started:
        issue('L-102', 'missing INPUT BEGIN')
    if input_started and not input_finished:
        issue('L-102', 'missing INPUT FINISH')
    if stack:
        # EOF with open blocks other than the tolerated SITE (e.g. INPUT FINISH missing)
        issue('L-102', 'unclosed block(s) at end of file: %s'
              % ', '.join('/%s (%s, line %d)' % (b['name'] or '?', b['type'], b['line']) for b in stack))

    total = sum(counts.values())

    # ---- counts vs generator summary ----
    if expect:
        exp_counts = expect.get('by_type') or {}
        for typ in sorted(set(exp_counts) | set(counts)):
            a, b = exp_counts.get(typ, 0), counts.get(typ, 0)
            if a != b:
                issue('L-108', 'count mismatch for %s: generator expected %d, file has %d' % (typ, a, b))
        if 'elements' in expect and expect['elements'] != total:
            issue('L-108', 'element total mismatch: generator expected %d, file has %d'
                  % (expect['elements'], total))

    # ---- cross-check with cards: origins and nozzle local coordinates ----
    if cards:
        for card in cards:
            pd = card['pdms']
            eq = pd['equipment']
            kind = pd.get('kind', 'EQUIPMENT')
            want_type = 'STRU' if kind == 'STRUCTURE' else 'EQUIPMENT'
            pos_mm = (float(pd['pos_mm']['E']), float(pd['pos_mm']['N']), float(pd['pos_mm']['U']))
            _check_origin(by_name, eq, want_type, pos_mm, issue)
            for g in card.get('external_piping_groups', []):
                _check_origin(by_name, g['equipment'], 'EQUIPMENT', pos_mm, issue)
                _check_nozzle(by_name, g['equipment'], g['nozzle'], issue)
            for n in card['nozzles']:
                _check_nozzle(by_name, eq, n, issue)

    n_err = len(issues)
    ok = n_err == 0
    summary = ('listing read-back OK: %d elements' % total) if ok else \
              ('listing read-back FAILED: %d issue(s), %d elements parsed' % (n_err, total))
    return {'ok': ok, 'counts': counts, 'elements': total, 'issues': issues, 'summary': summary}


def _check_origin(by_name, name, want_type, pos_mm, issue):
    el = by_name.get(name)
    if el is None:
        issue('L-109', '%s /%s is missing from the listing' % (want_type, name))
        return
    if el['type'] != want_type:
        issue('L-109', '/%s is %s, expected %s' % (name, el['type'], want_type))
        return
    if el['pos'] is None:
        issue('L-109', '%s /%s has no POS line' % (want_type, name))
    elif not _close(el['pos'], pos_mm):
        issue('L-109', '%s /%s origin POS %s != card pdms.pos_mm %s (mm)'
              % (want_type, name, list(el['pos']), list(pos_mm)))


def _check_nozzle(by_name, equipment, n, issue):
    name = n['name']
    el = by_name.get(name)
    if el is None:
        issue('L-110', 'NOZZLE /%s is missing from the listing' % name)
        return
    if el['type'] != 'NOZZLE':
        issue('L-110', '/%s is %s, expected NOZZLE' % (name, el['type']))
        return
    if el['parent'] != 'EQUIPMENT':
        issue('L-110', 'NOZZLE /%s parent is %s, expected EQUIPMENT' % (name, el['parent']))
    x, y, z = n['pos_local_m']
    expected = (x * 1000.0, -z * 1000.0, y * 1000.0)     # t2p: three local (m) -> PDMS local (mm)
    if el['pos'] is None:
        issue('L-110', 'NOZZLE /%s has no POS line' % name)
    elif not _close(el['pos'], expected):
        issue('L-110', 'NOZZLE /%s POS %s != card pos_local_m -> PDMS local %s (mm, owner /%s)'
              % (name, list(el['pos']), list(expected), equipment))


def check_file(path, cards=None, expect=None):
    """Read a generated listing file (UTF-8/ASCII) and run check_listing()."""
    with open(path, encoding='utf-8', newline='') as f:
        lines = f.read().splitlines()
    res = check_listing(lines, cards=cards, expect=expect)
    res['path'] = path
    return res


if __name__ == '__main__':
    import json
    import os
    import sys

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    work = os.path.join(here, 'data')
    if not os.path.isdir(os.path.join(work, 'cards')):
        work = here
    cards = []
    cdir = os.path.join(work, 'cards')
    if os.path.isdir(cdir):
        for fn in sorted(os.listdir(cdir)):
            if fn.endswith('.json'):
                with open(os.path.join(cdir, fn), encoding='utf-8') as f:
                    cards.append(json.load(f))
    paths = args or sorted(os.path.join(work, 'out', fn) for fn in os.listdir(os.path.join(work, 'out'))
                           if fn.endswith('.txt'))
    if not paths:
        print('no listing .txt given/found')
        sys.exit(2)
    bad = 0
    for p in paths:
        res = check_file(p, cards=cards)
        print(('[ OK ] ' if res['ok'] else '[FAIL] ') + os.path.basename(p) + ': ' + res['summary'])
        for it in res['issues']:
            print('  [%s][%s] %s' % (it['severity'], it['code'], it['message']))
        bad += 0 if res['ok'] else 1
    sys.exit(1 if bad else 0)
