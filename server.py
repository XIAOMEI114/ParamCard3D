# -*- coding: utf-8 -*-
"""Local web app: equipment parameter card -> 3D preview -> confirm -> PDMS Dblisting .txt

Run:  python server.py [port] [--open]       (default http://127.0.0.1:8765/)
      python desktop.py                      (desktop build: embedded WebView2 window)
Only the Python standard library is required.  Nothing here touches PDMS:
export writes <data>/out/<name>.txt, which you then `$M/...` inside PDMS.

Packaged desktop build sets:
  PARAMCARD_DATA  writable data dir holding cards/ detail/ out/   (default: ./data when present, else this folder)
  PARAMCARD_WEB   read-only frontend dir holding index.html ...   (default: ./web)
  PARAMCARD_TOKEN shared secret required in X-API-Token for /api/* (auto-generated if unset)

Layout: the app folder holds one shared work folder `data/` (cards/ detail/ out/);
the packaged exe, source runs from this folder and the installer all read/write the same data.
"""
import base64
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from core.card import validate_card                      # noqa: E402
from core.export_pdms import build_listing, write_listing  # noqa: E402
from core.listing_check import check_listing              # noqa: E402
from core.report import build_report, collect_findings, report_path_for, write_report  # noqa: E402
from core.rules import counts_by_code                     # noqa: E402
from core.scene import (listing_summary, read_cards, scene_for, set_errors)  # noqa: E402

_WORK = os.path.join(HERE, 'data')
# Prefer the shared work folder (app folder\data) in source runs; the AI kit has no data/ (uses cards/ at root).
DATA = os.path.abspath(os.environ.get('PARAMCARD_DATA')
                       or (_WORK if os.path.isdir(os.path.join(_WORK, 'cards')) else HERE))
WEB = os.path.abspath(os.environ.get('PARAMCARD_WEB') or os.path.join(HERE, 'web'))
CARDS = os.path.join(DATA, 'cards')
DETAIL = os.path.join(DATA, 'detail')
OUT = os.path.join(DATA, 'out')
SNAPSHOTS = os.path.join(OUT, 'snapshots')
DEFAULT_OUT = 'PDMS_Models_coarse.txt'
# export name must be a .txt; download also serves the engineering report (.md) and screenshots (.png)
EXPORT_NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.txt$')
OUT_NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,100}\.(txt|md)$')
# download path: plain out file, or snapshots/<card-tag>/<view>.png (no '..' segments: every segment starts alnum)
DL_PATH_RE = re.compile(r'^(?:snapshots/[A-Za-z0-9][A-Za-z0-9._+-]{0,80}/)?[A-Za-z0-9][A-Za-z0-9._-]{0,100}\.(txt|md|png)$')
# acceptance screenshots: card tag like BHCD-600T or A+B, view name like iso.png
SNAP_CARD_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._+-]{0,80}$')
SNAP_NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,60}\.png$')
SNAP_MAX_BYTES = 12 * 1024 * 1024      # decoded PNG limit
MAX_BODY_BYTES = 24 * 1024 * 1024      # POST body limit (base64 of a 12 MB PNG fits)
PNG_SIG = b'\x89PNG\r\n\x1a\n'

MIME = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
        '.js': 'application/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8',
        '.txt': 'text/plain; charset=utf-8', '.md': 'text/markdown; charset=utf-8',
        '.png': 'image/png', '.svg': 'image/svg+xml'}

AI_KIT_NAME = 'ParamCard_AI_Kit.zip'


def ai_kit_path():
    """ParamCard_AI_Kit.zip in the work folder (data/AI_Kit), else next to the app / kit dist."""
    cands = [
        os.path.join(DATA, 'AI_Kit', AI_KIT_NAME),   # work folder: installed + desktop seed
        os.path.join(HERE, 'AI_Kit', AI_KIT_NAME),   # packaged bundle (_internal/AI_Kit)
        os.path.join(HERE, 'dist', AI_KIT_NAME),     # dev tree (source run)
    ]
    for p in cands:
        if os.path.isfile(p):
            return p
    return cands[0]


