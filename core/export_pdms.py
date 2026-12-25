# -*- coding: utf-8 -*-
"""Card-driven PDMS Dblisting exporter (PDMS 12.1 compatible).

  card  = tools/paramcard/cards/<id>.json      (equipment-card/v1)
  detail= tools/paramcard/detail/<id>.json     (preview-detail meshes, equipment-local three.js)

LOD: card['lod']['pdms'] == 'coarse' (default):
  parts with lod 'coarse' are collapsed per coarse_group into ONE primitive:
    shape box      -> BOX (union bbox, PDMS axes E/N/U)
    shape cylinder -> vertical CYLINDER (default axis U), DIAM = diameter_mm or min(spanE, spanN)
  parts with lod 'fine'   -> emitted part-by-part into SUBEQUIPMENT /<part id>
  parts with lod 'skip'   -> omitted from PDMS (preview only)
  nozzles / datums / tie-in piping groups are always emitted at exact coordinates.
If card['lod']['pdms'] == 'detail', all parts go through the fine path.

Export-time LOD mode (build_listing(..., lod_mode=...), chosen by the two export buttons):
  'card' / None -> per-part lod config above (default, mixed)
  'fine'  -> every non-skip EQUIPMENT part exported mesh-by-mesh (one SUBEQUIPMENT per part)
  'coarse'-> every non-skip EQUIPMENT part collapsed to one primitive: parts sharing an
             explicit coarse_group merge using coarse_groups[group]; parts without one get
             their own single bounding BOX (never merged into a shared BODY box)
  'skip' parts are never exported in any mode; STRUCTURE (SCTN / PANEL) output is unaffected.

PDMS 12.1 rules baked in: primitives have no DESC; NOZZLE is a leaf element
(no geometry, flange sizes only as reference); DESP numeric only; pure ASCII;
CRLF line endings; names unique across the listing; nested INPUT BEGIN/FINISH.
"""
import json
import os

from .card import abs_pdms_mm, validate_card, load_card
from .geom import (DIR_Q, M, S_CYL, I3, mmul, num, ori_line, ori_line as _ori, t2p,
                   meshes_bbox_pdms_local_mm)

# First word of every line a valid Dblisting may contain (PDMS 12.1, verified by
# importing the tower/boiler listing). Anything else -> "CP: Syntax error" and
# the whole macro aborts, so build_listing refuses to emit unknown keywords.
PDMS_EQUIP_KEYWORDS = {
    'INPUT', 'NEW', 'POS', 'ORI', 'END', 'DESC', 'FUNC', 'PURP', 'BUIL', 'NUMBER',
    'XLEN', 'YLEN', 'ZLEN', 'DIAM', 'HEIG', 'RINS', 'ROUT', 'DTOP', 'DBOT', 'RADI',
    'USRWEIGHT', 'DESP', 'TEMP', 'PRES', 'TPAR', 'TARE',
    # structure hierarchy (verified in PDMS 12.1: ZONE > STRU > FRMW > SCTN / PANEL)
    'STRU', 'FRMW', 'SCTN', 'PANEL', 'PLOOP', 'PAVERT', 'GTYP', 'DRNS', 'DRNE',
    'POSS', 'POSE', 'SPRE', 'JLIN', 'JUSL', 'MEML', 'SHOP', 'SJUS', 'GRADE', 'FIRE',
}
_SCRIPT_LINES = set()


def q(s):
    assert "'" not in s and all(32 <= ord(c) < 127 for c in s), s
    return "'%s'" % s


def _pos_line(pos):
    return 'POS E %s N %s U %s' % (num(pos[0]), num(pos[1]), num(pos[2]))


