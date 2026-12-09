#!/usr/bin/env python3
"""
测试案例 1：嘉立创 SMT 基础库（Basic Part）无损降本与 135° 手工级 0-DRC 制版闭环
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

    print("[Case 1] 1/4 正在创建模块化实线原理图与 2mm 圆角 135° 手工级走线基准工程...")
    jp.invoke_js(
        cli_path,
        sid,
        BUILDER_JS,
        args_obj={"mode": "build_all", "projPrefix": "Case1_SMT降本测试", "slugPrefix": "case1-smt-costdown"},
        timeout_ms=180000,
    )

    case_dir = Path(__file__).resolve().parent
    out_dir = case_dir / "output"
    out_dir.mkdir(exist_ok=True)

    print("[Case 1] 2/4 执行优化前审计 (audit)...")
    before = run_cmd(["audit", "--session", sid, "--json", "--report-file", str(case_dir / "audit_before.md")])
    fee_before = before["smtCostAudit"]["currentExtendedFeederFeeCNY"]
    ext_before = before["smtCostAudit"]["extendedOrVirtualUniqueTypes"]
    print(f"  -> 优化前扩展库/虚拟料种数: {ext_before} 种，预计 SMT 换料费: ¥{fee_before}")

    print("[Case 1] 3/4 执行嘉立创基础库双层无损替换 (optimize-bom，保留全部原理图实线)...")
    opt = run_cmd(["optimize-bom", "--session", sid])
    (case_dir / "optimize_result.json").write_text(json.dumps(opt, ensure_ascii=False, indent=2), encoding="utf-8")
    run_cmd(["audit", "--session", sid, "--json", "--report-file", str(case_dir / "audit_after.md")])
    print(
        f"  -> 优化后扩展库种数: {opt['afterExtendedTypes']} 种，预计换料费: ¥{opt['afterFeeCNY']} "
        f"（实测立省 ¥{opt['actualFeeSavingsCNY']}！）"
    )

    print("[Case 1] 4/4 按新封装焊盘中心刷新 135° 手工级走线、双面覆铜并导出 0-DRC 量产包 (deliver)...")
    jp.invoke_js(cli_path, sid, BUILDER_JS, args_obj={"mode": "route_pcb_only"}, timeout_ms=120000)
    deliv = run_cmd(["deliver", "--session", sid, "--out-dir", str(out_dir)])
    print(f"  -> 最终飞线数: {deliv['ratlinesAfter']}，PCB DRC 违规数: {deliv['pcbDrcCount']}")

    assert opt["actualFeeSavingsCNY"] >= 100, f"预期至少节省 ¥100 换料费，实际节省 ¥{opt['actualFeeSavingsCNY']}"
    assert opt["afterElectricalHealth"]["fabricationReady"] is True, "替换后原理图网表存在断线隐患！"
    assert deliv["ratlinesAfter"] == 0 and deliv["pcbDrcCount"] == 0, "PCB 未达到 0 飞线 & 0 DRC！"
    print("[Case 1] ✅ 全部验收断言通过！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
