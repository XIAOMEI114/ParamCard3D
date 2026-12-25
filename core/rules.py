# -*- coding: utf-8 -*-
"""Stable rule codes for card / detail validation and listing read-back.

A Finding is a plain dict so it survives JSON round-trips unchanged:
    {'code': 'D-110', 'severity': 'ERROR'|'WARN', 'message': '<file>: ...', 'hint': '...'}

Text output:  format_finding(f) -> "[ERROR][D-110] detail/X.json: ..."
JSON output:  validate_card.py --json  (see run_validate.py / validate_card.main)

Code ranges
    C-1xx  card: top-level / equipment / pdms basics & units
    C-2xx  card: parts (incl. struct rules, kind overrides, coarse_group)
    C-3xx  card: nozzles
    C-4xx  card: external_piping_groups
    C-5xx  card: lod / coarse_groups
    D-1xx  detail: container, ids, mesh type
    D-2xx  detail: pos / rot transforms
    D-3xx  detail: primitive params
    D-4xx  detail: material / extra mesh fields (non-palette etc. are WARN)
    D-5xx  detail: coverage & consistency (WARN, preview-only parts, nozzles outside bbox)
    L-1xx  export listing read-back (core/listing_check.py)
"""
from __future__ import annotations

# code -> (severity, short title)
RULES = {
    # ---- C-1xx card basics ----
    'C-101': ('ERROR', 'card 不是 JSON 对象'),
    'C-102': ('ERROR', '缺少顶层必填字段'),
    'C-103': ('ERROR', 'schema 必须是 equipment-card/v1'),
    'C-104': ('ERROR', 'id 只能包含字母数字 . _ -'),
    'C-105': ('ERROR', '缺少 detail/<id>.json（预览与导出都需要）'),
    'C-106': ('ERROR', '卡片文件无法解析为 JSON'),
    'C-107': ('ERROR', 'detail/<id>.json 无法解析为 JSON'),
    'C-110': ('ERROR', 'equipment 缺少必填字段'),
    'C-111': ('ERROR', 'equipment 字段必须是非空字符串'),
    'C-112': ('ERROR', 'equipment.qty 必须是 >= 1 的整数'),
    'C-113': ('ERROR', 'equipment.unit 必须是 "mm"'),
    'C-114': ('ERROR', 'equipment.desc/func 必须是 ASCII 且不含单引号'),
    'C-120': ('ERROR', 'pdms.site/zone/tag 必须是 [A-Z0-9_]+'),
    'C-121': ('ERROR', 'pdms.equipment 必须是 [A-Z0-9_]+'),
    'C-122': ('ERROR', 'pdms.pos_mm.E/N/U 必须是数字（mm）'),
    'C-123': ('ERROR', 'pdms.func 必须是 ASCII 且不含单引号'),
    'C-124': ('ERROR', 'pdms.kind 必须是 EQUIPMENT 或 STRUCTURE'),
    'C-125': ('ERROR', 'pdms.zone_func 必须是 ASCII 且不含单引号'),
    'C-126': ('ERROR', 'pdms.attrs/extra_attrs 必须是 ASCII 字符串列表'),
    'C-127': ('ERROR', 'pdms.attrs 含不允许的 PDMS 属性关键字'),
    # ---- C-2xx parts ----
    'C-201': ('ERROR', 'parts 必须是非空数组'),
    'C-202': ('ERROR', 'parts[].id 必须是 [A-Z0-9_]+'),
    'C-203': ('ERROR', 'part id 重复'),
    'C-204': ('ERROR', 'parts[].desc 必须是 ASCII 且不含单引号'),
    'C-205': ('ERROR', 'parts[].lod 必须是 coarse/fine/skip'),
    'C-206': ('ERROR', 'parts[].struct 必须是对象'),
    'C-207': ('ERROR', 'struct.mode 必须是 sctn/panel/auto/skip'),
    'C-208': ('ERROR', 'struct.gtype 必须是 BEAM 或 COLUMN'),
    'C-209': ('ERROR', 'struct.by_depth/by_cross/by_code 必须是对象'),
    'C-210': ('ERROR', 'struct 映射值必须是以 / 开头的型钢库全名'),
    'C-211': ('ERROR', 'struct.default 必须是以 / 开头的型钢库全名'),
    'C-212': ('ERROR', 'struct 含未知字段'),
    'C-213': ('ERROR', 'parts[].kind 必须是 EQUIPMENT 或 STRUCTURE'),
    'C-214': ('ERROR', 'STRUCTURE 部件缺少可用的 struct 规则'),
    'C-215': ('ERROR', 'STRUCTURE 覆盖产生的名字冲突'),
    'C-216': ('ERROR', 'kind 覆盖产生的名字冲突'),
    'C-217': ('ERROR', 'parts[].coarse_group 必须是 [A-Z0-9_]+'),
    'C-218': ('ERROR', 'parts[].coarse_group 未在 lod.coarse_groups 中定义'),
    # ---- C-3xx nozzles ----
    'C-301': ('ERROR', 'nozzle.name 必须是 [A-Z0-9_]+'),
    'C-302': ('ERROR', 'nozzle.name 与其他元素重名'),
    'C-303': ('ERROR', 'nozzle.datum 必须是 [A-Z0-9_]+'),
    'C-304': ('ERROR', 'nozzle datum 点名字冲突'),
    'C-305': ('ERROR', 'nozzle.dir 必须是 +U/-U/+N/-N/+E/-E'),
    'C-306': ('ERROR', 'nozzle.pos_local_m 必须是 [x,y,z] 数字（m，设备局部坐标）'),
    'C-307': ('ERROR', 'nozzle.heig 必须是 > 0 的数字（mm）'),
    'C-308': ('ERROR', 'nozzle.radi 必须是 > 0 的数字（mm）'),
    'C-309': ('ERROR', 'nozzle.flange 必须是 null 或 [OD_mm, thickness_mm]'),
    'C-310': ('ERROR', 'nozzle.desc 必须是 ASCII 且不含单引号'),
    'C-311': ('ERROR', 'nozzle.func 必须是 ASCII'),
    'C-312': ('ERROR', 'nozzle.use/size/basis/note 必须是字符串'),
    'C-313': ('ERROR', 'nozzle.temp/pres 必须是数字或 null'),
    'C-314': ('ERROR', 'nozzle.name 重复'),
    # ---- C-4xx external piping groups ----
    'C-401': ('ERROR', 'piping group equipment 必须是 [A-Z0-9_]+'),
    'C-402': ('ERROR', 'piping group equipment 不能与主设备同名'),
    'C-403': ('ERROR', 'piping group equipment 重复'),
    'C-404': ('ERROR', 'piping group 名字与其他元素冲突'),
    'C-405': ('ERROR', 'piping group.func 必须是 ASCII'),
    'C-406': ('ERROR', 'piping group.desc 必须是 ASCII'),
    'C-407': ('ERROR', 'piping group.tag 必须是 [A-Z0-9_]+'),
    'C-408': ('ERROR', 'piping group.piping_x_m 必须是数字（m）'),
    'C-409': ('ERROR', 'piping group 缺少 nozzle'),
    'C-410': ('ERROR', 'piping group.nozzle.datum 必须是 TIEIN'),
    # ---- C-5xx lod / coarse_groups ----
    'C-501': ('ERROR', 'lod.preview 必须是 detail'),
    'C-502': ('ERROR', 'lod.pdms 必须是 coarse 或 detail'),
    'C-503': ('ERROR', 'lod.coarse_groups 必须是对象'),
    'C-510': ('ERROR', 'coarse_groups 组名必须是 [A-Z0-9_]+'),
    'C-511': ('ERROR', 'coarse_groups.shape 必须是 box 或 cylinder'),
    'C-512': ('ERROR', 'coarse_groups.desc 必须是 ASCII'),
    'C-513': ('ERROR', 'coarse_groups.diameter_mm/heig_mm 必须 > 0'),
    'C-514': ('ERROR', 'coarse_groups.axis 必须是 E/N/U'),
    'C-515': ('ERROR', 'axis 只能用于 cylinder'),
    'C-516': ('ERROR', 'coarse_groups.pos_mm 必须是 [E,N,U] 数字'),
    'C-517': ('ERROR', 'coarse_groups.size_mm 必须是 [XLEN,YLEN,ZLEN] 正数'),
    'C-518': ('ERROR', 'size_mm 只能用于 box'),
    'C-519': ('ERROR', 'box 不允许 axis'),
    'C-520': ('ERROR', 'coarse_groups 含未知字段'),
    # ---- D-1xx detail container / mesh type ----
    'D-101': ('ERROR', 'detail 不是 JSON 对象'),
    'D-102': ('ERROR', 'detail.id 与 card.id 不一致'),
    'D-103': ('ERROR', 'detail.meshes 必须是非空数组'),
    'D-104': ('ERROR', 'meshes[i] 不是对象'),
    'D-105': ('ERROR', 'meshes[i].part 缺失'),
    'D-106': ('ERROR', '不支持 type "Cone"：用 Cylinder 设 rt != rb'),
    'D-107': ('ERROR', 'meshes[i].type 必须是 Box/Cylinder/Torus/Sphere'),
    # ---- D-2xx transforms ----
    'D-110': ('ERROR', 'mesh.pos 必须是 [x,y,z] 数字（m，设备局部）'),
    'D-111': ('ERROR', 'mesh.pos 数值 > 1000，疑似把 mm 当 m 写'),
    'D-112': ('WARN', 'mesh.pos 数值 > 200 m，确认没把 mm 当 m'),
    'D-113': ('ERROR', 'mesh.rot 必须是 3x3 数字矩阵'),
    'D-114': ('ERROR', 'mesh.rot 不是正交矩阵'),
    'D-115': ('ERROR', 'mesh.rot 是镜像（det < 0），必须是纯旋转 det=+1'),
    # ---- D-3xx primitive params ----
    'D-120': ('ERROR', 'mesh.params 必须是对象'),
    'D-121': ('ERROR', 'mesh.params 缺少必填参数'),
    'D-122': ('ERROR', 'Cylinder rt/rb 必须是 >= 0 的数字'),
    'D-123': ('ERROR', 'Cylinder rt 和 rb 不能同时为 0'),
    'D-124': ('ERROR', 'Cylinder h 必须 > 0'),
    'D-125': ('ERROR', 'Cylinder seg 必须 >= 3'),
    'D-126': ('ERROR', 'Torus R/tube 必须 > 0'),
    'D-127': ('WARN', 'Torus tube >= R（自相交）'),
    'D-128': ('ERROR', 'Torus arc/rs/ts 必须 > 0'),
    'D-130': ('ERROR', 'Box/Sphere 尺寸必须 > 0'),
    'D-131': ('WARN', 'Box 上写了 cylinder/sphere 的参数名'),
    'D-132': ('WARN', 'Sphere 上写了 box 的参数名'),
    'D-133': ('WARN', 'params 含用不到的键'),
    # ---- D-4xx material / extra fields ----
    'D-140': ('WARN', 'material 缺失（预览灰色）'),
    'D-141': ('WARN', 'material 不在已知调色板（预览灰色）'),
    'D-150': ('ERROR', 'mesh.code 必须是字符串'),
    'D-151': ('ERROR', 'mesh.sec 必须是字符串'),
    'D-152': ('ERROR', 'mesh.hsec 必须是 {"tf":>0,"tw":>0}'),
    # ---- D-5xx coverage / consistency ----
    'D-160': ('WARN', 'detail 里的 part 不在 card.parts：仅预览、不导出'),
    'D-170': ('WARN', 'coarse 部件没有网格（粗模组可能为空）'),
    'D-171': ('WARN', '部件没有网格（导出的部件无几何）'),
    'D-180': ('WARN', '管口位置超出设备 bbox ±1.5 m'),
    # ---- L-1xx listing read-back ----
    'L-101': ('ERROR', '无法识别的行关键字'),
    'L-102': ('ERROR', '块结构错误（END 多余 / 未闭合 / 根块不完整）'),
    'L-103': ('ERROR', '元素层级不合法'),
    'L-104': ('ERROR', '元素重名'),
    'L-105': ('ERROR', 'NEW 缺少元素名'),
    'L-106': ('ERROR', '尺寸/半径/角度属性不是正数'),
    'L-107': ('ERROR', 'DESC 为空/超长/含非法字符'),
    'L-108': ('ERROR', '元素计数与预期不符'),
    'L-109': ('ERROR', 'EQUIPMENT/STRU 原点坐标与卡片 pdms.pos_mm 不一致'),
    'L-110': ('ERROR', 'NOZZLE 局部坐标与卡片 pos_local_m 不一致'),
    'L-111': ('ERROR', '数值属性无法解析为数字'),
}

