# -*- coding: utf-8 -*-
"""按设备位号补建"设备本体"（示意几何）——给 WBFRAME 卡片加 EQ_<位号> 部件。

做法（四层 25 台全部补完）：
  * 每个位号 1 个部件 EQ_<位号>，kind=EQUIPMENT、lod=fine：
    结构卡里该部件不进 STRU / FRMW，导出时另起 NEW EQUIPMENT /FR_EQ_<位号> + SUBEQUIPMENT。
  * 设备底面坐在已建支撑 EQ_SPT_<位号> 的顶面（自动取该支撑部件图元的最大 y）。
  * 形态与尺寸来源：
      - 平面尺寸由《装置土建基础详图.dwg》设备平面布置图轮廓量取（米）；
      - 立式设备 = 裙座 Cylinder + 上下两段封头 Cylinder(rt/rb 渐变 -> PDMS CONE) + 筒体 Cylinder；
      - 卧式设备 = 筒体沿 z 或 x 横放 + 两端两段封头(渐变 -> CONE) + 鞍座 Box（按支撑垫块位置）；
      - 泵 = 泵壳 Box + 出口短节 Cylinder + 联轴器护罩 Box + 电机 Box，坐在已有槽钢环顶板上；
      - 成组箱式设备（T-1601A/B）= 底座 Box + 机组外廓 Box（按平面外框 2590x4540）。
  * 高度、裙座高、封头深度为示意值（图上无设备图），desc 末尾标 SCHEMATIC，集中写在本表里，
    拿到设备一览表 / 厂家图后改数重跑即可。

幂等：重跑先删除 part id 以 EQ_ 开头但非 EQ_SPT_ 的网格与部件，再按本表重建。
"""
import json
import math
import os
import shutil

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# shared work folder <app>\data (merged dev + installed layout); fall back to project root
WORK = os.path.join(HERE, 'data') if os.path.isdir(os.path.join(HERE, 'data', 'cards')) else HERE
DETAIL = os.path.join(WORK, 'detail', 'WBFRAME.json')
CARD = os.path.join(WORK, 'cards', 'WBFRAME.json')
BACKUP_DIR = os.path.join(HERE, 'backup', '20261224_equip')

FLOOR_Y = {3: 4.6, 7: 8.6, 11: 12.6, 15: 16.6}   # EL+3.850/7.850/11.850/15.850 -> 模型 y

