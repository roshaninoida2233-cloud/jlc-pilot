# JLC-Pilot：面向嘉立创 SMT 量产交付的 AI 硬件审查、无损降本与增量改版 Skill

#嘉立创EDA AI生态热身赛

> **参赛赛道**：AI Agent 赛道（跨平台 Agent Skill + CLI 确定性验证工具集）  
> **支持系统**：Windows / macOS / Linux（同时兼容国内版 `lceda-pro` 与国际版 `easyeda-pro` v4.1.118+）  
> **兼容宿主与模型**：Google Antigravity (Gemini)、Claude Code (Claude)、Codex、Trae、Qoder、嘉立创专用 Agent 等所有支持 `SKILL.md` 的 AI Agent 平台

---

## 一、项目背景与解决的痛点

在使用嘉立创EDA CLI 或人工快速绘制硬件工程（`.eprj3`）并交付 **嘉立创 PCB 打样 + SMT 贴片** 时，工程师与 AI 普遍面临以下三大“最后一公里”痛点：

1. **原理图“假 0-Error”废板陷阱**：
   在通过 `SCH_Source*` API 或手工连线时，若 T 型搭接未拆分线段、引脚未精确落点，嘉立创EDA 原理图 DRC 往往显示 **`0 Error`**（仅报 `SHOWDANDLING` 警告），导致整个模块在网表中实际悬空断连（如单引脚孤立网络 `$1Nxx`），直接打样即成废板；此外还常漏掉 Type-C 金属外壳接地、芯片电源去耦电容等关键工程细节。
2. **SMT 扩展库换料费高昂与停产料隐患**：
   画图时随手选用的阻容、LED、三极管往往属于嘉立创 SMT **扩展库（Extended Part）** 甚至是停产型号。在嘉立创 SMT 经济型贴片中，**每多一种扩展库器件需额外支付 ¥20 换料费**；而若直接删除重放基础库器件，又会导致器件 `Unique ID`（`gge<N>`）变更，破坏已有 PCB 布局与走线关联。
3. **增量改版破坏既有约束 & 自动布线残留 DRC**：
   用户变更需求（如调整充电电流、修改定时频率）或替换器件后，缺少在保留既有板框、接口贴边位置（如 Type-C 贴板边）前提下的闭环同步、双面 `GND` 覆铜重建与 0-DRC 制版文件（Gerber / BOM / SMT 坐标文件）一键交付机制。

**JLC-Pilot** 将 **AI Agent 的电路理解与选型推理能力** 与 **确定性的嘉立创EDA CLI 审计/替换/交付脚本** 深度结合，打通从 **“问题工程” → “防废板网表审计” → “立创 SMT 基础库无损原位降本” → “0-DRC 生产包交付”** 的完整闭环。

---

## 二、目标验收表（对照立项目标）

| 序号 | 模块 | 立项目标与验收指标 | 当前状态 | 对应脚本 / 文件 |
| :---: | :--- | :--- | :---: | :--- |
| 1 | 跨平台环境探测 | 自动探测 Windows / macOS / Linux 下的 `lceda-pro` 或 `easyeda-pro` 客户端、运行模式与会话状态，无需硬编码路径 | 进行中 | `scripts/jlc_pilot.py` |
| 2 | 防废板网表与 ERC 深度审计 | 超越表面 DRC 布尔结果：自动解析 `.enet` 网表，精准揪出**单引脚孤立网络（假连通断线）**、未标记 NC 的悬空引脚、`SHOWDANDLING` 隐患、连接器外壳未接地及电源轨去耦缺失 | 进行中 | `scripts/jlc_pilot.py audit` |
| 3 | 嘉立创 SMT 基础库无损降本 | 扫描工程 BOM 中的 `Extended Part`（扩展库）与停产料，检索立创商城同封装同参数 `Basic Part`（基础库）平替，调用 `SCH_SourcePrimitiveComponent.replace` **保留 `Unique ID` 原位无损替换**，并量化计算节省的 SMT 换料费（¥20/种） | 进行中 | `scripts/jlc_pilot.py optimize-bom` |
| 4 | 异常拦截与安全边界 | 当目标器件无同封装基础库平替或 `REPLACE_REJECTED` 容差校验不通过时，自动拦截并锁定原器件，绝不静默破坏电路，在审计报告中标红说明 | 进行中 | `scripts/jlc_pilot.py optimize-bom` |
| 5 | PCB 闭环同步与 0-DRC 制造包导出 | 原理图改版/换料后，自动同步至关联 PCB（`importChanges`），保留既有板框与边缘连接器位置，支持 `ULTRA_FAST` 自动布线 + 双面 `GND` 覆铜重建，确保 **0 飞线、0 DRC 错误** 后一键导出 Gerber、BOM、SMT 坐标文件与高清图纸 | 进行中 | `scripts/jlc_pilot.py deliver` |
| 6 | 3 个可复现测试案例 | 提供 3 个带完整输入、运行命令和预期核验结果的端到端实测案例（① SMT 基础库无损降本；② 假连通废板排雷与自动修复；③ 需求变更增量改版） | 进行中 | `cases/` |
| 7 | 多模型兼容性实测 | 使用同一版本与同一组测试案例完成主流大模型厂商实测验证并附运行记录 | 规划中 | `docs/model-compatibility.md` |

---

## 三、目录结构

```text
jlc-pilot/
├── SKILL.md                     # AI Agent 核心技能指令文件（兼容 Claude Code / Antigravity / Trae 等）
├── README.md                    # 中文说明文档、安装复现指南与目标验收表
├── scripts/
│   ├── jlc_pilot.py             # 跨平台 CLI 驱动引擎（audit / optimize-bom / deliver）
│   └── eda_js/                  # 注入嘉立创EDA 命令空间的确定性 JS 模块
├── cases/                       # 3 个以上端到端可运行测试案例与复现脚本
│   ├── case1_smt_cost_down/     # 案例 1：25 器件呼吸灯充电板 SMT 基础库无损降本
│   ├── case2_phantom_net_fix/   # 案例 2：DRC 0-Error 下的 T 型假连通废板排雷与修复
│   └── case3_incremental_rev/   # 案例 3：锁定接口约束的充电电流与呼吸频率增量改版
└── docs/
    └── model-compatibility.md   # 多模型厂商实测兼容性记录表
```

---

## 四、快速安装与复现指南

### 1. 环境准备
1. 安装 **嘉立创EDA专业版桌面客户端**（`v4.1.118` 或更高版本，实测推荐 `v4.1.126`）：[官方下载页](https://lceda.cn/page/download)
2. Python `3.9+`（仅使用标准库，零第三方依赖，Windows / macOS / Linux 开箱即用）
3. 推荐同时安装官方基础技能包 `easyeda-cli-skill` 至 `~/.claude/skills/easyeda-cli`

### 2. 安装 JLC-Pilot Skill
```bash
git clone <你的仓库地址> ~/.claude/skills/jlc-pilot
```

### 3. 运行 3 个标准测试案例
> 各测试案例的详细运行命令、输入工程生成脚本及预期量化结果将在 `cases/` 目录与下文持续更新。

---

## 五、模型兼容性验证记录

详见 [`docs/model-compatibility.md`](docs/model-compatibility.md)。本项目遵循大赛规范，使用同一作品版本和同一组测试案例在不同大模型厂商宿主上进行实测验证。

---

## 六、开源协议

本项目采用 [MIT License](LICENSE) 开源。
