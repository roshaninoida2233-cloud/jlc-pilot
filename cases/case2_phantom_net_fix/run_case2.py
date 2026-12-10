#!/usr/bin/env python3
"""
测试案例 2：原理图“假 0-Error”T 型断线废板排雷与模块化实线自动修复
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

SETUP_BROKEN_JS = r"""
const LIB = '0819f05c4eef4c71ace90d822a990e87';
await eda.sch_Document.save().catch(() => {});
await eda.pcb_Document.save().catch(() => {});
const ts = Date.now();
const projectUuid = await eda.dmt_Project.createProject(
  'Case2_假连通废板排雷_' + ts, 'case2-phantom-net-' + ts,
  undefined, undefined, 'JLC-Pilot 案例2：DRC 0-Error 假连通断线排雷与实线修复'
);
for (let attempt = 0; attempt < 15; attempt++) {
  await new Promise(r => eda.sys_Timer.setTimeoutTimer('cp2-' + attempt + '-' + Math.random(), 1000, r));
  await eda.dmt_Project.openProject(projectUuid).catch(() => {});
  await eda.dmt_Project.waitForReady(projectUuid, 15000).catch(() => {});
  const cur = await eda.dmt_Project.getCurrentProjectInfo().catch(() => null);
  if (cur && cur.uuid === projectUuid) break;
}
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

for (const b of [
  { x: 60,  y: 350, w: 300, h: 380, title: '[1] Type-C 供电输入 (外壳漏接地隐患)' },
  { x: 400, y: 350, w: 560, h: 380, title: '[2] TLC555 振荡器 (T型未拆线假连通 + 缺去耦隐患)' },
]) {
  await eda.sch_SourcePrimitiveRectangle.add({ ...id, x: b.x, y: b.y, width: b.w, height: b.h });
  await eda.sch_SourcePrimitiveText.add({ ...id, x: b.x + 10, y: b.y + b.h - 20, text: b.title });
}

async function addPart(des, name, x, y, rot = 0) {
  const r = await eda.sch_SourcePrimitiveComponent.add({ ...id, libraryUuid: LIB, name, x, y, designator: des, rotation: rot });
  const g = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: r.value.primitiveId });
  const pins = {}, bySide = {};
  for (const p of g.value) { pins[String(p.pinNumber)] = p; bySide[p.side] = p; }
  return { pid: r.value.primitiveId, pins, rawPins: g.value, top: bySide.top, bot: bySide.bottom };
}
const w = (pts, net) => eda.sch_SourcePrimitiveWire.add(net ? { ...id, line: pts, net } : { ...id, line: pts });
const pwr = (net, x, y) => eda.sch_SourcePrimitiveComponent.addNetFlag({ ...id, type: 'Power', net, x, y, rotation: 0 });
const gnd = (x, y) => eda.sch_SourcePrimitiveComponent.addNetFlag({ ...id, type: 'Ground', net: 'GND', x, y, rotation: 0 });

const USB1 = await addPart('USB1', 'TYPE-C-31-M-12', 220, 560, 0);
const R1   = await addPart('R1',   '0603WAF5101T5E', 145, 445, 90);
const R2   = await addPart('R2',   '0603WAF5101T5E', 190, 445, 90);

// USB1 实线连 VBUS/GND/CC1/CC2，但故意悬空右侧 4 个 EH 外壳脚！
await w([[USB1.pins.A4B9.x, USB1.pins.A4B9.y], [110, USB1.pins.A4B9.y]], 'VBUS');
await w([[USB1.pins.B4A9.x, USB1.pins.B4A9.y], [110, USB1.pins.B4A9.y], [110, USB1.pins.A4B9.y]], 'VBUS');
await w([[110, USB1.pins.A4B9.y], [110, 680]], 'VBUS');
await pwr('VBUS', 110, 680);

await w([[USB1.pins.A1B12.x, USB1.pins.A1B12.y], [90, USB1.pins.A1B12.y], [90, USB1.pins.B1A12.y]], 'GND');
await w([[USB1.pins.B1A12.x, USB1.pins.B1A12.y], [90, USB1.pins.B1A12.y]], 'GND');
await w([[90, USB1.pins.B1A12.y], [90, 405]], 'GND');
await gnd(90, 405);

await w([[USB1.pins.A5.x, USB1.pins.A5.y], [145, USB1.pins.A5.y], [R1.top.x, R1.top.y]], 'CC1');
await w([[R1.bot.x, R1.bot.y], [145, 405]]);
await gnd(145, 405);
await w([[USB1.pins.B5.x, USB1.pins.B5.y], [125, USB1.pins.B5.y], [125, 485], [190, 485], [R2.top.x, R2.top.y]], 'CC2');
await w([[R2.bot.x, R2.bot.y], [190, 405]]);
await gnd(190, 405);
for (const p of USB1.rawPins) {
  if (['B8', 'B7', 'A6', 'A7', 'B6', 'A8'].includes(String(p.pinNumber))) {
    await eda.sch_SourcePin.setNoConnect({ ...id, primitiveId: USB1.pid, pinId: p.pinId, noConnect: true });
  }
}