# (tag, floor, 中心x, 中心z, kind, params, 详图号)
#   kind='vertical'   : {'D':直径, 'H':总高(含裙座与封头), 'skirt':裙座高, ['elev':抬高]}
#   kind='pump'       : {'W':撬块宽x, 'D':撬块长z}
#   kind='horizontal' : {'axis':'z'|'x', 'D':直径, 'L':筒体切线长, 'head':每端封头深,
#                        'saddles':[(dx,dz,w,d,h)] 相对中心、从支撑顶面起的鞍座 Box}
#   kind='boxunit'    : {'W':宽x, 'L':长z, 'H':高}
#   D/H 为示意值：平面直径/长度量自设备平面轮廓，高度图上无（标 SCHEMATIC）
EQUIP = [
    # ---------------- EL+3.850 (ST-1-004-03 设备平面布置图) ----------------
    ('P1401A', 3, 2.45, -1.55, 'pump', {'W': 0.29, 'D': 0.40}, 'ST-1-004-03'),
    ('P1401B', 3, 1.85, -1.55, 'pump', {'W': 0.29, 'D': 0.40}, 'ST-1-004-03'),
    ('P1401C', 3, 1.25, -1.55, 'pump', {'W': 0.29, 'D': 0.40}, 'ST-1-004-03'),
    ('P1202A', 3, 7.20, -4.90, 'pump', {'W': 0.29, 'D': 0.50}, 'ST-1-004-03'),
    ('P1202B', 3, 6.40, -4.90, 'pump', {'W': 0.29, 'D': 0.50}, 'ST-1-004-03'),
    ('T1401', 3, 3.02, -0.90, 'vertical', {'D': 0.44, 'H': 2.40, 'skirt': 0.35}, 'ST-1-004-03'),
    ('V1502', 3, 4.90, -1.10, 'vertical', {'D': 1.40, 'H': 2.60, 'skirt': 0.35}, 'ST-1-004-03'),
    ('V1301A', 3, 7.55, -1.25, 'vertical', {'D': 0.90, 'H': 2.10, 'skirt': 0.30}, 'ST-1-004-03'),
    ('V1301B', 3, 10.05, -1.25, 'vertical', {'D': 0.90, 'H': 2.10, 'skirt': 0.30}, 'ST-1-004-03'),
    # V-1202: 4 corner pads + P-1202A/B pumps sit under the ring area -> raised on skirt (elev 220)
    ('V1202', 3, 7.20, -4.25, 'vertical', {'D': 1.60, 'H': 2.90, 'skirt': 0.85, 'elev': 0.22}, 'ST-1-004-03'),
    ('V1101', 3, 2.35, -4.85, 'vertical', {'D': 1.40, 'H': 2.60, 'skirt': 0.35}, 'ST-1-004-03'),
    ('V1204', 3, 4.75, -4.85, 'vertical', {'D': 1.20, 'H': 2.20, 'skirt': 0.35}, 'ST-1-004-03'),
    ('E1501', 3, 8.63, -5.20, 'vertical', {'D': 0.42, 'H': 1.50, 'skirt': 0.35}, 'ST-1-004-03'),
    ('E1103', 3, 3.65, -5.75, 'vertical', {'D': 0.42, 'H': 1.50, 'skirt': 0.35}, 'ST-1-004-03'),
    # ---------------- EL+7.850 (ST-1-004-04 设备平面布置图) ----------------
    # E-1105/E-1104: 卧式（沿 z 放），筒体 D1100xL1120，平面量自设备轮廓
    ('E1105', 7, 1.55, -2.98, 'horizontal',
     {'axis': 'z', 'D': 1.10, 'L': 1.12, 'head': 0.20,
      'saddles': [(0.0, 0.335, 0.64, 0.24, 0.30), (0.0, -0.335, 0.64, 0.24, 0.30)]}, 'ST-1-004-04'),
    ('E1104', 7, 3.75, -2.98, 'horizontal',
     {'axis': 'z', 'D': 1.10, 'L': 1.12, 'head': 0.20,
      'saddles': [(0.0, 0.335, 0.64, 0.24, 0.30), (0.0, -0.335, 0.64, 0.24, 0.30)]}, 'ST-1-004-04'),
    ('E1201', 7, 8.95, -5.60, 'vertical', {'D': 0.58, 'H': 1.20, 'skirt': 0.25}, 'ST-1-004-04'),
    # ---------------- EL+11.850 (ST-1-004-05 设备平面布置图) ----------------
    # E-1106: 卧式（沿 x 放），筒体 D1000xL1120
    ('E1106', 11, 1.525, -3.80, 'horizontal',
     {'axis': 'x', 'D': 1.00, 'L': 1.12, 'head': 0.20,
      'saddles': [(0.335, 0.0, 0.24, 0.64, 0.28), (-0.335, 0.0, 0.24, 0.64, 0.28)]}, 'ST-1-004-05'),
    ('P1601A', 11, 10.70, -4.30, 'pump', {'W': 0.62, 'D': 0.80}, 'ST-1-004-05'),
    ('P1601B', 11, 9.30, -4.30, 'pump', {'W': 0.62, 'D': 0.80}, 'ST-1-004-05'),
    ('P1601C', 11, 7.90, -4.30, 'pump', {'W': 0.62, 'D': 0.80}, 'ST-1-004-05'),
    # ---------------- EL+15.850 (ST-1-004-06 设备平面布置图) ----------------
    # E-1102: 卧式（沿 z 放），平面量取 D1320、筒体切线长 4420、两端封头各 600，坐槽钢环上
    ('E1102', 15, 1.30, -2.955, 'horizontal',
     {'axis': 'z', 'D': 1.32, 'L': 4.42, 'head': 0.60,
      'saddles': [(0.0, 0.65, 1.02, 0.24, 0.52), (0.0, -0.65, 1.02, 0.24, 0.52)]}, 'ST-1-004-06'),
    # F-1401: 小型卧式过滤器/分离器（沿 z 放），平面 620x750，两端锥形过渡到管口
    ('F1401', 15, 3.81, -3.63, 'horizontal',
     {'axis': 'z', 'D': 0.62, 'L': 0.75, 'head': 0.17}, 'ST-1-004-06'),
    # T-1601A/B: 两台成组箱式机组（平面外框各 2590x4540，中心量自 ST-1-004-06 外框线）
    ('T1601B', 15, 7.32, -3.50, 'boxunit', {'W': 2.59, 'L': 4.54, 'H': 2.20}, 'ST-1-004-06'),
    ('T1601A', 15, 10.02, -3.50, 'boxunit', {'W': 2.59, 'L': 4.54, 'H': 2.20}, 'ST-1-004-06'),
]

