# -*- coding: utf-8 -*-
"""按设备位号给 WBFRAME 补"设备支撑/基座"（工程师意见②：各层设备支撑详图按设备位号对应）。

数据来源（装置土建基础详图.dwg，ST-1-004 系列）：
  设备平面布置图  EL+3.850 (ST-1-004-03) / EL+7.850 (-04) / EL+11.850 (-05) / EL+15.850 (-06)
      设备中心坐标由平面图中的设备轮廓/圆心量取，按轴 A/B/C/D、1/2 换算成模型坐标（米）
      （轴距 6000/6000/2450、6000；模型 x=0 为 A 轴，x=12.0 为 C 轴，z=0 为 1 轴，z=-6 为 2 轴）
  设备支座详图：P-1401A~C 290x400、P-1202A/B 290x500（-03）；P-1601A~C 620x800（-05）
      做法：[20a 槽钢围框（框宽 73，高 200），顶部 5mm 花纹钢板，4-φ15 孔
  基座详图（-14）：按位号逐件
      V-1101 1800x1800 槽钢环 + 4 角垫块；V-1502 2100x2000；V-1202 1900x1900；E-1102 1080x2000 槽钢环
      T-1401 / V-1204 / V-1301A/B / E-1501 / E-1104 / E-1105 / E-1106 / E-1103 / E-1201 / F-1401：垫块（290 宽，
      高 131，10mm 钢板焊成，M20 锚栓/2-φ24 孔）
  T-1601A/B 基座详图（-07）：5 根 GL40a 次梁列（6.00/7.41/8.80/10.19/11.60 m）上 4 排垫块（z -1.45/-2.57/-3.58/-5.70 m）

简化说明（预览/PDMS 均按下列规则，不建锚栓、焊缝、铜垫板细部）：
  * 槽钢环 = 4 根 Box 构件（截面 73x200 -> 导出按深度 200 取 /DIN-SPEC/IPE200 近似）围成外框 W x D；
  * 垫块 = Box，高 131mm（按 auto 规则：pad >=269mm 见方 -> PANEL，其余 -> SCTN IPE200 近似）；
  * 顶面 5mm 花纹钢板 = 薄 Box -> PANEL；
  * 标高：支撑坐在梁顶（= 楼层结构面 y=4.6/8.6/12.6/16.6，即 EL+3.850/+7.850/+11.850/+15.850 + 0.75）。

幂等：重跑先删除 part id 以 EQ_SPT_ 开头的网格与部件，再整体重建。
"""
import json
import os
import shutil

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# shared work folder <app>\data (merged dev + installed layout); fall back to project root
WORK = os.path.join(HERE, 'data') if os.path.isdir(os.path.join(HERE, 'data', 'cards')) else HERE
DETAIL = os.path.join(WORK, 'detail', 'WBFRAME.json')
CARD = os.path.join(WORK, 'cards', 'WBFRAME.json')
BACKUP_DIR = os.path.join(HERE, 'backup', '20261224_eq_supports')

RING_W = 0.073      # [20a 槽钢翼缘宽 b=73
RING_H = 0.200      # [20a 槽钢高 h=200
PLATE_T = 0.005     # 顶部花纹钢板 5mm
PAD_H = 0.131       # 基座垫块高 131

FLOOR_Y = {3: 4.6, 7: 8.6, 11: 12.6, 15: 16.6}   # EL+3.850/7.850/11.850/15.850 -> 模型 y

