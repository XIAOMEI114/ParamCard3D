# -*- coding: utf-8 -*-
"""Desktop launcher: local HTTP server (127.0.0.1 only) + chromeless Edge/Chrome app window.

Source run:   python desktop.py [--data DIR] [--browser] [--print-plan]
Packaged run: ParamCard3D.exe (PyInstaller onedir build, see build_win.py)

Behaviour
- Writable data lives in the app's own work folder: <app dir>\\data — both for the packaged/installed
  app (exe dir \\data) and source runs (script dir \\data); --data / PARAMCARD_DATA override.
  Bundled sample files (cards/detail) are seeded on first run only; later upgrades never overwrite
  user edits. `data/out` is output only — nothing is bundled or seeded into it, so it stays as the
  user left it (empty on a fresh install) until the user exports / takes snapshots.
  The bundled AI kit zip (AI_Kit/ParamCard_AI_Kit.zip) is synced into data\\AI_Kit on
  every start (replaced when its size differs) — the UI has a button that locates it in Explorer.
- "Built-in browser window": Edge (or Chrome) is started in `--app=URL` mode with a dedicated profile
  under the data dir — no address bar, own window/taskbar entry, isolated from the user's normal browser.
  (pywebview + WebView2 was tried first but rendered blank / never signalled "shown" on the dev machine,
  so the Chromium app window is the reliable path; Edge ships with every Windows 10/11.)
- Fallback: if no Edge/Chrome is found, the default browser is opened; the server then stays up until
  the process is ended.
- Single instance: a named mutex; a second launch POSTs /api/activate to the running instance
  (brings its window to front) and exits.
- Every /api/* call carries a per-run X-API-Token injected into index.html by server.py.
"""
import ctypes
import json
import os
import secrets
import shutil
import struct
import subprocess
import sys
import threading
import time
import urllib.request

APP_TITLE = '设备参数卡 · 3D 预览与 PDMS Dblisting 导出'   # must match <title> in web/index.html
APP_ID = '2D-to-3D'
MUTEX_NAME = 'Local\\ParamCard3D_SingleInstance'

# Chromium switches for a clean, single-purpose app window (no sync/onboarding popups, no background apps)
WINDOW_FLAGS = [
    '--no-first-run', '--no-default-browser-check', '--disable-sync',
    '--disable-background-mode', '--no-service-autorun', '--disable-component-update',
    '--disable-features=msEdgeOnRamp,msEdgeSyncPromo,msEdgeFRE,msEdgeWelcomePage,EdgeOnRamp,msEdgeSidebarV2',
    '--window-size=1560,960',
]


# ---------------------------------------------------------------- paths / data
def bundle_dir():
    """Read-only resources shipped with the app (web/ cards/ detail/ out/ core/)."""
    if getattr(sys, 'frozen', False):
        return getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.abspath(__file__))


def default_data_dir():
    # Both installed and source runs use the app/script folder's own work folder (e.g. D:\ParamCard3D\data);
    # no hidden %LOCALAPPDATA% copy, so one folder holds code, exe and data.
    if getattr(sys, 'frozen', False):
        return os.path.join(os.path.dirname(os.path.abspath(sys.executable)), 'data')
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')


def seed_ai_kit(data_dir, bundled):
    """Sync bundled AI kit zip into <data>/AI_Kit (installer may already have placed it)."""
    src = os.path.join(bundled, 'AI_Kit', 'ParamCard_AI_Kit.zip')
    if not os.path.isfile(src):
        return
    dst_dir = os.path.join(data_dir, 'AI_Kit')
    dst = os.path.join(dst_dir, 'ParamCard_AI_Kit.zip')
    try:
        os.makedirs(dst_dir, exist_ok=True)
        if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(src):
            shutil.copy2(src, dst)
    except OSError:
        pass


def seed_data(data_dir, bundled):
    """Seed bundled cards/detail samples into data dir when missing (never overwrite).

    `out` is a pure output folder: it is never bundled and never re-seeded, otherwise deleting
    old exports would look like "opening the app generates a pile of files again".
    """
    os.makedirs(os.path.join(data_dir, 'out'), exist_ok=True)
    for sub in ('cards', 'detail'):
        src = os.path.join(bundled, sub)
        dst = os.path.join(data_dir, sub)
        os.makedirs(dst, exist_ok=True)
        if not os.path.isdir(src):
            continue
        for fn in os.listdir(src):
            s, d = os.path.join(src, fn), os.path.join(dst, fn)
            if os.path.isfile(s) and not os.path.exists(d):
                try:
                    shutil.copy2(s, d)
                except OSError:
                    pass


