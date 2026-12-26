# 参数卡 · 3D 预览 · PDMS Dblisting 导出程序

输入一张（或多张）设备参数卡 JSON → 程序内 3D 精细预览（含全部管口 / 定位点 / 粗模轮廓）→
核对确认 → 直接导出 PDMS 12.1 可直接 `$M/` 导入的 Dblisting `.txt`。

## 下载安装

到 [Releases](https://github.com/XIAOMEI114/ParamCard3D/releases/latest) 下载：

- `ParamCard3D_1.0.0_setup.exe` — Windows 安装包（推荐）
- `ParamCard3D_1.0.0_win64.zip` — 绿色免安装版，解压后运行 `ParamCard3D.exe`

## 许可证

[MIT License](LICENSE) © 2026 XIAOMEI114：可自由使用、修改、商用与闭源分发，保留版权声明和许可文本即可；软件按“现状”提供，不附带担保。

## 启动

| 方式 | 操作 |
|---|---|
| **桌面版（推荐）** | 双击根目录 `ParamCard3D.exe`（安装版）或 `dist\ParamCard3D\ParamCard3D.exe`（绿色版 / 本地重新打包产物）；弹出无地址栏的应用窗口，详见下文“桌面版（打包为软件）” |
| 源码桌面模式 | 在本目录执行 `python desktop.py`（与 exe 行为一致，直接跑源码） |
| 浏览器模式 | 双击 `start.bat`，或 `python server.py 8765 --open`，浏览器打开 `http://127.0.0.1:8765/` |

运行只依赖 Python 标准库（打包 exe 不需要装 Python）；Three.js r128 已放在 `web/vendor/`，离线可用。

> **项目 / 安装目录：本项目根目录**（下文未注明时，路径均相对此处）。根目录同时放安装好的程序（`ParamCard3D.exe`、`_internal\`、`unins000.*`、`使用说明.txt`）和全部源码/脚本/打包产物（`desktop.py`、`server.py`、`core\`、`web\`、`scripts\`、`installer\`、`dist\`……）；
> **唯一工作数据目录是 `data\`**（`data\cards\` 参数卡、`data\detail\` 几何库、`data\out\` 导出、`data\AI_Kit\` 规范包）：安装版、源码模式 `python desktop.py` / `python server.py`、建模脚本、校验器、打包脚本都读写这一份，不再有第二份 `cards/ detail/ out/` 副本。
> 首次运行/打包只会把样例**补缺失**到 `data\`（仅 `cards/`、`detail/`；`out/` 是纯输出目录，不内置不补种）；升级只替换程序文件，不覆盖用户数据；备份或迁移只需拷走整个 `data\`。

## 界面与操作

1. **左栏 · 参数卡**：勾选参与预览 / 导出的卡片；点名称把 JSON 载入下方编辑器（有未保存修改的卡片会标“已改”，切走再切回不会丢）。
   - 改完数值点 **应用并刷新预览**（立即生效，不写盘）；点 **保存到文件** 写回 `cards/<id>.json`；
     点 **还原** 放弃未保存修改和未应用的输入，重新读取磁盘文件。
   - **应用并刷新预览不会自动改变左侧勾选**：取消勾选的卡点应用后仍保持未勾选（不参与预览/导出，只记为“已改”，重新勾选后生效）；内容与磁盘 `cards/<id>.json` 一致（含只改了缩进/键顺序）时不标“已改”、不写覆盖；改回原样再应用会自动取消“已改”。
   - **未勾选任何参数卡时**（0 张）：`应用并刷新预览` / `保存到文件` / `还原` 全部置灰，右上角徽章显示“未选择参数卡”（不再停在“加载中…”）。
   - **载入新参数卡 (.json)**：把新卡放进 `cards/`（要求 `detail/<id>.json` 几何库存在）。
   - **属性类型**（编辑器下方、三个按钮上方）：先选后确认的实体类型切换，**默认只改选中的部件**。
     - 未选中实体时整条置灰（按钮全禁用），状态提示“未选中实体”；选中外部示意管路（不属于任何参数卡）保持置灰并说明原因。
     - 选中某个构件（部件）时亮起，标题显示“针对：部件 FR_GRATING_L4 · WBFRAME”，状态显示
       “当前：STRUCTURE 结构（仅此部件，继承整卡 STRUCTURE）”或“（仅此部件，单独设置）”。
       点 `设备` / `结构` 进入**待确认**（描边高亮），点 `确定` 才只改这个部件，其余部件与整卡默认不受影响。
     - 勾选 **改整张模型** 后，作用范围变为整卡默认类型（标题变为“针对：整张模型 …”），确定后整卡统一转型并清除所有单件覆盖；
       不勾选时永远只改当前部件。选中管口 / 定位点 / 粗模时没有独立类型，复选框强制勾选并禁用，只能改整张模型。
     - `管道` 暂置灰占位（PDMS 的 PIPE / BRANCH 导出尚未支持）；待确认时再点一次该项或点回当前类型可取消。
     - 确定后**仅更新预览 / 导出**（列表标“已改”），点“保存到文件”才写回 `cards/`；“还原”或切换选中对象会清掉待确认与提示。
2. **中间 · 3D 预览**：左键旋转 / 滚轮缩放 / 右键平移；点击任意构件、管口、定位点、粗模查看属性。
   - 工具条：斜视 / 正视 / 侧视 / 俯视；`管口`（NOZZLE 实体 + 环形标记 + 箭头）、`标注`（名称标签）、
     `定位点`（DATUM）、`粗模轮廓`（半透明橙色 = PDMS 实际会导出的粗模形状）、`坐标轴`（默认开）、`旋转`、`复位`（视角按模型包围盒精确取景，宽/扁模型的正视与俯视不再被裁边）。
   - **`坐标轴` / 方向指示**（坐标约定 x=E 东、y=U 上、z=-N 北；场景单位 m）：
     - 场景原点 `(0,0,0)`（PDMS site 坐标原点）画三轴：**E 东 红 / N 北 绿 / U 上 蓝**（带文字标签，透视到几何之上始终可见）；当前总图把钢框架西南角基础垫层中心（`data/cards/WBFRAME.json` 的 `pdms.pos_mm`，导出 DATUM `/PLATFORM_ORG`）定为 `(0,0,0)`（2026-12-26 按工程师要求整体平移，塔/锅炉随同西移 22 m 以保持总图相对位置）；
     - 选中任意构件 / 管口 / 定位点 / 粗模时，在该对象的**绝对 PDMS 位置**（右侧属性里的 POS / PDMS 绝对坐标）再画一组同向三轴，把数字 POS 映射到模型上的实际位置；
     - 画面右下角（图例上方）常驻**方向球**：独立小画布随相机旋转实时显示 E/N/U 朝向，不随“坐标轴”开关隐藏，也不会被截进验收图；
     - 取消勾选 `坐标轴` 可同时隐藏原点三轴与选中点三轴（只保留方向球）。
   - **`验收图`**：一键依次切到斜视 / 正视 / 侧视 / 俯视并隐藏管口名称标注，用画布生成 4 张 PNG（只有模型，不含界面面板），
     上传保存到 `data\out\snapshots\<卡片分组>\`（单卡为 `BHCD-600T\`，多卡为按 id 排序的 `A+B+C\`；名称固定 `iso.png` / `front.png` / `side.png` / `top.png`）。
     完成后右栏“导出”区显示保存目录、4 个下载链接与“打开导出目录”；相机位置与开关自动还原，停在拖动中途也不会影响视图。
     上传失败只在该区报错（逐张列出原因），不写坏文件、**不阻断导出**；最近一次完整生成的 4 张会随下一次导出写进工程报告 §1.1（`snapshots` 字段）。
   - 颜色：设备管口（青蓝）、起管管口（橙）、示意管路（按 DN 分色）、定位点（紫）。
3. **右栏 · 选中对象属性（可直接编辑）**：点击构件后在面板里即时改模型 / 部件属性，改完自动刷新预览并随导出生效：
   - **PDMS 类型**：这里只读显示整卡默认类型（`EQUIPMENT 设备` / `STRUCTURE 结构`）与单件覆盖数量；
     选中部件的标题标签显示它的**有效类型**（单独设置时多一个“单件”标签）。修改请用左栏“属性类型”。
     切到 STRUCTURE 时按几何自动为部件推断 `struct` 规则（竖向杆件按 宽×深 套 RHS 规格、水平杆件按梁高套 IPE 规格、薄板→PANEL）；
     含圆柱 / 旋转图元且无法成为 SCTN/PANEL 的部件会拒绝单件转 STRUCTURE。
   - **模型属性**：设备/构件名（EQUIPMENT）、位号 TAG、区域 ZONE、区域功能 ZONE FUNC、位置 POS E/N/U（mm）；
     结构卡未填 ZONE FUNC 时默认导出 `Steelwork - General`，设备卡默认 `Equipment - above grade`。
   - **部件属性**：EQUIPMENT 卡可改部件 LOD（coarse / fine / skip）；STRUCTURE 卡可改 `struct.mode`
     （auto / panel / sctn / skip）、`GTYP`（BEAM / COLUMN）、兜底规格 `default` 以及 `by_cross` / `by_depth`
     各尺寸键对应的规格（须符合规范名格式，如 `/DIN-SPEC/IPE300`，非法输入会被拒绝并回滚）。
   - 非法命名、缺失规格映射、结构几何不合法等由服务端校验拦下，错误显示在“校验与统计”并禁止导出；
     修改只是**未保存状态**（列表标“已改”、编辑器同步更新），点 **保存到文件** 才写回 `cards/`。
   - **管口快速调节（滑块）**：点选任一参数卡管口（非起管管口）后，“选中对象属性”顶部出现「快速调节」：
     方位角 0–360°（步进 1°，绕设备竖轴：0°=+E、90°=+N、180°=-E、270°=-N，半径与标高不变；管口在竖轴上时禁用）、
     标高 U（当前值 ±2000 mm，步进 5）、伸出 HEIG（步进 5 mm，>0）、接管 OD（=2×RADI，步进 5 mm，>0）、
     法兰 OD（`flange[0]`，步进 5 mm；`flange` 为 `null` 时显示“无此项”）；每行右侧保留数字框可精确输入。
     - **拖动中**：只改本地 three.js 预览（位置 / 标高 / 半径 / 长度即时跟手，不发网络请求），下方蓝条显示“临时：…（未提交）”。
     - **松手后**：写入未保存覆盖（`S.overrides[file]`）→ `/api/scene` 服务端校验并重建 → 右栏属性 / 左侧 JSON 文本 / 列表“已改”同步；
       与卡片一致时不标“已改”，点「保存到文件」才写回 `cards/`。
     - **非法值回滚**：服务端拒绝时自动回滚到操作前的状态，属性区显示 `[ERROR][规则码]`（如 `[ERROR][C-308] ... radi must be a number > 0`），
       校验状态恢复“校验通过”。**超出外形**只给黄色 `[WARN][D-180]` 警告（属性区 + “校验与统计”顶部），不阻塞、不导出错误。
     - 拖动期间左侧“应用并刷新预览”暂不可用（先松手提交）；起管管口（`external_piping_groups`）首期不做滑块，仍显示外部管路只读提示。
4. **右栏 · 校验与统计**：逐条列出参数卡与导出器预检问题（任何错误都会禁止导出）。
5. **右栏 · 导出**：两个并排按钮 **导出粗模**（次按钮） / **导出精模**（主按钮，蓝色），共用同一个确认框：
   - 先勾选“已核对参数卡与图纸 / 厂家资料一致”，两个按钮才可点；每次刷新预览确认框自动取消。
   - **导出精模**：全部非 `skip` 的 EQUIPMENT 部件逐个图元导出（BOX / CYLINDER / CONE / CTORUS），每个部件一个 SUBEQUIPMENT。
   - **导出粗模**：全部非 `skip` 的 EQUIPMENT 部件各收敛为 1 个包络体——有显式 `coarse_group` 的按 `lod.coarse_groups`
     定义（可合并为 DRUM 圆柱、烟道箱体等）；没有 `coarse_group` 的部件**各自一个外包 BOX**，不会揉进同一个 BODY 箱子。
   - 两种模式都**不改卡片配置、不改预览**（右栏统计仍按卡片当前配置）；`skip` 部件在任何模式下都不导出；
     STRUCTURE（SCTN / PANEL）不受模式影响。只勾选结构卡时按钮下方提示“仅含结构件，粗/精模结果相同”。
   - **导出预检（不写文件）**：确认框上方的独立按钮（不要求勾选确认框，只要有勾选卡片即可点）。
     并行对粗模 / 精模各跑一次 `dry_run` 导出，弹窗显示两种模式的行数 / 字节 / 元素数、各类型元素计数、
     回读自检结论与校验提示（`[ERROR][CODE]` / `[WARN][CODE] ...`，最多列 30 条），确认"确实能导出"再落盘。
   - 实际导出前服务端还会再跑一次**回读自检**（`core/listing_check.py`）：应用端 `/api/export` 先写内存再解析校验，
     不通过就拒绝写文件并返回 `[ERROR][L-xxx]` 列表（`L-101` 未知关键字、`L-102` 块不配平、`L-103` 层级非法、
     `L-104` 重名、`L-106` 尺寸非正、`L-107` DESC 非法、`L-108` 计数不符、`L-109/110` 坐标与卡片不一致 等）。
   - **文件名**：未手动改过文件名时按所选模式自动命名 `PDMS_Models_coarse.txt` / `PDMS_Models_fine.txt`（互不覆盖）；
     手改过则尊重手填名称（`/api/export` 的 `mode` 可选 `coarse` / `fine`，缺省 `card` 为按卡片配置的混合导出，供接口兼容）。
   - 结果给出本次模式（粗模 / 精模）、元素 / 行数 / 字节统计、回读自检通过标记、两个下载链接（`下载 .txt` 与 `下载工程报告`）、
     以及 PDMS 中要粘贴的 `$M/...` 导入命令；同时在 `out\` 生成同名 `_report.md` 工程报告（见下）。
   - `/api/export` 请求体：`{"files":["BHCD-600T.json",...], "filename":"xxx.txt", "mode":"coarse|fine|card", "overrides":{},
     "confirmed":true, "dry_run":false, "snapshots":["snapshots/<卡片分组>/iso.png", ...]}`（`files` 是 `data/cards/` 下的卡片文件名；`confirmed` 仅真实导出需要；
     `snapshots` 可选，是已有的验收截图相对 `out/` 路径，界面自动带上最近一次生成的 4 张，不存在或非法的项会被忽略）；
     `dry_run:true` 时不要求 `confirmed`、不写任何文件、不返回报告正文。响应关键字段：`ok, dry_run, mode, file, lines, bytes,
     elements, by_type, cards, import_cmd, readback:{ok,elements,issues}, validation:{errors,warnings,by_code,items}, report_name,
     snapshots, report（报告文件名，不是正文）, report_path, report_download, download, path`；没有任何选中卡片或内部异常时也返回 `ok:false` + `errors`（不再断开连接）。
   - `POST /api/snapshot`（验收截图）：`{"card":"BHCD-600T+WBFRAME+YQW-3500Q","name":"iso.png","png_base64":"data:image/png;base64,..."}`；
     校验分组名（字母数字 `. _ + -`，≤81 字符）、文件名（字母数字 `. _ -`，`.png`）、base64、PNG 文件头、解码后 ≤12 MB（请求体上限 24 MB → 413）；
     写入 `out/snapshots/<card>/<name>`，返回 `ok, card, file, bytes, path, dir, rel, download`；`/api/download?file=snapshots/<card>/<name>` 可下载（`image/png`，路径防穿越）。
   - **工程报告 `<out名>_report.md`**（`core/report.py`，`schema: paramcard-report/v1`）：一、回读自检 + **1.1 多视图验收截图**（本次附带的截图清单与目录；没有也说明怎么生成）；
     二、图元统计（按类型与部件）；三、设备清单；四、设备明细（部件 / 管口 / 外接管道组 / DATUM 表）；五、校验摘要（按规则码计数 + 明细）；
     六、机器可读 JSON 摘要（含 `snapshots: {dir, files}`；供 AI 或脚本直接读）。下载：`/api/download?file=xxx_report.md`（`text/markdown; charset=utf-8`）。

PDMS 侧导入：`CE /WBPLANT` → `DELETE SITE`（如旧站点存在）→ 粘贴 `$M/<out 路径>` 回车；
若弹 Error，把报错文字反馈，改卡片 / 脚本后重新导出。

## 数据与文件

| 路径 | 说明 |
|---|---|
| `data/cards/<id>.json` | 设备参数卡（equipment-card/v1）：设备信息、PDMS 命名 / 位置、部件 LOD、管口、外部示意管路 |
| `data/cards/WBFRAME.json` | 示例：由《装置土建基础详图.dwg》四层结构布置图抽取的钢框架平台（EL-0.150~+15.850，1206 精细图元，无管口）；`pdms.kind=STRUCTURE`，导出 387 SCTN + 222 PANEL + 25 EQUIPMENT（40 组 FRMW）；楼梯已按 ST-1-004-17 重建（见“钢框架楼梯”）；梁柱逐根带构件编号/截面（见“构件编号与截面”）；已按设备位号补 25 个设备支撑部件 `EQ_SPT_*`（见“设备支撑（按设备位号）”）与全部四层 25 台设备本体 `EQ_*`（见“设备本体”）；深链 `http://127.0.0.1:8765/?only=WBFRAME` 可只勾选它 |
| `data/detail/<id>.json` | 精细几何库（设备局部 three.js 坐标、m）：预览的图元来源；`BL_NOZGEOM` 等仅预览 |
| `schema/equipment-card.v1.schema.json` | 卡片 JSON Schema |
| `AI_CARD_AUTHORING.md` | **给其他 AI 读的卡片生产规范**（字段/单位/坐标/ASCII/校验/常见报错/DoD），详见“AI 产出卡片（AI Kit）” |
| `AI_PROMPT.md` | 复制给对方 AI 的开工提示词模板 |
| `core/card.py` | 读取、校验（必填/单位/ASCII/重名/管口参数/粗模配置）、坐标换算 `E=pos.E+x*1000, N=pos.N−z*1000, U=pos.U+y*1000` |
| `core/detail_check.py` | `detail/<id>.json` 几何校验（图元类型/参数/旋转正交/单位误写检测/材质白名单/部件覆盖/管口包围盒告警）；`validate_card.py` 会同时校验卡片与 detail；`nozzle_bbox_findings()` 单独产出 D-180 警告（导出校验与 `/api/scene` 预览共用，不重复实现） |
| `core/rules.py` | 校验/回读**规则码目录**：`RULES`（`code -> (severity, title)`，C-1xx…C-5xx 卡片、D-1xx 几何、L-1xx 回读）、`HINTS`、`finding()/format_findings()`、`counts_by_code()`；`python core/rules.py` 列出全部，`--markdown` 生成规范文档用的规则表 |
| `core/listing_check.py` | 导出文件**回读自检**：独立解析生成的 Dblisting txt，检查 INPUT BEGIN/FINISH 成对、END 配平、父子层级（`ALLOWED_PARENTS`）、重名（L-104）、DESC ASCII 且 1..100 字符（L-107）、尺寸正数（L-106）、计数与预期一致（L-108）、EQUIPMENT/STRU 的 POS 等于 `pdms.pos_mm`（L-109）、NOZZLE 局部 POS 等于 `t2p(pos_local_m)`（L-110）；`python -m core.listing_check [txt...]` 可单独跑 |
| `core/report.py` | 导出**工程报告**（Markdown，`schema: paramcard-report/v1`）：回读自检 + 1.1 多视图验收截图 / 图元统计 / 设备清单 / 设备明细 / 校验摘要 / 机器可读 JSON（含 `snapshots`） |
| `validate_card.py` | 命令行校验：`python validate_card.py [--json] [data/cards/X.json ...]`（无参数默认校验 `data/cards/*.json`），同时校验卡片与 detail；文本输出 `[ERROR][C-113] ...` / `[WARN][D-160] ...`；`--json` 输出 `paramcard-validation/v1`（`ok/summary/cards[].errors/warnings`）；退出码 0=全过 / 1=有错 / 2=无文件或未知选项 |
| `pack_ai_kit.py` | 打 AI Kit：`python pack_ai_kit.py` → `dist/ParamCard_AI_Kit.zip`（含规范/提示词/schema/core/validate/server/web/样例；样例从 `data/cards`、`data/detail` 读取，包内仍按 `cards/`、`detail/` 根布局） |
| `core/geom.py` | 图元包围盒、PDMS ORI 生成、数值格式 |
| `core/export_pdms.py` | 卡片 → Dblisting：粗模合并（BOX / CYLINDER）、精细部件逐图元、NOZZLE / DATUM、DESC≤100 守卫、纯 ASCII + CRLF；`build_listing(..., lod_mode='card'|'coarse'|'fine')` 支持导出时整体覆盖粗/精模；结构成员中**绕 X 轴旋转的 Box（斜梁）**走 `skewed_member_lines` → 斜向 SCTN（`POSS`/`POSE` 两端点，省略 `DRNS`/`DRNE`）；`export(cards, out, base_dir, mode, report_path, dry_run)` 校验 + 生成 + 回读自检一次完成（失败抛 `ValueError` 不落盘）；命令行：`python -m core.export_pdms [--mode card\|coarse\|fine] [--out P] [--report] [--dry-run] [--json] [cards...]`（默认写 `<data>/out/PDMS_Models_coarse.txt`，fine 为 `..._fine.txt`） |
| `core/scene.py` | 预览场景 JSON：精细图元、粗模形状、管口、定位点；跨卡片一致性检查；每台设备附 `nozzle_warnings`（来自 `detail_check.nozzle_bbox_findings` 的 D-180，UI 在滑块调参时即时显示） |
| `server.py` | 本地 HTTP 服务（仅 127.0.0.1）：`/api/state` `/api/card` `/api/scene` `/api/export` `/api/snapshot` `/api/save_card` `/api/upload` `/api/download` `/api/activate` `/api/open_out` `/api/ai_kit` `/api/open_ai_kit`（后两个：返回/在资源管理器定位工作文件夹里的 `data\AI_Kit\ParamCard_AI_Kit.zip`，`open_ai_kit` 可带 `{"dry":true}` 只解析路径）；`/api/*` 需 `X-API-Token`（`/api/download` 只读豁免），token 每次启动随机生成并注入 `index.html` 的 `window.__API_TOKEN`，`app.js` 自动带在 fetch 头里；Host 头只接受 127.0.0.1/localhost；`create_server(port, token, on_activate)` 端口占用时自动改用空闲端口；支持 `PARAMCARD_DATA` / `PARAMCARD_WEB` 改写数据/前端目录；POST 请求体上限 24 MB |
| `desktop.py` | 桌面启动器：**数据目录 = 程序/脚本同目录 `data\`**（打包版 exe 同目录、源码版脚本同目录，`--data`/`PARAMCARD_DATA` 可覆盖），首次运行把内置 `cards/detail` 样例**只补缺失**（`out` 是纯输出目录，不内置、不补种，打开程序不会往 `data\out` 里塞任何文件），每次启动把内置 `AI_Kit/ParamCard_AI_Kit.zip` 同步到 `data\AI_Kit\`；单实例互斥量（`Local\ParamCard3D_SingleInstance`，第二次启动 POST `/api/activate` 把已有窗口置前并退出；若对方正在启动或退出则重试约 6 s，对方已退出就接管互斥量）、启动本地服务、用 Edge/Chrome `--app=URL` + 独立 profile（`data/window-profile`）开无地址栏应用窗口——启动前先清理仍占用该 profile 的残留浏览器进程，并结束本工具遗留的 `python server.py ...` 预览服务（按 cmdline 含 `server.py` 且工作目录里的 `server.py` 含本项目标记识别，不动其他 Python 进程），运行期间按“属于本 profile 的可见应用窗口”判断是否打开/关闭（不看 msedge.exe 启动进程的退出），窗口关闭后清理残留浏览器进程、停服务退出；无 Edge/Chrome 时退回默认浏览器 |
| `installer/ParamCard3D.iss`、`installer/安装说明.txt` | Inno Setup 7 安装脚本 + 向导前说明页：安装 `dist/ParamCard3D/*` 到 `{autopf}\ParamCard3D`（当前用户默认 `%LOCALAPPDATA%\Programs\ParamCard3D`，无需管理员；也可自定义安装目录，例如装到项目根目录与源码合并），并把 `ParamCard_AI_Kit.zip` 放到 `{app}\data\AI_Kit\`；建开始菜单/桌面快捷方式与卸载项；简体中文向导 |
| `build_win.py` | PyInstaller 打包脚本（onedir / windowed / 图标 / 版本信息，不含 `scripts/` 的 DWG 解析依赖）→ `dist/ParamCard3D/ParamCard3D.exe` + `dist/ParamCard3D_1.0.0_win64.zip` |
| `build_tools/make_icon.py`、`assets/` | 用 Pillow 生成 `assets/app.ico`（等轴测立方体图标）与版本资源 `assets/version_info.txt` |
| `dist/` | 打包产物（构建后生成，不随仓库提交）：`ParamCard3D/`（约 24 MB，含 `_internal/` 与 `使用说明.txt`）、`ParamCard3D_1.0.0_win64.zip`（约 9.5 MB，绿色版）、**`ParamCard3D_1.0.0_setup.exe`（约 9.1 MB，安装包，含 AI 规范包）**、`ParamCard_AI_Kit.zip`（约 307 KB，AI 规范包） |
| `web/` | 前端（index.html / style.css / app.js + vendor Three.js） |
| `scripts/rebuild_stair.py` | 按 ST-1-004-17 重建 `WBFRAME` 楼梯几何（幂等，可重复运行）：删除/重生成 `FR_STAIR`、`FR_STAIR_TL1`、`FR_STAIR_TL2`、`FR_STAIR_TZ1` 四个部件的网格与卡片条目 |
| `scripts/tag_members.py` | 按材料表/构件表给 `WBFRAME` 每根梁柱回填 `code`/`sec`/`hsec` 与卡片 `by_code` 映射（幂等，可重复运行） |
| `scripts/build_eq_supports.py` | 按设备位号生成 25 个 `EQ_SPT_*` 设备支撑部件（槽钢环 / 垫块，幂等，可重复运行） |
| `scripts/build_equipments.py` | 按设备位号建设备本体 `EQ_*`（`kind=EQUIPMENT`，四层 25 台；立式 = 裙座+双封头+筒体，卧式 = 横筒+两端封头+鞍座，泵 = 泵壳+护罩+电机，T-1601A/B = 底座+箱体，幂等） |
| `data/out/` | 导出目录（**仓库与首次安装均为空**，仅留 `.gitkeep`；点击导出或「验收图」后才生成）：导出产生 `<名称>.txt` 与同名 `_report.md` 工程报告，验收图存 `snapshots/<卡片分组>/`（`iso.png` / `front.png` / `side.png` / `top.png`） |

## 卡片要点（equipment-card/v1）

- `pdms`: `site/zone/equipment/tag/func/pos_mm{E,N,U}/attrs/extra_attrs`；`pos_mm` 为设备在 PDMS 世界坐标（mm）。
- **总图原点约定（2026-12-26）**：`WBFRAME` 西南角（局部 x=0,z=0）基础垫层中心 = `E 0, N 0, U 0`（即 `PLATFORM_ORG`，垫层底面/EL 0.000）；三张卡整体平移 `E -22000 mm` 保持相对布置不变：`WBFRAME` E 0、`BHCD-600T` E -27600、`YQW-3500Q` E -17400（N/U 均 0）。
- `parts[]`: `{id, desc, lod, coarse_group}`；`lod` 是卡片默认/预览配置，导出时可被右下角按钮整体覆盖：
  - `coarse` → PDMS 中按 `coarse_group` 合并为 1 个粗模图元（见 `lod.coarse_groups`，`shape: box|cylinder`，
    可配 `size_mm` / `pos_mm` / `axis` / `diameter_mm` / `heig_mm`）；预览仍显示精细几何。
  - `fine` → PDMS 逐图元导出；`skip` → 仅预览（如 `TW_PIPING`、`BL_NOZGEOM`），任何导出模式都不会导出。
  - 导出按钮：`导出精模` = 所有非 skip 部件按 fine；`导出粗模` = 所有非 skip 部件按 coarse（无 coarse_group 的每件一箱）。
    锅炉卡（YQW-3500Q）实测：卡片混合 77 元素 / 483 行，精模 117 元素 / 752 行，粗模 48 元素 / 286 行。
- `nozzles[]`: `{name, datum, dir(+U/-U/+E/-E/+N/-N), pos_local_m[x,y,z 设备局部 m = 连接面], heig, radi, flange[OD,t], desc, func, temp, pres, use, size, basis, note}`。
  POS 为连接面（法兰面），`HEIG` 向设备内侧延伸。
- `external_piping_groups[]`: 示意管路拆成独立 EQUIPMENT（设备名 = 管径标注），各带 1 个起管管口
  （`pos_local_m` 在法兰外端面），与设备本体共用同一 `pos_mm`。

### PDMS 12.1 约束（导出器已内置）

| 约束 | 处理 |
|---|---|
| 图元无 `DESC` | 不给 BOX/CYLINDER/CONE/CTORUS 写 DESC |
| `NOZZLE` 是叶子元素、不能含图元 | 管口只写属性；法兰尺寸仅记在卡片 |
| 粗模 `DESP` 只收数值 | `extra_attrs` 写数值数组 |
| `TPRES` / `DUTY` 语法不接受 | 不导出，用 `TEMP` / `PRES` |
| 文件纯 ASCII + CRLF | 写出时强制 `ascii` + `\r\n` |
| 同层名字全库唯一 | 跨卡检查 + 导出后重名检测 |
| DESC 过长报 `Too many values given for attribute DESC` | 超过 100 字符导出前直接拒绝 |
| 图元 POS 为几何中心 | 粗模按中心输出；横向圆柱用 `ORI Y is … and Z is …` |
| `attrs` / `extra_attrs` 按行原样写进宏，未知关键字会让 PDMS 报 `CP: Syntax error` 整份中止 | 只允许 `NUMBER / USRWEIGHT / DESP / TPAR / TARE`；导出器同时保留全部行首关键字白名单，出现未知关键字直接拒绝导出 |

### 结构类卡片（pdms.kind = STRUCTURE）

- `pdms.kind: "STRUCTURE"` 时导出 **ZONE(Steelwork - General) > STRU > FRMW > SCTN / PANEL**，
  在 PDMS 里按结构类型着色（型钢蓝白/青色、板件米色），不再用 EQUIPMENT 的橙色。
- 每个 part 可带 `struct`:
  - `{"mode":"sctn","gtype":"COLUMN|BEAM","by_cross":{"300x350":"/DIN-SPEC/RHS350x350x10"},"by_depth":{"300":"/DIN-SPEC/IPE300"},"by_code":{"GL40":"/DIN-SPEC/IPE400"},"default":"/DIN-SPEC/IPE300"}`
    → 每个 box 转一根型钢 SCTN：**优先按图元 `code`（构件编号）查 `by_code`**，其次竖向按截面尺寸查 `by_cross`、水平按梁高查 `by_depth`，最后用 `default`。
  - `{"mode":"panel"}` 或 `{"mode":"auto"}` → 水平薄板转 PANEL（`auto`：厚度 ≤ 平面最小边一半当板，否则按杆件）。
  - `{"mode":"skip"}` → 仅 3D 预览，不导出到 PDMS（如 JOISTS / BRACES）。
  - 部件里只要有非 Box（圆柱/球/圆环）或**绕 X/Y/Z 以外更一般轴**旋转的图元，就无法整件转 SCTN/PANEL，导出前会被拒绝；
    **绕 X 轴旋转的 Box（楼梯斜梁 TL1）**例外：按轴向两端点导出斜 `SCTN`（POSS/POSE，靠 `by_depth` 梁高或 `default` 查规格，不写 DRNS/DRNE）；
    预览里切 STRUCTURE 时这类部件会自动设 `skip`，其余按上面规则自动生成 `struct` 配置。
- 可用规格（Sample 项目）：`/DIN-SPEC/IPE80…IPE600`、`/DIN-SPEC/RHS40x40x3.2` 等方矩管；
  截面规格路径须是项目库中真实存在的 SPCO 名，写错导入时会报 `Undefined name`。
- 示例：`WBFRAME`（335 根 SCTN + 156 块 PANEL，FRMW 按部件分 15 组）。

### 钢框架楼梯（WBFRAME，按 ST-1-004-17 重建）

由 `scripts/rebuild_stair.py` 从《装置土建基础详图.dwg》楼梯详图重建，4 层（EL-0.150→EL+15.850，层高 4000）双跑楼梯，共 4 个部件 / 144 图元：

| 部件 | 内容 | 图元 | 截面 / 尺寸（mm） |
|---|---|---|---|
| `FR_STAIR` | 踏步板 + 中间/楼层平台花纹钢板 | 96 Box（h=5） | 踏面 260×11=2860、级高 166.67；梯段宽 1075 / 1100，梯井 100；中间平台 1200、楼层平台 1815+125；导出为 PANEL（5 mm） |
| `FR_STAIR_TL1` | 梯段斜梁（每跑两侧各 1 根，4 层共 16 根） | 16 旋转 Box | `[22a` 槽钢：高 220 × 宽 77 × 长 3397，倾角 32.66°；导出为斜 SCTN |
| `FR_STAIR_TL2` | 平台梁（每层中间平台、楼层平台各 1 边梁 + 2 侧梁，共 24 根） | 24 Box | `HN250×125×6×9`：高 250 × 宽 125；导出为 SCTN（BEAM） |
| `FR_STAIR_TZ1` | 梯柱（每层中间平台内角 2 根，共 8 根） | 8 Box | `HW200×200×8×12`：200×200，首层高 2195，标准层高 2395；导出为 SCTN（COLUMN） |

- 模型坐标：楼梯间位于 x 12.100~14.375（C-D 轴 2450）、z 0~-6.0（1-2 轴 6000）；`y=0.6` 为首层起步面（EL-0.150），楼层平台面 `y=4.6/8.6/12.6/16.6`、中间平台面 `y=2.6/6.6/10.6/14.6`。
- 平面布置：梯段投影 2985（起步收口 125 + 11×260）+ 中间平台 1200（靠 1 轴 / z=0）+ 楼层平台 1815+125（靠 2 轴 / z=-6）；第一跑沿 C 轴侧（z 上行至中间平台），第二跑沿 D 轴侧（-z 上行至楼层）。
- **PDMS 规格近似**：项目库 DIN-SPEC 没有国标型钢，卡片暂按 `TL1→/DIN-SPEC/IPE240`、`TL2→/DIN-SPEC/IPE240`、`TZ1→/DIN-SPEC/RHS300x300x10` 近似（真实截面写在部件 `desc`），待确认项目有对应 SPEC 库后在卡片 `struct` 中替换即可。
### 构件编号与截面（WBFRAME，材料表逐根规格匹配）

`scripts/tag_members.py` 按《装置土建基础详图.dwg》的材料表 / 构件表，把 `detail/WBFRAME.json` 里每根梁柱标注 `code`（构件编号）、`sec`（真实国标截面）和 `hsec`（H 型钢预览参数）：

| 编号 | 截面（Q235B） | 出处 | PDMS 规格（暂用已实测的 DIN-SPEC，待项目有国标库再换） |
|---|---|---|---|
| GL40 | HN400×200×8×13 | 材料表 EL+3.850~15.850 | `/DIN-SPEC/IPE400` |
| GL40a | H400×300×10×16 | 材料表 EL+15.850 | `/DIN-SPEC/IPE400` |
| GL30 | HN300×150×6.5×9 | 材料表 | `/DIN-SPEC/IPE300` |
| GL25 | HN250×125×6×9 | 材料表 / 构件表 | `/DIN-SPEC/IPE240` |
| GL20 | HN200×100×8×12 | 构件表 / EL+7.850 平面 | `/DIN-SPEC/IPE200` |
| GKZ1 | 箱型 300×350×16×16（6 根） | 钢柱平面布置图 / 顶部材料表 | `/DIN-SPEC/RHS350x350x10` |
| GKZ2 | 箱型 300×300×14×14（2 根） | 同上 | `/DIN-SPEC/RHS300x300x10` |
| TL1 | `[22a` 槽钢 | 楼梯材料表 / ST-1-004-17 | `/DIN-SPEC/IPE240` |
| TL2 | HN250×125×6×9 | 同上 | `/DIN-SPEC/IPE240` |
| TZ1 | HW200×200×8×12 | 同上 | `/DIN-SPEC/RHS300x300x10` |

- 判定依据：梁的截面外廓（深度 `h`、翼缘宽 = 平面短边 `d`）原本就按实际截面建模，与截面表 1:1 对应，故逐根按 `(h, 翼缘宽)` 回填编号；`GKZ1/GKZ2` 按柱截面 300×350 / 300×300 区分（6+2 与材料表一致）。
- 导出：卡片的 `struct.by_code` 优先于 `by_depth / by_cross`，所以以后拿到项目国标 SPEC 名称，只改 `by_code` 即可逐编号换规格；几何导出未变（仍是 335 SCTN + 156 PANEL），只有部件 `DESC` 换成了带编号/截面的说明。
- 预览：带 `hsec` 的型钢梁按 **H 型钢断面**（上下翼缘 + 腹板）绘制而非实心 Box；右侧属性面板显示选中图元的 `构件编号 / 截面规格`，如 `GL40 · HN400x200x8x13`。导出/PDMS 仍按 1 根 SCTN 处理（预览细分不影响导出）。
- 核对结果（模型按截面识别 vs 材料表合计）：

  | 层 | GL40 | GL40a | GL30 | GL25 | GL20 | 其他短件 | 材料表合计 |
  |---|---|---|---|---|---|---|---|
  | L1 (EL+3.850) | 9 / 9 | – | 19 / 13 | 4 / – | 1 / – | – | 22 |
  | L2 (EL+7.850) | 8 / 8 | – | 7 / 6 | 8 / 14 | 2 / – | – | 28 |
  | L3 (EL+11.850) | 10 / 9 | – | 8 / 10 | 2 / 4 | 5 / – | 12 | 23 |
  | L4 (EL+15.850) | 9 / 7 | 7 / 7 | 14 / 12 | 3 / 2 | – / – | 7 | 28 |

  “/”前为模型数量、后为材料表数量。材料表本身标“仅供参考”，且只列部分梁；**差异较大的 GL30/GL25 及 19 个未编号短件**（集中在楼梯口、洞口边，h=200、宽 50~80 的 0.3~1.3 m 小件）需工程师确认是否另属次梁/设备支座梁，确认后再补 `by_code`。`FR_JOISTS`（418 根示意 100×50 次梁）和 `FR_BRACES`（38 根支撑）仍为 `skip`，未参与导出。

- 未建：节点板 / 高强螺栓 / 起步预埋件 YMJ1 / 花纹钢板折边 / 平台分格加劲；原 `FR_RAILING`（平台周边栏杆）保持不变。
- AI 产出的设备卡若实际是整件钢结构，不必改 JSON：在预览里选中任意构件 / 管口 / 定位点，在左栏勾选“改整张模型”并选 `结构` 点 `确定`，
  系统自动推断 `struct` 规则并按结构层级预览 / 导出；“保存到文件”写回卡片。
- **部件级类型覆盖（`parts[].kind`）与混合导出**：
  - 每个部件可选 `kind: "EQUIPMENT" | "STRUCTURE"`，缺省继承整卡 `pdms.kind`；左栏默认只改选中部件。
  - **结构卡里有部件改为 EQUIPMENT**：主 `STRU` 跳过该部件，另在同 ZONE 下导出独立设备
    `NEW EQUIPMENT /<EQ>_<PART>` + `SUBEQUIPMENT /<PART>_SUB` + 该部件的精细图元 BOX（橙色）；
    例：WBFRAME 的 `FR_GRATING_L4` 改设备 → 主结构剩 335 SCTN + 147 PANEL，另加 1 台设备 / 9 个 BOX。
  - **设备卡里有部件改为 STRUCTURE**：主 `EQUIPMENT` 跳过该部件，另在同 ZONE 下导出 `NEW STRU /<EQ>_ST`（FRMW / SCTN / PANEL）；
    例：冷却塔 `TW_CASING` 改结构 → 设备仍在，另加 STRU `/TOWER_ST`。
  - 混合导出里的额外名字（`<EQ>_<PART>`、`<PART>_SUB`、`<EQ>_ST`）参与卡片/全局重名校验；
    结构覆盖部件必须有可用的 `struct` 规则（`auto / sctn / panel`，不能是 `skip`）。
  - 图例中该类模型会标 `EQUIPMENT + STRUCTURE ×1`，按 `window.__pc`/右侧标题的“单件”可定位到具体部件。
  - “确定”后仅预览生效，点“保存到文件”才写入 `cards/`；`管道` 暂为置灰占位（导出器仅支持 EQUIPMENT / STRUCTURE）。

## 设备支撑（按设备位号，ST-1-004 设备支座/基座详图）

`scripts/build_eq_supports.py` 按《装置土建基础详图.dwg》的 4 张设备平面布置图（EL+3.850 -03 / +7.850 -04 / +11.850 -05 / +15.850 -06）量取设备中心，按设备支座详图（-03、-05）与基座详图（-14、-07）给每个位号建 1 个部件 `EQ_SPT_<位号>`（共 25 个部件 / 118 图元），坐落在梁顶（= 楼层结构面 y = 4.6 / 8.6 / 12.6 / 16.6）：

| 位号 | 楼层 | 中心 (x, z) m | 支撑形式（简化） | 详图 |
|---|---|---|---|---|
| P-1401A/B/C | L1 | 2.45 / 1.85 / 1.25, -1.55 | `[20a` 槽钢环 290×400 + 5mm 顶板 | -03 |
| P-1202A/B | L1 | 7.20 / 6.40, -4.90 | `[20a` 槽钢环 290×500 + 5mm 顶板 | -03 |
| P-1601A/B/C | L3 | 10.70 / 9.30 / 7.90, -4.00 | `[20a` 槽钢环 620×800 + 5mm 顶板 | -05 |
| T-1401 | L1 | 3.02, -0.90 | 4× 垫块 290×290×131 | -14 |
| V-1502 | L1 | 4.90, -1.10 | 槽钢环 2100×2000 + 4 角垫块 | -14 |
| V-1301A / V-1301B | L1 | 7.55 / 10.05, -1.25 | 2× 垫块 290×290×131 | -14 |
| V-1202 | L1 | 7.20, -4.25 | 槽钢环 1900×1900 + 4 角垫块 | -14 |
| V-1101 | L1 | 2.35, -4.85 | 槽钢环 1800×1800 + 4 角垫块 | -14 |
| V-1204 | L1 | 4.75, -4.85 | 4× 垫块 290×290×131 | -14 |
| E-1501 | L1 | 8.63, -5.20 | 2× 垫块 290×290×131 | -14 |
| E-1103 | L1 | 3.65, -5.75 | 1× 垫块 317×200×131 | -14 |
| E-1105 / E-1104 | L2 | 1.55 / 3.75, -2.98 | 4× 垫块 290×290×131（960×960 布置） | -14 |
| E-1201 | L2 | 8.95, -5.60 | 1× 垫块 310×150×131 | -14 |
| E-1106 | L3 | 1.60, -3.59 | 4× 垫块 290×290×131（960×960 布置） | -14 |
| E-1102 | L4 | 1.30, -3.90 | 槽钢环 1080×2000 | -14 |
| F-1401 | L4 | 3.81, -3.63 | 2× 垫块 100×150×131（间距 600） | -14 |
| T-1601A | L4 | 垫块列 x = 8.80 / 10.19 / 11.60 | 12× 垫块 290×290×131（4 排 z = -1.45 / -2.57 / -3.58 / -5.70） | -07 |
| T-1601B | L4 | 垫块列 x = 6.00 / 7.41 | 8× 垫块 290×290×131（同上 4 排） | -07 |

- 简化规则：槽钢环按 4 根 `[20a`（73×200）Box 围成外框 + 顶面 5mm 花纹板（薄 Box → PANEL）；垫块按高 131mm 的 Box（10mm 钢板焊成，含 M20 锚栓/2-φ24 孔的做法不建）；不建锚栓、焊缝、二次灌浆。
- 导出：部件 `struct.mode=auto`——槽钢/薄垫块按深度 200/131/150 走 `by_depth` → `/DIN-SPEC/IPE200` 近似，见方垫块（≥269mm）与 5mm 顶板自动成 `PANEL`；`FRMW /EQ_SPT_<位号>`，DESC 带位号与详图号（≤100 字符）。WBFRAME 单独导出：387 SCTN + 222 PANEL + 40 FRMW（10083 行），三卡各模式无重名。
- 说明：设备中心由平面图设备轮廓圆心量取（轴线 A/B/C/D = x 0/6/12/14.45 m，1/2 = z 0/-6 m）；垫块排列、角垫块位置按详图示意简化，设备平面上的设备外形本身仍未建模（塔/锅炉两张设备卡另算）。
- T-1601A/B 的 5 列 GL40a 支承梁已在 `FR_BEAMS_L4` 中，`EQ_SPT_T1601A/B` 只补梁上垫块。
- 位置校正（2026-12-24 建设备本体时按平面轮廓实测）：E-1102 槽钢环中心由估计的 (1.30, -3.90) 改为 (1.30, -2.955)；E-1106 垫块组中心 (1.60, -3.59) → (1.525, -3.80)；P-1601A/B/C 支撑中心 z = -4.00 → -4.30（钢板/泵撬块实际中心）。

## 设备本体（四层 25 台，示意）

`scripts/build_equipments.py` 按位号给 WBFRAME 加 `EQ_<位号>` 部件（`kind=EQUIPMENT`、`lod=fine`）：主 `STRU` 跳过这些部件，导出时另起 `NEW EQUIPMENT /PLATFORM_EQ_<位号>` + `SUBEQUIPMENT /EQ_<位号>_SUB` + 图元（不影响 387 SCTN / 222 PANEL / 40 FRMW）。

- 平面尺寸/中心由 ST-1-004-03/04/05/06 四张设备平面布置图轮廓量取；底面自动坐在 `EQ_SPT_<位号>` 支撑顶面（垫块顶 / 槽钢环顶板 / 环+角垫块）。高度、裙座、封头深度图上无，为示意值，每个 DESC 带 `SCHEMATIC`，集中写在 `build_equipments.py` 的 `EQUIP` 表里，改数重跑即可。
- 形态：
  - 立式 = 裙座 Cylinder + 上下封头各 2 段 Cylinder（`rt/rb` 渐变 → PDMS `CONE`）+ 筒体 Cylinder；
  - 卧式 = 筒体 Cylinder 沿 z（`rot=RZ`）或 x（`rot=RX`）横放 + 两端各 2 段封头（→ CONE）+ 鞍座 Box（按支撑垫块位置）；
  - 泵 = 泵壳 Box + 出口短节 Cylinder + 联轴器护罩 Box + 电机 Box；
  - 成组箱式机组（T-1601A/B）= 底座 Box + 箱体 Box。

| 楼层 | 位号 | 中心 (x, z) m | 形态（示意 D/L/H mm） | 支撑顶 | 图元 |
|---|---|---|---|---|---|
| EL+3.850 | P-1401A/B/C | 2.45 / 1.85 / 1.25, -1.55 | 泵 + 电机，撬块 290×400 | 4.805 | 各 4 |
| EL+3.850 | P-1202A/B | 7.20 / 6.40, -4.90 | 泵 + 电机，撬块 290×500 | 4.805 | 各 4 |
| EL+3.850 | T-1401 | 3.02, -0.90 | 立式塔 D440×H2400，裙座 350 | 4.731 | 6 |
| EL+3.850 | V-1502 / V-1101 | 4.90, -1.10 / 2.35, -4.85 | 立式 D1400×H2600，裙座 350 + 4 耳座板 | 4.931 | 各 10 |
| EL+3.850 | V-1202 | 7.20, -4.25 | 立式 D1600×H2900，裙座 850，抬高 220（让开 P-1202A/B） | 4.931 | 10 |
| EL+3.850 | V-1204 | 4.75, -4.85 | 立式 D1200×H2200，裙座 350 | 4.731 | 6 |
| EL+3.850 | V-1301A/B | 7.55 / 10.05, -1.25 | 立式 D900×H2100，裙座 300 | 4.731 | 各 6 |
| EL+3.850 | E-1501 / E-1103 | 8.63, -5.20 / 3.65, -5.75 | 立式换热器 D420×H1500，裙座 350 | 4.731 | 各 6 |
| EL+7.850 | E-1105 / E-1104 | 1.55 / 3.75, -2.98 | 卧式沿 z，D1100×总长 1520（筒体 1120 + 封头 200），2 鞍座 | 8.731 | 各 7 |
| EL+7.850 | E-1201 | 8.95, -5.60 | 立式 D580×H1200，裙座 250 | 8.731 | 6 |
| EL+11.850 | E-1106 | 1.525, -3.80 | 卧式沿 x，D1000×总长 1520，2 鞍座 | 12.731 | 7 |
| EL+11.850 | P-1601A/B/C | 10.70 / 9.30 / 7.90, -4.30 | 泵 + 电机，撬块 620×800 | 12.805 | 各 4 |
| EL+15.850 | E-1102 | 1.30, -2.955 | 卧式沿 z，D1320×总长 5620（筒体 4420 + 封头 600×2），2 鞍座 | 16.800（槽钢环顶） | 7 |
| EL+15.850 | F-1401 | 3.81, -3.63 | 小型卧式过滤器 D620×总长 1090（筒体 750 + 封头 170×2） | 16.731 | 5 |
| EL+15.850 | T-1601B / T-1601A | 7.32 / 10.02, -3.50 | 箱式机组 2590×4540×H2200（平面外框量取） | 16.731 | 各 2 |

- 合计 25 个部件 / 141 图元（48 BOX + 33 CYLINDER + 60 CONE）；WBFRAME 67 部件 / 1206 图元；单独导出 `out/WBFRAME_WithEquipment.txt` = 11269 行：387 SCTN + 222 PANEL + 40 FRMW + 25 EQUIPMENT + 25 SUBEQUIPMENT，无重名；三卡 card/coarse/fine = 2210 / 1959 / 2348 个元素，无重名。
- 预览材质：`eqshell`（筒体/箱体）/ `eqhead`（封头）/ `eqskirt`（裙座、耳座、支墩、鞍座、底座）/ `pumpcase`（泵壳）/ `motor`（电机）。
- 简化：不建管口、法兰、人孔、接管、液位计、梯子平台、保温、风机等细部；高度/裙座/封头为示意；V-1202 抬高与裙座加高是为了避开下方泵（图上设备与泵投影重叠处）；T-1601A/B 按平面外框建成同尺寸箱体（图上未表达内部构造与高度）。

## 桌面版（打包为软件）

`dist\ParamCard3D\ParamCard3D.exe` 双击即用，给现场工程师的形态：一个无地址栏、无标签页的独立窗口（标题 = 设备参数卡 · 3D 预览与 PDMS Dblisting 导出），关窗即退出。

**启动流程（`desktop.py`）**
0. 自动清理（每次启动，无需手动）：结束本工具遗留的 `python server.py ...` 预览服务（它们会占着 8765 并留下旧界面；只命中 cmdline 含 `server.py` 且进程工作目录内的 `server.py` 带本项目标记的 Python 进程），再在打开窗口前结束仍占用 `data\window-profile` 的 msedge/chrome 进程；清理结果写 `desktop.log`（`cleaned leftover preview server(s)` / `cleaned leftover browser process(es)`）。
1. 数据目录（程序工作文件夹）：`--data DIR` > 环境变量 `PARAMCARD_DATA` > **打包/安装版 = 同目录 exe 的 `data\`，源码运行 `python desktop.py` = 同目录脚本的 `data\`**（合并安装时即项目根目录下的 `data\`）。首次运行把内置 `cards/ detail/` 样例**仅复制缺失文件**到数据目录（不覆盖已有）；`out/` 只作为导出目录，不内置也不补种（打开程序不会再生成任何文件，删空后保持为空）；之后所有编辑、导出都写这里；升级只换程序文件。每次启动把内置 `AI_Kit\ParamCard_AI_Kit.zip` 同步到 `data\AI_Kit\`（大小不同才覆盖，`data\AI_Kit` 是只读分发物不是用户数据）。`data\desktop.log` 记录启动、窗口命令、关闭与异常。
2. 单实例：命名互斥量 `Local\ParamCard3D_SingleInstance`；再次双击读 `data/instance.json`（含端口与 token）POST `/api/activate`，由运行中的实例 `EnumWindows` 找到标题匹配的 Chrome 应用窗口并 `SetForegroundWindow` 置前，第二次进程约 0.4 s 退出。若对方还在启动（尚未写 `instance.json`）或正在退出，会在 6 s 内每 0.25 s 重试；`/api/activate` 只有在真的把窗口置前时才返回 `activated: true`，重试期间对方退出则第二个进程接管互斥量正常启动，不会删除别人的 `instance.json`。
3. 服务：`server.create_server(8765, token=随机)`；**8765 被占用时自动改用系统分配的空闲端口**（`allow_reuse_address=False`，否则 Windows 下 SO_REUSEADDR 会让两个进程同时绑 8765），页面 URL 与注入的 token 随实际端口。只监听 `127.0.0.1`。
4. 窗口：找系统的 Edge（`Program Files (x86)/Microsoft/Edge/Application/msedge.exe` 等）或 Chrome，用 `--app=<url> --user-data-dir=<data>/window-profile` 加 `--no-first-run --disable-sync --disable-features=msEdgeOnRamp,msEdgeSyncPromo,...` 启动——无地址栏/标签页，专用 profile 与用户日常浏览器隔离，不出现同步/首次运行弹窗。**窗口生命周期不看 `msedge.exe` 启动进程**（Edge 发现同 profile 已有进程时会把 URL 交给旧进程并立刻以 0 退出，若据此停服务，窗口就会显示“127.0.0.1 拒绝连接”）：启动前先结束仍占用 `window-profile` 的残留 msedge/chrome 进程，运行中按 `EnumWindows` 里属于本 profile 的可见 `Chrome_WidgetWin` 窗口判断——窗口出现后一直保持服务，直到窗口消失才停服务退出，并再次清理该 profile 的残留进程。找不到 Edge/Chrome 才退回默认浏览器（此时服务会一直运行，直到进程被结束）。
5. 接口鉴权：每次启动生成 `X-API-Token`，注入首页 `window.__API_TOKEN`，`app.js` 顶层包装 `fetch` 自动带头；`/api/download` GET 只读豁免；Host 头必须是 `127.0.0.1` / `localhost`。
6. 导出结果区显示 **下载**（浏览器默认下载目录）与 **打开导出目录**（`POST /api/open_out` → 服务端 `os.startfile(out)` 打开资源管理器），下一行是 `$M/...` 导入命令。
7. **AI 规范包定位入口**：窗口右上角「AI 规范包」按钮（`#btn-open-aikit`）→ `POST /api/open_ai_kit` → 服务端 `explorer.exe /select,"<data>\AI_Kit\ParamCard_AI_Kit.zip"` 在资源管理器打开并选中该压缩包；顶栏显示 `已定位：<完整路径>` 或失败原因。接口 `/api/ai_kit` 可只查询路径（不打开资源管理器）。

**为什么不用内嵌 WebView2（pywebview）**：先按 pywebview 6.2.1 + 系统 WebView2 Runtime 实测过，窗口窗框正常但内容全白、`shown` 事件不触发、`evaluate_js` 报 `Main window failed to start`、DevTools 端口无响应（实测环境 Win11 + WebView2 159）；排查成本高且换机器结果不确定，因此弃用该依赖，改用系统 Edge 的 `--app` 应用窗口（同样无地址栏，且所有 Win10/11 都有 Edge）。以后若要再试 WebView2，可在 `desktop.py` 里加回可选分支，不影响现有链路。

**构建**：在项目根目录执行 `python build_win.py`（需 `pip install pyinstaller pillow`，图标缺失时自动生成；约 20 s）会先自动跑 `pack_ai_kit.py` 再把 `ParamCard_AI_Kit.zip` 以 `AI_Kit/ParamCard_AI_Kit.zip` 打进 `_internal`，**样例只从 `data/cards`、`data/detail` 打进包内 `cards/`、`detail/`**（`data/out` 是纯输出目录，不打包、不补种），产出 `dist/ParamCard3D/`（PyInstaller onedir + windowed + 图标 + 版本信息，无 UPX）+ `dist/ParamCard3D_1.0.0_win64.zip`（含 `使用说明.txt`，绿色便携版）。包内只有 `desktop.py / server.py / core/ / web/ / cards/ / detail/ / AI_Kit/`；`scripts/` 里依赖 `aspose.cad`、`ezdxf`、`PIL` 的 DWG 解析脚本与 `backup/`、`schema/` 都不进包。已用全新数据目录验证 exe：种子复制（`cards/`、`detail/`，`out/` 仅建空目录）、token 注入与未授权 403、窗口渲染、8765 被占自动换端口（13515）、第二实例置前、关窗退出并清理 `instance.json`。

**安装包（Setup，`dist/ParamCard3D_1.0.0_setup.exe`，约 9.1 MB）**
- 制作：Inno Setup 7.1.1（`winget install JRSoftware.InnoSetup.7`，装在 `%LOCALAPPDATA%\Programs\Inno Setup 7`）→ `cd installer && "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" ParamCard3D.iss`；脚本 `installer/ParamCard3D.iss`，向导前说明页 `installer/安装说明.txt`（UTF-8 with BOM），简体中文官方语言文件 `compiler:Languages\ChineseSimplified.isl`，`lzma2/max` 固实压缩。
- 行为：当前用户安装（`PrivilegesRequired=lowest`，不弹 UAC），默认目录 `%LOCALAPPDATA%\Programs\ParamCard3D`（也可自定义为项目根目录，与源码/数据合并；升级 setup 默认沿用已安装目录）；安装 `ParamCard3D.exe`/`_internal`/`使用说明.txt`，并把 **`ParamCard_AI_Kit.zip` 放到 `{app}\data\AI_Kit\ParamCard_AI_Kit.zip`**（程序工作文件夹，装完即可见，不用先启动）；同时建 `data\cards|detail|out`（`uninsneveruninstall`，卸载不删用户数据）；开始菜单「设备参数卡 3D 预览」「程序工作文件夹（含 AI 规范包）」「卸载 …」+ 可选桌面快捷方式；完成页可勾选「立即启动」。卸载只删安装文件（含 `data\AI_Kit\ParamCard_AI_Kit.zip`），保留用户卡片/导出。
- 实测：双击向导安装到默认目录 → 文件齐全、`data\AI_Kit\ParamCard_AI_Kit.zip` 约 307 KB 存在、桌面与开始菜单快捷方式存在；启动后补种 `data\cards`、`data\detail`（`data\out` 保持为空目录）；`GET /api/ai_kit`、`POST /api/open_ai_kit {"dry":true}` 返回工作文件夹 zip 路径，无 token 仍 403。
- 注意：Git Bash 里调用 Setup 时 `/VERYSILENT` 这类参数会被 MSYS 当路径转换，静默安装请用 `cmd //c "dist\\ParamCard3D_1.0.0_setup.exe /VERYSILENT ..."` 或 `MSYS_NO_PATHCONV=1`；Inno 用 `AppId` 识别同一应用，重复运行 setup 会按升级/维护处理（`UsePreviousAppDir` 默认沿用旧目录）。

**运行要求与提醒**
- Windows 10/11 64 位 + 系统自带 Edge（或 Chrome）；不需要 Python，也不需要 WebView2。
- exe 未做商业代码签名：360 / 火绒 / Defender 首次运行可能提示“未知发布者 / 风险”，选择允许即可；批量部署建议管理员加白名单；不建议再用 UPX 或单文件模式（更容易误报）。
- 首次打开某个 profile 若仍弹出 Edge 的引导页，关掉即可，之后不再出现（flags 已禁用同步与 onramp）；介意可改用 `--browser` 源码模式或浏览器模式。
- 语言/数据：界面中文；一个工作文件夹 `data\`（安装版 = 安装目录\data）对应一份 `cards/detail/out/AI_Kit`，拷走整个 `data\` 即备份全部工作数据。

## AI 产出卡片（AI Kit）

- 目的：让别人电脑上的 AI（没有本工具环境）也能按统一规范产出 `cards/<ID>.json` + `detail/<ID>.json`。**是一份规范 + 可执行校验 + 样例，不只是规范文档**。
- 分发：`python pack_ai_kit.py` → `dist/ParamCard_AI_Kit.zip`（约 307 KB，28 个条目）：`AI_CARD_AUTHORING.md`（规范 + 规则码表）、`AI_PROMPT.md`（提示词模板）、`schema/`、`core/`（含 `card` / `detail_check` / `rules` / `export_pdms` / `listing_check` / `report` / `geom` / `scene`）、`validate_card.py`、`server.py`、`start.bat`、`web/`（含 three.js，可预览）、三套完整样例 `cards/` + `detail/`、空的 `out/`。对方只需 Python 3 标准库。
- 安装版内置：安装包把 zip 装到程序工作文件夹 `data\AI_Kit\ParamCard_AI_Kit.zip`（装完即存在），启动后界面右上角「AI 规范包」按钮（`POST /api/open_ai_kit`）在资源管理器中定位它；每次启动若 zip 大小变化会自动同步为当前版本内置的 zip。绿色版/源码目录下同样可用（找不到 `data\AI_Kit` 时回退 `_internal\AI_Kit` 或 `dist\`）。
- 流程：对方解压 → 把 `AI_PROMPT.md` 的提示词和设备资料交给其 AI → AI 先读 `AI_CARD_AUTHORING.md` → 写两个 JSON → 跑 `python validate_card.py cards/<ID>.json` 到 0 ERROR（可 `python server.py 8765 --open` 看预览）→ 回传两个 JSON 拷进本机 `data\cards\`、`data\detail\`（名字冲突按 `core/scene.py:set_errors` 的处理）。
- 校验升级：`validate_card.py` 现在同时校验 detail：图元类型（`Cone` 直接报错，必须 `Cylinder` 的 rt/rb）、参数是否为正数/齐全、`rot` 是否正交且 det=+1、坐标是否把 mm 当 m、材质是否在白名单（warning）、每个部件是否有网格、管口是否在设备包围盒附近（warning）。**所有错误/警告都带稳定规则码**（`[ERROR][C-113] ...`；`--json` 输出 `paramcard-validation/v1`），`AI_CARD_AUTHORING.md §9` 有完整规则表（由 `python core/rules.py --markdown` 生成）。
- 导出侧（M1 新增）：导出前自动**回读自检**（`core/listing_check.py`，L-1xx），通过后同时写出 `<out名>_report.md` 工程报告（`core/report.py`）；界面新增**导出预检**按钮；命令行可用 `python -m core.export_pdms --dry-run [--report] [--json]` 与 `python -m core.listing_check`。
- 验收截图（M2 新增）：界面工具条 **`验收图`** 按钮依次生成斜视 / 正视 / 侧视 / 俯视 4 张 PNG（隐藏标注、仅画布、不含界面），存到 `data\out\snapshots\<卡片分组>\`（`iso/front/side/top.png`）；`POST /api/snapshot` 校验文件名 / PNG 头 / ≤12 MB，`/api/download?file=snapshots/...` 可取回；最近一次截图随导出写进工程报告 §1.1 与 JSON 摘要 `snapshots`。视角取景改为按包围盒八角点精确适配水平+垂直视场，宽/扁模型不再裁边。
- 坐标轴（2026-12-25 追加）：工具条新增 `坐标轴` 开关（默认开）；场景原点 E(东·红)/N(北·绿)/U(上·蓝) 三轴带 `E 东` 等标签；选中对象时在其绝对 POS 处显示同向三轴（`depthTest:false` 透视显示，贴墙不消失）；右下角独立 WebGL 画布方向球随相机同步旋转（E/N/U，不进入验收图）。颜色约定与场景坐标 `x=E, y=U, z=-N` 一致。
- 样例自检：`python validate_card.py` → `3/3 cards valid`（BHCD-600T / YQW-3500Q / WBFRAME）；两条 `[WARN][D-160]` 是 detail-only 装饰件（`TW_PIPING` 28 个、`BL_NOZGEOM` 34 个网格）仅预览不导出。
- 规范要点：卡片 mm / detail m；名称 `[A-Z0-9_]+`；`desc/func` ASCII 且不含单引号；`desc` ≤ 90 字符；`pdms.attrs` 首词白名单 `NUMBER/USRWEIGHT/DESP/TPAR/TARE`；示意尺寸 `basis: "示意·待核"`；量规示例 `TK-001`（见规范 §6，已实测 0 ERROR 通过）。
- 限制：detail 仍是手写/生成几何，没有参数化自动建模；其他人的 AI 若只看文字资料，尺寸多半只能到“示意”级。

## 目录结构（项目根目录）

```
项目根目录\
  ParamCard3D.exe, _internal\, unins000.*, 使用说明.txt   已安装程序（安装包产物，升级会替换）
  data\                     唯一工作数据（安装版与源码共用；备份/迁移拷这个）
    cards\, detail\, out\    参数卡 / 几何库 / 导出 txt
    AI_Kit\ParamCard_AI_Kit.zip   给其他电脑 AI 的规范包（界面“AI 规范包”按钮定位）
    window-profile\, desktop.log, instance.json   桌面窗口配置与运行日志
  desktop.py server.py core\ web\       运行源码（python desktop.py 可直接跑）
  scripts\                   WBFRAME 建模/标注脚本（rebuild_stair / build_equipments / build_eq_supports / tag_members）
  build_win.py pack_ai_kit.py validate_card.py start.bat
  installer\ParamCard3D.iss  build_tools\make_icon.py  assets\  schema\
  dist\                      打包产物（绿色版目录/zip、setup、AI Kit zip）
  backup\                    历史备份（含迁移前的源码快照）
  README.md  AI_CARD_AUTHORING.md  AI_PROMPT.md  LICENSE
```

重建流程：改源码 → `python validate_card.py` → `python build_win.py` → `cd installer && "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" ParamCard3D.iss` → 运行 `dist\ParamCard3D_1.0.0_setup.exe` 升级（会保留 `data\`）。

## 限制与下一步

- **新设备类型**需要先有 `detail/<id>.json` 精细几何库（由图纸 / 示意图抽取）才能预览；
  参数化模板（按卡片尺寸自动拼几何）是下一步。
- 管口坐标、标高目前来自图面示意重建，正式下料前须按厂家管口方位图 / 基础图核对
  （卡片 `source.note` 字段已注明）。
- WBFRAME 楼梯已按图重做，但**斜梁 TL1 的斜向 SCTN（省略 DRNS/DRNE）尚未在 PDMS 12.1 实测**；
  `out/WBFRAME_Stair.txt` 可先测试整卡导入，若 PDMS 报错请把原文反馈（可临时把 `FR_STAIR_TL1` 的 `struct.mode` 改 `skip` 跳过斜梁再导）。
- WBFRAME 梁柱已按材料表/构件表逐根标注编号与真实截面（见“构件编号与截面”）；`by_code` 暂映射到已实测的 DIN-SPEC，等确认项目有国标 HN/HW/箱型 SPEC 库后替换；GL30/GL25 数量差、19 个未编号短件与 `FR_JOISTS` 截面待工程师核对。
- 设备支撑已按设备位号建 25 个 `EQ_SPT_*` 部件（见“设备支撑”），为简化模型（槽钢环 + 垫块，不建锚栓/焊缝/节点板、角垫块按轴向放置、垫块数量按详图示意）；槽钢环与垫块在 PDMS 暂按 `/DIN-SPEC/IPE200` 近似（见方垫块/顶板走 PANEL），待工程师确认后调整；E-1102 槽钢环中心、V-1301A/B 垫块数量、E-1104/E-1105/E-1106 垫块排布是按平面位置与详图示意取值，下料前需核对；T-1601A/B 只补了梁上垫块。
- 四层 25 台设备本体 `EQ_*` 均为示意几何（见“设备本体”）：平面尺寸量自设备平面图，高度/裙座/封头/鞍座为假定值，不建管口等细部；卧式设备圆柱用 `RZ`/`RX` 旋转矩阵转成沿 z / x 轴（与 BHCD 塔卡水平圆柱同一写法）；`Cylinder`/`CONE` 导出路径此前在塔/锅炉卡验证过，但**结构卡内 25 个 `kind=EQUIPMENT` 部件一起跳出为独立设备、且含旋转圆柱/锥体**尚未在 PDMS 12.1 实测，报错请发原文（可先把个别 `EQ_*` 的 `lod` 改 `skip` 定位）。
- 桌面版 exe 未签名，个别杀毒软件可能误报（见“桌面版”）；窗口依赖系统 Edge/Chrome，若目标机被精简到没有 Edge/Chrome 会退回默认浏览器，此时需手动关进程结束服务；未提供英文界面与自动更新。
- 导出的是宏文件，不会自动操作 PDMS；导入仍按 `$M/...` 在 Command Window 执行。
- 修改卡片里的 `id` 会找不到 `detail/<id>.json`；改设备名请改 `pdms.equipment` / `equipment.name`。
- 优化路线（见 `优化计划_借鉴GitHub同类项目_2026-12-25.md`）：M1（规则码 + `--json`、导出工程报告 + dry-run、回读自检）已完成；M2 已完成——管口滑块实时调参（D，本地即时预览 + 松手提交 + 非法值回滚 + D-180 提示，实测 `/api/scene` 单卡 ~6.5 ms）与多视图截图验收（F，「验收图」四视图截图 + `/api/snapshot` + 报告 §1.1）；M3 做表单/JSON 双模式编辑器（E）；直连 E3D（G）暂不排期。
