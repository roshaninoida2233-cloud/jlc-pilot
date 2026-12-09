#!/usr/bin/env python3
"""
测试案例 2：原理图“假 0-Error”T 型断线废板排雷与自动闭环修复
#嘉立创EDA AI生态热身赛

场景说明：
复现 AI 自动画原理图最容易翻车的现场：
1. T 型分叉导线未在交点拆分线段（例如 555 的 DISCH / THRES / TRIG 落在导线中段），
   导致嘉立创EDA 原理图表面 DRC 报 `0 Error`，但网表中实际断成多个单引脚孤立网络（`$1Nxx`）！
2. USB Type-C 金属外壳固定脚（EH1~EH4）悬空未接 GND；
3. 555 定时器 VDD 电源轨缺少去耦电容。

验证流程：
1. 自动构建上述“表面 DRC 0 Error 的故障工程”；
2. 运行 `jlc_pilot.py audit --strict` —— 精准拦截并输出 `BLOCKED` 报告（捕获全部单引脚断线网络、悬空外壳与缺失去耦）；
3. 执行自动修复（拆除悬空T型线、改为逐脚命名短线、将 EH1~EH4 全部接 GND、补齐 C6 100nF 去耦电容）；
4. 再次运行 `jlc_pilot.py audit --strict` —— 验证 `0` 孤立网络、`0` SHOWDANDLING、`PASS`！
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import jlc_pilot as jp  # noqa: E402

SETUP_BROKEN_JS = r"""
const LIB = '0819f05c4eef4c71ace90d822a990e87';
const ts = Date.now();
const projectUuid = await eda.dmt_Project.createProject(
  'Case2_假连通废板排雷_' + ts, 'case2-phantom-net-' + ts,
  undefined, undefined, 'JLC-Pilot 案例2：DRC 0-Error 假连通断线排雷与修复', undefined, 'eprj3'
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

// 放置 USB1 + U2 (TLC555) + R6 + R7 + C4（故意不放 VDD 去耦电容 C6，故意悬空 USB1 EH，故意用未拆分的 T 型中点搭接！）
const parts = [
  ['USB1', 'TYPE-C-31-M-12', 180, 450, 0],
  ['R1', '0603WAF5101T5E', 260, 320, 90],
  ['R2', '0603WAF5101T5E', 310, 320, 90],
  ['U2', 'TLC555QDRG4', 640, 450, 0],
  ['C3', 'CC0603KRX7R9BB104', 560, 320, 90],
  ['R6', '0603WAF1002T5E', 500, 520, 90],
  ['R7', '0603WAF1003T5E', 500, 440, 90],
  ['C4', 'CL21A106KAYNNNE_C15850', 500, 360, 90],
];

const pids = {};
for (const [des, name, x, y, rot] of parts) {
  const r = await eda.sch_SourcePrimitiveComponent.add({ ...id, libraryUuid: LIB, name, x, y, designator: des, rotation: rot });
  pids[des] = r.value.primitiveId;
}

// 读取引脚几何，构造典型的“中点 T 型未拆分搭接”错误
const u2Pins = (await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: pids.U2 })).value;
const r6Pins = (await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: pids.R6 })).value;
const r7Pins = (await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: pids.R7 })).value;
const c4Pins = (await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: pids.C4 })).value;
const usbPins = (await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: pids.USB1 })).value;
const r1Pins = (await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: pids.R1 })).value;
const r2Pins = (await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: pids.R2 })).value;
const c3Pins = (await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: pids.C3 })).value;

const findPin = (arr, num) => arr.find(p => String(p.pinNumber) === String(num));

// USB1 基础连线（故意漏掉 EH 1~4 接地！）
for (const p of usbPins) {
  if (['A1B12', 'B1A12'].includes(p.pinNumber)) {
    await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[p.x, p.y], [p.x - 20, p.y]], net: 'GND' });
  } else if (['A4B9', 'B4A9'].includes(p.pinNumber)) {
    await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[p.x, p.y], [p.x - 20, p.y]], net: 'VBUS' });
  } else if (p.pinNumber === 'A5') {
    await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[p.x, p.y], [p.x - 20, p.y]], net: 'CC1' });
  } else if (p.pinNumber === 'B5') {
    await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[p.x, p.y], [p.x - 20, p.y]], net: 'CC2' });
  } else if (!['1', '2', '3', '4'].includes(p.pinNumber)) {
    await eda.sch_SourcePin.setNoConnect({ ...id, primitiveId: pids.USB1, pinId: p.pinId, noConnect: true });
  }
}
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[r1Pins[0].x, r1Pins[0].y], [r1Pins[0].x, r1Pins[0].y + 20]], net: 'CC1' });
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[r1Pins[1].x, r1Pins[1].y], [r1Pins[1].x, r1Pins[1].y - 20]], net: 'GND' });
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[r2Pins[0].x, r2Pins[0].y], [r2Pins[0].x, r2Pins[0].y + 20]], net: 'CC2' });
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[r2Pins[1].x, r2Pins[1].y], [r2Pins[1].x, r2Pins[1].y - 20]], net: 'GND' });

