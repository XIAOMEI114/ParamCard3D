# -*- coding: utf-8 -*-
"""equipment-card/v1 loader, validator and coordinate helpers.

Card = single source of truth for one equipment model:
  equipment / pdms naming & placement / parts (preview detail vs PDMS coarse LOD)
  / nozzles (PDMS-local three.js coords, m) / external_piping_groups (optional).

Coordinate conventions (same as legacy make_dblisting.py):
  card nozzle pos_local_m : three.js equipment-local (x, y, z) in metres, y = up
  card pdms.pos_mm        : PDMS world offset of EQUIPMENT (mm), E/N/U
  PDMS world (mm)         : E = pos.E + x*1000 ; N = pos.N - z*1000 ; U = pos.U + y*1000

Validation:
  validate_card_findings(card, path) -> [Finding]   (see core/rules.py for the code catalogue)
  validate_card(card, path)          -> [str]       "[ERROR][C-102] card.json: ..." (stable text form)
"""
import json
import re

from .rules import finding, format_findings

DIRS = {'+U', '-U', '+N', '-N', '+E', '-E'}
LOD_VALUES = {'coarse', 'fine', 'skip'}
NAME_RE = re.compile(r'^[A-Z0-9_]+$')
ID_RE = re.compile(r'^[A-Za-z0-9._-]+$')
# PDMS 12.1 EQUIPMENT attribute keywords that are safe to inject as raw attrs lines
# (validated earlier: tower/boiler cards using these import cleanly).
PDMS_EQUIP_ATTRS = {'NUMBER', 'USRWEIGHT', 'DESP', 'TPAR', 'TARE'}


