# 设备参数卡 JSON 生产规范（AI 必读）

> 面向：在其他电脑上为「设备参数卡 · 3D 预览与 PDMS Dblisting 导出」工具产出 JSON 的 AI。
> 读完本文件再动手。所有约束都有对应的自动校验，**验收只认 `python validate_card.py` 的结果**。
> 校验输出带稳定规则码（`[ERROR][C-113] ...`），机器可读用 `python validate_card.py --json`，对照表见 §9。

---

## 0. 30 秒版

你要为每台设备产出**成对的两个 JSON 文件**：

| 文件 | 内容 | 单位 | 校验 |
|---|---|---|---|
| `cards/<ID>.json` | 设备参数卡：位号、名称、PDMS 命名/定位、部件清单、管口表 | 数值是 **mm**（坐标见 §3） | `core.card.validate_card` |
| `detail/<ID>.json` | 细部几何：用 Box / Cylinder / Torus / Sphere 拼出设备外形 | **米**（m） | `core.detail_check.validate_detail` |

流程只有一句话：**读样例 → 写两个文件 → 跑校验 → 按报错改到 0 error →（能开浏览器就）看预览 → 交付**。
不要交付任何 `validate_card.py` 报错的文件；不要用中文写 `desc/func/name`；不要把 mm 写进 detail 的坐标。

---

## 1. 动手前必读（按顺序）

1. `AI_CARD_AUTHORING.md`（本文件）
2. `schema/equipment-card.v1.schema.json` —— 卡片的 JSON Schema 原文
3. `core/card.py` —— 校验器实现（消息即规则）
4. `core/detail_check.py` —— 几何校验实现 + 材质白名单 `MATERIALS`
5. `core/rules.py` —— 规则码目录（C-xxx / D-xxx / L-xxx 与修改提示）
6. `core/export_pdms.py` —— 导出器，确认哪些字段真正会被用到；`core/listing_check.py` 导出回读自检；`core/report.py` 工程报告
7. 完整正例：`cards/BHCD-600T.json` + `detail/BHCD-600T.json`（冷却塔）、
   `cards/YQW-3500Q.json` + `detail/YQW-3500Q.json`（锅炉）、
   `cards/WBFRAME.json` + `detail/WBFRAME.json`（结构类卡片）
8. `web/app.js` 中 `HEX` —— 预览配色（与 `MATERIALS` 对应）

---

## 2. 输入与来源

你拿到的输入可能是：设备位号、设备数据表、总图/平面图、管口表、外形尺寸。

- 所有**实测/图纸尺寸**：在 `note` / `basis` 写清来源（如 `FROM DWG EL+3.850`）。
- 所有**推测或示意尺寸**：`basis` 写 `"示意·待核"` 或 `"SCHEMATIC - TO BE VERIFIED"`，并在 `desc` 末尾带 `(SCHEMATIC)` 之类的标注。
- 图纸上确实没有的信息（管口精确位置、法兰标准等）：不要编造精度，放合理值并标注待核。
- 位号/设备名是中文的放 `equipment.name`；`desc/func/type/model/parts.desc/nozzles.desc` 必须 **ASCII**（原因见 §7）。

---

## 3. 坐标系、单位与朝向（最容易错）

### 3.1 两套单位

- `cards/<ID>.json`：长度一律 **mm**（`pos_mm`、`heig`、`radi`、`flange`、`size_mm`、`pos_mm` of coarse groups）。
- `detail/<ID>.json`：长度一律 **米**（`pos`、`params.w/h/d/r/R/tube/...`）。
- 例外：`nozzles[].pos_local_m` 和 `external_piping_groups[].nozzle.pos_local_m` 也用 **米**（与 detail 同坐标系）。

### 3.2 轴对应

| 坐标系 | x | y | z | 说明 |
|---|---|---|---|---|
| three.js / detail / `pos_local_m` | **E**（东，+x） | **U**（上，+y） | **−N**（z=−N） | 设备本地坐标，原点由 `pdms.pos_mm` 定位 |
| PDMS 世界 | E | N | U | 毫米 |

换算式（代码在 `core/card.py:abs_pdms_mm`）：

```
E = pdms.pos_mm.E + x*1000
N = pdms.pos_mm.N - z*1000
U = pdms.pos_mm.U + y*1000
```

`detail` 的 `origin_three` 字段不参与计算，可原样写 `[0,0,0]` 或设备偏移，工具不读它。
设备原点惯例：**底面中心**（`y=0` 在地面/基座顶面，`x=0,z=0` 在设备平面中心）；`pdms.pos_mm` 即该原点在 PDMS 世界的位置。

### 3.3 旋转

`mesh.rot` 是 3×3 行主序旋转矩阵，`pos`/`rot` 直接组成变换矩阵（不做缩放、不做镜像）。默认单位矩阵 `[[1,0,0],[0,1,0],[0,0,1]]`。
three.js 圆柱默认轴为 **y**（+y 是 `params.rt` 一端，−y 是 `params.rb` 一端）。

常用矩阵（已验证）：

| 用途 | rot |
|---|---|
| 竖立（轴 +y） | `[[1,0,0],[0,1,0],[0,0,1]]` |
| 卧式，轴沿 **z** | `[[1,0,0],[0,0,-1],[0,1,0]]` |
| 卧式，轴沿 **x** | `[[0,1,0],[-1,0,0],[0,0,1]]` |
| 绕 y 转 90°（Box：w 与 d 互换） | `[[0,0,1],[0,1,0],[-1,0,0]]` |