def prim_block(m, tag, cnt):
    """one detail mesh -> PDMS primitive lines (equipment-local coords)."""
    t = m['type']
    p = m['params']
    pos = t2p(m['pos'])
    R = m['rot']
    L = []

    def emit(ptype, nm, Q, attrs):
        L.append('NEW %s /%s' % (ptype, nm))
        L.append(_pos_line(pos))
        ol = ori_line(Q)
        if ol:
            L.append(ol)
        for k, v in attrs:
            L.append('%s %s' % (k, v))
        L.append('END')

    if t == 'Box':
        cnt['B'] = cnt.get('B', 0) + 1
        emit('BOX', '%sB%04d' % (tag, cnt['B']), mmul(M, R),
             [('XLEN', num(p['w'] * 1000.0)), ('YLEN', num(p['h'] * 1000.0)), ('ZLEN', num(p['d'] * 1000.0))])
    elif t == 'Cylinder':
        Q = mmul(mmul(M, R), S_CYL)
        if abs(p['rt'] - p['rb']) <= 1e-9:
            cnt['C'] = cnt.get('C', 0) + 1
            emit('CYLINDER', '%sC%04d' % (tag, cnt['C']), Q,
                 [('DIAM', num(2 * p['rt'] * 1000.0)), ('HEIG', num(p['h'] * 1000.0))])
        else:
            cnt['K'] = cnt.get('K', 0) + 1
            emit('CONE', '%sK%04d' % (tag, cnt['K']), Q,
                 [('DTOP', num(2 * p['rt'] * 1000.0)), ('DBOT', num(2 * p['rb'] * 1000.0)),
                  ('HEIG', num(p['h'] * 1000.0))])
    elif t == 'Torus':
        cnt['T'] = cnt.get('T', 0) + 1
        emit('CTORUS', '%sT%04d' % (tag, cnt['T']), mmul(M, R),
             [('RINS', num((p['R'] - p['tube']) * 1000.0)), ('ROUT', num((p['R'] + p['tube']) * 1000.0))])
    elif t == 'Sphere':
        cnt['C'] = cnt.get('C', 0) + 1
        r = p['r'] * 1000.0
        emit('CYLINDER', '%sC%04d' % (tag, cnt['C']), I3, [('DIAM', num(2 * r * 1.06)), ('HEIG', num(2 * r))])
    else:
        raise ValueError('unsupported mesh type %r' % (t,))
    return L


def nozzle_block(n):
    """card nozzle -> PDMS NOZZLE block (POS/ORI are equipment-local)."""
    pos = t2p(n['pos_local_m'])
    L = ['NEW NOZZLE /%s' % n['name'], _pos_line(pos)]
    ol = ori_line(DIR_Q[n['dir']])
    if ol:
        L.append(ol)
    L.append('DESC %s' % q(n['desc']))
    if n.get('func'):
        L.append('FUNC %s' % q(n['func']))
    L.append('PURP NOZZ')
    L.append('HEIG %s' % num(n['heig']))
    L.append('RADI %s' % num(n['radi']))
    for key, attr in (('temp', 'TEMP'), ('pres', 'PRES')):
        if n.get(key) is not None:
            L.append('%s %s' % (attr, num(n[key])))
    L.append('END')
    return L


# cylinder axis -> right-handed frame (columns = local X, Y, Z) with Z along the axis.
# PDMS primitives are positioned by their CENTRE (verified in PDMS 12.1: a CYLINDER with
# POS U 0 and HEIG 5900 spans U -2950..+2950).
AXIS_IDX = {'E': 0, 'N': 1, 'U': 2}
AXIS_Q = {
    'U': I3,
    'E': [[0, 0, 1], [0, 1, 0], [-1, 0, 0]],    # Z=+E, Y=+N, X=-U
    'N': [[-1, 0, 0], [0, 0, 1], [0, 1, 0]],    # Z=+N, Y=+U, X=-E
}


def coarse_group_block(group, meshes, cfg, tag, cnt):
    """collapse meshes of one coarse group into a single BOX or CYLINDER (centred on POS)."""
    (e0, n0, u0), (e1, n1, u1) = meshes_bbox_pdms_local_mm(meshes)
    lo, hi = [e0, n0, u0], [e1, n1, u1]
    span = [hi[i] - lo[i] for i in range(3)]
    ctr = list(cfg['pos_mm']) if cfg.get('pos_mm') is not None else [(lo[i] + hi[i]) / 2.0 for i in range(3)]
    shape = cfg.get('shape', 'box')
    if shape == 'box':
        size = list(cfg['size_mm']) if cfg.get('size_mm') is not None else span
        cnt['B'] = cnt.get('B', 0) + 1
        return ['NEW BOX /%sB%04d' % (tag, cnt['B']), _pos_line(ctr),
                'XLEN %s' % num(size[0]), 'YLEN %s' % num(size[1]), 'ZLEN %s' % num(size[2]),
                'END']
    if shape == 'cylinder':
        axis = cfg.get('axis', 'U')
        i = AXIS_IDX[axis]
        heig = cfg.get('heig_mm') or span[i]
        others = [span[j] for j in range(3) if j != i]
        dia = cfg.get('diameter_mm') or min(others)
        cnt['C'] = cnt.get('C', 0) + 1
        L = ['NEW CYLINDER /%sC%04d' % (tag, cnt['C']), _pos_line(ctr)]
        ol = ori_line(AXIS_Q[axis])
        if ol:
            L.append(ol)
        L += ['DIAM %s' % num(dia), 'HEIG %s' % num(heig), 'END']
        return L
    raise ValueError('unknown coarse shape %r' % (shape,))


def part_kind(card, part):
    """effective kind of a part: parts[].kind overrides the card default pdms.kind."""
    return part.get('kind') or card['pdms'].get('kind') or 'EQUIPMENT'


LOD_MODES = ('card', 'coarse', 'fine')