// TLC555 模块：故意用未拆分的直通长线 + T 型中点搭接（表面 DRC 0 Error，实则断路！），且漏放 VDD 去耦电容 C6！
const U2 = await addPart('U2', 'TLC555QDRG4', 700, 540, 0);
const R6 = await addPart('R6', '0603WAF1002T5E', 500, 640, 90);
const R7 = await addPart('R7', '0603WAF1003T5E', 500, 540, 90);
const C4 = await addPart('C4', 'CL21A106KAYNNNE_C15850', 500, 440, 90);
const C3 = await addPart('C3', 'CC0603KRX7R9BB104', 820, 465, 90);

await w([[U2.pins['1'].x, U2.pins['1'].y], [615, U2.pins['1'].y], [615, 495]]);
await gnd(615, 495);
await w([[U2.pins['4'].x, U2.pins['4'].y], [595, U2.pins['4'].y], [595, 615]]);
await pwr('VBUS', 595, 615);
await w([[U2.pins['8'].x, U2.pins['8'].y], [810, U2.pins['8'].y], [810, 645]]);
await pwr('VBUS', 810, 645);
await w([[U2.pins['5'].x, U2.pins['5'].y], [820, U2.pins['5'].y], [C3.top.x, C3.top.y]], 'CTRL');
await w([[C3.bot.x, C3.bot.y], [820, 415]]);
await gnd(820, 415);
await eda.sch_SourcePin.setNoConnect({ ...id, primitiveId: U2.pid, pinId: U2.pins['3'].pinId, noConnect: true });

// 致命错误示范：R6.bot -> R7.top 画一整根线，U2.7(DISCH) 落在其中点 (500, 590) 未拆分！
await w([[R6.top.x, R6.top.y], [500, 685]]);
await pwr('VBUS', 500, 685);
await w([[R6.bot.x, R6.bot.y], [R7.top.x, R7.top.y]]);
await w([[U2.pins['7'].x, U2.pins['7'].y], [790, U2.pins['7'].y], [790, 590], [500, 590]]);

// R7.bot -> C4.top 画一整根线，U2.2(TRIG) 与 U2.6(THRES) 落在其中点 (500, 490) 未拆分！
await w([[R7.bot.x, R7.bot.y], [C4.top.x, C4.top.y]]);
await w([[U2.pins['2'].x, U2.pins['2'].y], [500, U2.pins['2'].y], [500, 490]]);
await w([[U2.pins['6'].x, U2.pins['6'].y], [790, U2.pins['6'].y], [790, 415], [540, 415], [540, 490], [500, 490]]);
await w([[C4.bot.x, C4.bot.y], [500, 395]]);
await gnd(500, 395);

await eda.sch_SourceDocument.waitForPersistReady({ projectId: projectUuid, timeoutMs: 60000 });
return { projectUuid };
"""

FIX_BROKEN_JS = r"""
const LIB = '0819f05c4eef4c71ace90d822a990e87';
const proj = await eda.dmt_Project.getCurrentProjectInfo();
const projectId = proj.uuid;
const sch = (await eda.dmt_Schematic.getAllSchematicsInfo())[0];
const id = { projectId, schematicName: sch.name, pageName: sch.page[0].name };
const w = (pts, net) => eda.sch_SourcePrimitiveWire.add(net ? { ...id, line: pts, net } : { ...id, line: pts });
const pwr = (net, x, y) => eda.sch_SourcePrimitiveComponent.addNetFlag({ ...id, type: 'Power', net, x, y, rotation: 0 });
const gnd = (x, y) => eda.sch_SourcePrimitiveComponent.addNetFlag({ ...id, type: 'Ground', net: 'GND', x, y, rotation: 0 });

async function getPart(des) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...id, designator: des });
  const g = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: c.value.primitiveId });
  const pins = {}, bySide = {};
  for (const p of g.value) { pins[String(p.pinNumber)] = p; bySide[p.side] = p; }
  return { pid: c.value.primitiveId, pins, top: bySide.top, bot: bySide.bottom };
}

// 1. 将 USB1 右侧 4 个外壳脚 EH1~EH4 用分段同网名汇流实线全部接 GND 符号！
const USB1 = await getPart('USB1');
const eh4 = USB1.pins['4'], eh3 = USB1.pins['3'], eh2 = USB1.pins['2'], eh1 = USB1.pins['1'];
await w([[eh4.x, eh4.y], [285, eh4.y], [285, eh3.y]], 'GND');
await w([[eh3.x, eh3.y], [285, eh3.y]], 'GND');
await w([[285, eh3.y], [285, eh2.y]], 'GND');
await w([[eh2.x, eh2.y], [285, eh2.y]], 'GND');
await w([[285, eh2.y], [285, eh1.y]], 'GND');
await w([[eh1.x, eh1.y], [285, eh1.y]], 'GND');
await w([[285, eh1.y], [285, 455]], 'GND');
await gnd(285, 455);