// U2 电源与 CONT
const pGnd = findPin(u2Pins, '1'), pVdd = findPin(u2Pins, '8'), pRst = findPin(u2Pins, '4'), pCont = findPin(u2Pins, '5'), pOut = findPin(u2Pins, '3');
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[pGnd.x, pGnd.y], [pGnd.x - 20, pGnd.y]], net: 'GND' });
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[pVdd.x, pVdd.y], [pVdd.x + 20, pVdd.y]], net: 'VBUS' });
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[pRst.x, pRst.y], [pRst.x - 20, pRst.y]], net: 'VBUS' });
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[pCont.x, pCont.y], [pCont.x + 20, pCont.y]], net: 'CTRL' });
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[c3Pins[0].x, c3Pins[0].y], [c3Pins[0].x, c3Pins[0].y - 20]], net: 'GND' });
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[c3Pins[1].x, c3Pins[1].y], [c3Pins[1].x, c3Pins[1].y + 20]], net: 'CTRL' });
await eda.sch_SourcePin.setNoConnect({ ...id, primitiveId: pids.U2, pinId: pOut.pinId, noConnect: true });

// 致命错误示范：一条竖直长线直接穿过/连接 R6-R7，然后 U2.DISCH (pin 7) 搭在这条线中段而不拆分！
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[r6Pins[0].x, r6Pins[0].y], [r6Pins[0].x, r6Pins[0].y + 20]], net: 'VBUS' });
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[500, r6Pins[1].y], [500, r7Pins[0].y]] }); // (500,500)->(500,460)
const pDis = findPin(u2Pins, '7');
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[pDis.x, pDis.y], [730, pDis.y], [730, 480], [500, 480]] }); // 落在 (500,480) 中点！

await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[500, r7Pins[1].y], [500, c4Pins[0].y]] }); // (500,420)->(500,380)
const pTrig = findPin(u2Pins, '2');
const pThr = findPin(u2Pins, '6');
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[pTrig.x, pTrig.y], [500, pTrig.y], [500, 400]] }); // 落在 (500,400) 中点！
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[pThr.x, pThr.y], [720, pThr.y], [720, 400], [500, 400]] });
await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[c4Pins[1].x, c4Pins[1].y], [c4Pins[1].x, c4Pins[1].y - 20]], net: 'GND' });

await eda.sch_SourceDocument.waitForPersistReady({ projectId: projectUuid, timeoutMs: 60000 });
return { projectUuid };
"""

FIX_BROKEN_JS = r"""
const LIB = '0819f05c4eef4c71ace90d822a990e87';
const proj = await eda.dmt_Project.getCurrentProjectInfo();
const projectId = proj.uuid;
const sch = (await eda.dmt_Schematic.getAllSchematicsInfo())[0];
const id = { projectId, schematicName: sch.name, pageName: sch.page[0].name };
const STUB = 20;

// 1. 将 USB1 的 4 个外壳脚 EH (1~4) 全部接 GND
const usb = await eda.sch_SourcePrimitiveComponent.get({ ...id, designator: 'USB1' });
const usbGeom = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: usb.value.primitiveId });
for (const p of usbGeom.value) {
  if (['1', '2', '3', '4'].includes(String(p.pinNumber))) {
    const d = { left: [-STUB, 0], right: [STUB, 0], top: [0, STUB], bottom: [0, -STUB] }[p.side];
    await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[p.x, p.y], [p.x + d[0], p.y + d[1]]], net: 'GND' });
  }
}

// 2. 自动读取 DRC 中的 SHOWDANDLING 悬空导线图元并直接清除，同时对故障引脚重新拉出命名短线
const schTab = await eda.dmt_EditorControl.openDocument(sch.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(schTab, 30000);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });
const drcList = await eda.sch_Drc.check(true, false, true);
for (const v of drcList) {
  if (v.rule === 'SHOWDANDLING') {
    for (const p of (v.primitives || [])) {
      if (p.primitiveId) {
        await eda.sch_SourcePrimitiveWire.remove({ ...id, primitiveId: p.primitiveId }).catch(() => {});
      }
    }
  }
}

const fixTargets = {
  R6: { '1': 'VBUS', '2': 'DIS' },
  R7: { '1': 'DIS', '2': 'THR' },
  C4: { '1': 'GND', '2': 'THR' },
  U2: { '5': 'CTRL', '7': 'DIS', '2': 'THR', '6': 'THR' }
};
for (const [des, pinMap] of Object.entries(fixTargets)) {
  const comp = await eda.sch_SourcePrimitiveComponent.get({ ...id, designator: des });
  const geom = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: comp.value.primitiveId });
  for (const p of geom.value) {
    const targetNet = pinMap[String(p.pinNumber)];
    if (!targetNet) continue;
    await eda.sch_SourcePrimitiveWire.removePinWires({ ...id, primitiveId: comp.value.primitiveId, pinId: p.pinId });
    const d = { left: [-STUB, 0], right: [STUB, 0], top: [0, STUB], bottom: [0, -STUB] }[p.side];
    await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[p.x, p.y], [p.x + d[0], p.y + d[1]]], net: targetNet });
  }
}