HINTS = {
    'C-102': 'required keys: schema, id, equipment, pdms, lod, parts, nozzles',
    'C-105': 'create detail/<id>.json next to cards/ (or ask your AI to generate it per AI_CARD_AUTHORING.md)',
    'C-106': 'the file is not valid JSON (check trailing commas / BOM / smart quotes)',
    'C-107': 'the detail file is not valid JSON',
    'C-113': 'all card dimensions are mm; detail meshes are m (see AI doc units table)',
    'C-127': 'allowed: NUMBER, USRWEIGHT, DESP, TPAR, TARE',
    'C-205': 'coarse = exported as one bbox primitive; fine = mesh-by-mesh; skip = preview only',
    'C-210': 'example: "/DIN-SPEC/IPE300"',
    'C-218': 'add the group under lod.coarse_groups or fix coarse_group spelling',
    'C-305': 'one of: +U, -U, +N, -N, +E, -E',
    'C-306': 'metres, equipment-local: x=E, y=U(up), z=-N; do not use mm here',
    'D-106': 'Cylinder with rt != rb becomes a PDMS CONE; type "Cone" is rejected',
    'D-110': 'metres, equipment-local [x, y, z]; 1 m = 1000 mm',
    'D-111': 'divide by 1000: card is mm, detail meshes are m',
    'D-114': 'use identity or one of the documented axis-aligned rotations (det=+1)',
    'D-115': 'use identity or axis rotations with determinant +1',
    'D-121': 'Cylinder: rt, rb, h; Torus: R, tube; Box: w, h, d; Sphere: r',
    'D-122': 'radii are metres; a pipe of OD 200 mm has rt = rb = 0.1',
    'D-124': 'height is metres (> 0)',
    'D-141': 'use only material names listed in AI_CARD_AUTHORING.md; unknown names render grey',
    'D-160': 'add the part to card.parts or remove its meshes from detail',
    'D-180': 'check pos_local_m (metres) and equipment origin; +-1.5 m tolerance',
    'L-103': 'allowed parents: SITE->ZONE/EQUIPMENT/STRU/DATUM, ZONE->EQUIPMENT/STRU/DATUM, '
             'EQUIPMENT->SUBEQUIPMENT/NOZZLE, SUBEQUIPMENT->BOX/CYLINDER/CONE/CTORUS, '
             'STRU->FRMW, FRMW->SCTN/PANEL, PANEL->PLOOP, PLOOP->PAVERT',
    'L-104': 'element names must be unique across the whole listing (PDMS rejects duplicates)',
    'L-107': 'DESC must be printable ASCII, without single quotes, at most 100 chars',
}