// 2. 清除未拆分 T 型故障导线，按官方三叉结点规范分段同网名重绘完整实线！
const R6 = await getPart('R6'), R7 = await getPart('R7'), C4 = await getPart('C4'), U2 = await getPart('U2');
for (const [part, pObj] of [[R6, R6.bot], [R7, R7.top], [R7, R7.bot], [C4, C4.top], [U2, U2.pins['7']], [U2, U2.pins['2']], [U2, U2.pins['6']]]) {
  await eda.sch_SourcePrimitiveWire.removePinWires({ ...id, primitiveId: part.pid, pinId: pObj.pinId });
}

await w([[U2.pins['7'].x, U2.pins['7'].y], [790, U2.pins['7'].y], [790, 590], [500, 590]], 'DIS');
await w([[R6.bot.x, R6.bot.y], [500, 590]], 'DIS');
await w([[500, 590], [R7.top.x, R7.top.y]], 'DIS');

await w([[U2.pins['6'].x, U2.pins['6'].y], [790, U2.pins['6'].y], [790, 415], [540, 415], [540, 490]], 'THR');
await w([[U2.pins['2'].x, U2.pins['2'].y], [540, U2.pins['2'].y], [540, 490]], 'THR');
await w([[500, 490], [540, 490]], 'THR');
await w([[R7.bot.x, R7.bot.y], [500, 490]], 'THR');
await w([[500, 490], [C4.top.x, C4.top.y]], 'THR');

// 3. 在 U2.8(VDD) 旁就近补齐 100nF 去耦电容 C6 并用实线接入电源与地！
const c6Res = await eda.sch_SourcePrimitiveComponent.add({
  ...id, libraryUuid: LIB, name: 'CC0603KRX7R9BB104', x: 880, y: 600, designator: 'C6', rotation: 90
});
const c6Geom = (await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: c6Res.value.primitiveId })).value;
const c6Top = c6Geom.find(p => p.side === 'top'), c6Bot = c6Geom.find(p => p.side === 'bottom');
await w([[c6Top.x, c6Top.y], [880, 645]]);
await pwr('VBUS', 880, 645);
await w([[c6Bot.x, c6Bot.y], [880, 555]]);
await gnd(880, 555);

await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 60000 });
const schTab = await eda.dmt_EditorControl.openDocument(sch.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(schTab, 30000);
await new Promise(r => eda.sys_Timer.setTimeoutTimer('fix-settle1-' + Math.random(), 1500, r));
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });

// 自动隐藏冗余/竖排导线组 Name 文字，让原理图清爽无叠字
const shownOnce = new Set();
for (const wire of await eda.sch_PrimitiveWire.getAll()) {
  for (const a of await eda.sch_PrimitiveAttribute.getAll(wire.getState_PrimitiveId()).catch(() => [])) {
    if (a.getState_Key() !== 'Name' || !a.getState_ValueVisible()) continue;
    const val = (a.getState_Value() || '').trim();
    const rot = a.getState_Rotation() || 0;
    if (val === 'GND' || val === 'VBUS' || rot !== 0 || shownOnce.has(val)) {
      await eda.sch_PrimitiveAttribute.modify(a.getState_PrimitiveId(), { valueVisible: false }).catch(() => {});
    } else {
      shownOnce.add(val);
    }
  }
}
await eda.sch_Document.save();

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
    env = dict(**os.environ, PYTHONIOENCODING="utf-8")
    cli_path, _ = jp.find_cli_executable()
    if not cli_path:
        raise RuntimeError("未检测到 lceda-pro / easyeda-pro")
    sid = jp.get_or_open_session(cli_path, None, ensure_open=True)
    case_dir = Path(__file__).resolve().parent

    print("[Case 2] 1/4 创建模块化实线故障工程（T 型未拆线假连通 + 外壳悬空 + 缺去耦电容）...")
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
    assert proc_before.returncode == 2
    assert ea_before["schDrcErrorCount"] == 0
    assert len(ea_before["singlePinIsolatedNets"]) > 0 or ea_before["danglingWireWarnCount"] > 0

    print("[Case 2] 3/4 执行三叉交点分段实线重连、外壳接地汇流与就近去耦电容补齐...")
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
        raise AssertionError("修复后严格审计仍未通过")
    assert rep_after["health"]["fabricationReady"] is True
    assert len(ea_after["singlePinIsolatedNets"]) == 0
    assert ea_after["danglingWireWarnCount"] == 0
    assert len(ea_after["ungroundedShieldPins"]) == 0
    assert len(ea_after["missingDecouplingRails"]) == 0
    print("[Case 2] ✅ 全部防废板排雷与实线修复断言通过！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