def normalize_lod_mode(lod_mode):
    if lod_mode in (None, ''):
        return 'card'
    if lod_mode not in LOD_MODES:
        raise ValueError('unknown export mode %r (expected coarse / fine)' % (lod_mode,))
    return lod_mode


def build_subs(card, detail, lod_mode='card'):
    """-> [(sub_name, sub_desc, [prim lines]), ...] following card parts order.
    Only parts whose effective kind is EQUIPMENT are included (STRUCTURE overrides are
    emitted separately as a sibling STRU block). lod_mode: see module docstring."""
    lod_mode = normalize_lod_mode(lod_mode)
    meshes_by_part = {}
    for m in detail['meshes']:
        meshes_by_part.setdefault(m['part'], []).append(m)
    parts = card['parts']
    eligible = {p['id'] for p in parts if part_kind(card, p) == 'EQUIPMENT'}
    coarse_cfg = card['lod'].get('coarse_groups', {})
    coarse_mode = card['lod'].get('pdms', 'coarse') == 'coarse'
    tag = card['pdms']['tag']
    cnt = {}
    subs = []
    seen_groups = set()
    for part in parts:
        pid = part['id']
        if pid not in eligible:
            continue
        lod = part['lod']
        if lod == 'skip':
            continue
        # effective per-part mode under the requested export mode
        if lod_mode == 'fine':
            eff = 'fine'
        elif lod_mode == 'coarse':
            eff = 'coarse'
        else:
            eff = 'fine' if (lod == 'fine' or not coarse_mode) else 'coarse'
        if eff == 'fine':
            lines = []
            for m in meshes_by_part.get(pid, []):
                lines += prim_block(m, tag, cnt)
            if lines:
                subs.append((pid, part['desc'], lines))
            continue
        if lod_mode == 'coarse':
            # explicit coarse_group -> merge with siblings sharing it; otherwise one box per part
            explicit = part.get('coarse_group')
            grp = explicit or pid
            key = ('grp', grp) if explicit else ('part', pid)
            if key in seen_groups:
                continue
            seen_groups.add(key)
            if explicit:
                grp_meshes = []
                for p2 in parts:
                    if p2['id'] in eligible and p2['lod'] != 'skip' and p2.get('coarse_group') == grp:
                        grp_meshes += meshes_by_part.get(p2['id'], [])
                cfg = coarse_cfg.get(grp, {'shape': 'box'})
                sub_name = '%s_%s' % (tag, grp)
            else:
                grp_meshes = meshes_by_part.get(pid, [])
                cfg = coarse_cfg.get(pid) or {'shape': 'box'}
                sub_name = pid
            if not grp_meshes:
                continue
            desc = cfg.get('desc') or part['desc']
            lines = coarse_group_block(grp, grp_meshes, cfg, tag, cnt)
            subs.append((sub_name, desc, lines))
            continue
        # legacy mixed mode (card config): coarse parts merge by coarse_group, default BODY
        grp = part.get('coarse_group', 'BODY')
        if grp in seen_groups:
            continue
        seen_groups.add(grp)
        grp_meshes = []
        for p2 in parts:
            if p2['id'] in eligible and p2['lod'] == 'coarse' and p2.get('coarse_group', 'BODY') == grp:
                grp_meshes += meshes_by_part.get(p2['id'], [])
        cfg = coarse_cfg.get(grp, {'shape': 'box'})
        desc = cfg.get('desc') or part['desc']
        lines = coarse_group_block(grp, grp_meshes, cfg, tag, cnt)
        subs.append(('%s_%s' % (tag, grp), desc, lines))
    return subs


def equipment_block(card, detail, extra_first_prim=None, lod_mode='card'):
    pd = card['pdms']
    L = ['NEW EQUIPMENT /%s' % pd['equipment'], _pos_line((pd['pos_mm']['E'], pd['pos_mm']['N'], pd['pos_mm']['U'])),
         'DESC %s' % q(card['equipment']['desc']), 'FUNC %s' % q(pd['func']), 'PURP EQUI']
    L += pd.get('attrs', [])
    L += pd.get('extra_attrs', [])
    L.append('BUIL true')
    for sub_name, sub_desc, lines in build_subs(card, detail, lod_mode):
        L += ['NEW SUBEQUIPMENT /%s' % sub_name, 'POS E 0 N 0 U 0', 'DESC %s' % q(sub_desc), 'BUIL true']
        L += lines
        L.append('END')
    for n in card['nozzles']:
        L += nozzle_block(n)
    L.append('END')
    return L


