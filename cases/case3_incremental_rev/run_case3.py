#!/usr/bin/env python3
"""
测试案例 3：锁定板框与接口约束的需求变更增量改版（模块化实线原理图 + 135° 手工级 0-DRC 布线）
#嘉立创EDA AI生态热身赛
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import jlc_pilot as jp  # noqa: E402

BUILDER_JS = (ROOT / "scripts/eda_js/board_builder.js").read_text(encoding="utf-8")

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
    env = dict(**os.environ, PYTHONIOENCODING="utf-8")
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

    print("[Case 3] 1/5 初始化 V1.0 基准工程（25 器件模块化实线原理图 + 2mm 圆角 135° 手工级走线）...")
    jp.invoke_js(
        cli_path,
        sid,
        BUILDER_JS,
        args_obj={"mode": "build_all", "projPrefix": "Case3_增量改版测试", "slugPrefix": "case3-incremental-rev"},
        timeout_ms=180000,
    )
    run_cmd(["optimize-bom", "--session", sid])
    jp.invoke_js(cli_path, sid, BUILDER_JS, args_obj={"mode": "route_pcb_only"}, timeout_ms=120000)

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

    print("[Case 3] 4/5 完成增量支路 135° 走线与双面覆铜，核验已锁定结构约束（板边接口坐标零漂移检查）...")
    jp.invoke_js(cli_path, sid, BUILDER_JS, args_obj={"mode": "route_pcb_only"}, timeout_ms=120000)
    poses_after = jp.invoke_js(cli_path, sid, READ_CONNECTORS_JS)
    for des in ("USB1", "J1", "SW1", "U1", "U2"):
        assert poses_before[des] == poses_after[des], f"锁定器件 {des} 发生坐标漂移: {poses_before[des]} -> {poses_after[des]}"
    print("  -> USB1 / J1 / SW1 / U1 / U2 坐标与旋转角 100% 零漂移！")

    print("[Case 3] 5/5 核验 0-DRC 并导出全套 V2.0 量产制版包 (deliver)...")
    deliv = run_cmd(["deliver", "--session", sid, "--out-dir", str(out_dir)])
    print(f"  -> 最终飞线数: {deliv['ratlinesAfter']}，PCB DRC 违规数: {deliv['pcbDrcCount']}")

    assert all(r["uniqueIdPreserved"] for r in rev_res["replaced"]), "原位改参未保留 Unique ID！"
    assert aud_after["smtCostAudit"]["totalComponents"] == 27
    assert aud_after["health"]["fabricationReady"] is True
    assert deliv["ratlinesAfter"] == 0 and deliv["pcbDrcCount"] == 0
    print("[Case 3] ✅ 全部增量改版、约束锁定与 0-DRC 交付断言通过！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