# ---------------------------------------------------------------------------
# 支撑定义：(tag, 楼层, 中心x, 中心z, 类型, 参数, 详图号, 描述后缀)
#   kind='ring' : params={'W':x外框, 'D':z外框, 'plate':是否顶板5mm, 'pads':[(dx,dz,pw,pd)] 角垫块相对中心偏移}
#   kind='pads' : params={'pads':[(dx,dz,pw,pd)]}  垫块相对中心偏移（米）
# ---------------------------------------------------------------------------
SUPPORTS = [
    # ---------------- EL+3.850 (ST-1-004-03 设备平面布置图) ----------------
    ('P1401A', 3, 2.45, -1.55, 'ring', {'W': 0.29, 'D': 0.40, 'plate': True}, 'ST-1-004-03',
     'PUMP SKID [20A RING 290X400 + 5MM PLATE'),
    ('P1401B', 3, 1.85, -1.55, 'ring', {'W': 0.29, 'D': 0.40, 'plate': True}, 'ST-1-004-03',
     'PUMP SKID [20A RING 290X400 + 5MM PLATE'),
    ('P1401C', 3, 1.25, -1.55, 'ring', {'W': 0.29, 'D': 0.40, 'plate': True}, 'ST-1-004-03',
     'PUMP SKID [20A RING 290X400 + 5MM PLATE'),
    ('P1202A', 3, 7.20, -4.90, 'ring', {'W': 0.29, 'D': 0.50, 'plate': True}, 'ST-1-004-03',
     'PUMP SKID [20A RING 290X500 + 5MM PLATE'),
    ('P1202B', 3, 6.40, -4.90, 'ring', {'W': 0.29, 'D': 0.50, 'plate': True}, 'ST-1-004-03',
     'PUMP SKID [20A RING 290X500 + 5MM PLATE'),
    ('T1401', 3, 3.02, -0.90, 'pads', {'pads': [(0.28, 0.28, 0.29, 0.29), (-0.28, 0.28, 0.29, 0.29),
                                               (0.28, -0.28, 0.29, 0.29), (-0.28, -0.28, 0.29, 0.29)]},
     'ST-1-004-14', 'PAD BASE 4X 290X290 ON BEAMS'),
    ('V1502', 3, 4.90, -1.10, 'ring', {'W': 2.10, 'D': 2.00, 'plate': False,
                                       'pads': [(0.905, 0.855, 0.29, 0.29), (-0.905, 0.855, 0.29, 0.29),
                                                (0.905, -0.855, 0.29, 0.29), (-0.905, -0.855, 0.29, 0.29)]},
     'ST-1-004-14', 'VESSEL BASE [20A RING 2100X2000 + 4 CORNER PADS'),
    ('V1301A', 3, 7.55, -1.25, 'pads', {'pads': [(0.20, 0.0, 0.29, 0.29), (-0.20, 0.0, 0.29, 0.29)]},
     'ST-1-004-14', 'PAD BASE 2X 290X290 ON BEAMS'),
    ('V1301B', 3, 10.05, -1.25, 'pads', {'pads': [(0.20, 0.0, 0.29, 0.29), (-0.20, 0.0, 0.29, 0.29)]},
     'ST-1-004-14', 'PAD BASE 2X 290X290 ON BEAMS'),
    ('V1202', 3, 7.20, -4.25, 'ring', {'W': 1.90, 'D': 1.90, 'plate': False,
                                      'pads': [(0.805, 0.805, 0.29, 0.29), (-0.805, 0.805, 0.29, 0.29),
                                               (0.805, -0.805, 0.29, 0.29), (-0.805, -0.805, 0.29, 0.29)]},
     'ST-1-004-14', 'VESSEL BASE [20A RING 1900X1900 + 4 CORNER PADS'),
    ('V1101', 3, 2.35, -4.85, 'ring', {'W': 1.80, 'D': 1.80, 'plate': False,
                                      'pads': [(0.755, 0.755, 0.29, 0.29), (-0.755, 0.755, 0.29, 0.29),
                                               (0.755, -0.755, 0.29, 0.29), (-0.755, -0.755, 0.29, 0.29)]},
     'ST-1-004-14', 'VESSEL BASE [20A RING 1800X1800 + 4 CORNER PADS'),
    ('V1204', 3, 4.75, -4.85, 'pads', {'pads': [(0.33, 0.33, 0.29, 0.29), (-0.33, 0.33, 0.29, 0.29),
                                               (0.33, -0.33, 0.29, 0.29), (-0.33, -0.33, 0.29, 0.29)]},
     'ST-1-004-14', 'PAD BASE 4X 290X290 ON BEAMS'),
    ('E1501', 3, 8.63, -5.20, 'pads', {'pads': [(0.135, 0.0, 0.29, 0.29), (-0.135, 0.0, 0.29, 0.29)]},
     'ST-1-004-14', 'PAD BASE 2X 290X290 ON BEAMS'),
    ('E1103', 3, 3.65, -5.75, 'pads', {'pads': [(0.0, 0.0, 0.317, 0.20)]},
     'ST-1-004-14', 'PAD BASE 317X200 ON BEAMS'),
    # ---------------- EL+7.850 (ST-1-004-04 设备平面布置图) ----------------
    ('E1105', 7, 1.55, -2.98, 'pads', {'pads': [(0.175, 0.335, 0.29, 0.29), (-0.175, 0.335, 0.29, 0.29),
                                               (0.175, -0.335, 0.29, 0.29), (-0.175, -0.335, 0.29, 0.29)]},
     'ST-1-004-14', 'PAD BASE 4X 290X290 ON BEAMS 960X960'),
    ('E1104', 7, 3.75, -2.98, 'pads', {'pads': [(0.175, 0.335, 0.29, 0.29), (-0.175, 0.335, 0.29, 0.29),
                                               (0.175, -0.335, 0.29, 0.29), (-0.175, -0.335, 0.29, 0.29)]},
     'ST-1-004-14', 'PAD BASE 4X 290X290 ON BEAMS 960X960'),
    ('E1201', 7, 8.95, -5.60, 'pads', {'pads': [(0.0, 0.0, 0.31, 0.15)]},
     'ST-1-004-14', 'PAD BASE 310X150 ON BEAMS'),
    # ---------------- EL+11.850 (ST-1-004-05 设备平面布置图) ----------------
    ('E1106', 11, 1.525, -3.80, 'pads', {'pads': [(0.335, 0.175, 0.29, 0.29), (-0.335, 0.175, 0.29, 0.29),
                                                (0.335, -0.175, 0.29, 0.29), (-0.335, -0.175, 0.29, 0.29)]},
     'ST-1-004-14', 'PAD BASE 4X 290X290 ON BEAMS 960X960'),
    ('P1601A', 11, 10.70, -4.30, 'ring', {'W': 0.62, 'D': 0.80, 'plate': True}, 'ST-1-004-05',
     'PUMP SKID [20A RING 620X800 + 5MM PLATE'),
    ('P1601B', 11, 9.30, -4.30, 'ring', {'W': 0.62, 'D': 0.80, 'plate': True}, 'ST-1-004-05',
     'PUMP SKID [20A RING 620X800 + 5MM PLATE'),
    ('P1601C', 11, 7.90, -4.30, 'ring', {'W': 0.62, 'D': 0.80, 'plate': True}, 'ST-1-004-05',
     'PUMP SKID [20A RING 620X800 + 5MM PLATE'),
    # ---------------- EL+15.850 (ST-1-004-06 设备平面布置图) ----------------
    ('E1102', 15, 1.30, -2.955, 'ring', {'W': 1.08, 'D': 2.00, 'plate': False}, 'ST-1-004-14',
     'VESSEL BASE [20A RING 1080X2000'),
    ('F1401', 15, 3.81, -3.63, 'pads', {'pads': [(0.30, 0.0, 0.10, 0.15), (-0.30, 0.0, 0.10, 0.15)]},
     'ST-1-004-14', 'PAD BASE 2X 100X150 ON GL40 AT 600'),
]

