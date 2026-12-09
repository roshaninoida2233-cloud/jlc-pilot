# JLC-Pilot：面向嘉立创 SMT 量产交付的 AI 硬件审查、无损降本与增量改版 Skill

#嘉立创EDA AI生态热身赛

> **参赛赛道**：AI Agent 赛道（跨平台 Agent Skill + CLI 确定性验证工具集）  
> **支持系统**：Windows / macOS / Linux（同时兼容国内版 `lceda-pro` 与国际版 `easyeda-pro` v4.1.118+，实测版本 `v4.1.126`）  
> **兼容宿主与模型**：Google Antigravity (Gemini)、Claude Code (Claude)、Codex、Trae、Qoder、嘉立创专用 Agent 等所有支持 `SKILL.md` 的 AI Agent 平台

---

## 一、项目背景与解决的痛点

在使用嘉立创EDA CLI 或人工快速绘制硬件工程（`.eprj3`）并交付 **嘉立创 PCB 打样 + SMT 贴片** 时，工程师与 AI 普遍面临以下三大“最后一公里”痛点：

1. **原理图“假 0-Error”废板陷阱**：
   在通过 `SCH_Source*` API 或手工连线时，若 T 型搭接未拆分线段、引脚未精确落点，嘉立创EDA 原理图 DRC 往往显示 **`0 Error`**（仅报 `SHOWDANDLING` 警告），导致整个模块在网表中实际断成**单引脚孤立网络（`$1Nxx`）**，直接打样即成废板；此外还常漏掉 Type-C 金属外壳接地（`EH`）、芯片电源去耦电容等工程细节。
2. **SMT 扩展库换料费高昂与符号超差换料难题**：
   画图时随手选用的阻容、LED、三极管往往属于嘉立创 SMT **扩展库（Extended Part）** 甚至是 `C9900*` 虚拟编码/停产型号。在嘉立创 SMT 经济型贴片中，**每多一种扩展库器件需额外支付 ¥20 换料费**；若直接删除重放基础库器件，会导致 `Unique ID`（`gge<N>`）变更，破坏已有 PCB 布局关联；而直接调用官方 `replace` 又常因不同库符号外框尺寸偏差 `>5%` 触发 `REPLACE_REJECTED`（如不同作者绘制的 LED 符号，且部分库 LED 阴阳极脚号 1/2 颠倒）。
3. **增量改版破坏既有结构约束 & 自动布线残留 DRC**：
   用户追加或变更需求（如把充电电流从 600mA 提升至 1A、修改呼吸频率、新增指示灯）时，极易打乱已锁定的板框和贴边连接器坐标（如贴板边的 USB Type-C 母座），且自动布线后若不重建双面 `GND` 覆铜，会残留 `GND` 焊盘未连接 DRC 错误，另外导出的 CSV BOM/坐标文件默认为 `UTF-16LE` 编码易在外部工具乱码。

**JLC-Pilot** 将 **AI Agent 的电路理解能力** 与 **确定性的嘉立创EDA CLI 审计/双层无损换料/锁定约束增量改版引擎** 深度结合，打通从 **“问题工程” → “防废板网表排雷” → “立创 SMT 基础库无损降本” → “锁定约束增量改版 & 0-DRC 生产包交付”** 的完整闭环。

---

## 二、目标验收表（对照立项目标）

| 序号 | 模块 | 立项目标与验收指标 | 完成状态 | 对应文件 / 核验证据 |
| :---: | :--- | :--- | :---: | :--- |
| 1 | 跨平台环境探测 | 自动探测 Windows / macOS / Linux 下的 `lceda-pro` 或 `easyeda-pro` 客户端、运行模式与活动会话，Linux 无桌面环境支持 `xvfb-run` 自动拉起无头会话 | ✅ 已完成 | `scripts/jlc_pilot.py detect` |
| 2 | 防废板网表与 ERC 深度审计 | 超越表面 DRC 布尔结果：自动解析 `.enet` 网表，精准拦截**单引脚孤立网络（假连通断线）**、`SHOWDANDLING` 悬空导线、连接器外壳（`EH`）未接地、IC 电源轨缺失去耦电容及虚拟/停产立创编码 | ✅ 已完成 | `scripts/jlc_pilot.py audit` / `cases/case2_phantom_net_fix/` |
| 3 | 双层无损基础库（Basic Part）降本 | 优先调用 `SCH_SourcePrimitiveComponent.replace` **保留 `Unique ID` 原位替换**；当触发符号外框 `>5%` `REPLACE_REJECTED` 时自动启用 **语义引脚极性重映射（自动识别 A/K 极性）+ PCB 坐标姿态无损继承**，精确计算节省的嘉立创 SMT 换料费（¥20/种） | ✅ 已完成 | `scripts/jlc_pilot.py optimize-bom` / `cases/case1_smt_cost_down/` |
| 4 | 异常拦截与安全边界 | 对专用 IC（如 `TP4056`、`TLC555`）与特定接口（`TYPE-C-31-M-12`）无同封装基础库平替时，自动锁定原器件并在报告中说明，绝不静默破坏电路 | ✅ 已完成 | `cases/case1_smt_cost_down/optimize_result.json` |
| 5 | 锁定约束增量改版 | 支持原位改参（保留 `Unique ID`）+ 新增功能支路，快照并严格恢复已锁定的 PCB 板框与贴边接口（`USB1`、`J1`、`SW1`）坐标零漂移 | ✅ 已完成 | `scripts/jlc_pilot.py revise` / `cases/case3_incremental_rev/` |
| 6 | PCB 0-DRC 闭环与 UTF-8 制造包导出 | 自动同步 PCB（`importChanges`）、`ULTRA_FAST` 极速布线（电源轨加宽至 `16mil`）、双面 `GND` 实心覆铜重建，强制门禁 **0 飞线 & 0 PCB DRC 错误**，一键导出 Gerber、高清图纸及自动转码的 `UTF-8` BOM 与 SMT 坐标文件 | ✅ 已完成 | `scripts/jlc_pilot.py deliver` |
| 7 | 3 个可运行端到端测试案例 | 仓库内置 3 个零外部依赖、全自动建板与断言核验的测试案例，覆盖 SMT 降本、假连通排雷修复、增量改版三大场景 | ✅ 已完成 | `cases/case1_*`, `cases/case2_*`, `cases/case3_*` |
| 8 | 多模型兼容性文档与记录 | 提供标准 `SKILL.md` 及跨模型实测记录与复现指南（已完成 Google Gemini 实测，支持 Claude / Codex / DeepSeek / Qwen 等直接加载） | ✅ 已完成（持续扩展更多厂商） | `docs/model-compatibility.md` |