def log_line(data_dir, text):
    try:
        p = os.path.join(data_dir, 'desktop.log')
        st = os.stat(p) if os.path.exists(p) else None
        if st and st.st_size > 200000:
            os.replace(p, p + '.1')
        with open(p, 'a', encoding='utf-8') as f:
            f.write('%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), text))
    except OSError:
        pass
    try:
        print('[desktop] ' + text)
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- single instance
_mutex = None


def acquire_single_instance():
    """True = we are the first instance; False = another one owns the mutex."""
    global _mutex
    if os.name != 'nt':
        return True
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    ctypes.set_last_error(0)
    h = k32.CreateMutexW(None, False, MUTEX_NAME)
    if ctypes.get_last_error() == 183:   # ERROR_ALREADY_EXISTS
        if h:
            k32.CloseHandle(h)           # do not keep the previous instance's mutex object alive
        return False
    _mutex = h
    return True


def instance_file(data_dir):
    return os.path.join(data_dir, 'instance.json')


def read_instance(data_dir):
    try:
        with open(instance_file(data_dir), encoding='utf-8') as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None


def send_activate(data_dir):
    """POST /api/activate to the running instance; True when it answered 200."""
    info = read_instance(data_dir)
    if not info:
        return False
    try:
        req = urllib.request.Request(
            info['url'] + 'api/activate', data=b'{}', method='POST',
            headers={'Content-Type': 'application/json', 'X-API-Token': info.get('token', '')})
        with urllib.request.urlopen(req, timeout=4) as r:
            if r.status != 200:
                return False
            data = json.loads(r.read().decode('utf-8') or '{}')
            return bool(data.get('activated'))   # False while the owner is closing (window gone)
    except Exception:  # noqa: BLE001
        return False


def find_app_window():
    """EnumWindows for our visible top-level app window (title == APP_TITLE); 0 if absent."""
    if os.name != 'nt':
        return 0
    try:
        u32 = ctypes.WinDLL('user32', use_last_error=True)
        found = []
        proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def cb(h, _):
            if not u32.IsWindowVisible(h):
                return True
            n = u32.GetWindowTextLengthW(h)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(h, buf, n + 1)
            if buf.value == APP_TITLE:
                cls = ctypes.create_unicode_buffer(128)
                u32.GetClassNameW(h, cls, 128)
                rank = 0 if cls.value.startswith('Chrome_WidgetWin') else 1
                found.append((rank, h))
            return True

        u32.EnumWindows(proto(cb), 0)
        found.sort(key=lambda t: t[0])
        return found[0][1] if found else 0
    except Exception:  # noqa: BLE001
        return 0


def focus_app_window():
    """Bring our Edge/Chrome app window to the foreground (works for hidden helper windows too)."""
    if os.name != 'nt':
        return False
    try:
        u32 = ctypes.WinDLL('user32', use_last_error=True)
        hwnd = find_app_window()
        if not hwnd:
            return False
        if u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, 9)                    # SW_RESTORE
        # foreground lock workaround: tap Alt before SetForegroundWindow
        u32.keybd_event(0x12, 0, 0, 0)
        u32.SetForegroundWindow(hwnd)
        u32.keybd_event(0x12, 0, 2, 0)
        return True
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- profile processes / windows
def _norm_path(s):
    return s.replace('/', '\\').lower()