要求：正交（`R·Rᵀ = I`，容差 1e-3）且 `det = +1`。不要写斜矩阵之外的"缩放矩阵"。斜撑/斜梁用旋转矩阵把长轴对准两点方向即可（可参考 `detail/WBFRAME.json` 中 `FR_BRACES`）。

---

## 4. `cards/<ID>.json` —— 设备参数卡

### 4.1 顶层骨架

```json
{
  "schema": "equipment-card/v1",
  "id": "XX-001",
  "equipment": { "name": "中文设备名", "model": "XX-001", "type": "PUMP",
                 "desc": "ASCII DESCRIPTION <= 100 CHARS", "func": "PUMPING",
                 "qty": 1, "unit": "mm" },
  "pdms": { "site": "WBPLANT", "zone": "WBPROC", "equipment": "PUMP_XX001",
            "pos_mm": { "E": 10000, "N": 2000, "U": 0 }, "tag": "P001",
            "func": "PUMPING", "attrs": ["NUMBER 1"], "extra_attrs": [] },
  "lod": { "preview": "detail", "pdms": "coarse", "coarse_groups": { } },
  "parts": [ { "id": "XX_BASE", "desc": "BASE PLATE AND SKID", "lod": "fine" } ],
  "nozzles": [ ]
}
```

- `id`（= 文件名去掉 `.json`）：`[A-Za-z0-9._-]+`，且 `detail/<id>.json` 必须存在。
- 顶层只允许：`schema, id, equipment, pdms, lod, parts, nozzles` 以及可选的 `external_piping_groups, source`。

### 4.2 `equipment`

| 字段 | 要求 |
|---|---|
| `name` | 非空字符串（可中文） |
| `model` / `type` | 非空字符串 |
| `desc` / `func` | ASCII 可打印、无单引号、非空；导出 `DESC` **总长 ≤ 100 字符**（含前缀，建议 ≤ 90） |
| `qty` | 整数 ≥ 1 |
| `unit` | 必须 `"mm"` |

### 4.3 `pdms`

| 字段 | 要求 |
|---|---|
| `site` / `zone` / `tag` | 大写 ASCII `[A-Z0-9_]+` |
| `equipment` | PDMS EQUIPMENT 名，`[A-Z0-9_]+`，**全局唯一** |
| `pos_mm` | `{E, N, U}` 数字，mm，设备原点世界坐标 |
| `func` | ASCII；`kind=STRUCTURE` 时是 STRU 的 FUNC；设备时是 EQUIPMENT 的 FUNC |
| `kind` | 可选，`"EQUIPMENT"`（默认，导出 `NEW EQUIPMENT` 图元）或 `"STRUCTURE"`（导出 `ZONE>STRU>FRMW>SCTN/PANEL`） |
| `zone_func` | 可选，结构类 ZONE 的 FUNC 覆盖 |
| `attrs` | 可注入的 EQUIPMENT 属性行，**首词白名单**：`NUMBER, USRWEIGHT, DESP, TPAR, TARE`（如 `["NUMBER 1"]`） |
| `extra_attrs` | 同上 |

### 4.4 `lod`

- `preview` 必须 `"detail"`。
- `pdms`：`"coarse"` = 设备只导出**一组粗图元**（一个盒/圆柱，来自 `coarse_groups`，每个 coarse_group 一个 `SUBEQUIPMENT /<tag>_<group>`）；`"detail"` = 每个 `fine` 部件导出全部细图元，不生成粗图元。
- `coarse_groups`：键是大写 `[A-Z0-9_]+` 的组名。**本工具推荐全部用 `box`**：

```json
"coarse_groups": {
  "BODY": { "shape": "box", "desc": "MAIN BODY - ONE COARSE BOX",
            "size_mm": [E, N, U], "pos_mm": [E, N, U] }
}
```
- `size_mm` = `[XLEN(E), YLEN(N), ZLEN(U)]`（mm，正数）；`pos_mm` = 粗图元中心（PDMS 设备局部 mm，`[E,N,U]`）。两者都可省略，省略时取组内网格的包围盒。
- 可用 `cylinder`（`axis`: `"E"|"N"|"U"`，`diameter_mm`，`heig_mm`，`pos_mm`）表示立式/卧式筒体。
- 卡片 `parts[].lod == "coarse"` 的部件**必须**带 `coarse_group`，且其组名必须已在 `coarse_groups` 中定义。

### 4.5 `parts`

每个部件：

```json
{ "id": "TW_CASING", "desc": "FRP CASING PANELS AND STIFFENERS", "lod": "coarse", "coarse_group": "BODY" }
```

| 字段 | 要求 |
|---|---|
| `id` | 大写 `[A-Z0-9_]+`；**建议带设备前缀**（`TW_` / `BL_` / `EQ_`）；fine/skip 的 id 会作为 SUBEQUIPMENT 名，必须全局唯一 |
| `desc` | ASCII、无单引号、非空、≤ 90 字符 |
| `lod` | `"fine"`（逐图元导出为 `<equipment>_<id>` 下的原生图元） / `"coarse"`（合并进 coarse 组，逐图元不导出）/ `"skip"`（不导出，仅预览） |
| `coarse_group` | `lod=="coarse"` 时必填，须在 `lod.coarse_groups` 里 |
| `struct` | 仅结构件用；`{"mode":"auto"|"sctn"|"panel"|"skip", "gtype":"BEAM"|"COLUMN", "by_code":{...}, "by_depth":{...}, "by_cross":{...}, "default":"/SPEC"}`，规格值必须是 `/` 开头的目录规格（如 `/DIN-SPEC/IPE300`） |
| `kind` | 可选覆盖：`EQUIPMENT` / `STRUCTURE`（十字类型混合时用；不熟就不要写） |

