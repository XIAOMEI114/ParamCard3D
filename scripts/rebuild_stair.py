# -*- coding: utf-8 -*-
"""Rebuild the WBFRAME stair geometry from drawing ST-1-004-17 (装置土建基础详图.dwg).

Source dimensions (verified against the DXF text/geometry, 1:25 drawings):
  storey height 4.00 m, 4 storeys (EL-0.150 .. EL+15.850)   -> model y 0.6 .. 16.6
  2 flights per storey, 12 risers @ 166.67 mm (half-storey 2.00 m)
  11 treads @ 260 mm = 2860 mm per flight, 1200 mid-landing, 1815 floor landing
  stair well C-D 2450 mm: C-axis 100 + flight 1075 + gap 100 + flight 1100 + 75 to D-axis
  length 6000 mm: mid landing 1200 + flight projection 2985 + floor landing 1815
  members (楼梯构件表): TZ1 HW200x200x8x12, TL1 [22a channel, TL2 HN250x125x6x9

Model axes (WBFRAME detail): x = width (C 12.0 .. D 14.45), y = height (up),
z = length (axis 1 at z=0 .. axis 2 at z=-6.0).

The script is idempotent: it removes the four stair parts (meshes + card entries)
and regenerates them.  Run:  python scripts/rebuild_stair.py [base_dir]
"""
import json
import math
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if len(sys.argv) > 1:
    BASE = os.path.abspath(sys.argv[1])

I3 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]

# ---- geometry constants (metres) -------------------------------------------
Y0 = 0.6            # model y of EL-0.150 (stair start)
STOREY = 4.0
RISE = 2.0 / 12.0   # 166.667 mm
TREAD = 0.26        # 260 mm
N_STEP = 11         # 11 treads => 12 risers per flight
PLATE = 0.005       # 5 mm checker plate

X_C, X_D = 12.0, 14.45
FL1_X0, FL1_X1 = 12.100, 13.175   # flight 1 (nearer C axis), width 1075
FL2_X0, FL2_X1 = 13.275, 14.375   # flight 2 (nearer D axis), width 1100
LAND_X0, LAND_X1 = 12.100, 14.375  # landings 2275 wide

Z_MID0, Z_MID1 = -1.2, 0.0        # mid landing (at axis 1)
Z_FL0, Z_FL1 = -6.0, -4.185       # floor landing (at axis 2)
Z_EDGE_MID = -1.2                 # mid landing inner edge = flight end (TZ1 line)
Z_EDGE_FL = -4.185                # floor landing inner edge = flight start
Z_START1 = -4.06                  # first riser of flight 1 (125 mm from floor landing edge)
Z_END2 = -4.06                    # last riser of flight 2

# section approximation (box models, metres) from 楼梯构件表
TL1_H, TL1_B, TL1_T = 0.220, 0.077, 0.007   # [22a channel: height x flange
TL2_H, TL2_B = 0.250, 0.125                 # HN250x125x6x9
TZ1_B = 0.200                               # HW200x200x8x12

# landing beam lines (TL2 side beams / edge beams)
TL2_X_LEFT = LAND_X0 + TL2_B / 2.0      # 12.1625
TL2_X_RIGHT = LAND_X1 - TL2_B / 2.0     # 14.3125

PARTS = ['FR_STAIR', 'FR_STAIR_TL1', 'FR_STAIR_TL2', 'FR_STAIR_TZ1']


def box(part, pos, w, h, d, mat='galv', rot=None):
    return {
        'part': part, 'type': 'Box',
        'pos': [round(float(v), 6) for v in pos],
        'rot': rot if rot is not None else [list(r) for r in I3],
        'params': {'w': round(float(w), 6), 'h': round(float(h), 6), 'd': round(float(d), 6)},
        'material': mat,
    }


