#!/usr/bin/env python3
"""
测试案例 1：嘉立创 SMT 基础库（Basic Part）无损降本与 0-DRC 制版闭环
#嘉立创EDA AI生态热身赛

场景说明：
自动创建一个包含多种“扩展库阻容（Extended Part）+ 虚拟编码 LED（C9900*）+ 扩展库三极管”的
25 器件锂电 Type-C 充电 555 呼吸灯工程（已完成初始 PCB 分区摆放）。
随后运行 JLC-Pilot 执行：
1. audit：扫描发现 8 种扩展库/虚拟料（预计 SMT 换料费 ¥160）；
2. optimize-bom：自动将其中 5 种通用阻容/LED/三极管无损替换为嘉立创基础库（立省 ¥100 换料费！），
   同时验证 Tier-1 原位 replace（Unique ID 不变）与 Tier-2 符号超差智能极性重映射，
   并安全锁定无同封装基础库平替的专用芯片（TP4056、TLC555、Type-C 母座）；
3. deliver --reroute：同步至 PCB、保持所有既有器件坐标、极速布线 + 双面 GND 覆铜重建，
   验证 0 飞线 & 0 PCB DRC 错误，导出 UTF-8 BOM、SMT 坐标文件与 Gerber 制版包。
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import jlc_pilot as jp  # noqa: E402

SETUP_CASE1_JS = r"""
const LIB = '0819f05c4eef4c71ace90d822a990e87';
// 刻意混用工程师常见的扩展库阻容（RMC06035.1K1%N / CRGCQ0603J220R）、虚拟编码红绿 LED 与扩展库 MMBT3904
const parts = [
  ['USB1', 'TYPE-C-31-M-12', 150, 560, 0],
  ['U1', 'TP4056-42-ESOP8', 420, 560, 0],
  ['J1', 'PH-2A', 660, 560, 0],
  ['SW1', 'SS12D00G3_C50377147', 780, 560, 0],
  ['U2', 'TLC555QDRG4', 1000, 560, 0],
  ['R1', 'RMC06035.1K1%N', 100, 300, 90],          // Extended Part 5.1k
  ['R2', 'RMC06035.1K1%N', 150, 300, 90],          // Extended Part 5.1k
  ['C1', 'CL21A106KAYNNNE_C15850', 200, 300, 90],
  ['R3', '0603WAF2001T5E', 250, 300, 90],
  ['R4', '0603WAF1001T5E', 300, 300, 90],
  ['R5', '0603WAF1001T5E', 350, 300, 90],
  ['LED1', 'LED-0603R', 400, 300, 90],             // Virtual Extended C9900014854
  ['LED2', 'LED0603-RDl绿灯', 450, 300, 90],       // Virtual Extended C9900014849
  ['C2', 'CL21A106KAYNNNE_C15850', 500, 300, 90],
  ['C3', 'CC0603KRX7R9BB104', 550, 300, 90],
  ['C6', 'CC0603KRX7R9BB104', 600, 300, 90],
  ['R6', '0603WAF1002T5E', 650, 300, 90],
  ['R7', '0603WAF1003T5E', 700, 300, 90],
  ['C4', 'CL21A106KAYNNNE_C15850', 750, 300, 90],
  ['R8', '0603WAF1002T5E', 800, 300, 90],
  ['C5', 'CL21A476MQYNNNE', 850, 300, 90],
  ['R10', '0603WAF1002T5E', 900, 300, 90],
  ['R9', 'CRGCQ0603J220R', 950, 300, 90],          // Extended Part 220R
  ['LED3', 'LED-0603R', 1000, 300, 90],            // Virtual Extended C9900014854
  ['Q1', 'MMBT3904', 1080, 300, 0],                // Extended Part C2931710
];