**命名要点**：
- fine part 的 id 在导出时直接做 PDMS 元素名，跨卡片不可重名（`set_errors` 会查）。
- 粗图元/设备级名字会占用：`<equipment>`、`<tag>_<group>`（coarse 组）、各 nozzle 名、各 datum `<equipment>_<datum>`。
- `skip` 的部件通常作为"预览装饰"存在（比如 `TW_PIPING`、`BL_NOZGEOM`）：detail 里有网格，但 `parts` 里不列，就会被校验器提示"NOT exported"。

### 4.6 `nozzles`

```json
{ "name": "TW_N1", "datum": "N1", "dir": "+N", "heig": 52.5, "radi": 85,
  "flange": [268, 45], "desc": "INLET WATER DN150", "func": "INLET",
  "use": "进水", "size": "DN150（示意）", "basis": "示意·待核",
  "note": "集水盘 -z 端壁", "pos_local_m": [-0.55, 1.55, -3.5525] }
```

| 字段 | 要求 |
|---|---|
| `name` | `[A-Z0-9_]+`，全局唯一 |
| `datum` | `[A-Z0-9_]+`；datum 元素名为 `<equipment>_<datum>`，要唯一 |
| `dir` | 管口朝向：`+U / -U / +N / -N / +E / -E`（设备局部坐标轴，U 向上） |
| `pos_local_m` | **法兰面中心**，设备局部 `[x, y, z]`，**米**；应落在 detail 包围盒内或贴近（校验器允许 1.5 m 余量，超出给 warning） |
| `heig` | 管口从露出面到法兰面的长度（沿 −dir 方向），**mm**，> 0 |
| `radi` | 管内/管外半径（PDMS RADI，接管外半径），**mm**，> 0 |
| `flange` | `[OD, 厚度]` mm 或 `null`（仅参考，不导出） |
| `desc` | ASCII，`FUNC` 行也导出；`func` ASCII；`use/size/basis/note` 可中文 |
| `temp` / `pres` | 可选数字或 `null`（导出 `TEMP`/`PRES`） |

### 4.7 `external_piping_groups`（可选）

每项 = 一个独立 `EQUIPMENT /<equipment>` + 一个接点管口：

```json
{ "equipment": "DN350", "func": "OUTLET WATER", "tag": "TP350",
  "desc": "OUTLET WATER DN350 - EXTERNAL PIPING (SCHEMATIC)",
  "piping_x_m": 0.42,
  "nozzle": { "name": "DN350_OUT", "datum": "TIEIN", "dir": "+N",
              "pos_local_m": [0.42, 0.64, -4.14], "heig": 60, "radi": 175,
              "flange": [520, 60], "desc": "TIE-IN FLANGE FACE", "func": "OUTLET" } }
```

- `nozzle.datum` 必须 `"TIEIN"`；`equipment` 名全局唯一且不能等于主设备名。
- `piping_x_m`：该组配管的 x（米，设备局部 three x）；仅用于把 `part=="TW_PIPING"` 的预览网格归组上色。

### 4.8 `source`（可选）

任意对象，记录图纸/表来源，例如 `{"drawing":"...dwg","sheets":"...","note":"..."}`。

---

## 5. `detail/<ID>.json` —— 细部几何

### 5.1 骨架

```json
{ "id": "XX-001", "origin_three": [0, 0, 0],
  "meshes": [
    { "part": "XX_BASE", "type": "Box", "pos": [0, 0.09, 0],
      "rot": [[1,0,0],[0,1,0],[0,0,1]],
      "params": { "w": 2.4, "h": 0.18, "d": 1.4 }, "material": "conc" },
    { "part": "XX_SHELL", "type": "Cylinder", "pos": [0, 1.3, 0],
      "rot": [[1,0,0],[0,1,0],[0,0,1]],
      "params": { "rt": 0.6, "rb": 0.6, "h": 2.2, "seg": 28 }, "material": "eqshell" }
  ] }
```

- `detail.id` 必须等于卡片 `id`，`meshes` 非空。
- 每个 mesh 的 `part` 应是 `card.parts` 里的某个 `id`；不在 `parts` 中的 part 只预览、不导出（校验器给 warning）。
- `card.parts` 里列出的每个部件都应有 mesh（尤其 `lod=="coarse"` 的，否则粗图元包围盒可能为空）。

### 5.2 四种图元（长度全部是米）

| `type` | `params` | 说明 |
|---|---|---|
| `Box` | `w, h, d`（分别沿局部 x, y, z，正数） | 长方体；`rot` 取默认时 w→E，h→U，d→N |
| `Cylinder` | `rt, rb, h`（正数，半径可以 `rt==rb`；`seg` 可选 3..48；`open` 可选 bool） | **唯一的"锥/圆台"写法**：`rt != rb` 就是圆台/锥（rt=顶半径，rb=底半径，顶在 +y）。**不要写 `"type":"Cone"`，导出器不认** |
| `Torus` | `R`（环半径）, `tube`（管半径）；可选 `arc`（弧度，默认 2π）, `rs`, `ts` | 圆环/弯头/栏杆弯 |
| `Sphere` | `r` | 球（封头过渡、球形封头可用 `Sphere` 或短段 `Cylinder` 叠） |

可选附加字段：

- `material`：字符串，见 §5.3；未知材质渲染成灰（warning）。
- `code`：构件编号（结构件用，如 `GL40`），导出时按 `struct.by_code` 选规格。
- `sec`：图元级目录规格字符串（结构件）。
- `hsec`：`{"tf": 翼缘厚, "tw": 腹板厚}`（米）——仅预览把 Box 画成 H 型钢断面，导出仍是 Box。