def build_stair_meshes():
    meshes = []
    # ---- FR_STAIR : 5 mm checker plate treads + landing plates ---------------
    for k in range(4):
        base = Y0 + STOREY * k
        mid_top = base + 2.0
        floor_top = base + 4.0
        # mid landing plate (z -1.2 .. 0)
        meshes.append(box('FR_STAIR', [(LAND_X0 + LAND_X1) / 2.0, mid_top - PLATE / 2.0, (Z_MID0 + Z_MID1) / 2.0],
                          LAND_X1 - LAND_X0, PLATE, Z_MID1 - Z_MID0, 'frame'))
        # floor landing plate: from axis 2 to the last riser of flight 2 (covers the 125 mm
        # edge strip between axis-2 side line -4.185 and the riser at -4.06)
        meshes.append(box('FR_STAIR', [(LAND_X0 + LAND_X1) / 2.0, floor_top - PLATE / 2.0, (Z_FL0 + Z_END2) / 2.0],
                          LAND_X1 - LAND_X0, PLATE, Z_END2 - Z_FL0, 'frame'))
        # flight 1 (near C): starts at floor landing edge, climbs towards +z to mid landing
        for i in range(1, N_STEP + 1):
            z0 = Z_START1 + (i - 1) * TREAD
            meshes.append(box('FR_STAIR', [(FL1_X0 + FL1_X1) / 2.0, base + i * RISE - PLATE / 2.0, z0 + TREAD / 2.0],
                              FL1_X1 - FL1_X0, PLATE, TREAD, 'frame'))
        # flight 2 (near D): starts at mid landing edge, climbs towards -z to floor landing
        for i in range(1, N_STEP + 1):
            z1 = Z_EDGE_MID - (i - 1) * TREAD   # near edge of tread i
            meshes.append(box('FR_STAIR', [(FL2_X0 + FL2_X1) / 2.0, base + 2.0 + i * RISE - PLATE / 2.0, z1 - TREAD / 2.0],
                              FL2_X1 - FL2_X0, PLATE, TREAD, 'frame'))

    # ---- FR_STAIR_TL1 : inclined stringer channels [22a, 2 per flight -------
    dz = N_STEP * TREAD                 # 2.86 horizontal
    dy = N_STEP * RISE                  # 1.8333 vertical (11 risers@166.67)
    L = math.hypot(dz, dy)              # 3.3971
    th = math.atan2(dy, dz)
    s, c = math.sin(th), math.cos(th)
    # strings sit 0.045 inside the flight edges (channel flange half width + 6.5 mm)
    off = TL1_B / 2.0 + 0.0065
    strings1 = [FL1_X0 + off, FL1_X1 - off]
    strings2 = [FL2_X0 + off, FL2_X1 - off]
    # centre line = line through tread front-top corners, lowered by half channel height + plate
    drop = TL1_H / 2.0 + PLATE          # 0.115
    for k in range(4):
        base = Y0 + STOREY * k
        # flight 1: (+z, +y)
        z_a, z_b = Z_START1, Z_EDGE_MID
        y_a = base + RISE - drop        # tread-1 front corner lowered
        y_b = base + 2.0 - drop
        R1 = [[1.0, 0.0, 0.0], [0.0, c, s], [0.0, -s, c]]
        for x in strings1:
            meshes.append(box('FR_STAIR_TL1', [x, (y_a + y_b) / 2.0, (z_a + z_b) / 2.0],
                              TL1_B, TL1_H, L, 'galv', [[round(v, 12) + 0.0 for v in row] for row in R1]))
        # flight 2: (-z, +y)
        z_c, z_d = Z_EDGE_MID, Z_END2
        y_c = base + 2.0 + RISE - drop
        y_d = base + 4.0 - drop
        R2 = [[1.0, 0.0, 0.0], [0.0, -c, s], [0.0, -s, -c]]
        for x in strings2:
            meshes.append(box('FR_STAIR_TL1', [x, (y_c + y_d) / 2.0, (z_c + z_d) / 2.0],
                              TL1_B, TL1_H, L, 'galv', [[round(v, 12) + 0.0 for v in row] for row in R2]))

    # ---- FR_STAIR_TL2 : landing beams HN250x125 ------------------------------
    for k in range(4):
        base = Y0 + STOREY * k
        # mid landing: edge beam tucked under the landing plate edge (z -1.2 .. -1.075)
        y = base + 2.0 - PLATE - TL2_H / 2.0
        meshes.append(box('FR_STAIR_TL2', [(LAND_X0 + LAND_X1) / 2.0, y, Z_EDGE_MID + TL2_B / 2.0],
                          LAND_X1 - LAND_X0, TL2_H, TL2_B, 'galv'))         # edge beam along x
        for x in (TL2_X_LEFT, TL2_X_RIGHT):
            meshes.append(box('FR_STAIR_TL2', [x, y, (Z_MID0 + Z_MID1) / 2.0],
                              TL2_B, TL2_H, Z_MID1 - Z_MID0, 'galv'))       # side beams along z
        # floor landing: edge beam just inside the last riser (z -4.185 .. -4.06)
        y = base + 4.0 - PLATE - TL2_H / 2.0
        meshes.append(box('FR_STAIR_TL2', [(LAND_X0 + LAND_X1) / 2.0, y, Z_END2 - TL2_B / 2.0],
                          LAND_X1 - LAND_X0, TL2_H, TL2_B, 'galv'))
        for x in (TL2_X_LEFT, TL2_X_RIGHT):
            meshes.append(box('FR_STAIR_TL2', [x, y, (Z_FL0 + Z_END2) / 2.0],
                              TL2_B, TL2_H, Z_END2 - Z_FL0, 'galv'))

    # ---- FR_STAIR_TZ1 : landing columns HW200x200, 2 per storey ---------------
    for k in range(4):
        base = Y0 + STOREY * k
        bot = (Y0 - 0.2) if k == 0 else (base - 0.4)
        top = base + 2.0 - PLATE
        for x in (TL2_X_LEFT, TL2_X_RIGHT):
            meshes.append(box('FR_STAIR_TZ1', [x, (bot + top) / 2.0, Z_EDGE_MID],
                              TZ1_B, top - bot, TZ1_B, 'galv'))
    return meshes


