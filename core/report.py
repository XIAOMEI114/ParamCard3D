# -*- coding: utf-8 -*-
"""Engineering report (Markdown) for one PDMS Dblisting export.

The report is written next to the exported listing (`<name>_report.md`) and is meant to be
read by both engineers and AI agents: fixed section headings, Markdown tables, a final
fenced ```json block with the same numbers in machine-readable form (schema paramcard-report/v1).

    build_report(cards, details, lines, lod_mode, out_path, check, findings, snapshots=None) -> str
    collect_findings(cards, details) -> [Finding]     # card + detail validation (with rule codes)

`snapshots` is an optional list of out-relative screenshot paths ("snapshots/<card-tag>/<view>.png")
from the UI's 验收图 (multi-view acceptance screenshots) action.
"""
import datetime
import json
import os

from .card import validate_card_findings
from .detail_check import validate_detail_findings
from .rules import counts_by_code

SCHEMA = 'paramcard-report/v1'
MODE_LABEL = {
    'card': '按卡片配置（lod.pdms / 每部件 lod）',
    'coarse': '粗模（每部件/粗模组一个包络体）',
    'fine': '精模（逐图元导出）',
}


def _fmt(v):
    v = round(float(v), 2)
    if v == 0:
        return '0'
    s = ('%.2f' % v).rstrip('0').rstrip('.')
    return s if s not in ('-0', '') else '0'


def _mm3(p):
    return '%s, %s, %s' % (_fmt(p[0]), _fmt(p[1]), _fmt(p[2]))


def _cell(s):
    return str('' if s is None else s).replace('|', '\\|').replace('\r', ' ').replace('\n', ' ')


def _table(headers, rows, align=None):
    align = align or ['---'] * len(headers)
    out = ['| ' + ' | '.join(headers) + ' |', '|' + '|'.join(align) + '|']
    for r in rows:
        out.append('| ' + ' | '.join(_cell(c) for c in r) + ' |')
    return out


def collect_findings(cards, details):
    """Validate every card + detail again in memory -> list of Finding (errors and warnings)."""
    out = []
    for c in cards:
        name = '%s.json' % c.get('id', 'card')
        out += validate_card_findings(c, name)
        d = details.get(c.get('id'))
        if d is not None:
            de, dw = validate_detail_findings(c, d, 'detail/%s.json' % c.get('id'))
            out += de + dw
    return out


def _count_new_lines(lines):
    counts = {}
    for ln in lines:
        if ln.startswith('NEW '):
            t = ln.split()[1]
            counts[t] = counts.get(t, 0) + 1
    return counts


def _counts_table(counts):
    order = ['SITE', 'ZONE', 'DATUM', 'EQUIPMENT', 'SUBEQUIPMENT', 'NOZZLE',
             'BOX', 'CYLINDER', 'CONE', 'CTORUS',
             'STRU', 'FRMW', 'SCTN', 'PANEL', 'PLOOP', 'PAVERT']
    keys = [k for k in order if k in counts] + sorted(k for k in counts if k not in order)
    return _table(['PDMS 类型', '数量'], [[k, counts[k]] for k in keys], ['---', '---:'])


def _datum_table(card):
    pd = card['pdms']
    eq = pd['equipment']
    p = pd['pos_mm']
    rows = [('%s_ORG' % eq, _fmt(p['E']), _fmt(p['N']), _fmt(p['U']), '设备原点（BASE CENTER AT GRADE）')]
    for n in card.get('nozzles', []):
        x, y, z = n['pos_local_m']
        rows.append(('%s_%s' % (eq, n.get('datum', '')), _fmt(p['E'] + x * 1000.0),
                     _fmt(p['N'] - z * 1000.0), _fmt(p['U'] + y * 1000.0),
                     '管口 %s 连接点' % n.get('name', '')))
    for g in card.get('external_piping_groups', []):
        n = g['nozzle']
        x, y, z = n['pos_local_m']
        rows.append(('%s_%s' % (g['equipment'], n.get('datum', '')), _fmt(p['E'] + x * 1000.0),
                     _fmt(p['N'] - z * 1000.0), _fmt(p['U'] + y * 1000.0),
                     '外接管道组 %s 接点' % g['equipment']))
    return _table(['DATUM 名称', 'E (mm)', 'N (mm)', 'U (mm)', '说明'], rows, ['---', '---:', '---:', '---:', '---'])