### 5.3 材质白名单（`web/app.js` 的 `HEX`，与 `core/detail_check.py:MATERIALS` 同步）

```
frp frpDark frpRoof frpLight conc towerSteel galv darkGap louver
pipe pipeDeep motor blade doorFrame doorPanel hood
shell shellEnd band skid burnerBody orange black duct preheater
glass frame chimney nozzle nozzleDeep brass red blower
eqshell eqhead eqskirt pumpcase
```

- 设备本体推荐：`eqshell`（筒体/主体）、`eqhead`（封头）、`eqskirt`（裙座/支座）、`pumpcase`、`motor`、`frame`、`skid`、`galv`、`conc`。
- 其他名字不报错但会变灰。

### 5.4 建模建议

1. 先把设备拆成 4–8 个 `parts`（`BASE/SKIRT`、`SHELL`、`HEADS`、`NOZZLE_GEOM`、`LADDER`、`RAILING` 等），粗细适中：每个 part 几到几十个 mesh，总 mesh 通常 50–300。
2. 先定总包络（长×宽×高），再摆大件（底座→筒体/箱体→封头/盖→附件）。
3. 圆柱/封头用 `Cylinder` 叠加：例如立式容器 = `Cylinder` 筒体 + 上下两段渐缩 `Cylinder(rt/rb)` 封头；卧式容器用 §3.3 的 z/x 轴旋转矩阵。
4. 管口本体网格（接管+法兰环，`Torus` 或短 `Cylinder`）放 `NOZ_GEOM` / `NOZZLE` part；`nozzles[]` 的 `pos_local_m` 必须与网格位置一致。
5. 预览里 1 米 = 1 单位；摆件坐标直接写米，别超过 ±200 m（超过会被判 mm 误写）。
6. 典型包络检查：立式设备把 `y=0` 放底座底；卧式设备把鞍座底放在 `y=0`。

---

## 6. 最小骨架示例（立式小罐）

`cards/TK-001.json`：

```json
{
  "schema": "equipment-card/v1",
  "id": "TK-001",
  "equipment": { "name": "小型立式储罐", "model": "TK-001", "type": "VERTICAL TANK",
                 "desc": "VERTICAL TANK TK-001 (SCHEMATIC)", "func": "STORAGE", "qty": 1, "unit": "mm" },
  "pdms": { "site": "WBPLANT", "zone": "WBPROC", "equipment": "TK_001",
            "pos_mm": { "E": 12000, "N": 3000, "U": 0 }, "tag": "TK1",
            "func": "STORAGE", "attrs": ["NUMBER 1"], "extra_attrs": [] },
  "lod": { "preview": "detail", "pdms": "coarse",
           "coarse_groups": { "BODY": { "shape": "box", "desc": "TANK - ONE COARSE BOX",
                                        "size_mm": [1400, 1400, 2600], "pos_mm": [0, 0, 1300] } } },
  "parts": [
    { "id": "TK_SKIRT", "desc": "SKIRT AND BASE RING", "lod": "fine" },
    { "id": "TK_SHELL", "desc": "SHELL AND HEADS", "lod": "coarse", "coarse_group": "BODY" }
  ],
  "nozzles": [
    { "name": "TK_N1", "datum": "N1", "dir": "+N", "heig": 50, "radi": 60,
      "flange": [190, 16], "desc": "INLET DN80", "func": "INLET",
      "use": "进料", "size": "DN80（示意）", "basis": "示意·待核",
      "pos_local_m": [0, 1.9, -0.7] }
  ]
}
```

`detail/TK-001.json`：

```json
{
  "id": "TK-001", "origin_three": [0, 0, 0],
  "meshes": [
    { "part": "TK_SKIRT", "type": "Cylinder", "pos": [0, 0.3, 0],
      "rot": [[1,0,0],[0,1,0],[0,0,1]], "params": { "rt": 0.6, "rb": 0.6, "h": 0.6 }, "material": "eqskirt" },
    { "part": "TK_SHELL", "type": "Cylinder", "pos": [0, 1.4, 0],
      "rot": [[1,0,0],[0,1,0],[0,0,1]], "params": { "rt": 0.7, "rb": 0.7, "h": 1.6 }, "material": "eqshell" },
    { "part": "TK_SHELL", "type": "Cylinder", "pos": [0, 2.35, 0],
      "rot": [[1,0,0],[0,1,0],[0,0,1]], "params": { "rt": 0.25, "rb": 0.7, "h": 0.3 }, "material": "eqhead" }
  ]
}
```

（`TK-001` 是示例位号，别直接复用；放到 `cards/` 会与现有卡片同 site 一起导出。）

---

## 7. ASCII / 命名 / 长度硬约束

- `NAME_RE = ^[A-Z0-9_]+$` 用于：`pdms.site/zone/tag/equipment`、`parts[].id`、`coarse_group`、`coarse_groups` 键、`nozzle.name/datum`、`piping.equipment/tag/name/datum`、`struct` 键。
- `_ascii_text`：可打印 ASCII（0x20–0x7E）且 **不含单引号 `'`**、不能为空。用于所有 `desc`、`func`、`coarse_groups.*.desc`、`struct` 规格名。
- `pdms.attrs/extra_attrs` 每行首词必须属于 `NUMBER / USRWEIGHT / DESP / TPAR / TARE`，否则 PDMS 导入会整文件报错。
- `DESC` 导出长度（含单引号与字符串）**超过 100 字符 PDMS 会拒绝**：`desc` 保持 ≤ 90 字符。
- `equipment.desc` 与各 `parts[].desc` / `nozzles[].desc` 都要满足。
- 中文只能放在：`equipment.name`、`nozzles[].use/size/basis/note`。