VLABEL = {'V': 'VERTICAL VESSEL', 'T': 'TOWER', 'E': 'VERTICAL EXCHANGER'}
I3 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
# 局部 +Y(圆柱轴) -> 世界 +Z（卧式沿 z），与 BHCD 卡里水平圆柱同一矩阵
RZ = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
# 局部 +Y -> 世界 +X（卧式沿 x）
RX = [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]


def tag_text(tag):
    """P1401A -> P-1401A"""
    return tag[0] + '-' + tag[1:]


def r4(v):
    return round(v, 4)


def box(x, y, z, w, h, d, mat):
    return {'part': None, 'type': 'Box', 'pos': [r4(x), r4(y), r4(z)], 'rot': [row[:] for row in I3],
            'params': {'w': r4(w), 'h': r4(h), 'd': r4(d)}, 'material': mat}


def cyl(x, y, z, rt, rb, h, mat, rot=None):
    return {'part': None, 'type': 'Cylinder', 'pos': [r4(x), r4(y), r4(z)],
            'rot': [row[:] for row in (rot or I3)],
            'params': {'rt': r4(rt), 'rb': r4(rb), 'h': r4(h), 'seg': 28}, 'material': mat}


def build_vertical(cx, y0, cz, P, pads=()):
    """裙座 + 下封头(2 段) + 筒体 + 上封头(2 段)；底面在 y0 支撑顶面（或 elev 抬高的底座上）。

    pads: 支撑顶层垫块 [(dx, dz, pw, pd)]；pads 完全落在裙座外时自动补 4 块耳座/支腿板；
          elev>0 时在每个垫块上加一段短支墩把设备抬起来（V-1202 让开下方泵 P-1202A/B）。
    """
    r = P['D'] / 2.0
    H = P['H']
    skirt = P.get('skirt', 0.0)
    elev = P.get('elev', 0.0)
    b1, b2 = 0.20 * r, 0.30 * r          # 每侧封头总深 0.5r（椭球封头示意）
    ms = []
    base = y0
    if elev > 0 and pads:
        for (dx, dz, pw, pd) in pads:
            ms.append(box(cx + dx, y0 + (elev + 0.02) / 2.0, cz + dz, 0.24, elev + 0.02, 0.24, 'eqskirt'))
        base = y0 + elev
    # pads entirely outside the skirt ring -> support lugs from skirt out to the pads
    out = []
    for (dx, dz, pw, pd) in pads:
        nd = math.hypot(max(abs(dx) - pw / 2.0, 0.0), max(abs(dz) - pd / 2.0, 0.0))
        if nd > 0.96 * r + 0.005:
            out.append((dx, dz))
    if out and elev == 0:
        base = y0 + 0.08
        for (dx, dz) in out:
            lx = cx + dx - math.copysign(0.10, dx)
            lz = cz + dz - math.copysign(0.10, dz)
            ms.append(box(lx, y0 + 0.05, lz, 0.34, 0.10, 0.36 if abs(dz) > 0.2 else 0.34, 'eqskirt'))
    y = base
    if skirt > 0:
        ms.append(cyl(cx, y + skirt / 2.0, cz, 0.96 * r, 0.96 * r, skirt, 'eqskirt'))
        y += skirt
    ms.append(cyl(cx, y + b1 / 2.0, cz, 0.62 * r, 0.22 * r, b1, 'eqhead'))
    y += b1
    ms.append(cyl(cx, y + b2 / 2.0, cz, r, 0.62 * r, b2, 'eqhead'))
    y += b2
    body = H - skirt - r
    assert body > 0.2, ('body too short', P)
    ms.append(cyl(cx, y + body / 2.0, cz, r, r, body, 'eqshell'))
    y += body
    ms.append(cyl(cx, y + b2 / 2.0, cz, 0.62 * r, r, b2, 'eqhead'))
    y += b2
    ms.append(cyl(cx, y + b1 / 2.0, cz, 0.22 * r, 0.62 * r, b1, 'eqhead'))
    y += b1
    assert abs((y - base) - H) < 1e-6, (y - base, H)
    return ms