---

## 三、快速安装步骤

### 1. 前置环境
- **嘉立创EDA专业版桌面客户端**：`v4.1.118` 或更高版本（推荐 `v4.1.126+`），下载地址：[lceda.cn/page/download](https://lceda.cn/page/download)（国际版：[easyeda.com/page/download](https://easyeda.com/page/download)）
- **Python**：`3.9+`（仅使用 Python 标准库，**无需 `pip install` 任何第三方依赖**，Windows / macOS / Linux 开箱即用）
- *（可选，Linux 无界面服务器）*：安装 `xvfb`（`sudo apt-get install -y xvfb`），`jlc_pilot.py` 会自动通过 `xvfb-run` 启动无头编辑器会话。

### 2. 安装 Skill 到 AI Agent
将本仓库克隆至你的 Agent Skills 目录（兼容 Claude Code、Google Antigravity、Trae 等）：
```bash
# macOS / Linux
git clone <仓库URL> ~/.claude/skills/jlc-pilot

# Windows (PowerShell)
git clone <仓库URL> "$env:USERPROFILE\.claude\skills\jlc-pilot"
```

### 3. 验证客户端探测
```bash
python3 scripts/jlc_pilot.py detect --ensure-session
```
预期输出 JSON 中 `"ok": true`、`"bridgeConnected": true`，并返回当前活动会话 `sessionId`。

---

## 四、3 个可运行测试案例（运行命令与预期结果）

所有案例均**完全自包含**（脚本会自动调用嘉立创EDA CLI 创建全新测试工程、注入电路、执行 JLC-Pilot 命令并通过 `assert` 严格校验各项指标，无需手动准备工程文件）。

### 案例 1：嘉立创 SMT 基础库（Basic Part）无损降本与 0-DRC 制版闭环
- **测试场景**：自动创建一块含 25 颗器件的锂电池 Type-C 充电 555 呼吸灯板，其中混用了多种 `Extended Part` 扩展库阻容（`RMC06035.1K1%N`、`CRGCQ0603J220R`）、虚拟编码红绿 LED（`C9900014854`、`C9900014849`）和扩展库 `MMBT3904` 三极管。
- **运行命令**：
  ```bash
  python3 cases/case1_smt_cost_down/run_case1.py
  ```
- **预期结果**：
  1. 优化前审计识别出 **8 种** SMT 扩展库/虚拟料（预计扩展库换料费 **¥160**）；
  2. `optimize-bom` 自动将 5 种通用阻容/LED/三极管无损替换为嘉立创基础库（`C23186`、`C22962`、`C2286`、`C2297`、`C2146`），其中阻容与三极管通过 Tier-1 原位 `replace` 保持 `Unique ID` 不变，符号超差的虚拟 LED 通过 Tier-2 极性自动对齐重连并恢复 PCB 坐标；同时安全锁定 `TP4056`、`TLC555`、`TYPE-C-31-M-12` 3 种专用器件；
  3. 扩展库种数由 **8 种降至 3 种**，单次贴片换料费直接从 **¥160 降至 ¥60（立省 ¥100）**；
  4. `deliver --reroute` 输出 **`最终飞线数: 0，PCB DRC 违规数: 0`**，并在 `cases/case1_smt_cost_down/output/` 下生成 `gerber_jlcpcb.zip`、`bom_jlcpcb_utf8.csv`、`pick_and_place_utf8.csv`、`pcb_layers_and_bom.pdf` 与 `schematic.png`。

---

### 案例 2：原理图“假 0-Error”T 型断线废板排雷与自动修复
- **测试场景**：自动构造典型的 AI 画图翻车工程——T 型分叉导线落在另一导线中段而未拆分、Type-C 外壳固定脚 `EH1~EH4` 悬空未接地、555 芯片 `VDD` 电源轨缺少去耦电容。此时嘉立创EDA 表面原理图 DRC Error 为 **`0`**！
- **运行命令**：
  ```bash
  python3 cases/case2_phantom_net_fix/run_case2.py
  ```
- **预期结果**：
  1. 首次运行 `audit --strict` 成功返回退出码 `2` 并标记 `BLOCKED`：在表面 `DRC Error: 0` 的假象下，精准揪出 **3 个单引脚孤立断线网络**、**3 条 `SHOWDANDLING` 悬空导线**、**4 个未接地外壳引脚**及缺失去耦的 `['VBUS']` 电源轨；
  2. 自动清除悬空导线图元、改为逐脚命名短线、将 `EH1~EH4` 接地并补齐 `100nF` 去耦电容 `C6`；
  3. 二次运行 `audit --strict` 全部清零（`0` 孤立网络、`0` `SHOWDANDLING`、`0` 未接地外壳、去耦齐全），审计状态转为 **`PASS`**。

---

### 案例 3：锁定板框与接口约束的需求变更增量改版
- **测试场景**：在已完成布局布线的 25 器件呼吸灯充电板基础上，按 [`cases/case3_incremental_rev/revision_spec.json`](cases/case3_incremental_rev/revision_spec.json) 执行三项客户需求变更，同时严格锁定 `50.8mm × 35.6mm` 板框及贴边接口坐标：
  - 充电电流从 **600mA 提升至 1A**（`R3`: `2kΩ` → `1.2kΩ` 基础库 `C22765`）；
  - 呼吸频率**加快约 2 倍**（`R7`: `100kΩ` → `47kΩ` 基础库 `C25819`）；
  - **新增上电白光指示灯支路**（新增 `R11` `1kΩ C21190` + `LED4` `KT-0603W C2290`，总器件数 `25 → 27` 颗）。
- **运行命令**：
  ```bash
  python3 cases/case3_incremental_rev/run_case3.py
  ```
- **预期结果**：
  1. `R3` 与 `R7` 原位替换后 **`Unique ID` 100% 保持不变**；
  2. 新增器件全部选用嘉立创基础库，改版后 **27 颗器件 0 孤立断线网络**，且扩展库种数仍保持 **3 种（新增功能 0 额外 SMT 换料费）**；
  3. 已锁定的 `USB1` `(450, 145)`、`J1` `(450, 1200)`、`SW1` `(950, 1230)`、`U1`、`U2` 坐标与旋转角 **100% 零漂移**；
  4. 增量重布线与双面 `GND` 覆铜重建后达成 **`最终飞线数: 0，PCB DRC 违规数: 0`**，并在 `cases/case3_incremental_rev/output/` 下导出全套 V2.0 量产文件。

---

## 五、CLI 独立命令参考

除了在 AI 对话中通过 `SKILL.md` 自动触发外，工程师也可直接在命令行或 CI 中调用：

```bash
# 1. 探测本地客户端与会话（无会话时自动后台拉起）
python3 scripts/jlc_pilot.py detect --ensure-session

# 2. 对当前打开的工程生成 Markdown 防废板 & SMT 降本审计报告
python3 scripts/jlc_pilot.py audit --strict --report-file ./audit_report.md

# 3. 预览或执行嘉立创 SMT 基础库无损替换
python3 scripts/jlc_pilot.py optimize-bom --dry-run
python3 scripts/jlc_pilot.py optimize-bom

# 4. 按 JSON 规范执行锁定约束的增量改版
python3 scripts/jlc_pilot.py revise --spec-file ./revision_spec.json

# 5. 同步 PCB、极速布线铺铜、核验 0-DRC 并导出全套量产包
python3 scripts/jlc_pilot.py deliver --reroute --out-dir ./release_fab
```

---

## 六、现有限制与后续演进计划

1. **基础库规则覆盖范围**：当前内置实测映射表优先覆盖最常产生无效扩展库换料费的 `0603/0805` 阻容、多色 LED、SOT-23 通用三极管与 SS14 肖特基二极管；后续将结合 `LIB_Device.searchByProperties` 动态扩展至 LDO（如 `AMS1117-3.3`）、常用运放与 ESD 二极管。
2. **高速差分对与多层板阻抗**：当前 `deliver --reroute` 默认面向最主流的双面板（电源网络自动加宽至 `16mil` + 顶底双面 `GND` 覆铜），暂未内置 USB 2.0/3.0 高速差分等长与四层板阻抗叠层约束。

---

## 七、多模型兼容性记录与开源协议

- 多模型实测记录与跨平台复现方法详见 [`docs/model-compatibility.md`](docs/model-compatibility.md)。
- 本项目采用 [MIT License](LICENSE) 开源。