# T-1601A/B 基座详图（ST-1-004-07）：5 列 x 4 排垫块
T1601_COLS = {'T1601B': [6.00, 7.41], 'T1601A': [8.80, 10.19, 11.60]}
T1601_ROWS = [-1.45, -2.57, -3.58, -5.70]


def add_support(tag, floor, cx, cz, kind, P, ref, tail):
    """-> (part_id, desc, [mesh dicts])"""
    pid = 'EQ_SPT_' + tag
    y = FLOOR_Y[floor]
    meshes = []
    if kind == 'ring':
        W, D = P['W'], P['D']
        rw = RING_W
        # 4 channel members (outer frame W x D, height 200)
        xlen_z_side = D - 2 * rw
        for sx in (1, -1):
            meshes.append(mk(cx + sx * (W - rw) / 2, y + RING_H / 2, cz, rw, RING_H, xlen_z_side))
        for sx in (1, -1):
            meshes.append(mk(cx, y + RING_H / 2, cz + sx * (D - rw) / 2, W, RING_H, rw))
        if P.get('plate'):
            meshes.append(mk(cx, y + RING_H + PLATE_T / 2, cz, W, PLATE_T, D))
        for (dx, dz, pw, pd) in P.get('pads', []):
            meshes.append(mk(cx + dx, y + RING_H + PAD_H / 2, cz + dz, pw, PAD_H, pd))
    else:
        for (dx, dz, pw, pd) in P['pads']:
            meshes.append(mk(cx + dx, y + PAD_H / 2, cz + dz, pw, PAD_H, pd))
    desc = ('EQUIP SUPPORT %s %s (%s)' % (tag_text(tag), tail, ref))
    assert len(desc) <= 100, (pid, len(desc), desc)
    return pid, desc, meshes


def tag_text(tag):
    """P1401A -> P-1401A"""
    return tag[0] + '-' + tag[1:]


