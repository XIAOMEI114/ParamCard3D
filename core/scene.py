# -*- coding: utf-8 -*-
"""Preview scene builder: cards + detail geometry -> JSON for the web 3D viewer.

Scene coordinates (three.js, metres, y up):
    x = E/1000      y = U/1000      z = -N/1000
Detail meshes are equipment-local; an equipment offset (its PDMS pos_mm) is
applied on top.  Everything here is read-only: it never writes PDMS files.
"""
import json
import os
import re

from .card import validate_card, abs_pdms_mm
from .detail_check import nozzle_bbox_findings
from .export_pdms import build_listing, datum_lines_for, AXIS_IDX, listing_summary
from .geom import meshes_bbox_pdms_local_mm

DIR_THREE = {
    '+U': [0, 1, 0], '-U': [0, -1, 0],
    '+N': [0, 0, -1], '-N': [0, 0, 1],
    '+E': [1, 0, 0], '-E': [-1, 0, 0],
}
NAME_RE = re.compile(r'^[A-Z0-9_]+$')


def eq_offset(card):
    p = card['pdms']['pos_mm']
    return [p['E'] / 1000.0, p['U'] / 1000.0, -p['N'] / 1000.0]


def pdms_mm_to_three(e, n, u):
    return [e / 1000.0, u / 1000.0, -n / 1000.0]


def coarse_primitives(card, detail):
    """Coarse LOD primitives that the exporter will emit for this card."""
    meshes_by_part = {}
    for m in detail.get('meshes', []):
        meshes_by_part.setdefault(m['part'], []).append(m)
    if card['lod'].get('pdms', 'coarse') != 'coarse':
        return []
    cfg_map = card['lod'].get('coarse_groups', {})
    parts = card['parts']
    out, seen = [], set()
    for part in parts:
        if part.get('lod') != 'coarse':
            continue
        grp = part.get('coarse_group', 'BODY')
        if grp in seen:
            continue
        seen.add(grp)
        ms = []
        for p2 in parts:
            if p2.get('lod') == 'coarse' and p2.get('coarse_group', 'BODY') == grp:
                ms += meshes_by_part.get(p2['id'], [])
        if not ms:
            continue
        cfg = cfg_map.get(grp, {'shape': 'box'})
        (e0, n0, u0), (e1, n1, u1) = meshes_bbox_pdms_local_mm(ms)
        lo, hi = [e0, n0, u0], [e1, n1, u1]
        span = [hi[i] - lo[i] for i in range(3)]
        ctr = list(cfg['pos_mm']) if cfg.get('pos_mm') is not None else [(lo[i] + hi[i]) / 2.0 for i in range(3)]
        shape = cfg.get('shape', 'box')
        desc = cfg.get('desc') or part['desc']
        if shape == 'box':
            size = cfg.get('size_mm') or span
            # size is [XLEN(E), YLEN(N), ZLEN(U)] in mm -> three [x, y, z] = [E, U, N]
            out.append({'group': grp, 'shape': 'box', 'center': pdms_mm_to_three(*ctr),
                        'size': [size[0] / 1000.0, size[2] / 1000.0, size[1] / 1000.0], 'desc': desc})
        elif shape == 'cylinder':
            axis = cfg.get('axis', 'U')
            i = AXIS_IDX[axis]
            heig = cfg.get('heig_mm') or span[i]
            dia = cfg.get('diameter_mm') or min(span[j] for j in range(3) if j != i)
            out.append({'group': grp, 'shape': 'cylinder', 'center': pdms_mm_to_three(*ctr),
                        'axis': axis, 'dia': dia / 1000.0, 'heig': heig / 1000.0, 'desc': desc})
    return out


def _nozzle_json(card, n, tiein, owner):
    p = abs_pdms_mm(card, n['pos_local_m'])
    d = {
        'name': n['name'], 'datum': n.get('datum'), 'dir': n['dir'],
        'pos_local_m': list(n['pos_local_m']), 'dir_three': DIR_THREE[n['dir']],
        'heig': n['heig'], 'radi': n['radi'], 'flange': n.get('flange'),
        'desc': n['desc'], 'func': n.get('func'), 'tiein': tiein, 'owner': owner,
        'abs_mm': [round(p[0], 1), round(p[1], 1), round(p[2], 1)],
    }
    for k in ('temp', 'pres', 'use', 'size', 'basis', 'note'):
        if n.get(k) is not None:
            d[k] = n[k]
    return d