def build_horizontal(cx, y0, cz, P):
    """卧式设备：筒体沿 z（RZ）或 x（RX）横放，两端各两段封头（渐变 -> CONE）；
    最低点坐在 y0；鞍座 Box 从 y0 起，高 h，按 (dx,dz) 偏移摆。"""
    axis = P['axis']
    assert axis in ('x', 'z'), axis
    R = RZ if axis == 'z' else RX
    r = P['D'] / 2.0
    L, hd = P['L'], P['head']
    yc = y0 + r
    ms = []

    def put(rt, rb, h, s, mat):
        if axis == 'z':
            ms.append(cyl(cx, yc, cz + s, rt, rb, h, mat, R))
        else:
            ms.append(cyl(cx + s, yc, cz, rt, rb, h, mat, R))

    for (dx, dz, w, d, h) in P.get('saddles', ()):
        ms.append(box(cx + dx, y0 + h / 2.0, cz + dz, w, h, d, 'eqskirt'))
    put(r, r, L, 0.0, 'eqshell')
    for sgn in (1.0, -1.0):
        # near-body segment: body side radius r -> 0.62r ; outer segment: 0.62r -> 0.22r
        s1 = sgn * (L / 2.0 + 0.4 * hd / 2.0)
        s2 = sgn * (L / 2.0 + 0.4 * hd + 0.6 * hd / 2.0)
        if sgn > 0:
            put(0.62 * r, r, 0.4 * hd, s1, 'eqhead')
            put(0.22 * r, 0.62 * r, 0.6 * hd, s2, 'eqhead')
        else:
            put(r, 0.62 * r, 0.4 * hd, s1, 'eqhead')
            put(0.62 * r, 0.22 * r, 0.6 * hd, s2, 'eqhead')
    return ms


def build_pump(cx, y0, cz, P):
    """泵壳 + 出口短节 + 联轴器护罩 + 电机（沿 z 卧放，泵在 -z 端、电机在 +z 端）；底面在 y0。"""
    W, D = P['W'], P['D']
    L = D
    ms = []
    cw, ch, cl = 0.62 * W, 0.62 * W, 0.45 * L
    zc = cz - 0.25 * L
    ms.append(box(cx, y0 + ch / 2.0, zc, cw, ch, cl, 'pumpcase'))
    r, sh = 0.16 * W, 0.22 * W
    ms.append(cyl(cx, y0 + ch + sh / 2.0, zc, r, r, sh, 'pumpcase'))
    gw, gh, gl = 0.30 * W, 0.20 * W, 0.15 * L
    ms.append(box(cx, y0 + gh / 2.0 + 0.02, cz, gw, gh, gl, 'motor'))
    mw, mh, ml = 0.55 * W, 0.55 * W, 0.45 * L
    ms.append(box(cx, y0 + mh / 2.0, cz + 0.25 * L, mw, mh, ml, 'motor'))
    return ms


def build_boxunit(cx, y0, cz, P):
    """成组箱式机组：底座 Box + 机组外廓 Box。"""
    W, L, H = P['W'], P['L'], P['H']
    ms = [box(cx, y0 + 0.05, cz, W - 0.06, 0.10, L - 0.06, 'eqskirt')]
    ms.append(box(cx, y0 + 0.10 + (H - 0.10) / 2.0, cz, W, H - 0.10, L, 'eqshell'))
    return ms


def part_desc(tag, kind, P, ref):
    tt = tag_text(tag)
    if kind == 'pump':
        d = 'EQUIP %s PUMP + MOTOR ON SKID %dX%d SCHEMATIC (%s)' % (
            tt, round(P['W'] * 1000), round(P['D'] * 1000), ref)
    elif kind == 'horizontal':
        overall = round((P['L'] + 2 * P['head']) * 1000)
        d = 'EQUIP %s HORIZ VESSEL D%dXL%d ALONG %s SCHEMATIC (%s)' % (
            tt, round(P['D'] * 1000), overall, P['axis'].upper(), ref)
    elif kind == 'boxunit':
        d = 'EQUIP %s PACKAGE UNIT %dX%dXH%d SCHEMATIC (%s)' % (
            tt, round(P['W'] * 1000), round(P['L'] * 1000), round(P['H'] * 1000), ref)
    else:
        d = 'EQUIP %s %s D%dXH%d SKIRT %d%s SCHEMATIC (%s)' % (
            tt, VLABEL.get(tag[0], 'VERTICAL VESSEL'), round(P['D'] * 1000),
            round(P['H'] * 1000), round(P.get('skirt', 0.0) * 1000),
            (' ELEV %d' % round(P.get('elev', 0.0) * 1000)) if P.get('elev') else '', ref)
    assert len(d) <= 100, (len(d), d)
    return d


