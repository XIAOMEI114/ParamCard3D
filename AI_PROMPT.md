# 给其他 AI 的开工提示词（复制粘贴用）

> 用法：把本工具目录（或 `ParamCard_AI_Kit.zip` 解压后的目录）交给对方，配上下面的提示词，
> 把设备位号 / 数据表 / 图纸信息放在提示词末尾。对方 AI 会在目录里读规范、写文件、跑校验。

---

```text
你现在在一个「设备参数卡 · 3D 预览 · PDMS Dblisting 导出」工具目录里工作。
请先按顺序读：
  1) AI_CARD_AUTHORING.md          （规范，必须遵守）
  2) schema/equipment-card.v1.schema.json
  3) core/card.py 和 core/detail_check.py（校验规则）
  4) cards/BHCD-600T.json + detail/BHCD-600T.json（完整正例）

任务：根据下面给的资料，为设备 <位号> 产出两个 JSON 文件：
  - cards/<ID>.json      设备参数卡（长度单位 mm）
  - detail/<ID>.json     细部几何（长度单位 米，Box/Cylinder/Torus/Sphere）
  <ID> 用位号原文（只含 A-Za-z0-9._-，如 E-1102）。写之前先看是否已有同名文件，有则覆盖。

硬性要求：
  - 严格遵守 AI_CARD_AUTHORING.md：ASCII 约束、命名约束、desc ≤ 90 字符、单位不混用、
    detail 里禁止写 "type":"Cone"（用 Cylinder 的 rt/rb 渐变）、rot 只能正交矩阵。
  - 图纸/数据表没有的数值不要编造精度，标 basis "示意·待核" 或 desc 加 (SCHEMATIC)。
  - 写完运行：python validate_card.py cards/<ID>.json
    必须 0 ERROR、退出码 0（WARN 要读懂并在交付说明里列出原因）。
    报错格式是 [ERROR][规则码] 消息（如 [ERROR][C-113] ...），按规则码对照 AI_CARD_AUTHORING.md §9 修改；
    需要程序化读取时用 python validate_card.py --json（paramcard-validation/v1）。
  - 改到 0 ERROR 后，建议再跑一次导出预检（不写文件）：
    python -m core.export_pdms --dry-run
    输出 read-back OK 才算真正能进 PDMS；有 [ERROR][L-xxx] 按提示改卡片数据。
  - 如果本机有浏览器，再运行 python server.py 8765 --open 看预览（可加 ?only=<ID>），
    确认外形和高/宽/长与资料一致、管口在设备上；可点工具条“验收图”生成斜视/正视/侧视/俯视四张 PNG
    （存到 out/snapshots/<卡片分组>/），无法看图时请工程师打开这四张核对朝向与比例。
  - 不得修改 core/、schema/、validate_card.py 或已有卡片来让校验通过。

交付时只汇报：
  1. 新增/修改的文件路径；
  2. python validate_card.py 的完整输出（最后一行必须是 N/N cards valid）；
  3. 关键尺寸与来源（实测/图纸 or 示意·待核）；
  4. 仍不确定、需要人工核对的地方。

资料：
<在这里粘贴设备位号、名称、数据表/管口表、外形尺寸、所在图层/坐标，或说明图纸文件在哪>
```

---

## 交付包说明

`ParamCard_AI_Kit.zip` 由 `python pack_ai_kit.py` 生成，含：

- `AI_CARD_AUTHORING.md`、`AI_PROMPT.md`（本文件）
- `schema/equipment-card.v1.schema.json`
- `core/`（card / detail_check / rules 规则码 / export_pdms / listing_check 回读自检 / report 工程报告 / geom / scene）
- `validate_card.py`、`server.py`、`web/`、`start.bat`、`README.md`
- `cards/`、`detail/` 的 3 套完整样例（BHCD-600T、YQW-3500Q、WBFRAME）
- `out/` 空目录

对方只需 Python 3（标准库即可，无需 pip 安装）即可在校验和预览。
