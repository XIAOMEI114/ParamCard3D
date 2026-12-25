# -*- coding: utf-8 -*-
"""按 材料表/构件表（装置土建基础详图.dwg）把 WBFRAME 的每根梁柱标注真实构件编号与截面。

数据来源：
  材料表(仅供参考) EL+3.850 / EL+7.850 / EL+11.850 / EL+15.850 / 楼梯
  构件表：钢梁截面 GKZ1/GKZ2/TZ1/L1/GL20/GL25/GL30/GL35 + 材料表 GL40/GL40a

几何库里梁的截面外廓（深度 h、翼缘宽 = 平面内的短边）本就按实际截面建模，
因此按 (h, 翼缘宽) 一对一回填构件编号（code）与截面（sec）：
  GL40  HN400x200x8x13   GL40a H400x300x10x16   GL35 HN350x175x7x11
  GL30  HN300x150x6.5x9  GL25  HN250x125x6x9    GL20 HN200x100x8x12
列：GKZ1 箱型300x350x16x16 (6 根)、GKZ2 箱型300x300x14x14 (2 根)
楼梯：TL1 [22a、TL2 HN250x125x6x9、TZ1 HW200x200x8x12
hsec = {tf, tw}（米）：预览按 H 型钢断面绘制（上下翼缘 + 腹板），导出不受影响。
同时给卡片补 by_code（构件编号 → PDMS 规格）映射，导出优先按编号取规格。
"""
import json
import os
import collections

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# shared work folder <app>\data (merged dev + installed layout); fall back to project root
WORK = os.path.join(HERE, 'data') if os.path.isdir(os.path.join(HERE, 'data', 'cards')) else HERE
DETAIL = os.path.join(WORK, 'detail', 'WBFRAME.json')
CARD = os.path.join(WORK, 'cards', 'WBFRAME.json')

# (h_mm, flange_width_mm) -> code, section, flange_thickness_mm, web_thickness_mm
SECTIONS = {
    (400, 200): ('GL40', 'HN400x200x8x13', 13, 8),
    (400, 300): ('GL40a', 'H400x300x10x16', 16, 10),
    (350, 175): ('GL35', 'HN350x175x7x11', 11, 7),
    (300, 150): ('GL30', 'HN300x150x6.5x9', 9, 6.5),
    (250, 125): ('GL25', 'HN250x125x6x9', 9, 6),
    (200, 100): ('GL20', 'HN200x100x8x12', 12, 8),
}
# PDMS 规格：仅用项目里已实测导入过的 DIN-SPEC 名称（不含国标 HN/HW 库时近似）
PDMS = {
    'GL40': '/DIN-SPEC/IPE400',
    'GL40a': '/DIN-SPEC/IPE400',
    'GL35': '/DIN-SPEC/IPE300',
    'GL30': '/DIN-SPEC/IPE300',
    'GL25': '/DIN-SPEC/IPE240',
    'GL20': '/DIN-SPEC/IPE200',
}
COLUMNS = {
    (300, 350): ('GKZ1', 'BOX300x350x16x16', '/DIN-SPEC/RHS350x350x10'),
    (300, 300): ('GKZ2', 'BOX300x300x14x14', '/DIN-SPEC/RHS300x300x10'),
}
STAIR = {
    'FR_STAIR_TL1': ('TL1', '[22a', None, None),
    'FR_STAIR_TL2': ('TL2', 'HN250x125x6x9', 9, 6),
    'FR_STAIR_TZ1': ('TZ1', 'HW200x200x8x12', None, None),
}
STAIR_PDMS = {'TL1': '/DIN-SPEC/IPE240', 'TL2': '/DIN-SPEC/IPE240', 'TZ1': '/DIN-SPEC/RHS300x300x10'}

DESC = {
    'FR_COLUMNS': 'BOX COLUMNS GKZ1 300X350X16X16 (6) AND GKZ2 300X300X14X14 (2), 16M HIGH',
    'FR_BEAMS_L1': 'EL+4.000 BEAMS GL40 HN400x200x8x13 / GL30 HN300x150 / GL25 HN250x125 / GL20 HN200x100',
    'FR_BEAMS_L2': 'EL+8.000 BEAMS GL40 HN400x200x8x13 / GL30 HN300x150 / GL25 HN250x125 / GL20 HN200x100',
    'FR_BEAMS_L3': 'EL+12.000 BEAMS GL40 HN400x200x8x13 / GL30 HN300x150 / GL25 HN250x125 / GL20 HN200x100',
    'FR_BEAMS_L4': 'EL+16.000 BEAMS GL40 HN400x200x8x13 / GL40a H400x300 / GL30 HN300x150 / GL25 HN250x125',
}