def build_scene(cards, details, files=None):
    """cards: [card dict]; details: {id: detail dict}; files: optional [card file]."""
    files = files or [c['id'] + '.json' for c in cards]
    scene = {'equipments': [], 'piping_equipments': [], 'datums': [], 'stats': {}}
    stats = {'detail_meshes': 0, 'coarse_prims': 0, 'nozzles': 0, 'tiein_nozzles': 0, 'datums': 0, 'equipments': 0}
    for idx, card in enumerate(cards):
        detail = details[card['id']]
        pd = card['pdms']
        eq = pd['equipment']
        parts = card['parts']
        count_by_part = {}
        for m in detail['meshes']:
            count_by_part[m['part']] = count_by_part.get(m['part'], 0) + 1
        groups = card.get('external_piping_groups', [])
        grp_x = [(g['piping_x_m'], g['equipment']) for g in groups]

        def grp_of(m):
            if m['part'] != 'TW_PIPING':
                return None
            for x, gname in grp_x:
                if abs(m['pos'][0] - x) <= 0.05:
                    return gname
            return None

        meshes = []
        for m in detail['meshes']:
            item = {'part': m['part'], 'type': m['type'], 'pos': m['pos'], 'rot': m['rot'],
                    'params': m['params'], 'material': m.get('material'), 'grp': grp_of(m)}
            if m.get('code'):
                item['code'] = m['code']
            if m.get('sec'):
                item['sec'] = m['sec']
            if m.get('hsec'):
                item['hsec'] = m['hsec']
            meshes.append(item)

        part_list = []
        for p in parts:
            part_list.append({'id': p['id'], 'desc': p['desc'], 'lod': p['lod'],
                              'coarse_group': p.get('coarse_group') if p['lod'] == 'coarse' else None,
                              'struct': p.get('struct'), 'kind': p.get('kind'),
                              'mesh_count': count_by_part.get(p['id'], 0)})
        # detail parts that exist in the geometry library but are not listed in the card
        listed = {p['id'] for p in parts}
        for pid in count_by_part:
            if pid not in listed:
                part_list.append({'id': pid, 'desc': '(detail only, not exported)', 'lod': 'skip',
                                  'coarse_group': None, 'mesh_count': count_by_part[pid]})
        coarse = coarse_primitives(card, detail)
        nozzles = [_nozzle_json(card, n, False, eq) for n in card['nozzles']]

        scene['equipments'].append({
            'file': files[idx], 'id': card['id'], 'order': idx,
            'equipment': card['equipment'], 'pdms': pd, 'offset': eq_offset(card),
            'kind': pd.get('kind', 'EQUIPMENT'),
            'parts': part_list, 'meshes': meshes, 'coarse': coarse, 'nozzles': nozzles,
            'nozzle_warnings': nozzle_bbox_findings(card, detail, 'detail/%s.json' % card['id']),
            'lod': card['lod'],
        })
        stats['detail_meshes'] += len(meshes)
        stats['coarse_prims'] += len(coarse)
        stats['nozzles'] += len(nozzles)
        stats['equipments'] += 1

        for g in groups:
            gz = _nozzle_json(card, g['nozzle'], True, g['equipment'])
            scene['piping_equipments'].append({
                'equipment': g['equipment'], 'desc': g['desc'], 'func': g['func'], 'tag': g['tag'],
                'piping_x_m': g['piping_x_m'], 'nozzle': gz, 'owner_file': files[idx],
                'pos_mm': pd['pos_mm'],
            })
            stats['nozzles'] += 1
            stats['tiein_nozzles'] += 1

        for name, pos, desc in datum_lines_for(card):
            scene['datums'].append({'name': name, 'pos': pdms_mm_to_three(*pos), 'desc': desc, 'eq': eq})
            stats['datums'] += 1

    scene['stats'] = stats
    return scene