def piping_group_block(card, detail, group):
    """one external piping group -> EQUIPMENT + SUBEQUIPMENT + tie-in NOZZLE."""
    x = group['piping_x_m']
    meshes = [m for m in detail['meshes'] if m['part'] == 'TW_PIPING' and abs(m['pos'][0] - x) <= 0.05]
    tag = group['tag']
    cnt = {}
    lines = []
    for m in meshes:
        lines += prim_block(m, tag, cnt)
    sub_name = '%s_SCHEM' % group['equipment']
    sub_desc = 'EXTERNAL PIPING CONNECTIONS - %s (SCHEMATIC - SEE NOZZLE SCHEDULE)' % group['desc'].split(' - ')[0]
    pd = card['pdms']
    L = ['NEW EQUIPMENT /%s' % group['equipment'],
         _pos_line((pd['pos_mm']['E'], pd['pos_mm']['N'], pd['pos_mm']['U'])),
         'DESC %s' % q(group['desc']), 'FUNC %s' % q(group['func']), 'PURP EQUI', 'BUIL true',
         'NEW SUBEQUIPMENT /%s' % sub_name, 'POS E 0 N 0 U 0', 'DESC %s' % q(sub_desc), 'BUIL true']
    L += lines
    L.append('END')
    L += nozzle_block(group['nozzle'])
    L.append('END')
    return L


def datum_block(name, pos, desc):
    return ['NEW DATUM /%s' % name, _pos_line(pos), 'DESC %s' % q(desc), 'END']


def datum_lines_for(card, detail=None):
    out = []
    eq = card['pdms']['equipment']
    p = card['pdms']['pos_mm']
    out.append((eq + '_ORG', (p['E'], p['N'], p['U']), '%s ORIGIN - BASE CENTER AT GRADE' % eq))
    for n in card['nozzles']:
        out.append(('%s_%s' % (eq, n['datum']), abs_pdms_mm(card, n['pos_local_m']),
                    '%s NOZZLE CONNECTION PT' % n['datum']))
    for g in card.get('external_piping_groups', []):
        n = g['nozzle']
        out.append(('%s_%s' % (g['equipment'], n['datum']), abs_pdms_mm(card, n['pos_local_m']),
                    '%s NOZZLE CONNECTION PT' % n['datum']))
    return out


# ---------------------------------------------------------------------------
# STRUCTURE cards (steel platform): SITE > ZONE(steelwork) > STRU > FRMW > SCTN / PANEL
# Verified in PDMS 12.1:
#   NEW SCTN  : orientation via POSS/POSE + DRNS/DRNE, profile via SPRE SPCOMPONENT /DIN-SPEC/IPE300
#   NEW PANEL : POS + PLOOP(HEIG nmm, SJUS DBOT) + PAVERT corner list
#   -> sections render blue-white / white (structure colour), plates cream; BOX under
#      FRMW still renders orange (primitive colour), so everything is SCTN or PANEL.
# ---------------------------------------------------------------------------

def _mm(v):
    s = ('%.1f' % float(v)).rstrip('0').rstrip('.')
    if s in ('-0', ''):
        s = '0'
    return s + 'mm'


def _axis_terms(e, n, u):
    """(E,N,U) offsets -> 'E 0mm S 100mm U 50mm' style PDMS compass terms."""
    return ' '.join([
        ('E ' if e >= 0 else 'W ') + _mm(abs(e)),
        ('N ' if n >= 0 else 'S ') + _mm(abs(n)),
        ('U ' if u >= 0 else 'D ') + _mm(abs(u)),
    ])


def _is_ident(R):
    return R == I3 or [list(r) for r in R] == [[1, 0, 0], [0, 1, 0], [0, 0, 1]]


def _is_x_rot(R):
    """True for a rotation about the world X (width) axis: local X stays +X and Y/Z turn in the Y-Z plane."""
    try:
        if abs(R[0][0] - 1.0) > 1e-6 or abs(R[0][1]) > 1e-6 or abs(R[0][2]) > 1e-6:
            return False
        if abs(R[1][0]) > 1e-6 or abs(R[2][0]) > 1e-6:
            return False
        # 2x2 lower block must be orthonormal with det +1
        det = R[1][1] * R[2][2] - R[1][2] * R[2][1]
        return abs(det - 1.0) < 1e-6 and abs(R[1][1] * R[1][1] + R[1][2] * R[1][2] - 1.0) < 1e-6
    except Exception:
        return False


def _lookup(mapping, key):
    if not mapping:
        return None
    return mapping.get(str(key)) or mapping.get(key)