def load_card(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def abs_pdms_mm(card, pos_local_m):
    """three.js equipment-local (m) -> PDMS absolute world (mm) E,N,U."""
    p = card['pdms']['pos_mm']
    x, y, z = pos_local_m
    return (p['E'] + x * 1000.0, p['N'] - z * 1000.0, p['U'] + y * 1000.0)


def _ascii_text(s):
    return isinstance(s, str) and s != '' and all(32 <= ord(c) < 127 for c in s) and "'" not in s


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def validate_card_findings(card, path='<card>'):
    """Return a list of Finding dicts (empty = OK). Every error carries a C-xxx rule code."""
    errs = []

    def err(code, msg):
        errs.append(finding(code, '%s: %s' % (path, msg)))

    if not isinstance(card, dict):
        err('C-101', 'card is not a JSON object')
        return errs

    for k in ('schema', 'id', 'equipment', 'pdms', 'lod', 'parts', 'nozzles'):
        if k not in card:
            err('C-102', 'missing top-level key "%s"' % k)
    if errs:
        return errs

    if card['schema'] != 'equipment-card/v1':
        err('C-103', 'schema must be equipment-card/v1')
    if not (isinstance(card['id'], str) and ID_RE.match(card['id'])):
        err('C-104', 'id must match %s' % ID_RE.pattern)

    # ---- equipment ----
    eq = card['equipment']
    for k in ('name', 'model', 'type', 'desc', 'func', 'qty', 'unit'):
        if k not in eq:
            err('C-110', 'equipment.%s missing' % k)
    for k in ('name', 'model', 'type'):
        if not (isinstance(eq.get(k), str) and eq.get(k).strip()):
            err('C-111', 'equipment.%s must be a non-empty string' % k)
    if not (isinstance(eq.get('qty'), int) and eq['qty'] >= 1):
        err('C-112', 'equipment.qty must be an integer >= 1')
    if eq.get('unit') != 'mm':
        err('C-113', 'equipment.unit must be "mm" (card works in mm)')
    for k in ('desc', 'func'):
        if not _ascii_text(eq.get(k)):
            err('C-114', 'equipment.%s must be printable ASCII without single quotes' % k)

    # ---- pdms ----
    pd = card['pdms']
    eqname = pd.get('equipment', '')
    for k in ('site', 'zone', 'tag'):
        if not (isinstance(pd.get(k), str) and NAME_RE.match(pd.get(k) or '')):
            err('C-120', 'pdms.%s must be uppercase ASCII [A-Z0-9_]+' % k)
    if not (isinstance(eqname, str) and NAME_RE.match(eqname)):
        err('C-121', 'pdms.equipment must be uppercase ASCII [A-Z0-9_]+')
    pos = pd.get('pos_mm', {})
    for k in ('E', 'N', 'U'):
        if not _num(pos.get(k)):
            err('C-122', 'pdms.pos_mm.%s must be a number (mm)' % k)
    if not _ascii_text(pd.get('func')):
        err('C-123', 'pdms.func must be printable ASCII without single quotes')
    kind = pd.get('kind', 'EQUIPMENT')
    if kind not in ('EQUIPMENT', 'STRUCTURE'):
        err('C-124', 'pdms.kind must be "EQUIPMENT" or "STRUCTURE"')
    if 'zone_func' in pd and not _ascii_text(pd['zone_func']):
        err('C-125', 'pdms.zone_func must be printable ASCII without single quotes')
    for k in ('attrs', 'extra_attrs'):
        lst = pd.get(k, [])
        if not isinstance(lst, list) or not all(_ascii_text(x) for x in lst):
            err('C-126', 'pdms.%s must be a list of ASCII strings' % k)
            continue
        # attrs are injected verbatim into the Dblisting: only allow known-safe
        # EQUIPMENT attributes, otherwise PDMS aborts the whole file with
        # "CP: Syntax error" and creates nothing.
        for line in lst:
            kw = line.strip().split()[0] if line.strip() else ''
            if kw not in PDMS_EQUIP_ATTRS:
                err('C-127', 'pdms.%s: "%s" is not a valid PDMS EQUIPMENT attribute '
                    '(allowed: %s)' % (k, line[:40], ', '.join(sorted(PDMS_EQUIP_ATTRS))))

    # ---- lod ----
    lod = card['lod']
    if lod.get('preview') != 'detail':
        err('C-501', 'lod.preview must be "detail"')
    if lod.get('pdms') not in ('coarse', 'detail'):
        err('C-502', 'lod.pdms must be "coarse" or "detail"')
    cgs = lod.get('coarse_groups', {})
    if not isinstance(cgs, dict):
        err('C-503', 'lod.coarse_groups must be an object')
        cgs = {}
    for gname, gcfg in cgs.items():
        if not NAME_RE.match(gname):
            err('C-510', 'lod.coarse_groups key "%s" must be uppercase ASCII [A-Z0-9_]+' % gname)
        if not isinstance(gcfg, dict) or gcfg.get('shape') not in ('box', 'cylinder'):
            err('C-511', 'lod.coarse_groups.%s.shape must be "box" or "cylinder"' % gname)
            continue
        if 'desc' in gcfg and not _ascii_text(gcfg['desc']):
            err('C-512', 'lod.coarse_groups.%s.desc must be printable ASCII without single quotes' % gname)
        for k in ('diameter_mm', 'heig_mm'):
            if k in gcfg and not (_num(gcfg[k]) and gcfg[k] > 0):
                err('C-513', 'lod.coarse_groups.%s.%s must be > 0' % (gname, k))
        if 'axis' in gcfg:
            if gcfg['axis'] not in ('E', 'N', 'U'):
                err('C-514', 'lod.coarse_groups.%s.axis must be "E", "N" or "U"' % gname)
            if gcfg.get('shape') != 'cylinder':
                err('C-515', 'lod.coarse_groups.%s.axis is only valid for shape "cylinder"' % gname)
        if 'pos_mm' in gcfg:
            pm = gcfg['pos_mm']
            if not (isinstance(pm, list) and len(pm) == 3 and all(_num(x) for x in pm)):
                err('C-516', 'lod.coarse_groups.%s.pos_mm must be [E, N, U] numbers' % gname)
        if 'size_mm' in gcfg:
            sm = gcfg['size_mm']
            if not (isinstance(sm, list) and len(sm) == 3 and all(_num(x) and x > 0 for x in sm)):
                err('C-517', 'lod.coarse_groups.%s.size_mm must be [XLEN, YLEN, ZLEN] positive numbers' % gname)
            if gcfg.get('shape') != 'box':
                err('C-518', 'lod.coarse_groups.%s.size_mm is only valid for shape "box"' % gname)
        if gcfg.get('shape') == 'box' and 'axis' in gcfg:
            err('C-519', 'lod.coarse_groups.%s.axis is not valid for shape "box"' % gname)
        extra = set(gcfg) - {'shape', 'axis', 'desc', 'diameter_mm', 'heig_mm', 'pos_mm', 'size_mm'}
        if extra:
            err('C-520', 'lod.coarse_groups.%s has unknown keys: %s' % (gname, ', '.join(sorted(extra))))

    # ---- parts ----
    all_names = set()
    if isinstance(eqname, str):
        all_names.add(eqname)
    seen_parts = set()
    st_override_added = False
    parts = card['parts']
    if not isinstance(parts, list) or not parts:
        err('C-201', 'parts must be a non-empty list')
    else:
        for i, part in enumerate(parts):
            pid = part.get('id')
            if not (isinstance(pid, str) and NAME_RE.match(pid)):
                err('C-202', 'parts[%d].id must be uppercase ASCII [A-Z0-9_]+' % i)
                continue
            if pid in seen_parts:
                err('C-203', 'duplicate part id %s' % pid)
            seen_parts.add(pid)
            if not _ascii_text(part.get('desc')):
                err('C-204', 'parts[%s].desc must be printable ASCII without single quotes' % pid)
            if part.get('lod') not in LOD_VALUES:
                err('C-205', 'parts[%s].lod must be one of coarse/fine/skip' % pid)
            st = part.get('struct')
            if st is not None:
                if not isinstance(st, dict):
                    err('C-206', 'parts[%s].struct must be an object' % pid)
                else:
                    if st.get('mode') not in ('sctn', 'panel', 'auto', 'skip'):
                        err('C-207', 'parts[%s].struct.mode must be sctn/panel/auto/skip' % pid)
                    if 'gtype' in st and st['gtype'] not in ('BEAM', 'COLUMN'):
                        err('C-208', 'parts[%s].struct.gtype must be BEAM or COLUMN' % pid)
                    for mk in ('by_depth', 'by_cross', 'by_code'):
                        mp = st.get(mk)
                        if mp is not None:
                            if not isinstance(mp, dict):
                                err('C-209', 'parts[%s].struct.%s must be an object' % (pid, mk))
                            else:
                                for kk, vv in mp.items():
                                    if not (isinstance(vv, str) and vv.startswith('/') and all(32 <= ord(c) < 127 for c in vv)):
                                        err('C-210', 'parts[%s].struct.%s["%s"] must be an absolute catalogue spec like /DIN-SPEC/IPE300' % (pid, mk, kk))
                    if 'default' in st and not (isinstance(st['default'], str) and st['default'].startswith('/')):
                        err('C-211', 'parts[%s].struct.default must be an absolute catalogue spec' % pid)
                    unknown = set(st) - {'mode', 'gtype', 'by_depth', 'by_cross', 'by_code', 'default'}
                    if unknown:
                        err('C-212', 'parts[%s].struct has unknown keys: %s' % (pid, ', '.join(sorted(unknown))))
            pk = part.get('kind')
            if pk is not None:
                if pk not in ('EQUIPMENT', 'STRUCTURE'):
                    err('C-213', 'parts[%s].kind must be "EQUIPMENT" or "STRUCTURE"' % pid)
                elif pk == 'STRUCTURE':
                    if not (isinstance(st, dict) and st.get('mode') in ('sctn', 'panel', 'auto')):
                        err('C-214', 'parts[%s] is STRUCTURE but has no usable struct rules '
                            '(need struct.mode = auto / sctn / panel)' % pid)
                    if kind != 'STRUCTURE' and not st_override_added:
                        # EQUIPMENT card with STRUCTURE overrides -> sibling STRU /<EQ>_ST (one block)
                        st_name = '%s_ST' % eqname
                        if st_name in all_names:
                            err('C-215', 'STRUCTURE override name "%s" collides with another name' % st_name)
                        else:
                            all_names.add(st_name)
                        st_override_added = True
                elif pk == 'EQUIPMENT' and kind == 'STRUCTURE':
                    # STRUCTURE card part exported as standalone EQUIPMENT /<EQ>_<PID>
                    eq_override = '%s_%s' % (eqname, pid)
                    sub_override = '%s_SUB' % pid
                    for nm, what in ((eq_override, 'override equipment'), (sub_override, 'override subequipment')):
                        if nm in all_names:
                            err('C-216', 'name "%s" (%s of part %s) collides with another name' % (nm, what, pid))
                        else:
                            all_names.add(nm)
            if part.get('lod') == 'coarse':
                cg = part.get('coarse_group', 'BODY')
                if not (isinstance(cg, str) and NAME_RE.match(cg)):
                    err('C-217', 'parts[%s].coarse_group must be uppercase ASCII' % pid)
                elif not isinstance(cgs, dict) or cg not in cgs:
                    err('C-218', 'parts[%s].coarse_group "%s" is not defined in lod.coarse_groups' % (pid, cg))

    # ---- nozzles ----
    def check_nozzle(n, where, allow_datum=True, owner=None):
        owner = owner or eqname
        nm = n.get('name', '')
        if not (isinstance(nm, str) and NAME_RE.match(nm)):
            err('C-301', '%s.name must be uppercase ASCII [A-Z0-9_]+' % where)
        elif nm in all_names:
            err('C-302', '%s.name "%s" collides with another element name' % (where, nm))
        else:
            all_names.add(nm)
        if allow_datum:
            dt = n.get('datum', '')
            if not (isinstance(dt, str) and NAME_RE.match(dt)):
                err('C-303', '%s.datum must be uppercase ASCII [A-Z0-9_]+' % where)
            elif isinstance(owner, str):
                dn = '%s_%s' % (owner, dt)
                if dn in all_names:
                    err('C-304', '%s datum name "%s" collides' % (where, dn))
                all_names.add(dn)
        if n.get('dir') not in DIRS:
            err('C-305', '%s.dir must be one of %s' % (where, '/'.join(sorted(DIRS))))
        p3 = n.get('pos_local_m')
        if not (isinstance(p3, list) and len(p3) == 3 and all(_num(v) for v in p3)):
            err('C-306', '%s.pos_local_m must be [x, y, z] numbers (metres, equipment-local)' % where)
        if not (_num(n.get('heig')) and n['heig'] > 0):
            err('C-307', '%s.heig must be a number > 0 (mm)' % where)
        if not (_num(n.get('radi')) and n['radi'] > 0):
            err('C-308', '%s.radi must be a number > 0 (mm)' % where)
        fl = n.get('flange')
        if fl is not None and not (isinstance(fl, list) and len(fl) == 2 and all(_num(v) and v > 0 for v in fl)):
            err('C-309', '%s.flange must be null or [OD_mm, thickness_mm]' % where)
        if not _ascii_text(n.get('desc')):
            err('C-310', '%s.desc must be printable ASCII without single quotes' % where)
        if 'func' in n and not _ascii_text(n['func']):
            err('C-311', '%s.func must be printable ASCII' % where)
        for k in ('use', 'size', 'basis', 'note'):
            if k in n and not isinstance(n[k], str):
                err('C-312', '%s.%s must be a string' % (where, k))
        for k in ('temp', 'pres'):
            if k in n and n[k] is not None and not _num(n[k]):
                err('C-313', '%s.%s must be a number or null' % (where, k))

    seen_noz = set()
    for i, n in enumerate(card['nozzles']):
        where = 'nozzles[%d]' % i
        if n.get('name') in seen_noz:
            err('C-314', '%s duplicate nozzle name %s' % (where, n.get('name')))
        seen_noz.add(n.get('name'))
        check_nozzle(n, where)

    # ---- external piping groups (optional; each = one EQUIPMENT + 1 tie-in NOZZLE) ----
    seen_grp = set()
    for i, g in enumerate(card.get('external_piping_groups', [])):
        where = 'external_piping_groups[%d]' % i
        geq = g.get('equipment', '')
        if not (isinstance(geq, str) and NAME_RE.match(geq)):
            err('C-401', '%s.equipment must be uppercase ASCII [A-Z0-9_]+' % where)
        elif geq == eqname:
            err('C-402', '%s.equipment must differ from main equipment name' % where)
        elif geq in seen_grp:
            err('C-403', '%s duplicate group equipment %s' % (where, geq))
        else:
            seen_grp.add(geq)
            if geq in all_names:
                err('C-404', '%s name "%s" collides' % (where, geq))
            all_names.add(geq)
        if not _ascii_text(g.get('func')):
            err('C-405', '%s.func must be ASCII text' % where)
        if not _ascii_text(g.get('desc')):
            err('C-406', '%s.desc must be ASCII text' % where)
        if not (isinstance(g.get('tag'), str) and NAME_RE.match(g.get('tag') or '')):
            err('C-407', '%s.tag must be uppercase ASCII [A-Z0-9_]+' % where)
        if not _num(g.get('piping_x_m')):
            err('C-408', '%s.piping_x_m must be a number (metres, three x)' % where)
        gz = g.get('nozzle')
        if not isinstance(gz, dict):
            err('C-409', '%s.nozzle missing' % where)
        else:
            if gz.get('datum') != 'TIEIN':
                err('C-410', '%s.nozzle.datum should be "TIEIN"' % where)
            check_nozzle(gz, where + '.nozzle', owner=geq)

    return errs


def validate_card(card, path='<card>'):
    """Return a list of human-readable strings "[ERROR][C-102] <file>: ..." (empty = OK)."""
    return format_findings(validate_card_findings(card, path))
