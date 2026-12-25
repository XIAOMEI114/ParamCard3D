# -*- coding: utf-8 -*-
"""Read-only validator for detail/<ID>.json geometry (preview + PDMS source geometry).

detail geometry lives in equipment-local three.js coordinates (metres, y up):
    {id, meshes: [{part, type, pos:[x,y,z], rot:[[..],[..],[..]], params:{..}, material}]}

validate_detail_findings(card, detail, path) -> (errors, warnings)   # lists of Finding (core/rules.py)
validate_detail(card, detail, path)          -> (errors, warnings)   # lists of "[ERROR][D-xxx] ..." strings
    errors   = block the preview / export
    warnings = allowed but probably a mistake (not exported, unknown material, ...)

Keep KNOWN_MATERIALS in sync with HEX in web/app.js (unknown names still render,
just fall back to neutral grey).
"""
import math

from .rules import finding, format_findings

MATERIALS = {
    'frp', 'frpDark', 'frpRoof', 'frpLight', 'conc', 'towerSteel', 'galv', 'darkGap',
    'louver', 'pipe', 'pipeDeep', 'motor', 'blade', 'doorFrame', 'doorPanel', 'hood',
    'shell', 'shellEnd', 'band', 'skid', 'burnerBody', 'orange', 'black', 'duct',
    'preheater', 'glass', 'frame', 'chimney', 'nozzle', 'nozzleDeep', 'brass', 'red',
    'blower', 'eqshell', 'eqhead', 'eqskirt', 'pumpcase',
}

TYPES = ('Box', 'Cylinder', 'Torus', 'Sphere')
PARAM_KEYS = {
    'Box': {'w', 'h', 'd'},
    'Cylinder': {'rt', 'rb', 'h', 'seg', 'open'},
    'Torus': {'R', 'tube', 'arc', 'rs', 'ts'},
    'Sphere': {'r'},
}
MAX_ABS_POS_M = 1000.0       # metres; anything beyond is a unit mistake (mm typed as m)
SUSPICIOUS_POS_M = 200.0     # warning threshold
NOZZLE_BBOX_MARGIN_M = 1.5   # nozzle flange face must sit within bbox + margin
ROT_TOL = 1e-3


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _mat3(v):
    return isinstance(v, list) and len(v) == 3 and all(
        isinstance(r, list) and len(r) == 3 and all(_num(x) for x in r) for r in v)