def skewed_member_lines(m, name, scfg, cnt):
    """Box rotated about the X axis (e.g. stair stringer TL1) -> inclined SCTN.

    The member axis is the local Z (d) direction = third column of rot.  POSS / POSE are the
    two axis end points (STRU-local mm, lower end first) and the profile comes from
    struct.by_depth[height] / struct.default.  DRNS / DRNE are omitted so PDMS derives the
    section orientation from POSS-POSE; NOTE: this inclined branch has not been imported into
    PDMS 12.1 yet (axis-aligned SCTN / PANEL are verified) - if PDMS rejects it, set the part's
    struct.mode to 'skip' or replace the mesh with an axis-aligned approximation.
    """
    if m['type'] != 'Box':
        raise ValueError('structure member %s: only Box meshes can become SCTN/PANEL' % name)
    R = m['rot']
    if not _is_x_rot(R):
        raise ValueError('structure member %s: rotated mesh not supported (only rotation about X)' % name)
    p = m['params']
    h = p['h'] * 1000.0
    d = p['d']
    x, y, z = m['pos']
    # local Z axis in three.js world (third column of R), end points of the member axis (m)
    ux, uy, uz = R[0][2], R[1][2], R[2][2]
    a = (x - ux * d / 2.0, y - uy * d / 2.0, z - uz * d / 2.0)
    b = (x + ux * d / 2.0, y + uy * d / 2.0, z + uz * d / 2.0)
    # three.js local (m) -> PDMS STRU-local (mm): E = x*1000, N = -z*1000, U = y*1000
    A = (a[0] * 1000.0, -a[2] * 1000.0, a[1] * 1000.0)
    B = (b[0] * 1000.0, -b[2] * 1000.0, b[1] * 1000.0)
    if A[2] > B[2]:      # POSS = lower end
        A, B = B, A
    if scfg.get('mode') == 'panel':
        raise ValueError('structure member %s: inclined member cannot be a PANEL' % name)
    key = str(round(h))
    spec = None
    code = m.get('code')
    if code and scfg.get('by_code'):
        spec = _lookup(scfg['by_code'], code)
    if not spec:
        spec = _lookup(scfg.get('by_depth'), key) or scfg.get('default')
    if not spec:
        raise ValueError('structure member %s: no section for depth %s (part rules: %r)' % (name, key, scfg))
    if not (isinstance(spec, str) and spec.startswith('/')):
        raise ValueError('structure member %s: spec must be an absolute catalogue name like /DIN-SPEC/IPE240, got %r' % (name, spec))
    cnt['S'] = cnt.get('S', 0) + 1
    return ['NEW SCTN /%s' % name,
            'GTYP %s' % (scfg.get('gtype') or 'BEAM'),
            'POSS %s' % _axis_terms(*A),
            'POSE %s' % _axis_terms(*B),
            'SPRE SPCOMPONENT %s' % spec,
            'END']


def struct_member_lines(m, name, scfg, cnt):
    """one detail mesh -> PDMS SCTN or PANEL block (structure-local coords).

    Axis-aligned Box meshes become SCTN (members) or PANEL (horizontal slabs).
    Box meshes rotated about X (inclined stair stringers) go through skewed_member_lines.
    """
    R = m['rot']
    if not _is_ident(R):
        return skewed_member_lines(m, name, scfg, cnt)
    p = m['params']
    if m['type'] != 'Box':
        raise ValueError('structure member %s: only Box meshes can become SCTN/PANEL' % name)
    w, h, d = p['w'] * 1000.0, p['h'] * 1000.0, p['d'] * 1000.0
    x, y, z = m['pos']
    E, N, U = x * 1000.0, -z * 1000.0, y * 1000.0
    mode = scfg.get('mode', 'auto')

    # slab test: thickness (vertical) is the smallest dim and clearly thinner than both plan dims
    is_slab = h <= 0.5 * min(w, d) + 1e-6
    if mode == 'auto':
        mode = 'panel' if is_slab else 'sctn'

    if mode == 'panel':
        if not is_slab:
            raise ValueError('structure member %s: not a horizontal slab (w=%g h=%g d=%g)' % (name, w, h, d))
        cnt['P'] = cnt.get('P', 0) + 1
        e0, n0, u0 = E - w / 2.0, N - d / 2.0, U - h / 2.0
        L = ['NEW PANEL /%s' % name,
             'POS %s' % _axis_terms(e0, n0, u0),
             'BUIL false', 'SHOP false', 'GRADE 0', 'FIRE 0',
             'NEW PLOOP', 'HEIG %s' % _mm(h), 'SJUS DBOT']
        for dx, dy in ((0, 0), (w, 0), (w, d), (0, d)):
            L += ['NEW PAVERT', 'POS %s' % _axis_terms(dx, dy, 0.0), 'BUIL false', 'SHOP false', 'END']
        L += ['END', 'END']
        return L

    # ---- SCTN member
    vertical = h >= w and h >= d
    code = m.get('code')
    by_code = scfg.get('by_code') or {}
    if vertical:
        key = '%dx%d' % (round(w), round(d))
        spec = (_lookup(by_code, code) if code else None) or _lookup(scfg.get('by_cross'), key) or scfg.get('default')
        if not spec:
            raise ValueError('structure member %s: no section for cross %s (part rules: %r)' % (name, key, scfg))
        gtype = scfg.get('gtype') or 'COLUMN'
        e0 = e1 = E
        n0 = n1 = N
        u0, u1 = U - h / 2.0, U + h / 2.0
        drns, drne = 'U', 'D'
    else:
        key = str(round(h))
        spec = (_lookup(by_code, code) if code else None) or _lookup(scfg.get('by_depth'), key) or scfg.get('default')
        if not spec:
            raise ValueError('structure member %s: no section for depth %s (part rules: %r)' % (name, key, scfg))
        gtype = scfg.get('gtype') or 'BEAM'
        if w >= d:   # member along E (X)
            e0, e1 = E - w / 2.0, E + w / 2.0
            n0 = n1 = N
            u0 = u1 = U
            drns, drne = 'E', 'W'
        else:        # member along N (Z)
            e0 = e1 = E
            n0, n1 = N - d / 2.0, N + d / 2.0
            u0 = u1 = U
            drns, drne = 'N', 'S'
    if not (isinstance(spec, str) and spec.startswith('/')):
        raise ValueError('structure member %s: spec must be an absolute catalogue name like /DIN-SPEC/IPE300, got %r' % (name, spec))
    cnt['S'] = cnt.get('S', 0) + 1
    return ['NEW SCTN /%s' % name,
            'GTYP %s' % gtype,
            'DRNS %s' % drns,
            'DRNE %s' % drne,
            'POSS %s' % _axis_terms(e0, n0, u0),
            'POSE %s' % _axis_terms(e1, n1, u1),
            'SPRE SPCOMPONENT %s' % spec,
            'END']