def list_cards():
    out = []
    if not os.path.isdir(CARDS):
        return out
    for fn in sorted(os.listdir(CARDS)):
        if not fn.endswith('.json'):
            continue
        p = os.path.join(CARDS, fn)
        item = {'file': fn, 'id': fn[:-5], 'valid': False, 'errors': []}
        try:
            with open(p, encoding='utf-8') as f:
                card = json.load(f)
        except Exception as e:  # noqa: BLE001
            item['errors'] = ['%s: invalid JSON: %s' % (fn, e)]
            out.append(item)
            continue
        errs = validate_card(card, fn)
        item['valid'] = not errs
        item['errors'] = errs
        eq = card.get('equipment', {}) if isinstance(card, dict) else {}
        pd = card.get('pdms', {}) if isinstance(card, dict) else {}
        item.update({
            'name': eq.get('name', ''), 'model': eq.get('model', ''), 'type': eq.get('type', ''),
            'eq': pd.get('equipment', ''), 'site': pd.get('site', ''), 'zone': pd.get('zone', ''),
            'n_parts': len(card.get('parts', [])), 'n_nozzles': len(card.get('nozzles', [])),
            'has_detail': os.path.exists(os.path.join(DETAIL, '%s.json' % card.get('id', ''))),
        })
        out.append(item)
    return out


def state():
    outs = []
    if os.path.isdir(OUT):
        for fn in sorted(os.listdir(OUT)):
            if fn.endswith('.txt'):
                st = os.stat(os.path.join(OUT, fn))
                outs.append({'file': fn, 'bytes': st.st_size, 'mtime': int(st.st_mtime)})
    return {'cards': list_cards(), 'out_dir': OUT, 'cards_dir': CARDS, 'outputs': outs,
            'default_out': DEFAULT_OUT}


def _finding_items(items):
    """Findings -> JSON-safe list (rule code + message + hint) for the web UI / AI agents."""
    return [{'code': f['code'], 'severity': f['severity'], 'message': f['message'],
             'hint': f.get('hint', '')} for f in items]


def _validation_summary(findings):
    by = counts_by_code(findings)
    return {
        'errors': sum(1 for f in findings if f['severity'] == 'ERROR'),
        'warnings': sum(1 for f in findings if f['severity'] == 'WARN'),
        'by_code': [{'code': c, 'ERROR': by[c].get('ERROR', 0), 'WARN': by[c].get('WARN', 0)} for c in sorted(by)],
        'items': _finding_items([f for f in findings if f['severity'] == 'ERROR']
                                + [f for f in findings if f['severity'] == 'WARN']),
    }


def safe_card_file(fn):
    fn = os.path.basename(fn or '')
    return fn if fn.endswith('.json') and fn in os.listdir(CARDS) else None