---

## 8. 验收（必须自己跑）

工具目录（本文件所在目录）下执行：

```bash
python validate_card.py
```

- 退出码 0 且输出 `N/N cards valid` 才算通过（退出码：0=全过，1=有 ERROR，2=无文件/未知选项）。
- 输出 `[WARN ]`（带规则码如 `[WARN][D-160]`）不阻塞，但要读懂：常见的是 detail-only 装饰件（预览有、不导出）、未知材质、nozzle 超出包围盒、part 没有 mesh。
- 只看某一张卡：`python validate_card.py cards/XX-001.json`。
- **机器可读**：`python validate_card.py --json` 输出 `paramcard-validation/v1`：
  `{"schema":"paramcard-validation/v1","ok":true,"summary":{"cards":3,"valid":3,"errors":0,"warnings":2},"cards":[{"file","path","id","ok","summary","counts":{"D-160":{"ERROR":0,"WARN":1}},"errors":[{"code","severity","message","hint"}],"warnings":[...]}]}`。
  循环改稿时优先读 JSON 里 `cards[].errors` / `warnings` 的 `code` 与 `message`，按规则码改；`hint` 是给 AI 的修改提示。
- 有错时**逐条改到 0 [ERROR]**，不要绕过校验器、不要改 `core/detail_check.py` 的规则来迁就自己的数据。

能开浏览器时做视觉确认（可选但推荐）：

```bash
python server.py 8765 --open        # 打开 http://127.0.0.1:8765/ ，只显示新卡时可用 ?only=<ID>
```

预览能旋转、管口在设备上、粗图元（切到 coarse 显示）与外形一致即可。导出在页面里点"导出 Dblisting"（或"导出预检（不写文件）"先看结果），结果写到 `out/*.txt`，同时生成 `<out名>_report.md` 工程报告。

若 AI / 环境无法看图，可请工程师打开页面点工具条 **`验收图`**：会依次生成斜视 / 正视 / 侧视 / 俯视 4 张 PNG（隐藏标注、只有模型），存到 `out/snapshots/<卡片分组>/`（`iso.png` / `front.png` / `side.png` / `top.png`），
用来肉眼核对朝向、比例、部件是否悬空；之后导出时这 4 张会自动列进工程报告 §1.1 与 JSON 摘要 `snapshots`。截图失败只提示，不影响校验与导出。

不开浏览器（或无界面环境 / 只想确认能否导出）时，用命令行预检：

```bash
python -m core.export_pdms --dry-run --report --mode coarse   # 只算不写文件，输出行数/元素数/回读结果
python -m core.export_pdms --report --mode fine              # 真写 txt + <out名>_report.md 到 out/（默认路径）
python -m core.export_pdms --json ...                         # 机器可读摘要（含 readback / check）
python -m core.listing_check out/PDMS_Models_fine.txt         # 单独对已生成的 txt 做回读自检
```

- 导出前自动做回读自检（`core/listing_check.py`，规则码 L-1xx）：INPUT BEGIN/FINISH 成对、END 配平、父子层级合法、元素不重名、DESC 为 ASCII 且 ≤ 100 字符、尺寸为正数、元素计数与预期一致、设备/管口坐标与卡片一致。回读不过会拒绝写文件并列出 `[ERROR][L-xxx]`。
- 工程报告 `<out名>_report.md`（`schema: paramcard-report/v1`）含：一、回读自检（+ 1.1 多视图验收截图清单）；二、图元统计；三、设备清单；四、设备明细（部件/管口/外接管道组/DATUM）；五、校验摘要（按规则码）；六、机器可读 JSON 摘要（含 `snapshots:{dir,files}`）。可整份丢给 AI 或人工复核。

---

## 9. 规则码与报错对照

校验输出统一格式：`[级别][规则码] 消息`，例如 `[ERROR][C-113] cards/TK-001.json: equipment.unit must be "mm"`。
规则码是稳定的（不会随文案改动），AI 可以按码定位问题；完整目录在 `core/rules.py`，也可运行
`python core/rules.py --markdown` 重新生成本节表格。

- **C-xxx**：卡片（card）校验，`core/card.py`。C-1xx 基础/命名/单位，C-2xx 部件，C-3xx 管口，
  C-4xx 外接管道组，C-5xx lod/粗模组。
- **D-xxx**：几何（detail）校验，`core/detail_check.py`。D-101…D-180：容器/id/图元类型、位置旋转、
  图元参数、材质与附加字段、覆盖一致性。`WARN` 不阻塞验收，但要在交付说明里解释。
- **L-xxx**：导出文件回读自检，`core/listing_check.py`（导出时自动执行，不会把问题留给 PDMS）。

### C-1xx ｜ 卡片 · 基础 / 命名 / 单位