def build_report(cards, details, lines, lod_mode='card', out_path=None, check=None,
                 findings=None, generated_at=None, snapshots=None):
    """-> Markdown report text (UTF-8 str)."""
    lod_mode = lod_mode or 'card'
    now = generated_at or datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    if findings is None:
        findings = collect_findings(cards, details)
    snaps = [str(x).replace('\\', '/').strip() for x in (snapshots or []) if str(x).strip()]
    counts = dict(check['counts']) if check and check.get('counts') else _count_new_lines(lines)
    elements = sum(counts.values())
    n_lines = len(lines)
    size = len('\r\n'.join(lines).encode('ascii'))   # exact size of write_listing() output
    filename = os.path.basename(out_path) if out_path else 'PDMS_Models.txt'
    import_cmd = ('$M/' + os.path.abspath(out_path).replace('/', '\\')) if out_path else '(未指定输出路径)'
    errors = [f for f in findings if f['severity'] == 'ERROR']
    warns = [f for f in findings if f['severity'] == 'WARN']
    readback_ok = bool(check['ok']) if check is not None else None

    L = []
    A = L.append
    A('# PDMS 导出工程报告')
    A('')
    A('- 生成时间：%s' % now)
    A('- 报告格式：`%s`（Markdown；末尾第 6 节附机器可读 JSON 摘要）' % SCHEMA)
    A('- 导出文件：`%s`' % filename)
    A('- 导出模式：%s（`%s`）' % (MODE_LABEL.get(lod_mode, lod_mode), lod_mode))
    A('- 规模：%d 行 / %d 字节 / %d 个元素' % (n_lines, size, elements))
    A('- PDMS 导入命令：`%s`' % import_cmd)
    if snaps:
        A('- 验收截图：%d 张（见 1.1；`out/%s`）' % (len(snaps), os.path.dirname(snaps[0])))
    A('')

    # ---- 1. read-back ----
    A('## 1. 导出文件回读自检')
    A('')
    if check is None:
        A('- 未执行回读自检。')
    else:
        A('- 结果：**%s** — %s' % ('通过' if readback_ok else '未通过', check.get('summary', '')))
        if check.get('issues'):
            A('')
            A('| 规则码 | 级别 | 问题 |')
            A('|---|---|---|')
            for it in check['issues']:
                A('| `%s` | %s | %s |' % (it['code'], it['severity'], _cell(it['message'])))
    A('')
    A('### 1.1 多视图验收截图')
    A('')
    if snaps:
        A('- 共 %d 张：%s' % (len(snaps), '、'.join('`out/%s`' % s for s in snaps)))
        A('- 位置：`out/%s/`（斜视 iso / 正视 front / 侧视 side / 俯视 top，已隐藏管口名称标注）'
          % os.path.dirname(snaps[0]))
        A('- 说明：截图由界面“验收图”按钮在导出前生成；若截图后还改过参数卡，请重新生成后再导出。')
    else:
        A('- 本次未附带截图（可在界面点“验收图”生成四视图，复核朝向 / 比例 / 部件是否悬空后再导出）。')
    A('')

    # ---- 2. counts ----
    A('## 2. 图元统计（按 PDMS 元素类型）')
    A('')
    L += _counts_table(counts)
    A('')

    # ---- 3. equipment overview ----
    A('## 3. 设备清单')
    A('')
    rows = []
    for c in cards:
        pd = c['pdms']
        eq = pd['equipment']
        kind = pd.get('kind', 'EQUIPMENT')
        n_parts = sum(1 for p in c['parts'] if p.get('lod') != 'skip')
        rows.append(('/%s' % eq, eq, '%s.json' % c['id'], c['equipment'].get('name', ''),
                     c['equipment'].get('model', ''), 'STRU' if kind == 'STRUCTURE' else 'EQUIPMENT',
                     n_parts, len(c.get('nozzles', [])), len(c.get('external_piping_groups', []))))
        for g in c.get('external_piping_groups', []):
            rows.append(('/%s' % g['equipment'], g['equipment'], '%s.json' % c['id'],
                         '外接管道组：%s' % g.get('desc', '')[:40], '—', 'EQUIPMENT', 1, 1, 0))
    L += _table(['导出元素', '位号', '卡片', '名称', '型号', 'PDMS 类型', '参与导出部件', '管口', '外接管道组'],
                rows, ['---', '---', '---', '---', '---', '---', '---:', '---:', '---:'])
    A('')

    # ---- 4. per-card detail ----
    A('## 4. 设备明细')
    A('')
    for ci, c in enumerate(cards, 1):
        pd = c['pdms']
        eq = pd['equipment']
        eqp = c['equipment']
        kind = pd.get('kind', 'EQUIPMENT')
        A('### 4.%d `/%s` — %s %s' % (ci, eq, eqp.get('name', ''), eqp.get('model', '')))
        A('')
        A('- 卡片：`%s.json`；设备类型：%s；规格：%s；数量：%s；单位：%s'
          % (c['id'], eqp.get('type', '—'), eqp.get('model', '—'), eqp.get('qty', '—'), eqp.get('unit', '—')))
        A('- PDMS：SITE `%s` / ZONE `%s` / kind `%s` / 原点 E %s, N %s, U %s (mm) / 卡片 LOD `%s`'
          % (pd.get('site'), pd.get('zone'), kind, _fmt(pd['pos_mm']['E']), _fmt(pd['pos_mm']['N']),
             _fmt(pd['pos_mm']['U']), c['lod'].get('pdms', 'coarse')))
        A('- 说明：%s' % _cell(eqp.get('desc', '')))
        cgs = c['lod'].get('coarse_groups') or {}
        if cgs:
            A('- 粗模组：%s' % '、'.join('`%s`(%s)' % (k, (v or {}).get('shape', 'box')) for k, v in cgs.items()))
        A('')
        A('**部件（%d）**' % len(c['parts']))
        A('')
        prow = []
        for p in c['parts']:
            eff_kind = p.get('kind') or kind
            cg = p.get('coarse_group', 'BODY' if p.get('lod') == 'coarse' else '')
            prow.append((p.get('id'), p.get('desc'), p.get('lod'), eff_kind, cg or '—'))
        L += _table(['部件 ID', '说明', 'lod', 'kind', '粗模组'], prow, ['---', '---', '---', '---', '---'])
        A('')
        noz = c.get('nozzles', [])
        A('**管口（%d）**' % len(noz))
        A('')
        if noz:
            nrow = []
            for n in noz:
                x, y, z = n['pos_local_m']
                p = pd['pos_mm']
                fl = n.get('flange')
                nrow.append((n.get('name'), n.get('datum'), n.get('dir'),
                             '%s, %s, %s' % (_fmt(x), _fmt(y), _fmt(z)),
                             '%s, %s, %s' % (_fmt(p['E'] + x * 1000.0), _fmt(p['N'] - z * 1000.0), _fmt(p['U'] + y * 1000.0)),
                             _fmt(n.get('heig', 0)), _fmt(n.get('radi', 0)),
                             ('%s / %s' % (_fmt(fl[0]), _fmt(fl[1]))) if fl else '—',
                             n.get('desc', '')))
            L += _table(['管口', 'datum', '方向', '局部 x,y,z (m)', '世界 E,N,U (mm)', 'HEIG (mm)', 'RADI (mm)',
                         '法兰 OD/厚 (mm)', '说明'], nrow,
                        ['---', '---', '---', '---', '---', '---:', '---:', '---:', '---'])
        else:
            A('（本卡片无管口）')
        A('')
        groups = c.get('external_piping_groups', [])
        if groups:
            A('**外接管道组（%d）**' % len(groups))
            A('')
            grow = []
            for g in groups:
                n = g['nozzle']
                x, y, z = n['pos_local_m']
                grow.append((g.get('equipment'), g.get('tag'), _fmt(g.get('piping_x_m')),
                             n.get('name'), n.get('datum'),
                             '%s, %s, %s' % (_fmt(x), _fmt(y), _fmt(z)), g.get('desc', '')))
            L += _table(['设备', 'tag', 'piping_x_m (m)', '管口', 'datum', '局部 x,y,z (m)', '说明'], grow,
                        ['---', '---', '---:', '---', '---', '---', '---'])
            A('')
        A('**基准点 / DATUM（%d）**' % (1 + len(noz) + len(groups)))
        A('')
        L += _datum_table(c)
        A('')

    # ---- 5. validation summary ----
    A('## 5. 校验摘要（卡片 + 几何）')
    A('')
    A('- ERROR %d 条，WARN %d 条' % (len(errors), len(warns)))
    by = counts_by_code(findings) if findings else {}
    if findings:
        sample = {}
        for f in findings:
            sample.setdefault((f['code'], f['severity']), f['message'])
        A('')
        A('| 规则码 | 级别 | 次数 | 示例 |')
        A('|---|---|---:|---|')
        for code in sorted(by):
            for sev in ('ERROR', 'WARN'):
                n = by[code].get(sev, 0)
                if n:
                    A('| `%s` | %s | %d | %s |' % (code, sev, n, _cell(sample.get((code, sev), ''))[:140]))
    A('')

    # ---- 6. machine-readable summary ----
    summary = {
        'schema': SCHEMA,
        'generated_at': now,
        'export': {
            'file': filename, 'mode': lod_mode, 'lines': n_lines, 'bytes': size,
            'elements': elements, 'import_cmd': import_cmd,
        },
        'counts': counts,
        'readback': {
            'ok': readback_ok,
            'issues': [{'code': i['code'], 'severity': i['severity'], 'message': i['message']}
                       for i in (check or {}).get('issues', [])],
        },
        'validation': {
            'errors': len(errors), 'warnings': len(warns),
            'by_code': [{'code': code, 'severity': sev, 'count': by[code][sev]}
                        for code in sorted(by) for sev in ('ERROR', 'WARN') if by[code].get(sev, 0)],
        },
        'snapshots': {
            'dir': os.path.dirname(snaps[0]) if snaps else None,
            'files': snaps,
        },
        'cards': [{
            'id': c['id'], 'file': '%s.json' % c['id'], 'equipment': c['pdms']['equipment'],
            'kind': c['pdms'].get('kind', 'EQUIPMENT'), 'site': c['pdms'].get('site'),
            'zone': c['pdms'].get('zone'), 'name': c['equipment'].get('name'),
            'model': c['equipment'].get('model'),
            'parts': len(c['parts']), 'nozzles': [n.get('name') for n in c.get('nozzles', [])],
            'piping_groups': [g.get('equipment') for g in c.get('external_piping_groups', [])],
            'lod_pdms': c['lod'].get('pdms', 'coarse'),
        } for c in cards],
    }
    A('## 6. 机器可读摘要（JSON）')
    A('')
    A('```json')
    A(json.dumps(summary, ensure_ascii=False, indent=2))
    A('```')
    A('')
    return '\n'.join(L)


def write_report(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def report_path_for(out_path):
    """PDMS_Models_fine.txt -> PDMS_Models_fine_report.md (same folder)."""
    return os.path.splitext(out_path)[0] + '_report.md'
