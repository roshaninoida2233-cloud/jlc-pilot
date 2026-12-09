---
name: jlc-pilot
description: >-
  面向嘉立创EDA专业版（lceda-pro / easyeda-pro）与嘉立创 SMT 量产交付的 AI 硬件工程审查、
  立创基础库（Basic Part）无损原位降本替换、防假连通网表排雷与 0-DRC 增量改版交付技能。
  当用户要求：审查原理图/PCB 隐患、优化 BOM 降低嘉立创 SMT 换料费、替换为立创基础库器件、
  排查断线/假连通、进行工程增量改版或一键导出 Gerber/BOM/坐标文件时触发。
---

# JLC-Pilot：嘉立创 SMT 量产审查、无损降本与闭环交付 Skill

本技能使 AI Agent 能够基于 **嘉立创EDA专业版桌面客户端内置 CLI**（`lceda-pro` / `easyeda-pro` v4.1.118+），对 `.eprj3` 硬件工程执行**量产级网表审计、嘉立创 SMT 基础库无损替换、锁定约束的增量改版以及 0-DRC 制版资料交付**。

## 核心工作流准则（Agent 必读）

1. **先探测，不猜测路径与版本**
   每次会话开始时，先运行 `python3 <skill-dir>/scripts/jlc_pilot.py detect`（或官方 `easyeda-cli` 的检测脚本），确认客户端可执行文件、版本号及活动会话（Linux 无桌面环境可配合 `xvfb-run -a <cli> open --headless true` 启动无头会话）。

2. **绝不轻信表面 `DRC 0 Error` —— 必须做网表级防废板审计**
   嘉立创EDA Source API 的导线不会自动合并 T 型中点搭接。表面 `DRC 0 Error` 仍可能存在大量单引脚孤立网络（`$1Nxx`）和 `SHOWDANDLING` 断线。
   - 任何新建或改版后的工程，**必须**运行 `python3 <skill-dir>/scripts/jlc_pilot.py audit --session <id>`。
   - 审计必须核验：① **0 个单引脚孤立网络**；② **0 条 `SHOWDANDLING` 悬空导线**；③ 连接器固定脚/金属外壳（`EH`/`SHIELD`）已可靠接地或显式处理；④ 核心 IC 电源轨具备就近去耦电容。

3. **SMT 降本换料必须使用 `replace` 原位无损替换，严禁删了重放**
   - 在嘉立创 SMT 经济型贴片中，每多一种 `Extended Part`（扩展库）需额外支付 **¥20 换料费**。
   - 优化 BOM 时，先通过 `audit` 识别所有 `Extended Part` 或含“停产”标记的器件，再匹配同封装（如 `R0603`、`C0603`、`C0805`、`SOT-23`）、同电气参数的嘉立创 `Basic Part`（基础库 C 编号）。
   - **必须**调用 `eda.sch_SourcePrimitiveComponent.replace({ projectId, schematicName, pageName, primitiveId, libraryUuid, name })` 执行替换，以完整保留器件 `Unique ID`（`gge<N>`），确保导入 PCB 时原有器件坐标与走线不丢失！
   - **异常处理准则**：若某器件（如特定型号接口或专用 IC）无同封装基础库平替，或 `replace` 返回 `REPLACE_REJECTED`，**必须保留原器件并在报告中明确标注原因**，严禁强行替换为引脚不兼容的器件。

4. **PCB 闭环同步与 0-DRC 制造交付**
   - 原理图修改或换料完成后，必须等待 `waitForPersistReady`，再打开关联 PCB 调用 `eda.pcb_Document.importChanges(undefined, true)` 同步变更。
   - 增量改版时**不得移动已锁定的板框（Layer 11）与边缘连接器（如贴边的 USB Type-C、电池座、开关）**。
   - 若存在新增飞线，调用 `startAutoRouting`（`ULTRA_FAST` 引擎，电源网络加宽）并重建顶层/底层 `GND` 覆铜（`rebuildCopperRegion`），最后确认 **`ratlineCount === 0` 且 `pcb_Drc.check` 为 0 违规**，方可导出 Gerber、BOM、PickAndPlace 坐标文件与 PDF 图纸。

## 标准 CLI 子命令速查

```bash
# 1. 探测本地 lceda-pro / easyeda-pro 环境与活动会话
python3 <skill-dir>/scripts/jlc_pilot.py detect

# 2. 对当前打开的工程执行深度网表审计 + SMT 扩展库/换料费扫描
python3 <skill-dir>/scripts/jlc_pilot.py audit --session <SESSION_ID> --json

# 3. 执行立创 SMT 基础库无损原位替换（支持 --dry-run 预览省钱明细）
python3 <skill-dir>/scripts/jlc_pilot.py optimize-bom --session <SESSION_ID>

# 4. 锁定既有板框与贴边连接器坐标的前提下，按 JSON 规范执行增量改版（原位改参 + 新增支路）
python3 <skill-dir>/scripts/jlc_pilot.py revise --session <SESSION_ID> --spec-file <SPEC_JSON>

# 5. 同步 PCB、自动重布线与双面 GND 覆铜、核验 0-DRC 并一键导出全套 UTF-8 量产制造包
python3 <skill-dir>/scripts/jlc_pilot.py deliver --session <SESSION_ID> --reroute --out-dir ./output
```