def structure_block(card, detail):
    """STRUCTURE card -> NEW STRU /NAME (POS = card pdms.pos_mm) with one FRMW per part."""
    pd = card['pdms']
    pos = (pd['pos_mm']['E'], pd['pos_mm']['N'], pd['pos_mm']['U'])
    L = ['NEW STRU /%s' % pd['equipment'], _pos_line(pos),
         'DESC %s' % q(card['equipment']['desc'])]
    meshes_by_part = {}
    for m in detail['meshes']:
        meshes_by_part.setdefault(m['part'], []).append(m)
    tag = pd['tag']
    cnt = {'S': 0, 'P': 0}
    for part in card['parts']:
        if part_kind(card, part) != 'STRUCTURE':
            continue
        scfg = part.get('struct')
        if not scfg or scfg.get('mode') == 'skip':
            continue
        pid = part['id']
        ms = meshes_by_part.get(pid, [])
        if not ms:
            continue
        # FRMWORK has no POS attribute (verified in PDMS 12.1) - coordinates are STRU-local
        L += ['NEW FRMW /%s' % pid, 'DESC %s' % q(part['desc'])]
        for m in ms:
            sub = cnt['S'] + cnt['P'] + 1
            nm = '%s%d' % (tag, sub)
            lines = struct_member_lines(m, nm, scfg, cnt)
            L += lines
        L.append('END')
    L.append('END')
    return L


def part_equipment_block(card, detail, part, lod_mode='card'):
    """STRUCTURE card with one part overridden to EQUIPMENT -> standalone EQUIPMENT sibling.
    Uses the part's detail meshes as BOX / primitives (orange equipment colour); local
    coordinates stay relative to the same card origin, so POS equals the card origin."""
    pd = card['pdms']
    pid = part['id']
    pos = (pd['pos_mm']['E'], pd['pos_mm']['N'], pd['pos_mm']['U'])
    L = ['NEW EQUIPMENT /%s_%s' % (pd['equipment'], pid), _pos_line(pos),
         'DESC %s' % q(part['desc']), 'FUNC %s' % q(pd['func']), 'PURP EQUI', 'BUIL true']
    meshes = [m for m in detail['meshes'] if m['part'] == pid]
    cnt = {}
    body = []
    if lod_mode == 'coarse' and meshes:
        cfg = card['lod'].get('coarse_groups', {}).get(part.get('coarse_group') or pid) or {'shape': 'box'}
        body = coarse_group_block(part.get('coarse_group') or pid, meshes, cfg, pid, cnt)
    else:
        for m in meshes:
            body += prim_block(m, pid, cnt)
    if body:
        L += ['NEW SUBEQUIPMENT /%s_SUB' % pid, 'POS E 0 N 0 U 0',
              'DESC %s' % q(part['desc']), 'BUIL true']
        L += body
        L.append('END')
    L.append('END')
    return L