def main():
    det = json.load(open(DETAIL, encoding='utf-8'))
    card = json.load(open(CARD, encoding='utf-8'))
    os.makedirs(BACKUP_DIR, exist_ok=True)
    for p in (DETAIL, CARD):
        dst = os.path.join(BACKUP_DIR, os.path.basename(p))
        if not os.path.exists(dst):
            shutil.copy2(p, dst)

    # strip previous equipment bodies (keep EQ_SPT_*)
    def is_eq(p):
        pid = p.get('id') if isinstance(p, dict) else p
        return str(pid).startswith('EQ_') and not str(pid).startswith('EQ_SPT_')

    det['meshes'] = [m for m in det['meshes'] if not is_eq(m.get('part', ''))]
    card['parts'] = [p for p in card['parts'] if not is_eq(p)]

    eq_by_tag = {e[0]: e for e in EQUIP}
    # support tops: max y of EQ_SPT_<tag> meshes; top-layer small boxes = pads (垫块)
    tops, top_pads = {}, {}
    for m in det['meshes']:
        pid = str(m.get('part', ''))
        if pid.startswith('EQ_SPT_'):
            tag = pid[len('EQ_SPT_'):]
            top = m['pos'][1] + m['params']['h'] / 2.0
            tops[tag] = max(tops.get(tag, 0.0), top)
    for m in det['meshes']:
        pid = str(m.get('part', ''))
        if not pid.startswith('EQ_SPT_'):
            continue
        tag = pid[len('EQ_SPT_'):]
        p = m['params']
        if tag not in eq_by_tag:
            continue
        if m['type'] == 'Box' and p['w'] <= 0.4 and p['d'] <= 0.4 and p['h'] >= 0.05 \
                and abs(m['pos'][1] + p['h'] / 2.0 - tops[tag]) < 1e-4:
            dx = m['pos'][0] - eq_by_tag[tag][2]
            dz = m['pos'][2] - eq_by_tag[tag][3]
            top_pads.setdefault(tag, []).append((round(dx, 4), round(dz, 4), p['w'], p['d']))

    new_parts = []
    total = 0
    for (tag, floor, cx, cz, kind, P, ref) in EQUIP:
        assert tag in tops, 'no support EQ_SPT_%s for EQ_%s' % (tag, tag)
        y0 = tops[tag]
        assert abs(y0 - FLOOR_Y[floor]) < 0.5, (tag, y0, floor)
        if kind == 'vertical':
            ms = build_vertical(cx, y0, cz, P, top_pads.get(tag, ()))
        elif kind == 'horizontal':
            ms = build_horizontal(cx, y0, cz, P)
        elif kind == 'pump':
            ms = build_pump(cx, y0, cz, P)
        elif kind == 'boxunit':
            ms = build_boxunit(cx, y0, cz, P)
        else:
            raise ValueError(kind)
        pid = 'EQ_' + tag
        for m in ms:
            m['part'] = pid
            det['meshes'].append(m)
        new_parts.append({'id': pid, 'desc': part_desc(tag, kind, P, ref), 'lod': 'fine', 'kind': 'EQUIPMENT'})
        total += len(ms)

    card['parts'].extend(new_parts)
    note = card['source'].get('note', '')
    if 'ALL 4 FLOORS' not in note:
        old = (' ; EQUIPMENT BODIES EQ_* (EL+3.850 FIRST) ARE SCHEMATIC: PLAN SIZE FROM '
               'ST-1-004-03 OUTLINES, HEIGHT/SKIRT/HEAD ASSUMED - VERIFY AGAINST VENDOR DATA')
        new = (' ; EQUIPMENT BODIES EQ_* (ALL 4 FLOORS, 25 UNITS) ARE SCHEMATIC: PLAN SIZE FROM '
               'ST-1-004-03/04/05/06 OUTLINES, HEIGHT/SKIRT/HEAD ASSUMED - VERIFY AGAINST VENDOR DATA')
        if old in note:
            note = note.replace(old, new)
        elif 'EQUIPMENT BODIES EQ_*' not in note:
            note += new
        card['source']['note'] = note
    card['source']['revision'] = '2026-12-24 (MEMBER CODES + EQ SUPPORTS + 25 EQUIPMENT BODIES SCHEMATIC)'

    json.dump(det, open(DETAIL, 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(card, open(CARD, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    open(CARD, 'a', encoding='utf-8').write('\n')

    print('EQ_* parts: %d, meshes: %d, total meshes: %d' % (len(new_parts), total, len(det['meshes'])))
    for p in new_parts:
        n = sum(1 for m in det['meshes'] if m['part'] == p['id'])
        print('  %-12s %2d  %s' % (p['id'], n, p['desc']))


if __name__ == '__main__':
    main()