def validate_detail_findings(card, detail, path='<detail>'):
    """-> (errs, warns): lists of Finding dicts, each error/warning carries a D-xxx rule code."""
    errs, warns = [], []

    def err(code, msg):
        errs.append(finding(code, '%s: %s' % (path, msg)))

    def warn(code, msg):
        warns.append(finding(code, '%s: %s' % (path, msg)))

    if not isinstance(detail, dict):
        err('D-101', 'detail is not a JSON object')
        return errs, warns

    cid = card.get('id') if isinstance(card, dict) else None
    if detail.get('id') != cid:
        err('D-102', 'detail.id "%s" must equal card.id "%s"' % (detail.get('id'), cid))
    meshes = detail.get('meshes')
    if not isinstance(meshes, list) or not meshes:
        err('D-103', 'detail.meshes must be a non-empty list')
        return errs, warns

    parts = card.get('parts', []) if isinstance(card, dict) else []
    part_ids = {p.get('id') for p in parts if isinstance(p, dict)}
    coarse_ids = {p.get('id') for p in parts if isinstance(p, dict) and p.get('lod') == 'coarse'}

    seen_parts = {}
    detail_only = {}
    bad_meshes = 0
    for i, m in enumerate(meshes):
        where = 'meshes[%d]' % i
        if not isinstance(m, dict):
            err('D-104', '%s is not an object' % where)
            bad_meshes += 1
            continue
        pid = m.get('part')
        if not isinstance(pid, str) or not pid:
            err('D-105', '%s.part missing' % where)
            bad_meshes += 1
        else:
            seen_parts[pid] = seen_parts.get(pid, 0) + 1
            if pid not in part_ids:
                detail_only[pid] = detail_only.get(pid, 0) + 1
        t = m.get('type')
        if t not in TYPES:
            if t == 'Cone':
                err('D-106', '%s.type "Cone" is not accepted by the exporter: use Cylinder with rt != rb '
                    '(rt = top radius, rb = bottom radius)' % where)
            else:
                err('D-107', '%s.type must be one of %s (got %r)' % (where, '/'.join(TYPES), t))
            bad_meshes += 1
            continue
        pos = m.get('pos')
        if not (isinstance(pos, list) and len(pos) == 3 and all(_num(x) for x in pos)):
            err('D-110', '%s.pos must be [x, y, z] numbers (metres, equipment-local)' % where)
            bad_meshes += 1
        else:
            mx = max(abs(x) for x in pos)
            if mx > MAX_ABS_POS_M:
                err('D-111', '%s.pos has |value| %.1f (looks like millimetres, should be METRES, equipment-local)' % (where, mx))
                bad_meshes += 1
            elif mx > SUSPICIOUS_POS_M:
                warn('D-112', '%s.pos has |value| %.1f m - check you did not type mm instead of m' % (where, mx))
        rot = m.get('rot')
        if not _mat3(rot):
            err('D-113', '%s.rot must be a 3x3 number matrix' % where)
            bad_meshes += 1
        else:
            worst = 0.0
            for a in range(3):
                for b in range(3):
                    s = sum(rot[k][a] * rot[k][b] for k in range(3))
                    worst = max(worst, abs(s - (1.0 if a == b else 0.0)))
            det = (rot[0][0] * (rot[1][1] * rot[2][2] - rot[1][2] * rot[2][1])
                   - rot[0][1] * (rot[1][0] * rot[2][2] - rot[1][2] * rot[2][0])
                   + rot[0][2] * (rot[1][0] * rot[2][1] - rot[1][1] * rot[2][0]))
            if worst > ROT_TOL:
                err('D-114', '%s.rot is not orthonormal (||R*Rt - I|| max %.2g); use identity or the documented '
                    'axis rotations' % (where, worst))
                bad_meshes += 1
            elif det < 0:
                err('D-115', '%s.rot is a mirror (det = %.2f); rotations must have det = +1' % (where, det))
                bad_meshes += 1
        p = m.get('params')
        if not isinstance(p, dict):
            err('D-120', '%s.params must be an object' % where)
            bad_meshes += 1
            continue
        need = PARAM_KEYS[t]
        if t == 'Cylinder':
            for k in ('rt', 'rb', 'h'):
                if k not in p:
                    err('D-121', '%s.params.%s missing (Cylinder needs rt, rb, h)' % (where, k))
                    bad_meshes += 1
            for k in ('rt', 'rb'):
                if k in p and not (_num(p[k]) and p[k] >= 0):
                    err('D-122', '%s.params.%s must be a number >= 0' % (where, k))
                    bad_meshes += 1
            if _num(p.get('rt')) and _num(p.get('rb')) and p['rt'] == 0 and p['rb'] == 0:
                err('D-123', '%s.params rt and rb are both 0' % where)
                bad_meshes += 1
            if 'h' in p and not (_num(p['h']) and p['h'] > 0):
                err('D-124', '%s.params.h must be a number > 0' % where)
                bad_meshes += 1
            if 'seg' in p and not (_num(p['seg']) and p['seg'] >= 3):
                err('D-125', '%s.params.seg must be a number >= 3' % where)
                bad_meshes += 1
        elif t == 'Torus':
            for k in ('R', 'tube'):
                if k not in p:
                    err('D-121', '%s.params.%s missing (Torus needs R, tube)' % (where, k))
                    bad_meshes += 1
                elif not (_num(p[k]) and p[k] > 0):
                    err('D-126', '%s.params.%s must be a number > 0' % (where, k))
                    bad_meshes += 1
            if _num(p.get('R')) and _num(p.get('tube')) and p['tube'] >= p['R']:
                warn('D-127', '%s.params.tube >= R (self-intersecting torus)' % where)
            for k in ('arc', 'rs', 'ts'):
                if k in p and not (_num(p[k]) and p[k] > 0):
                    err('D-128', '%s.params.%s must be a number > 0' % (where, k))
                    bad_meshes += 1
        else:  # Box, Sphere
            keys = ('w', 'h', 'd') if t == 'Box' else ('r',)
            for k in keys:
                if k not in p:
                    err('D-121', '%s.params.%s missing (%s needs %s)' % (where, k, t, ', '.join(keys)))
                    bad_meshes += 1
                elif not (_num(p[k]) and p[k] > 0):
                    err('D-130', '%s.params.%s must be a number > 0' % (where, k))
                    bad_meshes += 1
            if t == 'Box' and any(x in p for x in ('rt', 'rb', 'r')):
                warn('D-131', '%s.params has cylinder/sphere keys on a Box' % where)
            if t == 'Sphere' and any(x in p for x in ('w', 'd', 'h')):
                warn('D-132', '%s.params has box keys on a Sphere' % where)
        extra = set(p) - need
        if extra:
            warn('D-133', '%s.params has unused keys: %s' % (where, ', '.join(sorted(extra))))

        mat = m.get('material')
        if not (isinstance(mat, str) and mat):
            warn('D-140', '%s.material missing -> preview falls back to neutral grey' % where)
        elif mat not in MATERIALS:
            warn('D-141', '%s.material "%s" is not in the known palette -> preview falls back to neutral grey '
                 '(allowed: %s)' % (where, mat, ', '.join(sorted(MATERIALS))))
        if 'code' in m and not isinstance(m['code'], str):
            err('D-150', '%s.code must be a string' % where)
        if 'sec' in m and not isinstance(m['sec'], str):
            err('D-151', '%s.sec must be a string' % where)
        if 'hsec' in m:
            hs = m['hsec']
            if not (isinstance(hs, dict) and all(_num(hs.get(k)) and hs[k] > 0 for k in ('tf', 'tw'))):
                err('D-152', '%s.hsec must be {"tf": number>0, "tw": number>0} (flange / web thickness, metres)' % where)

    # ---- detail-only helper geometry: previewed but never exported ----
    for pid, n in sorted(detail_only.items()):
        warn('D-160', 'part "%s" (%d meshes) is not listed in card.parts -> preview only, NOT exported to PDMS' % (pid, n))

    # ---- coverage: every listed part should have geometry; coarse parts must, or the coarse box is empty ----
    for p in parts:
        if not isinstance(p, dict):
            continue
        pid = p.get('id')
        if pid not in seen_parts:
            if p.get('lod') == 'coarse':
                warn('D-170', 'part "%s" (lod coarse) has no mesh in detail -> its coarse group may be empty' % pid)
            else:
                warn('D-171', 'part "%s" (lod %s) has no mesh in detail -> exported part has no geometry' % (pid, p.get('lod')))

    # ---- nozzles should sit on / near the equipment bbox (catches wrong pos_local_m) ----
    warns += nozzle_bbox_findings(card, detail, path)

    return errs, warns