def structure_overrides_block(card, detail, parts):
    """EQUIPMENT card with parts overridden to STRUCTURE -> sibling STRU /<EQ>_ST."""
    pd = card['pdms']
    pos = (pd['pos_mm']['E'], pd['pos_mm']['N'], pd['pos_mm']['U'])
    L = ['NEW STRU /%s_ST' % pd['equipment'], _pos_line(pos),
         'DESC %s' % q(card['equipment']['desc'])]
    meshes_by_part = {}
    for m in detail['meshes']:
        meshes_by_part.setdefault(m['part'], []).append(m)
    tag = pd['tag'] + 'S'
    cnt = {'S': 0, 'P': 0}
    for part in parts:
        pid = part['id']
        scfg = part.get('struct')
        if not scfg or scfg.get('mode') == 'skip':
            raise ValueError('part %s is STRUCTURE but has no usable struct rules' % pid)
        ms = meshes_by_part.get(pid, [])
        if not ms:
            continue
        L += ['NEW FRMW /%s' % pid, 'DESC %s' % q(part['desc'])]
        for m in ms:
            sub = cnt['S'] + cnt['P'] + 1
            nm = '%s%d' % (tag, sub)
            L += struct_member_lines(m, nm, scfg, cnt)
        L.append('END')
    L.append('END')
    return L


def build_listing(cards, details, lod_mode='card'):
    """cards: [main, ...]; details: {id: detail}. Site taken from cards[0]; one ZONE per
    pdms.zone (equipment cards default to 'Equipment - above grade', STRUCTURE cards
    default to 'Steelwork - General'). lod_mode: 'card' (per-part lod config, default) |
    'coarse' (one primitive per part / coarse group) | 'fine' (every mesh separately)."""
    lod_mode = normalize_lod_mode(lod_mode)
    site = cards[0]['pdms']['site']
    L = ['INPUT BEGIN', 'NEW SITE /%s' % site, 'POS E 0 N 0 U 0']
    # group cards by zone, preserving first-appearance order
    zones = []
    zmap = {}
    for c in cards:
        pd = c['pdms']
        z = pd['zone']
        if z not in zmap:
            zmap[z] = {'cards': [], 'func': None}
            zones.append(z)
        zmap[z]['cards'].append(c)
        if zmap[z]['func'] is None:
            default = 'Steelwork - General' if pd.get('kind') == 'STRUCTURE' else 'Equipment - above grade'
            zmap[z]['func'] = pd.get('zone_func') or default
    for z in zones:
        L += ['NEW ZONE /%s' % z, 'FUNC %s' % q(zmap[z]['func'])]
        zcards = zmap[z]['cards']
        for c in zcards:
            for name, pos, desc in datum_lines_for(c):
                L += datum_block(name, pos, desc)
        for c in zcards:
            d = details[c['id']]
            if c['pdms'].get('kind') == 'STRUCTURE':
                L += structure_block(c, d)
                for part in c['parts']:
                    if part_kind(c, part) == 'EQUIPMENT':
                        L += part_equipment_block(c, d, part, lod_mode)
            else:
                L += equipment_block(c, d, lod_mode=lod_mode)
                for g in c.get('external_piping_groups', []):
                    L += piping_group_block(c, d, g)
                st_parts = [p for p in c['parts'] if part_kind(c, p) == 'STRUCTURE']
                if st_parts:
                    L += structure_overrides_block(c, d, st_parts)
        L.append('END')
    L += ['END', 'INPUT FINISH', '']
    # PDMS 12.1: DESC longer than ~100 chars -> "(2,9) Too many values given for attribute DESC"
    for ln in L:
        if ln.startswith("DESC '") and len(ln) - 7 > 100:
            raise ValueError('DESC too long (%d > 100 chars), PDMS rejects it: %s' % (len(ln) - 7, ln))
        # raw pdms.attrs / extra_attrs lines are emitted verbatim: reject anything
        # whose leading keyword is not a known-safe attribute keyword
        if ln:
            kw = ln.split()[0]
            if kw not in PDMS_EQUIP_KEYWORDS:
                raise ValueError('invalid PDMS line %r (unknown attribute/keyword %r) -> CP: Syntax error' % (ln, kw))
    return L


def write_listing(path, lines):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='ascii', errors='strict', newline='\r\n') as f:
        f.write('\n'.join(lines))


def load_detail(card, base_dir):
    p = os.path.join(base_dir, 'detail', card['id'] + '.json')
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def listing_summary(lines):
    """Element counts / duplicate names of a generated listing."""
    counts = {}
    dups, all_names = [], set()
    desc_too_long = []
    for ln in lines:
        if ln.startswith('NEW '):
            parts = ln.split()
            typ = parts[1]
            counts[typ] = counts.get(typ, 0) + 1
            if len(parts) > 2:  # PLOOP / PAVERT carry no name
                name = parts[2].lstrip('/')
                if name in all_names:
                    dups.append(name)
                all_names.add(name)
        elif ln.startswith("DESC '") and len(ln) - 7 > 100:
            desc_too_long.append(ln[:60] + '...')
    return {'elements': sum(counts.values()), 'by_type': counts, 'dups': dups, 'desc_too_long': desc_too_long}


