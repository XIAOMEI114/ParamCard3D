# -*- coding: utf-8 -*-
"""Build the desktop app (onedir, windowed) with PyInstaller.

    python build_win.py            -> dist/ParamCard3D/ParamCard3D.exe (+ zip)

The build ships only the runtime: desktop.py / server.py / core / web / data(samples) / AI_Kit.
Dev scripts (scripts/*.py with aspose.cad, ezdxf, PIL) are NOT bundled.
(The project now lives in the same folder as the installed app, e.g. D:\\ParamCard3D:
 root = exe + dev source + installer + dist; data\\ = shared work folder with cards/detail/out.)
"""
import os
import shutil
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = 'ParamCard3D'
VERSION = '1.0.0'

VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=(1,0,0,0), prodvers=(1,0,0,0), mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0,0)),
  kids=[
    StringFileInfo([StringTable('080404b0', [
      StringStruct('CompanyName', ''),
      StringStruct('FileDescription', '设备参数卡 3D 预览与 PDMS Dblisting 导出'),
      StringStruct('FileVersion', '1.0.0.0'),
      StringStruct('InternalName', 'ParamCard3D'),
      StringStruct('OriginalFilename', 'ParamCard3D.exe'),
      StringStruct('ProductName', '设备参数卡 3D 预览'),
      StringStruct('ProductVersion', '1.0.0.0')])]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
"""

USAGE_TXT = """设备参数卡 · 3D 预览与 PDMS Dblisting 导出（桌面版 %s）
================================================================

启动
  双击 ParamCard3D.exe，会弹出一个无地址栏的应用窗口（Edge/Chrome 内核）。
  同一时间只运行一个实例；再次双击只会把已有窗口调到前台。

数据放哪里（程序工作文件夹）
  安装目录\\data\\        （便携版即 ParamCard3D.exe 所在目录下的 data\\）
    cards\\     参数卡（首次运行从程序内置样例复制，之后以这里为准）
    detail\\    几何明细库
    out\\       导出的 PDMS 宏 (.txt)
    AI_Kit\\ParamCard_AI_Kit.zip   给其他电脑 AI 用的规范包（规范 / 提示词 / 校验器 / 样例）
    desktop.log   启动 / 窗口日志（排查问题用）
  升级软件只替换程序文件，不会覆盖上面的用户数据。

AI 规范包
  程序窗口右上角的“AI 规范包”按钮会在资源管理器中定位 data\\AI_Kit\\ParamCard_AI_Kit.zip；
  把该 zip 发给对方，解压后让对方 AI 先读 AI_CARD_AUTHORING.md 再按规范产出卡片。
  升级时内置的 zip 会自动同步到工作文件夹。

导出与下载
  导出前可先点“导出预检（不写文件）”，确认粗/精模行数、元素数与回读自检都通过；
  预览工具条的“验收图”按钮会依次生成斜视 / 正视 / 侧视 / 俯视 4 张 PNG（隐藏标注、只有模型），
  存到 data\\out\\snapshots\\<卡片分组>\\，用于人工或 AI 视觉复核朝向 / 比例 / 部件是否悬空。
  预览工具条的“坐标轴”开关显示 E 东(红) / N 北(绿) / U 上(蓝) 三轴（原点与选中点），
  右下角方向球随视角指示 E/N/U，便于核对右侧的 POS 坐标。
  导出后界面显示“下载”“下载工程报告”与“打开导出目录”（直接打开 out 文件夹）。
  每次成功导出会同时写出 <out名>_report.md 工程报告（可整份交给 AI 或人工复核）；最近一次验收图会列进报告 1.1 节。
  导出的 .txt 在 PDMS 中按界面提示的 $M/... 路径导入。

许可
  本项目采用 MIT License，详见程序目录中的 LICENSE 文件。

运行要求
  Windows 10/11 64 位；系统自带或已安装 Microsoft Edge（或 Google Chrome）。
  不需要单独安装 Python，也不需要 WebView2。

安全软件提示
  exe 未做商业代码签名，个别杀毒软件首次运行可能提示“未知发布者/风险”，
  选择“允许运行/信任”即可；如需批量部署请联系管理员加白名单。

源码运行（开发）
  python desktop.py               启动桌面窗口
  python server.py 8765 --open    只用浏览器模式
  python build_win.py             重新打包
""" % VERSION


def main():
    os.chdir(HERE)
    assets = os.path.join(HERE, 'assets')
    icon = os.path.join(assets, 'app.ico')
    vfile = os.path.join(assets, 'version_info.txt')
    if not os.path.isfile(icon):
        subprocess.check_call([sys.executable, os.path.join('build_tools', 'make_icon.py')])
    os.makedirs(assets, exist_ok=True)
    with open(vfile, 'w', encoding='utf-8') as f:
        f.write(VERSION_INFO)

    dist = os.path.join(HERE, 'dist', NAME)
    if os.path.isdir(dist):
        shutil.rmtree(dist)
    # rebuild the AI kit zip first; it is bundled as AI_Kit/ParamCard_AI_Kit.zip inside the app
    subprocess.check_call([sys.executable, 'pack_ai_kit.py'])
    kit_zip = os.path.join('dist', 'ParamCard_AI_Kit.zip')
    # seed samples come from the shared work folder data/ (cards, detail only; out/ is output-only
    # and never bundled, so opening the app can never re-create old exports)
    work = os.path.join(HERE, 'data')
    for sub in ('cards', 'detail'):
        if not os.path.isdir(os.path.join(work, sub)):
            raise SystemExit('build input missing: %s' % os.path.join(work, sub))
    cmd = [
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed', '--noupx',
        # keep the auto-generated .spec out of the repo root so it never overwrites the
        # tracked portable ParamCard3D.spec (which uses SPECPATH-relative paths);
        # input paths are absolute because PyInstaller resolves relative ones from --specpath
        '--specpath', os.path.join(HERE, 'build'),
        '--name', NAME, '--icon', icon, '--version-file', vfile,
        '--add-data', os.path.join(HERE, 'web') + ';web',
        '--add-data', os.path.join(HERE, 'data', 'cards') + ';cards',
        '--add-data', os.path.join(HERE, 'data', 'detail') + ';detail',
        '--add-data', os.path.join(HERE, kit_zip) + ';AI_Kit',
        '--exclude-module', 'tkinter', '--exclude-module', 'unittest',
        os.path.join(HERE, 'desktop.py'),
    ]
    t0 = time.time()
    subprocess.check_call(cmd)
    exe = os.path.join(dist, NAME + '.exe')
    if not os.path.isfile(exe):
        raise SystemExit('build failed: %s not found' % exe)
    with open(os.path.join(dist, '使用说明.txt'), 'w', encoding='utf-8-sig') as f:
        f.write(USAGE_TXT)
    shutil.copyfile(os.path.join(HERE, 'LICENSE'), os.path.join(dist, 'LICENSE'))

    # zip for distribution
    zip_path = os.path.join(HERE, 'dist', '%s_%s_win64.zip' % (NAME, VERSION))
    if os.path.exists(zip_path):
        os.remove(zip_path)
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for dp, _, fns in os.walk(dist):
            for fn in fns:
                fp = os.path.join(dp, fn)
                z.write(fp, os.path.join(NAME, os.path.relpath(fp, dist)))
    total = sum(os.path.getsize(os.path.join(dp, fn)) for dp, _, fns in os.walk(dist) for fn in fns)
    print('built %s (%.1f MB) in %.0fs' % (exe, total / 1048576.0, time.time() - t0))
    print('zip   %s (%.1f MB)' % (zip_path, os.path.getsize(zip_path) / 1048576.0))


if __name__ == '__main__':
    main()