def nozzle_bbox_findings(card, detail, path='<detail>'):
    """D-180 warnings: nozzle flange face outside the detail bbox + NOZZLE_BBOX_MARGIN_M.

    Reused by the scene builder so the web UI can show the same warning while dragging a
    nozzle slider (the geometry/limit logic lives here only, never duplicated in JS)."""
    warns = []
    if not (isinstance(card, dict) and isinstance(detail, dict)):
        return warns
    meshes = detail.get('meshes')
    if not isinstance(meshes, list):
        return warns
    good_pos = [m['pos'] for m in meshes
                if isinstance(m, dict) and m.get('type') in TYPES
                and isinstance(m.get('pos'), list) and len(m['pos']) == 3 and all(_num(x) for x in m['pos'])]
    if not good_pos:
        return warns
    lo = [min(p[i] for p in good_pos) for i in range(3)]
    hi = [max(p[i] for p in good_pos) for i in range(3)]
    for n in card.get('nozzles', []) or []:
        p3 = n.get('pos_local_m')
        if not (isinstance(p3, list) and len(p3) == 3 and all(_num(x) for x in p3)):
            continue
        for i in range(3):
            if p3[i] < lo[i] - NOZZLE_BBOX_MARGIN_M or p3[i] > hi[i] + NOZZLE_BBOX_MARGIN_M:
                warns.append(finding('D-180', '%s: nozzle %s.pos_local_m %s is outside the equipment bbox %s..%s (axis %s)'
                                     % (path, n.get('name'), [round(x, 3) for x in p3],
                                        [round(x, 2) for x in lo], [round(x, 2) for x in hi], 'xyz'[i])))
                break
    return warns


def validate_detail(card, detail, path='<detail>'):
    """Backward-compatible wrapper -> (error strings, warning strings), each prefixed [ERROR][D-xxx]."""
    errs, warns = validate_detail_findings(card, detail, path)
    return format_findings(errs), format_findings(warns)