| 规则码 | 级别 | 含义 | 怎么改 |
|---|---|---|---|
| `C-101` | ERROR | card 不是 JSON 对象 | — |
| `C-102` | ERROR | 缺少顶层必填字段 | required keys: schema, id, equipment, pdms, lod, parts, nozzles |
| `C-103` | ERROR | schema 必须是 equipment-card/v1 | — |
| `C-104` | ERROR | id 只能包含字母数字 . _ - | — |
| `C-105` | ERROR | 缺少 detail/<id>.json（预览与导出都需要） | create detail/<id>.json next to cards/ (or ask your AI to generate it per AI_CARD_AUTHORING.md) |
| `C-106` | ERROR | 卡片文件无法解析为 JSON | the file is not valid JSON (check trailing commas / BOM / smart quotes) |
| `C-107` | ERROR | detail/<id>.json 无法解析为 JSON | the detail file is not valid JSON |
| `C-110` | ERROR | equipment 缺少必填字段 | — |
| `C-111` | ERROR | equipment 字段必须是非空字符串 | — |
| `C-112` | ERROR | equipment.qty 必须是 >= 1 的整数 | — |
| `C-113` | ERROR | equipment.unit 必须是 "mm" | all card dimensions are mm; detail meshes are m (see AI doc units table) |
| `C-114` | ERROR | equipment.desc/func 必须是 ASCII 且不含单引号 | — |
| `C-120` | ERROR | pdms.site/zone/tag 必须是 [A-Z0-9_]+ | — |
| `C-121` | ERROR | pdms.equipment 必须是 [A-Z0-9_]+ | — |
| `C-122` | ERROR | pdms.pos_mm.E/N/U 必须是数字（mm） | — |
| `C-123` | ERROR | pdms.func 必须是 ASCII 且不含单引号 | — |
| `C-124` | ERROR | pdms.kind 必须是 EQUIPMENT 或 STRUCTURE | — |
| `C-125` | ERROR | pdms.zone_func 必须是 ASCII 且不含单引号 | — |
| `C-126` | ERROR | pdms.attrs/extra_attrs 必须是 ASCII 字符串列表 | — |
| `C-127` | ERROR | pdms.attrs 含不允许的 PDMS 属性关键字 | allowed: NUMBER, USRWEIGHT, DESP, TPAR, TARE |

### C-2xx ｜ 卡片 · 部件（parts / struct / kind 覆盖）

| 规则码 | 级别 | 含义 | 怎么改 |
|---|---|---|---|
| `C-201` | ERROR | parts 必须是非空数组 | — |
| `C-202` | ERROR | parts[].id 必须是 [A-Z0-9_]+ | — |
| `C-203` | ERROR | part id 重复 | — |
| `C-204` | ERROR | parts[].desc 必须是 ASCII 且不含单引号 | — |
| `C-205` | ERROR | parts[].lod 必须是 coarse/fine/skip | coarse = exported as one bbox primitive; fine = mesh-by-mesh; skip = preview only |
| `C-206` | ERROR | parts[].struct 必须是对象 | — |
| `C-207` | ERROR | struct.mode 必须是 sctn/panel/auto/skip | — |
| `C-208` | ERROR | struct.gtype 必须是 BEAM 或 COLUMN | — |
| `C-209` | ERROR | struct.by_depth/by_cross/by_code 必须是对象 | — |
| `C-210` | ERROR | struct 映射值必须是以 / 开头的型钢库全名 | example: "/DIN-SPEC/IPE300" |
| `C-211` | ERROR | struct.default 必须是以 / 开头的型钢库全名 | — |
| `C-212` | ERROR | struct 含未知字段 | — |
| `C-213` | ERROR | parts[].kind 必须是 EQUIPMENT 或 STRUCTURE | — |
| `C-214` | ERROR | STRUCTURE 部件缺少可用的 struct 规则 | — |
| `C-215` | ERROR | STRUCTURE 覆盖产生的名字冲突 | — |
| `C-216` | ERROR | kind 覆盖产生的名字冲突 | — |
| `C-217` | ERROR | parts[].coarse_group 必须是 [A-Z0-9_]+ | — |
| `C-218` | ERROR | parts[].coarse_group 未在 lod.coarse_groups 中定义 | add the group under lod.coarse_groups or fix coarse_group spelling |

### C-3xx ｜ 卡片 · 管口（nozzles）

| 规则码 | 级别 | 含义 | 怎么改 |
|---|---|---|---|
| `C-301` | ERROR | nozzle.name 必须是 [A-Z0-9_]+ | — |
| `C-302` | ERROR | nozzle.name 与其他元素重名 | — |
| `C-303` | ERROR | nozzle.datum 必须是 [A-Z0-9_]+ | — |
| `C-304` | ERROR | nozzle datum 点名字冲突 | — |
| `C-305` | ERROR | nozzle.dir 必须是 +U/-U/+N/-N/+E/-E | one of: +U, -U, +N, -N, +E, -E |
| `C-306` | ERROR | nozzle.pos_local_m 必须是 [x,y,z] 数字（m，设备局部坐标） | metres, equipment-local: x=E, y=U(up), z=-N; do not use mm here |
| `C-307` | ERROR | nozzle.heig 必须是 > 0 的数字（mm） | — |
| `C-308` | ERROR | nozzle.radi 必须是 > 0 的数字（mm） | — |
| `C-309` | ERROR | nozzle.flange 必须是 null 或 [OD_mm, thickness_mm] | — |
| `C-310` | ERROR | nozzle.desc 必须是 ASCII 且不含单引号 | — |
| `C-311` | ERROR | nozzle.func 必须是 ASCII | — |
| `C-312` | ERROR | nozzle.use/size/basis/note 必须是字符串 | — |
| `C-313` | ERROR | nozzle.temp/pres 必须是数字或 null | — |
| `C-314` | ERROR | nozzle.name 重复 | — |

### C-4xx ｜ 卡片 · 外接管道组（external_piping_groups）

| 规则码 | 级别 | 含义 | 怎么改 |
|---|---|---|---|
| `C-401` | ERROR | piping group equipment 必须是 [A-Z0-9_]+ | — |
| `C-402` | ERROR | piping group equipment 不能与主设备同名 | — |
| `C-403` | ERROR | piping group equipment 重复 | — |
| `C-404` | ERROR | piping group 名字与其他元素冲突 | — |
| `C-405` | ERROR | piping group.func 必须是 ASCII | — |
| `C-406` | ERROR | piping group.desc 必须是 ASCII | — |
| `C-407` | ERROR | piping group.tag 必须是 [A-Z0-9_]+ | — |
| `C-408` | ERROR | piping group.piping_x_m 必须是数字（m） | — |
| `C-409` | ERROR | piping group 缺少 nozzle | — |
| `C-410` | ERROR | piping group.nozzle.datum 必须是 TIEIN | — |