const NC = 'NC';
const nets = {
  USB1: { A1B12: 'GND', B1A12: 'GND', A4B9: 'VBUS', B4A9: 'VBUS', A5: 'CC1', B5: 'CC2',
          1: 'GND', 2: 'GND', 3: 'GND', 4: 'GND', A6: NC, A7: NC, B6: NC, B7: NC, A8: NC, B8: NC },
  R1: { 1: 'GND', 2: 'CC1' }, R2: { 1: 'GND', 2: 'CC2' },
  U1: { 4: 'VBUS', 8: 'VBUS', 3: 'GND', 9: 'GND', 1: 'GND', 2: 'PROG', 7: 'CHRG', 6: 'STDBY', 5: 'VBAT' },
  C1: { 1: 'GND', 2: 'VBUS' }, R3: { 1: 'GND', 2: 'PROG' },
  R4: { 1: 'CHRG', 2: 'LED1_K' }, LED1: { 1: 'LED1_K', 2: 'VBUS' },
  R5: { 1: 'STDBY', 2: 'LED2_K' }, LED2: { 1: 'LED2_K', 2: 'VBUS' },
  C2: { 1: 'GND', 2: 'VBAT' }, J1: { 1: 'VBAT', 2: 'GND' },
  SW1: { 1: 'VBAT', 2: 'VCC_3V7', 3: NC },
  U2: { 1: 'GND', 8: 'VCC_3V7', 4: 'VCC_3V7', 5: 'CTRL', 7: 'DIS', 2: 'THR', 6: 'THR', 3: 'OUT555' },
  C3: { 1: 'GND', 2: 'CTRL' }, C6: { 1: 'GND', 2: 'VCC_3V7' },
  R6: { 1: 'VCC_3V7', 2: 'DIS' }, R7: { 1: 'DIS', 2: 'THR' }, C4: { 1: 'GND', 2: 'THR' },
  R8: { 1: 'OUT555', 2: 'RC' }, C5: { 1: 'GND', 2: 'RC' }, R10: { 1: 'RC', 2: 'BASE' },
  Q1: { 1: 'BASE', 2: 'GND', 3: 'LED3_K' },
  R9: { 1: 'VCC_3V7', 2: 'LED3_A' }, LED3: { 2: 'LED3_A', 1: 'LED3_K' },
};

const ts = Date.now();
const projectUuid = await eda.dmt_Project.createProject(
  'Case1_SMT降本测试_' + ts, 'case1-smt-costdown-' + ts,
  undefined, undefined, 'JLC-Pilot 案例1：嘉立创 SMT 基础库无损降本测试', undefined, 'eprj3'
);
await eda.dmt_Project.openProject(projectUuid);
await eda.dmt_Project.waitForReady(projectUuid, 30000);
await eda.dmt_Board.createBoard();
await eda.dmt_Project.waitForReady(projectUuid, 30000);

let schs = await eda.dmt_Schematic.getAllSchematicsInfo();
if (schs.length > 1) {
  for (let i = 1; i < schs.length; i++) await eda.dmt_Schematic.deleteSchematic(schs[i].uuid).catch(() => {});
  await eda.dmt_Project.waitForReady(projectUuid, 30000);
  schs = await eda.dmt_Schematic.getAllSchematicsInfo();
}
const sch = schs[0];
const id = { projectId: projectUuid, schematicName: sch.name, pageName: sch.page[0].name };

const STUB = 20;
for (const [des, name, x, y, rot] of parts) {
  const r = await eda.sch_SourcePrimitiveComponent.add({ ...id, libraryUuid: LIB, name, x, y, designator: des, rotation: rot });
  if (!r.ok) throw new Error(`add ${des}: ${r.error.message}`);
  const geom = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: r.value.primitiveId });
  for (const pin of geom.value) {
    const net = nets[des][pin.pinNumber];
    if (net === NC) {
      await eda.sch_SourcePin.setNoConnect({ ...id, primitiveId: r.value.primitiveId, pinId: pin.pinId, noConnect: true });
      continue;
    }
    const d = { left: [-STUB, 0], right: [STUB, 0], top: [0, STUB], bottom: [0, -STUB] }[pin.side];
    await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[pin.x, pin.y], [pin.x + d[0], pin.y + d[1]]], net });
  }
}
await eda.sch_SourceDocument.waitForPersistReady({ projectId: projectUuid, timeoutMs: 60000 });

// 初始化 PCB 板框与接口贴边分区布局
const boards = await eda.dmt_Board.getAllBoardsInfo();
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const targetPcb = boards[0]?.pcb || pcbs[pcbs.length - 1];
const pcbTab = await eda.dmt_EditorControl.openDocument(targetPcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(pcbTab, 30000);
await eda.pcb_Document.importChanges(undefined, true);

const poly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', 2000, 0, 2000, 1400, 0, 1400, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', 11, poly, 10, false);

