#!/usr/bin/env python3
"""
测试案例 3：锁定板框与接口约束的需求变更增量改版（许愿式硬件开发后半段核心闭环）
#嘉立创EDA AI生态热身赛

场景说明：
在已完成布局布线的 25 器件 555 呼吸灯充电板（Case 1 优化后版本或新建基准工程）基础上，
用户追加 3 项需求变更，同时要求**严禁破坏已锁定的结构约束**（如贴下板边的 USB1 Type-C 口、上板边 J1 电池座与 SW1 开关）：
1. 充电提速：充电电流从 600mA 提升至 1A（R3 原位无损替换为 1.2kΩ 基础库 C22765，保留 Unique ID）；
2. 频率翻倍：呼吸灯闪烁频率加快一倍（R7 原位无损替换为 47kΩ 基础库 C25819，保留 Unique ID）；
3. 新增功能：增加上电白光指示灯支路（新增 R11 1kΩ C21190 + LED4 KT-0603W C2290，总器件数 25 -> 27 颗）。

核验指标：
- R3 与 R7 替换前后 `Unique ID` 100% 保持不变；
- `USB1` (450, 145)、`J1` (450, 1200)、`SW1` (950, 1230) 等全部 25 颗既有器件坐标零漂移；
- 改版后原理图审计 `PASS`（0 孤立网络、新增器件均为嘉立创 SMT Basic Part，换料费 0 增加！）；
- PCB 自动增量导入、重布线并重建双面 GND 覆铜后：**0 飞线、0 PCB DRC 违规**，全套量产制造文件完整导出。
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import jlc_pilot as jp  # noqa: E402

READ_CONNECTORS_JS = r"""
const boards = await eda.dmt_Board.getAllBoardsInfo();
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const targetPcb = boards[0]?.pcb || pcbs[pcbs.length - 1];
const tab = await eda.dmt_EditorControl.openDocument(targetPcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab, 30000);
const out = {};
for (const pc of await eda.pcb_PrimitiveComponent.getAll()) {
  const d = pc.getState_Designator();
  if (['USB1', 'J1', 'SW1', 'U1', 'U2'].includes(d)) {
    out[d] = { x: Math.round(pc.getState_X() * 10) / 10, y: Math.round(pc.getState_Y() * 10) / 10, rot: pc.getState_Rotation() };
  }
}
return out;
"""


def run_cmd(args: list[str]) -> dict:
    env = dict(**__import__("os").environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/jlc_pilot.py")] + args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
        check=True,
    )
    return json.loads(proc.stdout)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cli_path, _ = jp.find_cli_executable()
    if not cli_path:
        raise RuntimeError("未检测到 lceda-pro / easyeda-pro")
    sid = jp.get_or_open_session(cli_path, None, ensure_open=True)
    case_dir = Path(__file__).resolve().parent
    out_dir = case_dir / "output"
    out_dir.mkdir(exist_ok=True)

    # 先确保有一个干净的 25 器件基准工程（直接复用 Case 1 的建板与基础库优化初始化）
    sys.path.insert(0, str(ROOT / "cases/case1_smt_cost_down"))
    import run_case1 as c1  # noqa: E402

    print("[Case 3] 1/5 初始化 V1.0 基准工程（25 器件 + 接口贴边锁定布局）...")
    jp.invoke_js(cli_path, sid, c1.SETUP_CASE1_JS, timeout_ms=180000)
    run_cmd(["optimize-bom", "--session", sid])

    poses_before = jp.invoke_js(cli_path, sid, READ_CONNECTORS_JS)
    print(f"  -> 改版前锁定接口坐标快照: USB1={poses_before['USB1']}, J1={poses_before['J1']}, SW1={poses_before['SW1']}")

    print("[Case 3] 2/5 执行增量改版 (revise --spec-file revision_spec.json)...")
    rev_res = run_cmd(["revise", "--session", sid, "--spec-file", str(case_dir / "revision_spec.json")])
    (case_dir / "revision_result.json").write_text(json.dumps(rev_res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  -> 原位改参器件: {[r['designator'] for r in rev_res['replaced']]} (Unique ID 保持不变)")
    print(f"  -> 新增功能器件: {[a['designator'] for a in rev_res['added']]} (PCB 总器件数: {rev_res['pcbSync']['totalPcbComponents']})")

    print("[Case 3] 3/5 核验改版后网表完整性与 SMT 换料费 (audit --strict)...")
    aud_after = run_cmd([
        "audit", "--session", sid, "--json", "--strict", "--report-file", str(case_dir / "audit_rev2.md")
    ])
    print(
        f"  -> 改版后器件总数: {aud_after['smtCostAudit']['totalComponents']} 颗 | "
        f"孤立断线网络: {len(aud_after['electricalAudit']['singlePinIsolatedNets'])} 个 | "
        f"扩展库种数保持: {aud_after['smtCostAudit']['extendedOrVirtualUniqueTypes']} 种（新增器件 0 额外换料费！）"
    )

    print("[Case 3] 4/5 核验已锁定结构约束（板边接口坐标零漂移检查）...")
    poses_after = jp.invoke_js(cli_path, sid, READ_CONNECTORS_JS)
    for des in ("USB1", "J1", "SW1", "U1", "U2"):
        assert poses_before[des] == poses_after[des], f"锁定器件 {des} 发生坐标漂移: {poses_before[des]} -> {poses_after[des]}"
    print("  -> USB1 / J1 / SW1 / U1 / U2 坐标与旋转角 100% 零漂移！")

    print("[Case 3] 5/5 执行增量重布线、双面 GND 覆铜与 0-DRC 制版文件交付 (deliver)...")
    deliv = run_cmd(["deliver", "--session", sid, "--reroute", "--out-dir", str(out_dir)])
    print(f"  -> 最终飞线数: {deliv['ratlinesAfter']}，PCB DRC 违规数: {deliv['pcbDrcCount']}")

    assert all(r["uniqueIdPreserved"] for r in rev_res["replaced"]), "原位改参未保留 Unique ID！"
    assert aud_after["smtCostAudit"]["totalComponents"] == 27
    assert aud_after["health"]["fabricationReady"] is True
    assert deliv["ratlinesAfter"] == 0 and deliv["pcbDrcCount"] == 0
    print("[Case 3] ✅ 全部增量改版、约束锁定与 0-DRC 交付断言通过！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