def mk(x, y, z, w, h, d, material='galv'):
    return {'part': None, 'type': 'Box', 'pos': [round(x, 4), round(y, 4), round(z, 4)],
            'rot': [[1, 0, 0], [0, 1, 0], [0, 0, 1]], 'params': {'w': round(w, 4), 'h': round(h, 4), 'd': round(d, 4)},
            'material': material}


ST_RULES = {
    'mode': 'auto',
    'gtype': 'BEAM',
    'by_depth': {'200': '/DIN-SPEC/IPE200', '131': '/DIN-SPEC/IPE200', '150': '/DIN-SPEC/IPE200'},
    'default': '/DIN-SPEC/IPE200',
}


def main():
    det = json.load(open(DETAIL, encoding='utf-8'))
    card = json.load(open(CARD, encoding='utf-8'))
    os.makedirs(BACKUP_DIR, exist_ok=True)
    for p in (DETAIL, CARD):
        dst = os.path.join(BACKUP_DIR, os.path.basename(p))
        if not os.path.exists(dst):
            shutil.copy2(p, dst)

    # strip previous EQ_SPT_ content (idempotent)
    det['meshes'] = [m for m in det['meshes'] if not str(m.get('part', '')).startswith('EQ_SPT_')]
    card['parts'] = [p for p in card['parts'] if not p.get('id', '').startswith('EQ_SPT_')]

    new_parts = []
    total = 0
    for (tag, floor, cx, cz, kind, P, ref, tail) in SUPPORTS:
        pid, desc, meshes = add_support(tag, floor, cx, cz, kind, P, ref, tail)
        for m in meshes:
            m['part'] = pid
            det['meshes'].append(m)
        new_parts.append({'id': pid, 'desc': desc, 'lod': 'fine', 'struct': dict(ST_RULES)})
        total += len(meshes)

    # T-1601A/B pad rows
    for tag, cols in T1601_COLS.items():
        pid = 'EQ_SPT_' + tag
        meshes = []
        for x in cols:
            for z in T1601_ROWS:
                meshes.append(mk(x, FLOOR_Y[15] + PAD_H / 2, z, 0.29, PAD_H, 0.29))
        for m in meshes:
            m['part'] = pid
            det['meshes'].append(m)
        desc = 'EQUIP SUPPORT %s PAD BASE %dX 290X290 ON GL40A BEAMS (ST-1-004-07)' % (tag_text(tag), len(meshes))
        assert len(desc) <= 100, (pid, len(desc))
        new_parts.append({'id': pid, 'desc': desc, 'lod': 'fine', 'struct': dict(ST_RULES)})
        total += len(meshes)

    card['parts'].extend(new_parts)
    card['source']['note'] = (
        'GEOMETRY FROM 2D FRAMING PLANS (PRIMARY BEAMS) + STAIR REBUILT FROM ST-1-004-17 '
        '(TL1 [22a, TL2 HN250x125x6x9, TZ1 HW200x200x8x12); MEMBERS TAGGED PER MATERIAL SCHEDULE '
        '(GL40 HN400x200x8x13, GL40a H400x300x10x16, GL30 HN300x150x6.5x9, GL25 HN250x125x6x9, '
        'GL20 HN200x100x8x12, GKZ1 BOX300x350x16x16, GKZ2 BOX300x300x14x14); EQUIPMENT SUPPORTS '
        'EQ_SPT_* ADDED BY EQUIPMENT TAG PER ST-1-004 BASIS/SKID DETAILS (CHANNEL RING + PAD BLOCKS, '
        'SIMPLIFIED); PDMS SPEC STILL DIN-SPEC APPROX PENDING CN SECTION CATALOGUE; JOISTS/BRACES '
        'SCHEMATIC; CHECK AGAINST DESIGN BEFORE FABRICATION'
    )
    card['source']['revision'] = '2026-12-24 (MEMBER CODES + EQUIPMENT SUPPORTS BY TAG)'

    json.dump(det, open(DETAIL, 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(card, open(CARD, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    open(CARD, 'a', encoding='utf-8').write('\n')

    print('EQ_SPT parts: %d, meshes: %d, total meshes: %d' % (len(new_parts), total, len(det['meshes'])))
    for p in new_parts:
        n = sum(1 for m in det['meshes'] if m['part'] == p['id'])
        print('  %-18s %2d  %s' % (p['id'], n, p['desc']))


if __name__ == '__main__':
    main()