# ---------------------------------------------------------------- card set handling
def read_cards(card_dir, files, overrides=None):
    """Load selected cards (with unsaved editor overrides). -> (cards, details, errors)"""
    overrides = overrides or {}
    cards, details, errs, files_ok = [], {}, [], []
    for fn in files:
        base = os.path.basename(fn)
        if base != fn or not base.endswith('.json'):
            errs.append('%s: invalid card file name' % fn)
            continue
        if fn in overrides and overrides[fn] is not None:
            card = overrides[fn]
        else:
            p = os.path.join(card_dir, base)
            if not os.path.exists(p):
                errs.append('%s: file not found' % base)
                continue
            try:
                with open(p, encoding='utf-8') as f:
                    card = json.load(f)
            except Exception as e:
                errs.append('%s: invalid JSON: %s' % (base, e))
                continue
        e = validate_card(card, base)
        if e:
            errs += e
            continue
        dp = os.path.join(os.path.dirname(card_dir), 'detail', card['id'] + '.json')
        if not os.path.exists(dp):
            errs.append('%s: detail geometry library detail/%s.json not found' % (base, card['id']))
            continue
        if card['id'] not in details:
            with open(dp, encoding='utf-8') as f:
                details[card['id']] = json.load(f)
        cards.append(card)
        files_ok.append(fn)
    return cards, details, errs, files_ok


def set_errors(cards):
    """Cross-card consistency: same site/zone, unique names across cards."""
    errs = []
    if len(cards) < 2:
        return errs
    site0 = cards[0]['pdms']['site']
    for c in cards[1:]:
        # zone may differ by discipline: equipment cards use their zone, STRUCTURE
        # cards live in a steelwork zone under the same site
        if c['pdms']['site'] != site0:
            errs.append('%s: pdms.site (%s) differs from %s of %s' % (
                c['id'], c['pdms']['site'], site0, cards[0]['id']))
    # unique element names across the combined listing
    names = {}
    for c in cards:
        eq = c['pdms']['equipment']

        def add(nm, where):
            if nm in names and names[nm] != c['id']:
                errs.append('name "%s" (%s) collides with a card %s' % (nm, where, names[nm]))
            names[nm] = c['id']

        add(eq, 'equipment')
        for part in c['parts']:
            if part['lod'] == 'skip' and not part.get('kind'):
                continue
            if part['lod'] == 'coarse':
                add('%s_%s' % (c['pdms']['tag'], part.get('coarse_group', 'BODY')), 'subequipment')
            else:
                add(part['id'], 'subequipment')
            # extra elements created by per-part kind overrides
            if part.get('kind') == 'EQUIPMENT' and c['pdms'].get('kind') == 'STRUCTURE':
                add('%s_%s' % (eq, part['id']), 'override equipment')
                add('%s_SUB' % part['id'], 'override subequipment')
            elif part.get('kind') == 'STRUCTURE' and c['pdms'].get('kind') != 'STRUCTURE':
                add(part['id'], 'override frame')
        if c['pdms'].get('kind') != 'STRUCTURE' and any(p.get('kind') == 'STRUCTURE' for p in c['parts']):
            add('%s_ST' % eq, 'override structure')
        for n in c['nozzles']:
            add(n['name'], 'nozzle')
            add('%s_%s' % (eq, n['datum']), 'datum')
        for g in c.get('external_piping_groups', []):
            add(g['equipment'], 'piping equipment')
            add('%s_SCHEM' % g['equipment'], 'subequipment')
            add(g['nozzle']['name'], 'tie-in nozzle')
            add('%s_%s' % (g['equipment'], g['nozzle']['datum']), 'datum')
    return errs


def scene_for(card_dir, files, overrides=None):
    """-> (scene, errors, listing_info) for the web app."""
    cards, details, errs, files_ok = read_cards(card_dir, files, overrides)
    if errs:
        return None, errs, None
    errs = set_errors(cards)
    if errs:
        return None, errs, None
    scene = build_scene(cards, details, files_ok)
    try:
        lines = build_listing(cards, details)
    except ValueError as e:
        return None, [str(e)], None
    info = listing_summary(lines)
    if info['dups']:
        errs = ['duplicate element names in combined listing: %s' % ', '.join(sorted(set(info['dups']))[:10])]
        return None, errs, None
    if info['desc_too_long']:
        errs = ['DESC longer than 100 chars (PDMS rejects it): %s' % info['desc_too_long'][0]]
        return None, errs, None
    scene['listing'] = {'elements': info['elements'], 'by_type': info['by_type'], 'lines': len(lines)}
    return scene, [], info
