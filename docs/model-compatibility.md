# 多模型厂商接入与实测兼容性记录

#嘉立创EDA AI生态热身赛

根据大赛“模型接入与兼容性”评审规则：
- 使用**同一作品版本**和**同一组测试样例（Case 1 / Case 2 / Case 3）**验证不同模型厂商；
- 每家实测通过的厂商均注明**宿主平台、模型名称及版本、运行命令、测试样例与核验结果**。

---

## 一、已实测通过的模型厂商记录

### 1. Google（Gemini 系列）
- **Agent 宿主平台**：Google Antigravity
- **模型厂商**：Google
- **模型名称与版本**：Gemini（Google Antigravity 内置主力编程 Agent 模型）
- **测试环境**：Ubuntu 24.04 LTS (Linux x64) + 嘉立创EDA专业版 `lceda-pro v4.1.126.e878aa07`（`HALF_OFFLINE` 无头会话模式）
- **同一作品版本测试命令**：
  ```bash
  # 环境探测
  python3 scripts/jlc_pilot.py detect --ensure-session

  # 案例 1：嘉立创 SMT 基础库无损原位降本 + 0-DRC 制版闭环
  python3 cases/case1_smt_cost_down/run_case1.py

  # 案例 2：原理图“假 0-Error”T 型断线排雷与自动修复
  python3 cases/case2_phantom_net_fix/run_case2.py

  # 案例 3：锁定接口约束的需求变更增量改版（1A 充电 + 2x 呼吸频率 + 新增白光电源灯）
  python3 cases/case3_incremental_rev/run_case3.py
  ```
- **实测结果**：
  - **Case 1**：成功识别 8 种扩展库/虚拟料，自动无损替换 5 种为立创 SMT 基础库（立省 ¥100 换料费），锁定 3 种专用器件，同步 PCB 达成 `0 飞线 / 0 DRC` 并导出全套量产包。
  - **Case 2**：在表面 `DRC 0 Error` 下成功拦截单引脚孤立网络、未接地外壳与缺失去耦电容，修复后严格审计 `PASS`。
  - **Case 3**：原位改参 `Unique ID` 100% 保留，新增支路后总器件 25 → 27 颗，锁定边缘连接器 `USB1`/`J1`/`SW1` 零坐标漂移，PCB `0 飞线 / 0 DRC`。

---

## 二、其他主流模型厂商复现指南（Claude / OpenAI / DeepSeek / Qwen 等）

`JLC-Pilot` 采用标准 `SKILL.md` + 零依赖 Python CLI 架构，天然兼容全球主流大模型与 Agent 宿主。你可以用你的 **Claude 订阅账号** 或免费平台按完全相同的步骤追加实测厂商记录以获取更高的兼容性加分：

### 在 Claude (Anthropic) 上运行验证
1. 将仓库放入 `~/.claude/skills/jlc-pilot`（Windows 为 `%USERPROFILE%\.claude\skills\jlc-pilot`）；
2. 在 Claude Code（或加载了 `SKILL.md` 的宿主）中发送统一测试提示词：
   > 请使用 `jlc-pilot` 技能依次运行 `cases/case1_smt_cost_down/run_case1.py`、`cases/case2_phantom_net_fix/run_case2.py` 和 `cases/case3_incremental_rev/run_case3.py`，核对每个案例的 SMT 换料费节省金额、网表孤立断线清零情况以及增量改版后的 PCB 0-DRC 交付文件。
3. 实测通过后，将模型版本号（如 `claude-sonnet-4-5` / `claude-opus-4-6`）与终端输出日志补充至上表即可计入新增通过厂商。