def export(card_paths, out_path, base_dir, lod_mode='card', report_path=None, dry_run=False):
    """Validate + build listing, run the read-back self check, write txt (+ optional report).

    Returns {'lines','cards','details','info','check','report','report_path','written'}.
    Raises ValueError when card validation or the listing read-back check fails (nothing is written).
    dry_run=True builds and checks everything in memory but writes no files.
    """
    from .listing_check import check_listing
    from .report import build_report, report_path_for, write_report

    cards, details, errs = [], {}, []
    for p in card_paths:
        c = load_card(p)
        e = validate_card(c, os.path.basename(p))
        if e:
            errs += e
        cards.append(c)
    if errs:
        raise ValueError('card validation failed:\n  ' + '\n  '.join(errs))
    for c in cards:
        details[c['id']] = load_detail(c, base_dir)
    lines = build_listing(cards, details, lod_mode)
    info = listing_summary(lines)
    check = check_listing(lines, cards=cards, expect=info)
    if not check['ok']:
        raise ValueError('listing read-back failed:\n  ' + '\n  '.join(
            '[%s] %s' % (it['code'], it['message']) for it in check['issues'][:20]))
    rp = report_path if report_path is not None else (report_path_for(out_path) if out_path else None)
    report_text = build_report(cards, details, lines, lod_mode=lod_mode, out_path=out_path, check=check)
    if not dry_run:
        if out_path:
            write_listing(out_path, lines)
        if rp:
            write_report(rp, report_text)
    return {'lines': lines, 'cards': cards, 'details': details, 'info': info, 'check': check,
            'report': report_text, 'report_path': rp, 'written': not dry_run}


if __name__ == '__main__':
    import argparse
    import glob
    import sys

    from .report import report_path_for

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    work = os.path.join(here, 'data')
    if not os.path.isdir(os.path.join(work, 'cards')):
        work = here
    ap = argparse.ArgumentParser(description='Equipment cards -> PDMS Dblisting .txt (+ engineering report)')
    ap.add_argument('cards', nargs='*', help='card json files (default: all cards in data/cards)')
    ap.add_argument('--mode', choices=['card', 'coarse', 'fine'], default='card',
                    help='card = per-part lod; coarse = one primitive per part/group; fine = mesh-by-mesh')
    ap.add_argument('--out', default=None, help='output .txt path (default: <data>/out/PDMS_Models_<mode>.txt)')
    ap.add_argument('--report', action='store_true', help='also write <out>_report.md (dry-run: print it to stdout)')
    ap.add_argument('--dry-run', action='store_true', help='validate + build + report in memory, write no files')
    ap.add_argument('--json', action='store_true', help='machine-readable summary on stdout')
    args = ap.parse_args()
    cards = args.cards or sorted(glob.glob(os.path.join(work, 'cards', '*.json')))
    default_name = 'PDMS_Models_fine.txt' if args.mode == 'fine' else 'PDMS_Models_coarse.txt'
    out = args.out or os.path.join(work, 'out', default_name)
    report_path = report_path_for(out) if args.report else None
    try:
        res = export(cards, out, work, args.mode, report_path=report_path, dry_run=args.dry_run)
    except ValueError as e:
        if args.json:
            print(json.dumps({'ok': False, 'errors': str(e).splitlines()}, ensure_ascii=False, indent=2))
        else:
            print(str(e))
        sys.exit(1)
    import_cmd = '$M/' + os.path.abspath(out).replace('/', '\\')
    summary = {
        'ok': True, 'dry_run': bool(args.dry_run), 'mode': args.mode, 'file': os.path.basename(out),
        'path': os.path.abspath(out), 'lines': len(res['lines']),
        'bytes': len('\r\n'.join(res['lines']).encode('ascii')),
        'elements': res['info']['elements'], 'by_type': res['info']['by_type'],
        'readback': {'ok': res['check']['ok'], 'elements': res['check']['elements']},
        'report_path': res['report_path'], 'import_cmd': import_cmd,
    }
    if args.json:
        summary['report'] = res['report']
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print('%s %s: %d lines, %d bytes, %d elements; read-back OK' % (
            '[dry-run]' if args.dry_run else '[wrote]', out, summary['lines'], summary['bytes'], summary['elements']))
        print('import in PDMS: ' + import_cmd)
        if res['report_path']:
            print('report: ' + res['report_path'])
        if args.dry_run and args.report:
            print()
            print(res['report'])
    sys.exit(0)