def build_parts():
    return [
        {
            'id': 'FR_STAIR', 'lod': 'fine',
            'desc': 'STAIR TREADS AND LANDING CHECKER PLATES 5MM (ST-1-004-17)',
            'struct': {'mode': 'auto'},
        },
        {
            'id': 'FR_STAIR_TL1', 'lod': 'fine',
            'desc': 'STAIR STRINGER TL1 [22a CHANNEL, 2 PER FLIGHT, 32.66 DEG, 4 STOREYS',
            # true section [22a; PDMS catalogue has no GB channel - IPE240 closest in DIN-SPEC
            'struct': {'mode': 'sctn', 'gtype': 'BEAM',
                       'by_depth': {'220': '/DIN-SPEC/IPE240'}, 'default': '/DIN-SPEC/IPE240'},
        },
        {
            'id': 'FR_STAIR_TL2', 'lod': 'fine',
            'desc': 'STAIR LANDING BEAM TL2 HN250x125x6x9 (2 SIDE + 1 EDGE PER LANDING)',
            'struct': {'mode': 'sctn', 'gtype': 'BEAM',
                       'by_depth': {'250': '/DIN-SPEC/IPE240'}, 'default': '/DIN-SPEC/IPE240'},
        },
        {
            'id': 'FR_STAIR_TZ1', 'lod': 'fine',
            'desc': 'STAIR COLUMN TZ1 HW200x200x8x12, 2 PER STOREY AT MID-LANDING',
            'struct': {'mode': 'sctn', 'gtype': 'COLUMN',
                       'by_cross': {'200x200': '/DIN-SPEC/RHS300x300x10'},
                       'default': '/DIN-SPEC/RHS300x300x10'},
        },
    ]


def main():
    work = os.path.join(BASE, 'data') if os.path.isdir(os.path.join(BASE, 'data', 'cards')) else BASE
    card_path = os.path.join(work, 'cards', 'WBFRAME.json')
    detail_path = os.path.join(work, 'detail', 'WBFRAME.json')
    with open(card_path, encoding='utf-8') as f:
        card = json.load(f)
    with open(detail_path, encoding='utf-8') as f:
        detail = json.load(f)

    new_parts = build_parts()
    new_meshes = build_stair_meshes()
    new_ids = set(PARTS)

    # replace card parts (keep the other parts, put stair parts where FR_STAIR was)
    idx = next((i for i, p in enumerate(card['parts']) if p['id'] == 'FR_STAIR'), len(card['parts']))
    kept = [p for p in card['parts'] if p['id'] not in new_ids]
    # index in kept list: count kept before original idx
    pos = sum(1 for p in card['parts'][:idx] if p['id'] not in new_ids)
    card['parts'] = kept[:pos] + new_parts + kept[pos:]
    card['source']['note'] = (
        'GEOMETRY EXTRACTED FROM 2D FRAMING PLANS (PRIMARY BEAMS); STAIR REBUILT FROM ST-1-004-17 '
        '(4 STOREYS, 2 FLIGHTS x 12 RISERS @166.67, 11 TREADS @260, MID LANDING 1200, FLOOR LANDING 1815; '
        'TL1 [22a, TL2 HN250x125x6x9, TZ1 HW200x200x8x12); BEAM/COLUMN SECTIONS ESTIMATED; '
        'RAILING/FOOTING SCHEMATIC; TL1/TL2/TZ1 PDMS SECTIONS APPROXIMATED BY DIN-SPEC PENDING PROJECT SPEC; '
        'CHECK AGAINST DESIGN BEFORE FABRICATION'
    )
    card['source']['revision'] = '2026-12-22 (STAIR REBUILT FROM ST-1-004-17)'

    # replace detail meshes: drop old stair parts, insert new meshes where the old block was
    old = detail['meshes']
    first = next((i for i, m in enumerate(old) if m['part'] in new_ids), len(old))
    k = first
    while k < len(old) and old[k]['part'] in new_ids:
        k += 1
    detail['meshes'] = old[:first] + new_meshes + old[k:]

    with open(card_path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(card, f, ensure_ascii=False, indent=2)
        f.write('\n')
    with open(detail_path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(detail, f, ensure_ascii=False)

    from collections import Counter
    print('card parts:', len(card['parts']), [p['id'] for p in card['parts']])
    print('new meshes:', len(new_meshes), dict(Counter(m['part'] for m in new_meshes)))
    print('detail meshes total:', len(detail['meshes']))
    xs = [m['pos'][0] for m in new_meshes]; ys = [m['pos'][1] for m in new_meshes]; zs = [m['pos'][2] for m in new_meshes]
    print('stair pos bbox: x[%.3f,%.3f] y[%.3f,%.3f] z[%.3f,%.3f]' % (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))


if __name__ == '__main__':
    main()