def finding(code, message):
    """Build one Finding; raises KeyError on an unregistered code (catches typos in validators)."""
    sev, _title = RULES[code]
    return {'code': code, 'severity': sev, 'message': message, 'hint': HINTS.get(code, '')}


def format_finding(f):
    return '[%s][%s] %s' % (f['severity'], f['code'], f['message'])


def format_findings(findings):
    return [format_finding(f) for f in findings]


def counts_by_code(findings):
    """-> {'D-110': {'ERROR': 2, 'WARN': 0}, ...} (only codes that occur)."""
    out = {}
    for f in findings or []:
        c = out.setdefault(f['code'], {'ERROR': 0, 'WARN': 0})
        c[f['severity']] = c.get(f['severity'], 0) + 1
    return out


_GROUPS = [
    ('C-1', '卡片 · 基础 / 命名 / 单位'),
    ('C-2', '卡片 · 部件（parts / struct / kind 覆盖）'),
    ('C-3', '卡片 · 管口（nozzles）'),
    ('C-4', '卡片 · 外接管道组（external_piping_groups）'),
    ('C-5', '卡片 · 显示层级与粗模组（lod / coarse_groups）'),
    ('D-1', '几何 · 容器 / 变换 / 图元参数 / 材质 / 覆盖'),
    ('D-2', '几何 · 位置与旋转'),
    ('D-3', '几何 · 图元参数'),
    ('D-4', '几何 · 材质与附加字段'),
    ('D-5', '几何 · 覆盖与一致性（WARN）'),
    ('L-1', '导出回读 · listing 自检'),
]


def rules_markdown():
    """Markdown tables of every rule code (used to build the AI authoring doc)."""
    lines = []
    for prefix, title in _GROUPS:
        codes = [c for c in sorted(RULES) if c.startswith(prefix)]
        if not codes:
            continue
        lines.append('### %s ｜ %s' % (prefix + 'xx', title))
        lines.append('')
        lines.append('| 规则码 | 级别 | 含义 | 怎么改 |')
        lines.append('|---|---|---|---|')
        for code in codes:
            sev, t = RULES[code]
            hint = HINTS.get(code, '')
            lines.append('| `%s` | %s | %s | %s |' % (code, sev, t, hint or '—'))
        lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


if __name__ == '__main__':
    import sys
    if '--markdown' in sys.argv[1:]:
        sys.stdout.write(rules_markdown())
    else:
        for c in sorted(RULES):
            sev, t = RULES[c]
            print('%s\t%s\t%s' % (c, sev, t))