def _iter_processes():
    """Yield (pid, exe_name, cmdline) on Windows; cmdline is '' when it cannot be read."""
    if os.name != 'nt':
        return
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    ntdll = ctypes.WinDLL('ntdll')

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ('dwSize', ctypes.c_uint32), ('cntUsage', ctypes.c_uint32),
            ('th32ProcessID', ctypes.c_uint32), ('th32DefaultHeapID', ctypes.c_void_p),
            ('th32ModuleID', ctypes.c_uint32), ('cntThreads', ctypes.c_uint32),
            ('th32ParentProcessID', ctypes.c_uint32), ('pcPriClassBase', ctypes.c_long),
            ('dwFlags', ctypes.c_uint32), ('szExeFile', ctypes.c_wchar * 260),
        ]

    k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    k32.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    k32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
    k32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    ntdll.NtQueryInformationProcess.restype = ctypes.c_long
    ntdll.NtQueryInformationProcess.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]

    def cmdline(pid):
        h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ''
        try:
            size = ctypes.c_ulong(0)
            # 60 = ProcessCommandLineInformation
            ntdll.NtQueryInformationProcess(h, 60, None, 0, ctypes.byref(size))
            if not size.value:
                return ''
            buf = ctypes.create_string_buffer(size.value + 16)
            if ntdll.NtQueryInformationProcess(h, 60, buf, size.value, ctypes.byref(size)) != 0:
                return ''
            length = ctypes.c_ushort.from_buffer(buf, 0).value       # UNICODE_STRING.Length
            ptr = ctypes.c_void_p.from_buffer(buf, 8).value          # UNICODE_STRING.Buffer
            return ctypes.wstring_at(ptr, length // 2) if ptr and length else ''
        finally:
            k32.CloseHandle(h)

    snap = k32.CreateToolhelp32Snapshot(0x2, 0)          # TH32CS_SNAPPROCESS
    if not snap or snap == ctypes.c_void_p(-1).value:
        return
    try:
        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(pe)
        ok = k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            yield pe.th32ProcessID, pe.szExeFile, cmdline(pe.th32ProcessID)
            ok = k32.Process32NextW(snap, ctypes.byref(pe))
    finally:
        k32.CloseHandle(snap)


def profile_browsers(profile):
    """[(pid, cmdline)] of Edge/Chrome processes that use our dedicated window profile."""
    key = _norm_path(profile)
    out = []
    for pid, name, cmd in _iter_processes():
        if name.lower() in ('msedge.exe', 'chrome.exe') and key in _norm_path(cmd):
            out.append((pid, cmd))
    return out


def _terminate_pids(pids):
    """Terminate the given PIDs (Windows).  Opened with PROCESS_TERMINATE only."""
    if os.name != 'nt' or not pids:
        return
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    for pid in pids:
        h = k32.OpenProcess(0x0001, False, pid)          # PROCESS_TERMINATE
        if h:
            k32.TerminateProcess(h, 1)
            k32.CloseHandle(h)


def _process_cwd(pid):
    """Current directory of another process on Windows ('' when unreadable)."""
    if os.name != 'nt':
        return ''
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    ntdll = ctypes.WinDLL('ntdll', use_last_error=True)
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    k32.ReadProcessMemory.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    ntdll.NtQueryInformationProcess.restype = ctypes.c_long
    ntdll.NtQueryInformationProcess.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
    h = k32.OpenProcess(0x0400 | 0x0010, False, pid)     # QUERY_INFORMATION | VM_READ
    if not h:
        return ''
    try:
        class PBI(ctypes.Structure):
            _fields_ = [
                ('ExitStatus', ctypes.c_void_p), ('PebBaseAddress', ctypes.c_void_p),
                ('AffinityMask', ctypes.c_void_p), ('BasePriority', ctypes.c_void_p),
                ('UniqueProcessId', ctypes.c_void_p), ('InheritedFromUniqueProcessId', ctypes.c_void_p),
            ]
        pbi = PBI()
        ret = ctypes.c_ulong(0)
        if ntdll.NtQueryInformationProcess(h, 0, ctypes.byref(pbi), ctypes.sizeof(pbi), ctypes.byref(ret)) != 0:
            return ''
        if not pbi.PebBaseAddress:
            return ''

        def rd(addr, n):
            b = ctypes.create_string_buffer(n)
            got = ctypes.c_size_t(0)
            if not k32.ReadProcessMemory(h, ctypes.c_void_p(addr), b, n, ctypes.byref(got)):
                return b''
            return b.raw[:got.value]

        is64 = ctypes.sizeof(ctypes.c_void_p) == 8
        pp_off, cur_off = (0x20, 0x38) if is64 else (0x10, 0x24)
        raw = rd(pbi.PebBaseAddress + pp_off, 8 if is64 else 4)
        if not raw:
            return ''
        pp = struct.unpack('<Q' if is64 else '<I', raw)[0]
        head = rd(pp + cur_off, 16 if is64 else 8)
        if not head:
            return ''
        ln = struct.unpack('<H', head[0:2])[0]
        bptr = struct.unpack('<Q', head[8:16])[0] if is64 else struct.unpack('<I', head[4:8])[0]
        buf = rd(bptr, ln) if ln and bptr else b''
        return buf.decode('utf-16le', 'ignore') if buf else ''
    except Exception:  # noqa: BLE001
        return ''
    finally:
        k32.CloseHandle(h)


def _is_tool_server_dir(cwd):
    """True when cwd holds this tool's server.py (marker strings from its source)."""
    try:
        p = os.path.join(cwd, 'server.py')
        if not os.path.isfile(p):
            return False
        with open(p, 'r', encoding='utf-8', errors='ignore') as f:
            text = f.read(8000)
        return 'PDMS_Models_coarse.txt' in text and 'PARAMCARD_DATA' in text
    except OSError:
        return False


def terminate_leftover_servers():
    """End old `python server.py ...` preview servers of this tool left from earlier sessions.

    They keep port 8765 busy (pushing the app onto random ports) and leave a stale UI around.
    Only Python processes whose command line runs server.py *and* whose working directory holds
    this tool's server.py are touched; unrelated Python servers are left alone.
    """
    if os.name != 'nt':
        return []
    pids = []
    for pid, name, cmd in _iter_processes():
        if name.lower() not in ('python.exe', 'pythonw.exe', 'py.exe'):
            continue
        if 'server.py' not in cmd.lower():
            continue
        cwd = _process_cwd(pid)
        if cwd and _is_tool_server_dir(cwd):
            pids.append(pid)
    if pids:
        _terminate_pids(pids)
    return pids


def terminate_profile_browsers(profile, wait=2.0):
    """Kill browser processes left on our dedicated profile (e.g. Edge background mode).

    A leftover browser owns the profile's process singleton: the next `msedge --app` would hand
    the URL to it and exit immediately, which used to shut the local server down under the window.
    Returns the PIDs that were terminated.
    """
    if os.name != 'nt':
        return []
    pids = [p for p, _ in profile_browsers(profile)]
    if not pids:
        return []
    _terminate_pids(pids)
    deadline = time.time() + wait
    while time.time() < deadline:
        time.sleep(0.15)
        if not profile_browsers(profile):
            break
    return pids


def app_windows(profile):
    """Visible Chromium top-level windows owned by a process on our dedicated profile."""
    if os.name != 'nt':
        return []
    key = _norm_path(profile)
    all_cmds = {}
    for pid, name, cmd in _iter_processes():
        if name.lower() in ('msedge.exe', 'chrome.exe'):
            all_cmds[pid] = cmd
    u32 = ctypes.WinDLL('user32', use_last_error=True)
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    found = []

    def cb(h, _):
        if not u32.IsWindowVisible(h):
            return True
        cls = ctypes.create_unicode_buffer(64)
        u32.GetClassNameW(h, cls, 64)
        if not cls.value.startswith('Chrome_WidgetWin'):
            return True
        pid = ctypes.c_ulong(0)
        u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if key in _norm_path(all_cmds.get(pid.value, '')):
            found.append((h, pid.value))
        return True

    u32.EnumWindows(proto(cb), 0)
    return found


# ---------------------------------------------------------------- browser / app window
def find_browser(prefer='edge'):
    pf = os.environ.get('ProgramFiles', r'C:\Program Files')
    pf86 = os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')
    local = os.environ.get('LOCALAPPDATA', '')
    edge = [
        os.path.join(pf86, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
        os.path.join(pf, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
        os.path.join(local, 'Microsoft', 'Edge', 'Application', 'msedge.exe') if local else '',
    ]
    chrome = [
        os.path.join(pf, 'Google', 'Chrome', 'Application', 'chrome.exe'),
        os.path.join(pf86, 'Google', 'Chrome', 'Application', 'chrome.exe'),
        os.path.join(local, 'Google', 'Chrome', 'Application', 'chrome.exe') if local else '',
    ]
    order = edge + chrome if prefer == 'edge' else chrome + edge
    for c in order:
        if c and os.path.isfile(c):
            return c
    return None


def run_app_window(url, data_dir):
    """Open a chromeless app window with a dedicated profile; block until that window is closed.

    Lifetime is tracked by the visible app window (not by the msedge.exe launcher process): Edge
    may delegate the URL to an existing process on the profile and exit at once, and treating that
    exit as "window closed" used to shut the server down while the window was still loading
    (browser showed 127.0.0.1 refused to connect).
    """
    exe = find_browser()
    if not exe:
        return None
    profile = os.path.join(data_dir, 'window-profile')
    os.makedirs(profile, exist_ok=True)
    killed = terminate_profile_browsers(profile)  # clear a leftover Edge holding the profile
    if killed:
        log_line(data_dir, 'cleaned leftover browser process(es): %s' % killed)
    args = [exe, '--app=' + url, '--user-data-dir=' + profile] + WINDOW_FLAGS
    log_line(data_dir, 'window: %s --app=%s (profile %s)' % (exe, url, profile))
    try:
        proc = subprocess.Popen(args)
    except Exception as e:  # noqa: BLE001
        log_line(data_dir, 'window launch failed: %s' % e)
        return 'failed'
    t0 = time.time()
    seen = False
    while True:
        time.sleep(0.4)
        if app_windows(profile):
            seen = True
            continue
        if seen:
            break                                # user closed the last app window
        if proc.poll() is not None and time.time() - t0 > 8:
            log_line(data_dir, 'window did not appear (launcher exit %s)' % proc.returncode)
            break
        if time.time() - t0 > 45:
            log_line(data_dir, 'window did not appear within 45s')
            break
    log_line(data_dir, 'window closed after %.0fs' % (time.time() - t0))
    killed = terminate_profile_browsers(profile) # leave no background Edge for the next start
    if killed:
        log_line(data_dir, 'cleaned browser process(es) after close: %s' % killed)
    return 'app'


def run_default_browser(url, data_dir):
    import webbrowser
    log_line(data_dir, 'fallback: default browser')
    webbrowser.open(url)
    try:                      # page lives in the shared browser; keep the server up until interrupted
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    return 'default'


# ---------------------------------------------------------------- main
def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    print_plan = '--print-plan' in argv
    data_dir = None
    if '--data' in argv:
        i = argv.index('--data')
        if i + 1 < len(argv):
            data_dir = os.path.abspath(argv[i + 1])
    data_dir = os.path.abspath(data_dir or os.environ.get('PARAMCARD_DATA') or default_data_dir())

    bundled = bundle_dir()
    os.makedirs(data_dir, exist_ok=True)
    seed_data(data_dir, bundled)
    seed_ai_kit(data_dir, bundled)
    web_dir = os.path.join(bundled, 'web')
    os.environ['PARAMCARD_DATA'] = data_dir
    os.environ['PARAMCARD_WEB'] = web_dir

    if print_plan:
        print(json.dumps({
            'frozen': bool(getattr(sys, 'frozen', False)),
            'bundle': bundled, 'data': data_dir, 'web': web_dir,
            'ai_kit': os.path.join(data_dir, 'AI_Kit', 'ParamCard_AI_Kit.zip'),
            'browser': find_browser(), 'title': APP_TITLE,
        }, ensure_ascii=False, indent=1))
        return 0

    if not acquire_single_instance():
        # The owner may still be starting up (instance.json not written yet) or closing down;
        # retry for a few seconds, and take over the mutex ourselves once it is released.
        deadline = time.time() + 6
        while time.time() < deadline:
            if send_activate(data_dir):
                log_line(data_dir, 'second instance: activated existing window')
                return 0
            if acquire_single_instance():
                break                            # previous instance finished; we are first now
            time.sleep(0.25)
        else:
            log_line(data_dir, 'another instance is still starting or not responding; exiting')
            return 0

    # Fresh start as the only instance: clear processes left over by earlier sessions (old
    # `python server.py` preview servers that would hold 8765, before binding the port).
    cleaned = terminate_leftover_servers()
    if cleaned:
        log_line(data_dir, 'cleaned leftover preview server(s): %s' % cleaned)

    import server
    token = secrets.token_urlsafe(24)

    def on_activate():
        return focus_app_window()

    srv = server.create_server(8765, token=token, on_activate=on_activate)
    port = srv.server_address[1]
    url = 'http://127.0.0.1:%d/' % port
    threading.Thread(target=srv.serve_forever, name='paramcard-http', daemon=True).start()
    try:
        with open(instance_file(data_dir), 'w', encoding='utf-8') as f:
            json.dump({'pid': os.getpid(), 'port': port, 'url': url, 'token': token,
                       'data': data_dir}, f, ensure_ascii=False)
    except OSError:
        pass
    log_line(data_dir, 'server %s  data=%s' % (url, data_dir))

    try:
        if run_app_window(url, data_dir) is None:
            run_default_browser(url, data_dir)
        return 0
    finally:
        try:
            srv.shutdown()
        except Exception:  # noqa: BLE001
            pass
        info = read_instance(data_dir)
        if info and info.get('pid') == os.getpid():
            try:
                os.remove(instance_file(data_dir))
            except OSError:
                pass


if __name__ == '__main__':
    sys.exit(main())