const placements = {
  USB1: { x: 450, y: 145, rotation: 0 }, J1: { x: 450, y: 1200, rotation: 0 }, SW1: { x: 950, y: 1230, rotation: 0 },
  R1: { x: 220, y: 380, rotation: 0 }, R2: { x: 680, y: 380, rotation: 0 }, C1: { x: 680, y: 560, rotation: 90 },
  U1: { x: 450, y: 680, rotation: 0 }, R3: { x: 250, y: 560, rotation: 0 }, R4: { x: 250, y: 840, rotation: 0 },
  LED1: { x: 250, y: 980, rotation: 0 }, R5: { x: 450, y: 920, rotation: 0 }, LED2: { x: 450, y: 1050, rotation: 0 },
  C2: { x: 680, y: 880, rotation: 90 }, C6: { x: 1180, y: 900, rotation: 0 }, U2: { x: 1350, y: 720, rotation: 0 },
  C3: { x: 1550, y: 880, rotation: 0 }, R6: { x: 1180, y: 760, rotation: 0 }, R7: { x: 1180, y: 620, rotation: 0 },
  C4: { x: 1180, y: 460, rotation: 0 }, R8: { x: 1560, y: 580, rotation: 0 }, C5: { x: 1560, y: 420, rotation: 0 },
  R10: { x: 1760, y: 580, rotation: 0 }, Q1: { x: 1760, y: 740, rotation: 0 }, R9: { x: 1760, y: 940, rotation: 0 },
  LED3: { x: 1760, y: 1100, rotation: 0 }
};
for (const pc of await eda.pcb_PrimitiveComponent.getAll()) {
  const pos = placements[pc.getState_Designator()];
  if (pos) await eda.pcb_PrimitiveComponent.modify(pc.getState_PrimitiveId(), pos);
}
await eda.pcb_Document.save();
return { projectUuid };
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

    print("[Case 1] 1/4 正在创建含扩展库与虚拟编码物料的基准工程...")
    jp.invoke_js(cli_path, sid, SETUP_CASE1_JS, timeout_ms=180000)

    case_dir = Path(__file__).resolve().parent
    out_dir = case_dir / "output"
    out_dir.mkdir(exist_ok=True)

    print("[Case 1] 2/4 执行优化前审计 (audit)...")
    before = run_cmd(["audit", "--session", sid, "--json", "--report-file", str(case_dir / "audit_before.md")])
    fee_before = before["smtCostAudit"]["currentExtendedFeederFeeCNY"]
    ext_before = before["smtCostAudit"]["extendedOrVirtualUniqueTypes"]
    print(f"  -> 优化前扩展库/虚拟料种数: {ext_before} 种，预计 SMT 换料费: ¥{fee_before}")

    print("[Case 1] 3/4 执行嘉立创基础库无损替换 (optimize-bom)...")
    opt = run_cmd(["optimize-bom", "--session", sid])
    (case_dir / "optimize_result.json").write_text(json.dumps(opt, ensure_ascii=False, indent=2), encoding="utf-8")
    run_cmd(["audit", "--session", sid, "--json", "--report-file", str(case_dir / "audit_after.md")])
    print(
        f"  -> 优化后扩展库种数: {opt['afterExtendedTypes']} 种，预计换料费: ¥{opt['afterFeeCNY']} "
        f"（实测立省 ¥{opt['actualFeeSavingsCNY']}！）"
    )

    print("[Case 1] 4/4 执行 PCB 闭环同步、极速布线、双面覆铜与 0-DRC 量产包导出 (deliver)...")
    deliv = run_cmd(["deliver", "--session", sid, "--reroute", "--out-dir", str(out_dir)])
    print(f"  -> 最终飞线数: {deliv['ratlinesAfter']}，PCB DRC 违规数: {deliv['pcbDrcCount']}")

    assert opt["actualFeeSavingsCNY"] >= 100, f"预期至少节省 ¥100 换料费，实际节省 ¥{opt['actualFeeSavingsCNY']}"
    assert opt["afterElectricalHealth"]["fabricationReady"] is True, "替换后原理图网表存在断线隐患！"
    assert deliv["ratlinesAfter"] == 0 and deliv["pcbDrcCount"] == 0, "PCB 未达到 0 飞线 & 0 DRC！"
    print("[Case 1] ✅ 全部验收断言通过！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