### C-5xx ｜ 卡片 · 显示层级与粗模组（lod / coarse_groups）

| 规则码 | 级别 | 含义 | 怎么改 |
|---|---|---|---|
| `C-501` | ERROR | lod.preview 必须是 detail | — |
| `C-502` | ERROR | lod.pdms 必须是 coarse 或 detail | — |
| `C-503` | ERROR | lod.coarse_groups 必须是对象 | — |
| `C-510` | ERROR | coarse_groups 组名必须是 [A-Z0-9_]+ | — |
| `C-511` | ERROR | coarse_groups.shape 必须是 box 或 cylinder | — |
| `C-512` | ERROR | coarse_groups.desc 必须是 ASCII | — |
| `C-513` | ERROR | coarse_groups.diameter_mm/heig_mm 必须 > 0 | — |
| `C-514` | ERROR | coarse_groups.axis 必须是 E/N/U | — |
| `C-515` | ERROR | axis 只能用于 cylinder | — |
| `C-516` | ERROR | coarse_groups.pos_mm 必须是 [E,N,U] 数字 | — |
| `C-517` | ERROR | coarse_groups.size_mm 必须是 [XLEN,YLEN,ZLEN] 正数 | — |
| `C-518` | ERROR | size_mm 只能用于 box | — |
| `C-519` | ERROR | box 不允许 axis | — |
| `C-520` | ERROR | coarse_groups 含未知字段 | — |

### D-1xx ｜ 几何 · 容器 / 变换 / 图元参数 / 材质 / 覆盖

| 规则码 | 级别 | 含义 | 怎么改 |
|---|---|---|---|
| `D-101` | ERROR | detail 不是 JSON 对象 | — |
| `D-102` | ERROR | detail.id 与 card.id 不一致 | — |
| `D-103` | ERROR | detail.meshes 必须是非空数组 | — |
| `D-104` | ERROR | meshes[i] 不是对象 | — |
| `D-105` | ERROR | meshes[i].part 缺失 | — |
| `D-106` | ERROR | 不支持 type "Cone"：用 Cylinder 设 rt != rb | Cylinder with rt != rb becomes a PDMS CONE; type "Cone" is rejected |
| `D-107` | ERROR | meshes[i].type 必须是 Box/Cylinder/Torus/Sphere | — |
| `D-110` | ERROR | mesh.pos 必须是 [x,y,z] 数字（m，设备局部） | metres, equipment-local [x, y, z]; 1 m = 1000 mm |
| `D-111` | ERROR | mesh.pos 数值 > 1000，疑似把 mm 当 m 写 | divide by 1000: card is mm, detail meshes are m |
| `D-112` | WARN | mesh.pos 数值 > 200 m，确认没把 mm 当 m | — |
| `D-113` | ERROR | mesh.rot 必须是 3x3 数字矩阵 | — |
| `D-114` | ERROR | mesh.rot 不是正交矩阵 | use identity or one of the documented axis-aligned rotations (det=+1) |
| `D-115` | ERROR | mesh.rot 是镜像（det < 0），必须是纯旋转 det=+1 | use identity or axis rotations with determinant +1 |
| `D-120` | ERROR | mesh.params 必须是对象 | — |
| `D-121` | ERROR | mesh.params 缺少必填参数 | Cylinder: rt, rb, h; Torus: R, tube; Box: w, h, d; Sphere: r |
| `D-122` | ERROR | Cylinder rt/rb 必须是 >= 0 的数字 | radii are metres; a pipe of OD 200 mm has rt = rb = 0.1 |
| `D-123` | ERROR | Cylinder rt 和 rb 不能同时为 0 | — |
| `D-124` | ERROR | Cylinder h 必须 > 0 | height is metres (> 0) |
| `D-125` | ERROR | Cylinder seg 必须 >= 3 | — |
| `D-126` | ERROR | Torus R/tube 必须 > 0 | — |
| `D-127` | WARN | Torus tube >= R（自相交） | — |
| `D-128` | ERROR | Torus arc/rs/ts 必须 > 0 | — |
| `D-130` | ERROR | Box/Sphere 尺寸必须 > 0 | — |
| `D-131` | WARN | Box 上写了 cylinder/sphere 的参数名 | — |
| `D-132` | WARN | Sphere 上写了 box 的参数名 | — |
| `D-133` | WARN | params 含用不到的键 | — |
| `D-140` | WARN | material 缺失（预览灰色） | — |
| `D-141` | WARN | material 不在已知调色板（预览灰色） | use only material names listed in AI_CARD_AUTHORING.md; unknown names render grey |
| `D-150` | ERROR | mesh.code 必须是字符串 | — |
| `D-151` | ERROR | mesh.sec 必须是字符串 | — |
| `D-152` | ERROR | mesh.hsec 必须是 {"tf":>0,"tw":>0} | — |
| `D-160` | WARN | detail 里的 part 不在 card.parts：仅预览、不导出 | add the part to card.parts or remove its meshes from detail |
| `D-170` | WARN | coarse 部件没有网格（粗模组可能为空） | — |
| `D-171` | WARN | 部件没有网格（导出的部件无几何） | — |
| `D-180` | WARN | 管口位置超出设备 bbox ±1.5 m | check pos_local_m (metres) and equipment origin; +-1.5 m tolerance |