def main():
    det = json.load(open(DETAIL, encoding='utf-8'))
    card = json.load(open(CARD, encoding='utf-8'))
    ms = det['meshes']
    report = {}
    for part in ('FR_COLUMNS', 'FR_BEAMS_L1', 'FR_BEAMS_L2', 'FR_BEAMS_L3', 'FR_BEAMS_L4',
                 'FR_STAIR_TL1', 'FR_STAIR_TL2', 'FR_STAIR_TZ1'):
        sub = [m for m in ms if m['part'] == part]
        cnt = collections.Counter()
        for m in sub:
            p = m['params']
            for k in ('code', 'sec', 'hsec'):
                m.pop(k, None)
            if part == 'FR_COLUMNS':
                key = (round(p['w'] * 1000), round(p['d'] * 1000))
                rec = COLUMNS.get(key)
                if rec:
                    code, sec, _ = rec
                    m['code'] = code
                    m['sec'] = sec
                    cnt[code] += 1
                else:
                    cnt['?' + str(key)] += 1
                continue
            if part in STAIR:
                code, sec, tf, tw = STAIR[part]
                m['code'] = code
                m['sec'] = sec
                if tf:
                    m['hsec'] = {'tf': tf / 1000.0, 'tw': tw / 1000.0}
                cnt[code] += 1
                continue
            # beam: h = depth, min(w,d) = flange width
            key = (round(p['h'] * 1000), round(min(p['w'], p['d']) * 1000))
            rec = SECTIONS.get(key)
            if rec:
                code, sec, tf, tw = rec
                m['code'] = code
                m['sec'] = sec
                m['hsec'] = {'tf': tf / 1000.0, 'tw': tw / 1000.0}
                cnt[code] += 1
            else:
                cnt['UNCLASSIFIED %s' % (key,)] += 1
        report[part] = dict(cnt)
        if part in DESC:
            for pp in card['parts']:
                if pp['id'] == part:
                    pp['desc'] = DESC[part]

    # card: by_code rules (only for codes that actually occur), keep existing rules as fallback
    part_by_id = {p['id']: p for p in card['parts']}
    for part in ('FR_COLUMNS', 'FR_BEAMS_L1', 'FR_BEAMS_L2', 'FR_BEAMS_L3', 'FR_BEAMS_L4'):
        counts = report[part]
        if part == 'FR_COLUMNS':
            mapping = {rec[0]: rec[2] for rec in COLUMNS.values() if rec[0] in counts}
        else:
            mapping = {code: PDMS[code] for code in PDMS if code in counts}
        part_by_id[part]['struct']['by_code'] = mapping
    for part, (code, sec, tf, tw) in STAIR.items():
        part_by_id[part]['struct']['by_code'] = {code: STAIR_PDMS[code]}

    card['source']['note'] = (
        'GEOMETRY FROM 2D FRAMING PLANS (PRIMARY BEAMS) + STAIR REBUILT FROM ST-1-004-17 '
        '(TL1 [22a, TL2 HN250x125x6x9, TZ1 HW200x200x8x12); MEMBERS TAGGED PER MATERIAL SCHEDULE '
        '(GL40 HN400x200x8x13, GL40a H400x300x10x16, GL30 HN300x150x6.5x9, GL25 HN250x125x6x9, '
        'GL20 HN200x100x8x12, GKZ1 BOX300x350x16x16, GKZ2 BOX300x300x14x14); PDMS SPEC STILL '
        'DIN-SPEC APPROX PENDING CN SECTION CATALOGUE; JOISTS/BRACES/RAILING/FOOTING SCHEMATIC; '
        'CHECK AGAINST DESIGN BEFORE FABRICATION'
    )
    for k, v in DESC.items():
        assert len(v) <= 100, (k, len(v))
    card['source']['revision'] = '2026-12-24 (MEMBER CODES + SECTIONS PER MATERIAL SCHEDULE)'

    json.dump(det, open(DETAIL, 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(card, open(CARD, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    open(CARD, 'a', encoding='utf-8').write('\n')

    for k, v in report.items():
        print(k, v)


if __name__ == '__main__':
    main()