class Handler(BaseHTTPRequestHandler):
    server_version = 'ParamCard/1.0'

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    # ------------------------------------------------------------ helpers
    def _send(self, code, body, ctype='application/json; charset=utf-8', extra=None):  # noqa: D401
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _token_ok(self):
        tok = getattr(self.server, 'api_token', '') or ''
        if not tok:
            return True
        got = self.headers.get('X-API-Token') or ''
        return hmac.compare_digest(got, tok)

    def _host_ok(self):
        # DNS-rebinding guard: only accept localhost Host headers when a token is set
        if not (getattr(self.server, 'api_token', '') or ''):
            return True
        host = (self.headers.get('Host') or '').split(':')[0].lower()
        return host in ('127.0.0.1', 'localhost')

    def _index_html(self):
        p = os.path.join(WEB, 'index.html')
        if not os.path.isfile(p):
            return self._send(404, 'index.html not found', 'text/plain; charset=utf-8')
        with open(p, encoding='utf-8') as f:
            html = f.read()
        tok = getattr(self.server, 'api_token', '') or ''
        if tok:
            # Injected per server run; app.js copies it into X-API-Token on every fetch().
            tag = '<script>window.__API_TOKEN=' + json.dumps(tok) + ';</script>\n</head>'
            html = html.replace('</head>', tag, 1)
        return self._send(200, html, MIME['.html'])

    def _body(self):
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n) if n else b'{}'
        try:
            return json.loads(raw.decode('utf-8'))
        except Exception:  # noqa: BLE001
            return None

    def _file(self, path):
        if not os.path.isfile(path):
            return self._send(404, 'not found', 'text/plain; charset=utf-8')
        with open(path, 'rb') as f:
            data = f.read()
        ext = os.path.splitext(path)[1].lower()
        self._send(200, data, MIME.get(ext, 'application/octet-stream'))

    # ------------------------------------------------------------ GET
    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        path, qs = u.path, parse_qs(u.query)
        if not self._host_ok():
            return self._send(403, 'forbidden host', 'text/plain; charset=utf-8')
        if path in ('/', '/index.html'):
            return self._index_html()
        if path.startswith('/web/'):
            rel = unquote(path[5:]).lstrip('/')
            full = os.path.normpath(os.path.join(WEB, rel))
            if not full.startswith(WEB + os.sep):
                return self._send(403, 'forbidden', 'text/plain')
            return self._file(full)
        if path.startswith('/api/') and path != '/api/download' and not self._token_ok():
            return self._json({'ok': False, 'errors': ['forbidden: missing or bad API token']}, 403)
        if path == '/api/state':
            return self._json(state())
        if path == '/api/ai_kit':
            p = ai_kit_path()
            return self._json({'ok': True, 'path': p, 'exists': os.path.isfile(p),
                               'dir': os.path.dirname(p), 'name': AI_KIT_NAME})
        if path == '/api/card':
            fn = safe_card_file((qs.get('file') or [''])[0])
            if not fn:
                return self._json({'ok': False, 'errors': ['card not found']}, 404)
            with open(os.path.join(CARDS, fn), encoding='utf-8') as f:
                card = json.load(f)
            return self._json({'ok': True, 'file': fn, 'card': card,
                               'errors': validate_card(card, fn)})
        if path == '/api/download':
            fn = (qs.get('file') or [''])[0].replace('\\', '/')
            if not DL_PATH_RE.match(fn or ''):
                return self._send(400, 'bad file name', 'text/plain; charset=utf-8')
            p = os.path.normpath(os.path.join(OUT, *fn.split('/')))
            if not p.startswith(os.path.abspath(OUT) + os.sep):
                return self._send(403, 'forbidden', 'text/plain; charset=utf-8')
            if not os.path.isfile(p):
                return self._send(404, 'not found', 'text/plain; charset=utf-8')
            with open(p, 'rb') as f:
                data = f.read()
            return self._send(200, data, MIME.get(os.path.splitext(fn)[1].lower(), 'application/octet-stream'),
                              {'Content-Disposition': 'attachment; filename="%s"' % os.path.basename(fn)})
        return self._send(404, 'not found', 'text/plain; charset=utf-8')

    # ------------------------------------------------------------ POST
    def do_POST(self):  # noqa: N802
        u = urlparse(self.path)
        path = u.path
        if not self._host_ok():
            return self._send(403, 'forbidden host', 'text/plain; charset=utf-8')
        if not self._token_ok():
            return self._json({'ok': False, 'errors': ['forbidden: missing or bad API token']}, 403)
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            length = 0
        if length > MAX_BODY_BYTES:
            return self._json({'ok': False, 'errors': [
                '请求体过大：%d 字节（上限 %d 字节，验收截图单张 PNG 不超过 %d MB）'
                % (length, MAX_BODY_BYTES, SNAP_MAX_BYTES // (1024 * 1024))]}, 413)
        body = self._body()
        if body is None or not isinstance(body, dict):
            return self._json({'ok': False, 'errors': ['bad JSON body']}, 400)

        if path == '/api/activate':
            cb = getattr(self.server, 'on_activate', None)
            ok = False
            if cb is not None:
                try:
                    ok = bool(cb())
                except Exception:  # noqa: BLE001
                    ok = False
            return self._json({'ok': True, 'activated': ok})

        if path == '/api/open_out':
            # reveal the export folder in Explorer (local desktop convenience; token required)
            try:
                os.makedirs(OUT, exist_ok=True)
                if os.name == 'nt':
                    os.startfile(OUT)  # noqa: S606
                return self._json({'ok': True, 'dir': OUT})
            except Exception as e:  # noqa: BLE001
                return self._json({'ok': False, 'errors': ['无法打开导出目录：%s' % e]})

        if path == '/api/open_ai_kit':
            # locate ParamCard_AI_Kit.zip in the work folder (Explorer selects the file).
            # body {"dry": true} only resolves the path (no Explorer window) for testing.
            p = ai_kit_path()
            if not os.path.isfile(p):
                return self._json({'ok': False, 'path': p, 'errors': ['AI 规范包不存在：%s' % p]}, 404)
            if not body.get('dry'):
                try:
                    if os.name == 'nt':
                        subprocess.Popen('explorer.exe /select,"%s"' % p)  # noqa: S603
                    else:
                        return self._json({'ok': False, 'path': p,
                                           'errors': ['当前系统无法自动定位文件：%s' % p]})
                except Exception as e:  # noqa: BLE001
                    return self._json({'ok': False, 'path': p, 'errors': ['无法定位 AI 规范包：%s' % e]})
            return self._json({'ok': True, 'path': p, 'dir': os.path.dirname(p)})

        if path == '/api/scene':
            files = body.get('files') or []
            overrides = body.get('overrides') or {}
            try:
                scene, errs, info = scene_for(CARDS, files, overrides)
            except Exception as e:  # noqa: BLE001  keep the API JSON even on exporter errors
                return self._json({'ok': False, 'errors': ['%s: %s' % (type(e).__name__, e)]})
            if errs:
                return self._json({'ok': False, 'errors': errs})
            return self._json({'ok': True, 'scene': scene})

        if path == '/api/snapshot':
            # acceptance screenshot: {"card": "<tag>", "name": "iso.png", "png_base64": "data:image/png;base64,..."}
            card_tag = str(body.get('card') or 'scene').strip()
            name = str(body.get('name') or '').strip()
            b64 = body.get('png_base64')
            if not SNAP_CARD_RE.match(card_tag):
                return self._json({'ok': False, 'errors': [
                    '截图分组名不合法：只允许字母数字 . _ + -（如 BHCD-600T 或 BHCD-600T+WBFRAME）']})
            if not SNAP_NAME_RE.match(name):
                return self._json({'ok': False, 'errors': ['截图文件名不合法：需为 .png，且只允许字母数字 . _ -']})
            if not isinstance(b64, str) or not b64.strip():
                return self._json({'ok': False, 'errors': ['缺少 png_base64（PNG 的 base64 或 data:image/png;base64,...）']})
            if b64.startswith('data:'):
                head, sep, b64 = b64.partition(',')
                if not sep or ';base64' not in head or 'image/png' not in head:
                    return self._json({'ok': False, 'errors': ['data URL 必须是 data:image/png;base64,...']})
            try:
                data = base64.b64decode(''.join(b64.split()), validate=True)
            except Exception:  # noqa: BLE001
                return self._json({'ok': False, 'errors': ['png_base64 不是合法的 base64 文本']})
            if len(data) > SNAP_MAX_BYTES:
                return self._json({'ok': False, 'errors': [
                    '截图过大：%d 字节（上限 %d 字节）' % (len(data), SNAP_MAX_BYTES)]})
            if len(data) < 64 or not data.startswith(PNG_SIG):
                return self._json({'ok': False, 'errors': ['内容不是 PNG 图片（缺少 PNG 文件头）']})
            snap_dir = os.path.join(SNAPSHOTS, card_tag)
            try:
                os.makedirs(snap_dir, exist_ok=True)
                target = os.path.join(snap_dir, name)
                with open(target, 'wb') as f:
                    f.write(data)
            except OSError as e:
                return self._json({'ok': False, 'errors': ['截图写入失败：%s' % e]})
            rel = 'snapshots/%s/%s' % (card_tag, name)
            return self._json({'ok': True, 'card': card_tag, 'file': name, 'bytes': len(data),
                               'path': target, 'dir': snap_dir, 'rel': rel,
                               'download': '/api/download?file=' + rel})

        if path == '/api/export':
            files = body.get('files') or []
            overrides = body.get('overrides') or {}
            dry_run = bool(body.get('dry_run'))
            mode = (body.get('mode') or 'card').strip()
            # acceptance screenshots (optional): list of out-relative "snapshots/<tag>/<view>.png"
            snaps_raw = body.get('snapshots') or []
            snaps = []
            if isinstance(snaps_raw, list):
                for x in snaps_raw[:24]:
                    rel = str(x).replace('\\', '/').strip()
                    if not rel.startswith('snapshots/') or not DL_PATH_RE.match(rel) or not rel.endswith('.png'):
                        continue
                    if os.path.isfile(os.path.normpath(os.path.join(OUT, *rel.split('/')))):
                        snaps.append(rel)
            if mode not in ('card', 'coarse', 'fine'):
                return self._json({'ok': False, 'errors': [
                    '导出模式不合法：%s（可选 coarse 粗模 / fine 精模）' % mode]})
            default_name = DEFAULT_OUT if mode == 'card' else 'PDMS_Models_%s.txt' % mode
            filename = (body.get('filename') or default_name).strip()
            if not EXPORT_NAME_RE.match(filename):
                return self._json({'ok': False, 'errors': [
                    '输出文件名不合法：只允许字母数字 . _ -，且以 .txt 结尾']})
            if not dry_run and not body.get('confirmed'):
                return self._json({'ok': False, 'errors': ['请先勾选“已核对参数卡与图纸/厂家资料一致”']})
            cards, details, errs, files_ok = read_cards(CARDS, files, overrides)
            if errs:
                return self._json({'ok': False, 'errors': errs})
            if not cards:
                return self._json({'ok': False, 'errors': [
                    '未选择参数卡：files 为空或没有匹配的卡片（本接口字段为 files / filename / mode / overrides）']})
            errs = set_errors(cards)
            if errs:
                return self._json({'ok': False, 'errors': errs})
            try:
                lines = build_listing(cards, details, lod_mode=mode)
                info = listing_summary(lines)
                if info['dups']:
                    return self._json({'ok': False, 'errors': [
                        '导出文件中出现重名元素：%s' % ', '.join(sorted(set(info['dups']))[:10])]})
                if info['desc_too_long']:
                    return self._json({'ok': False, 'errors': [
                        'DESC 超过 100 字符，PDMS 会拒绝：%s' % info['desc_too_long'][0]]})
                out_path = os.path.join(OUT, filename)
                size = len('\r\n'.join(lines).encode('ascii'))
                check = check_listing(lines, cards=cards, expect=info)
                findings = collect_findings(cards, details)
                report_path = report_path_for(out_path)
                report_name = os.path.basename(report_path)
                common = {
                    'mode': mode, 'file': filename, 'dry_run': dry_run,
                    'lines': len(lines), 'bytes': size,
                    'elements': info['elements'], 'by_type': info['by_type'],
                    'import_cmd': '$M/' + out_path.replace('/', '\\'),
                    'cards': [c['id'] for c in cards],
                    'readback': {'ok': check['ok'], 'elements': check['elements'],
                                 'issues': _finding_items(check['issues'])},
                    'validation': _validation_summary(findings),
                    'report_name': report_name,
                    'snapshots': snaps,
                }
                if not check['ok']:
                    return self._json(dict(common, ok=False, errors=[
                        '回读自检未通过（%d 项）：' % len(check['issues'])] +
                        ['[%s] %s' % (it['code'], it['message']) for it in check['issues'][:8]]))
                if dry_run:
                    # preflight only: nothing is written to out/
                    return self._json(dict(common, ok=True))
                report_text = build_report(cards, details, lines, lod_mode=mode, out_path=out_path,
                                           check=check, findings=findings, snapshots=snaps)
                os.makedirs(OUT, exist_ok=True)
                write_listing(out_path, lines)
                write_report(report_path, report_text)
            except ValueError as e:
                return self._json({'ok': False, 'errors': str(e).splitlines()})
            except Exception as e:  # noqa: BLE001  always answer JSON instead of dropping the connection
                return self._json({'ok': False, 'errors': ['导出失败：%s: %s' % (type(e).__name__, e)]})
            return self._json(dict(common, ok=True, dry_run=False, path=out_path,
                                   download='/api/download?file=' + filename,
                                   report=report_name, report_path=report_path,
                                   report_download='/api/download?file=' + report_name))

        if path == '/api/save_card':
            fn = (body.get('file') or '').strip()
            card = body.get('card')
            if os.path.basename(fn) != fn or not fn.endswith('.json'):
                return self._json({'ok': False, 'errors': ['无效的卡片文件名']})
            errs = validate_card(card, fn)
            if errs:
                return self._json({'ok': False, 'errors': errs})
            # cross check against other cards on disk
            others = []
            for o in list_cards():
                if o['file'] == fn or not o['valid']:
                    continue
                with open(os.path.join(CARDS, o['file']), encoding='utf-8') as f:
                    others.append(json.load(f))
            errs = set_errors([card] + others)
            if errs:
                return self._json({'ok': False, 'errors': errs})
            target = card['id'] + '.json'
            with open(os.path.join(CARDS, target), 'w', encoding='utf-8', newline='\n') as f:
                json.dump(card, f, ensure_ascii=False, indent=2)
                f.write('\n')
            if target != fn and os.path.exists(os.path.join(CARDS, fn)):
                os.remove(os.path.join(CARDS, fn))
            st = state()
            st.update({'ok': True, 'file': target})
            return self._json(st)

        if path == '/api/upload':
            raw = body.get('content')
            name = (body.get('name') or '').strip()
            try:
                card = json.loads(raw) if isinstance(raw, str) else raw
            except Exception as e:  # noqa: BLE001
                return self._json({'ok': False, 'errors': ['JSON 解析失败：%s' % e]})
            fn = (card.get('id') if isinstance(card, dict) else '') or ''
            errs = validate_card(card, (fn or 'upload') + '.json')
            if errs:
                return self._json({'ok': False, 'errors': errs})
            target = card['id'] + '.json'
            if os.path.exists(os.path.join(CARDS, target)):
                return self._json({'ok': False, 'errors': [
                    'cards/%s 已存在；请改卡片里的 id，或先删除/重命名现有卡片' % target]})
            with open(os.path.join(CARDS, target), 'w', encoding='utf-8', newline='\n') as f:
                json.dump(card, f, ensure_ascii=False, indent=2)
                f.write('\n')
            st = state()
            st.update({'ok': True, 'file': target, 'uploaded_from': name})
            return self._json(st)

        return self._json({'ok': False, 'errors': ['unknown API']}, 404)


class LocalHTTPServer(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR (HTTPServer's default) lets a second process bind the same port,
    # which would make "port busy" detection silently fail; we want a clean OSError instead.
    allow_reuse_address = False
    daemon_threads = True


def create_server(port=8765, token=None, on_activate=None):
    """Bind 127.0.0.1:port, or an OS-picked free port when that one is taken."""
    try:
        srv = LocalHTTPServer(('127.0.0.1', port), Handler)
    except OSError:
        srv = LocalHTTPServer(('127.0.0.1', 0), Handler)
    srv.api_token = token if token is not None else (os.environ.get('PARAMCARD_TOKEN') or secrets.token_urlsafe(24))
    srv.on_activate = on_activate
    return srv


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    port = int(args[0]) if args else 8765
    srv = create_server(port)
    port = srv.server_address[1]
    url = 'http://127.0.0.1:%d/' % port
    print('paramcard app: %s' % url)
    print('cards: %s' % CARDS)
    print('out  : %s' % OUT)
    if '--open' in sys.argv[1:]:
        import threading
        import webbrowser
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