// 3. 为 U2 电源轨 VBUS 补齐 100nF 去耦电容 C6
const c6 = await eda.sch_SourcePrimitiveComponent.add({
  ...id, libraryUuid: LIB, name: 'CC0603KRX7R9BB104', x: 780, y: 320, designator: 'C6', rotation: 90
});
const c6Geom = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: c6.value.primitiveId });
for (const p of c6Geom.value) {
  const net = String(p.pinNumber) === '1' ? 'GND' : 'VBUS';
  const d = { left: [-STUB, 0], right: [STUB, 0], top: [0, STUB], bottom: [0, -STUB] }[p.side];
  await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[p.x, p.y], [p.x + d[0], p.y + d[1]]], net });
}

await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 60000 });
await new Promise(r => eda.sys_Timer.setTimeoutTimer('fix-settle1-' + Math.random(), 1500, r));
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });

// 二次扫描并清理任何残余悬空线段（兼容全在线模式异步刷新延迟）
const postDrc = await eda.sch_Drc.check(true, false, true);
let cleanedExtra = 0;
for (const v of postDrc) {
  if (v.rule === 'SHOWDANDLING') {
    for (const p of (v.primitives || [])) {
      if (p.primitiveId) {
        await eda.sch_SourcePrimitiveWire.remove({ ...id, primitiveId: p.primitiveId }).catch(() => {});
        cleanedExtra++;
      }
    }
  }
}
if (cleanedExtra > 0) {
  await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 60000 });
  await new Promise(r => eda.sys_Timer.setTimeoutTimer('fix-settle2-' + Math.random(), 1500, r));
  await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });
}
return { fixed: true, cleanedExtra };
"""


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    env = dict(**__import__("os").environ, PYTHONIOENCODING="utf-8")
    cli_path, _ = jp.find_cli_executable()
    if not cli_path:
        raise RuntimeError("未检测到 lceda-pro / easyeda-pro")
    sid = jp.get_or_open_session(cli_path, None, ensure_open=True)
    case_dir = Path(__file__).resolve().parent

    print("[Case 2] 1/4 创建包含 T 型假连通断线、悬空外壳、缺失去耦的故障工程...")
    jp.invoke_js(cli_path, sid, SETUP_BROKEN_JS, timeout_ms=120000)

    print("[Case 2] 2/4 执行严格防废板审计 (audit --strict)...")
    proc_before = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/jlc_pilot.py"),
            "audit",
            "--session",
            sid,
            "--json",
            "--strict",
            "--report-file",
            str(case_dir / "audit_broken.md"),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )
    rep_before = json.loads(proc_before.stdout)
    ea_before = rep_before["electricalAudit"]
    print(
        f"  -> 表面 DRC Error 数: {ea_before['schDrcErrorCount']}（假安全！） | "
        f"JLC-Pilot 揪出孤立断线网络: {len(ea_before['singlePinIsolatedNets'])} 个 | "
        f"悬空导线警告: {ea_before['danglingWireWarnCount']} 条 | "
        f"未接地外壳引脚: {len(ea_before['ungroundedShieldPins'])} 个 | "
        f"缺失去耦电源轨: {ea_before['missingDecouplingRails']}"
    )
    assert proc_before.returncode == 2, "严格模式应当拦截故障工程并返回退出码 2！"
    assert ea_before["schDrcErrorCount"] == 0, "故障工程应当复现 DRC 0 Error 假安全现象"
    assert len(ea_before["singlePinIsolatedNets"]) > 0 or ea_before["danglingWireWarnCount"] > 0

    print("[Case 2] 3/4 执行网表断线重连、外壳接地与去耦电容自动补齐...")
    jp.invoke_js(cli_path, sid, FIX_BROKEN_JS, timeout_ms=120000)

    print("[Case 2] 4/4 重新执行严格防废板审计验证闭环...")
    proc_after = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/jlc_pilot.py"),
            "audit",
            "--session",
            sid,
            "--json",
            "--strict",
            "--report-file",
            str(case_dir / "audit_fixed.md"),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )
    rep_after = json.loads(proc_after.stdout)
    ea_after = rep_after["electricalAudit"]
    print(
        f"  -> 修复后孤立断线网络: {len(ea_after['singlePinIsolatedNets'])} 个 | "
        f"SHOWDANDLING: {ea_after['danglingWireWarnCount']} 条 | "
        f"未接地外壳: {len(ea_after['ungroundedShieldPins'])} 个 | "
        f"缺失去耦电源轨: {ea_after['missingDecouplingRails']}"
    )
    if proc_after.returncode != 0:
        print("  -> 残留致命项诊断:", json.dumps(rep_after["health"], ensure_ascii=False, indent=2))
        raise AssertionError("修复后严格审计仍未通过，请查看上方诊断信息")
    assert rep_after["health"]["fabricationReady"] is True
    assert len(ea_after["singlePinIsolatedNets"]) == 0
    assert ea_after["danglingWireWarnCount"] == 0
    assert len(ea_after["ungroundedShieldPins"]) == 0
    assert len(ea_after["missingDecouplingRails"]) == 0
    print("[Case 2] ✅ 全部防废板排雷与自动修复断言通过！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