### L-1xx ｜ 导出回读 · listing 自检

| 规则码 | 级别 | 含义 | 怎么改 |
|---|---|---|---|
| `L-101` | ERROR | 无法识别的行关键字 | — |
| `L-102` | ERROR | 块结构错误（END 多余 / 未闭合 / 根块不完整） | — |
| `L-103` | ERROR | 元素层级不合法 | allowed parents: SITE->ZONE/EQUIPMENT/STRU/DATUM, ZONE->EQUIPMENT/STRU/DATUM, EQUIPMENT->SUBEQUIPMENT/NOZZLE, SUBEQUIPMENT->BOX/CYLINDER/CONE/CTORUS, STRU->FRMW, FRMW->SCTN/PANEL, PANEL->PLOOP, PLOOP->PAVERT |
| `L-104` | ERROR | 元素重名 | element names must be unique across the whole listing (PDMS rejects duplicates) |
| `L-105` | ERROR | NEW 缺少元素名 | — |
| `L-106` | ERROR | 尺寸/半径/角度属性不是正数 | — |
| `L-107` | ERROR | DESC 为空/超长/含非法字符 | DESC must be printable ASCII, without single quotes, at most 100 chars |
| `L-108` | ERROR | 元素计数与预期不符 | — |
| `L-109` | ERROR | EQUIPMENT/STRU 原点坐标与卡片 pdms.pos_mm 不一致 | — |
| `L-110` | ERROR | NOZZLE 局部坐标与卡片 pos_local_m 不一致 | — |
| `L-111` | ERROR | 数值属性无法解析为数字 | — |

### 9.1 常见报错 → 修正（按症状查）

| 症状 / 关键词 | 规则码 | 修正 |
|---|---|---|
| 名字里有小写/中文/连字符 | C-104 C-202 C-301 C-303 | 改成 `[A-Z0-9_]+` |
| desc/func 有中文或单引号 | C-114 C-123 C-204 C-310 | 改英文、去掉单引号；中文只放 `equipment.name` / `nozzles[].use/size/basis/note` |
| attrs 用了白名单外的词 | C-127 | 只用 NUMBER/USRWEIGHT/DESP/TPAR/TARE |
| 结构部件没写 struct.mode | C-214 | 补 `struct: {mode: auto/sctn/panel}`，规格以 `/` 开头 |
| coarse 部件引用了未定义的组 | C-218 | 在 `lod.coarse_groups` 里加同名组 |
| 管口名/datum 重名 | C-302 C-304 C-314 | 换唯一名字 |
| 缺几何文件或 id 不一致 | C-105 C-102 C-107 | 文件名 = `card.id + ".json"`，`detail.id` 同步 |
| 写了 `"type":"Cone"` | D-106 | 改 `Cylinder`，用 `rt`/`rb` 不同表示锥 |
| 缺参数 / 尺寸为 0 或负 | D-121 D-122 D-124 D-126 D-130 | 补 `rt, rb, h`（米）等，全部正数 |
| rot 不是正交或带镜像 | D-114 D-115 | 用 §3.3 的矩阵或单位矩阵，det=+1 |
| detail 里把 mm 当 m | D-111 D-112 | 所有 detail 数值除以 1000 |
| JSON 语法错（尾逗号等） | C-106 C-107 D-101 | 用 JSON 校验工具修剪（注意 BOM / 中文引号） |
| 粗组部件没有几何 | D-170 | 给该 part 补至少 1 个 mesh |
| 管口位置超出外形 | D-180 | 核对 `pos_local_m`（米）是否贴在外壳上 |
| 装饰件 part 没列进 parts | D-160 | 正常（仅预览）；若是主体部件则加进 `parts` |
| 回读报了 L-xxx | L-101…L-111 | 属于导出器/卡片数据问题：先确认 `pdms.pos_mm`、`pos_local_m`、desc 长度，再把报错原文反馈给工具维护者 |

---

## 10. 完成定义（DoD）

- [ ] `python validate_card.py` 输出 `[ OK ]` 且退出码 0（0 个 ERROR）。
- [ ]（建议）`python -m core.export_pdms --dry-run` 回读通过（0 个 L-xxx 问题）。
- [ ] `cards/<ID>.json` 与 `detail/<ID>.json` 都已落盘、id 与文件名一致、JSON 可被 `json.load` 解析。
- [ ] 跨卡片不重名：`pdms.equipment`、各 fine part id、管口名、datum 名。
- [ ] 示意尺寸都标了 `basis: "示意·待核"` / `(SCHEMATIC)`。
- [ ] 所有 `desc/func` 是 ASCII 且不含单引号，且 `desc` ≤ 90 字符。
- [ ] detail 里长度单位是米，card 里长度单位是毫米；没有混用。
- [ ] `nozzles[].pos_local_m` 在设备外形上，与 detail 网格一致。
- [ ]（可开浏览器时）`server.py` 预览中设备能正常显示、粗图元与外形吻合。
- [ ] 交付时写明：产出文件路径、校验输出、哪些数据是示意/待核。

---

## 11. 红线

- 不要改 `core/`、`schema/`、`validate_card.py` 来"让校验通过"。
- 不要给现有卡片（`BHCD-600T`、`YQW-3500Q`、`WBFRAME`）改名或改字段来给自己的新卡让位；新卡自己的名字/位置自己调。
- 不要把一个设备的管口/部件坐标混进另一个设备；每张卡的 `pos_local_m` 都是相对自己 `pdms.pos_mm` 的本地坐标。
- 不确定的数值宁可标注"示意·待核"也不要伪装成图纸实测。
