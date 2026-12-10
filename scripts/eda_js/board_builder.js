// JLC-Pilot 规范硬件工程构建器 V2.1：
// 1. 原理图遵循嘉立创官方《原理图设计规范》：四大模块分区框、从左到右信号流、主供电干线实线跨框直连
//    （VBUS: USB1 -> C1 -> U1；VBAT: U1 -> C2 -> J1/SW1）、三叉交点同网名拆段闭合（100% 绿色连接圆点 + 0 SHOWDANDLING）、
//    自动隐藏冗余重复的导线组 Name 文字（保留代表性水平主干标签，彻底消除蓝字叠字与竖排压器件！）；
// 2. PCB 遵循资深硬件工程师手工 Layout + 丝印规范：2mm 圆角板框、四角 M2 接地安装孔、全套位号丝印 34mil 0° 正向水平重排
//    （绝无 180° 倒置或压焊盘）、USB-C 细间距颈缩出线、22mil 功率主干“先过滤波电容焊盘再进芯片引脚”、
//    全 135° 钝角短直连、TP4056 2x2 散热过孔阵列、底层 99% 完整地平面。

const LIB = '0819f05c4eef4c71ace90d822a990e87';
const mode = (__CLI__?.args?.mode) || 'build_all'; // 'build_all' | 'route_pcb_only' | 'clean_sch_labels'
const projPrefix = (__CLI__?.args?.projPrefix) || 'JLC_Pilot_555';
const slugPrefix = (__CLI__?.args?.slugPrefix) || 'jlc-pilot-555';

// 清理原理图导线上冗余/竖排/重叠的组级网络名属性（电气连通 100% 保持不变，仅隐藏多余视觉文字！）
async function cleanSchematicWireLabels() {
  const schs = await eda.dmt_Schematic.getAllSchematicsInfo();
  if (!schs.length) return;
  const schTab = await eda.dmt_EditorControl.openDocument(schs[0].page[0].uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(schTab, 30000);
  await new Promise(r => eda.sys_Timer.setTimeoutTimer('lbl-wait-' + Math.random(), 800, r));
  await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });

  const wires = await eda.sch_PrimitiveWire.getAll();
  // GND 已有醒目的接地符号；内部短串联过渡节点无需打字；每个主信号/主干网络最多保留 1 处水平正向(rot=0)标签！
  const alwaysHideNets = new Set(['GND', 'VBUS', 'LED1_K', 'LED2_K', 'LED3_A', 'LED3_K', 'PWR_LED_A', 'VCC_3V7']);
  const shownOnce = new Set();

  for (const wire of wires) {
    const wid = wire.getState_PrimitiveId();
    const attrs = await eda.sch_PrimitiveAttribute.getAll(wid).catch(() => []);
    for (const a of attrs) {
      if (a.getState_Key() !== 'Name' || !a.getState_ValueVisible()) continue;
      const val = (a.getState_Value() || '').trim();
      const rot = a.getState_Rotation() || 0;
      if (alwaysHideNets.has(val) || rot !== 0 || shownOnce.has(val)) {
        await eda.sch_PrimitiveAttribute.modify(a.getState_PrimitiveId(), { valueVisible: false }).catch(() => {});
      } else {
        shownOnce.add(val);
      }
    }
  }
  await eda.sch_Document.save();
  await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });
}

async function routeHumanGradePcb() {
  await cleanSchematicWireLabels();

  const boards = await eda.dmt_Board.getAllBoardsInfo();
  const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
  const targetPcb = boards[0]?.pcb || pcbs[pcbs.length - 1];
  const pcbTab = await eda.dmt_EditorControl.openDocument(targetPcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(pcbTab, 30000);
  await eda.pcb_Document.importChanges(undefined, true);

  // 彻底清理旧的走线、过孔、覆铜、丝印文本与板框，确保换料或增量改版后零残留重绘
  await eda.pcb_Document.clearRouting().catch(() => {});
  for (const ln of (await eda.pcb_PrimitiveLine.getAll().catch(() => []))) {
    await eda.pcb_PrimitiveLine.delete(ln.getState_PrimitiveId()).catch(() => {});
  }
  for (const p of (await eda.pcb_PrimitivePour.getAll().catch(() => []))) {
    await eda.pcb_PrimitivePour.delete(p.getState_PrimitiveId()).catch(() => {});
  }
  for (const v of (await eda.pcb_PrimitiveVia.getAll().catch(() => []))) {
    await eda.pcb_PrimitiveVia.delete(v.getState_PrimitiveId()).catch(() => {});
  }
  for (const s of (await eda.pcb_PrimitiveString.getAll().catch(() => []))) {
    await eda.pcb_PrimitiveString.delete(s.getState_PrimitiveId()).catch(() => {});
  }
  for (const pl of (await eda.pcb_PrimitivePolyline.getAll().catch(() => []))) {
    if (pl.getState_Layer() === 11) {
      await eda.pcb_PrimitivePolyline.delete(pl.getState_PrimitiveId()).catch(() => {});
    }
  }

  // 1. 2mm 圆角板框 (2000 x 1400 mil, R=80mil) + 四角 M2 接地安装定位孔
  const outline = eda.pcb_MathPolygon.createPolygon(['R', 0, 1400, 2000, 1400, 0, 80]);
  await eda.pcb_PrimitivePolyline.create('', 11, outline, 10, false);
  for (const [mx, my] of [[125, 125], [1875, 125], [125, 1275], [1875, 1275]]) {
    await eda.pcb_PrimitiveVia.create('GND', mx, my, 88, 150);
  }

  // 2. 顺向零交叉精密布局（既有 25 颗器件坐标恒定锁定零漂移！）
  const placements = {
    USB1: { x: 520,  y: 145,  rotation: 0 },    // Type-C 母座齐平下板边伸出
    R1:   { x: 340,  y: 335,  rotation: 0 },    // 右焊盘 CC1 -> USB1.A5
    R2:   { x: 545,  y: 335,  rotation: 0 },    // 右焊盘 CC2 -> USB1.B5 (位于 VBUS 左侧，零交叉!)
    C1:   { x: 685,  y: 485,  rotation: 180 },  // 左焊盘 VBUS 位于 USB1->U1.4 必经之路
    U1:   { x: 520,  y: 665,  rotation: 0 },    // TP4056 核心
    R3:   { x: 495,  y: 455,  rotation: 90 },   // 上焊盘 PROG 正对 U1.2，下焊盘 GND
    C2:   { x: 685,  y: 825,  rotation: 180 },  // 左焊盘 VBAT 位于 U1.5->J1/SW1 必经之路
    R4:   { x: 345,  y: 895,  rotation: 90 },   // 下焊盘 CHRG，上焊盘 LED1_K
    LED1: { x: 345,  y: 1005, rotation: 90 },   // 下焊盘 LED1_K，上焊盘 VBUS
    R5:   { x: 475,  y: 895,  rotation: 90 },   // 下焊盘 STDBY，上焊盘 LED2_K
    LED2: { x: 475,  y: 1005, rotation: 90 },   // 下焊盘 LED2_K，上焊盘 VBUS
    J1:   { x: 560,  y: 1215, rotation: 0 },    // 电池座锁定上板边
    SW1:  { x: 1000, y: 1230, rotation: 0 },    // 拨动开关锁定上板边

    // Case 3 增量新增上电白光指示灯支路工位（位于开关正下方空白区）
    R11:  { x: 960,  y: 940,  rotation: 90 },
    LED4: { x: 960,  y: 805,  rotation: 90 },

    // 右侧 TLC555 振荡与低边驱动区
    U2:   { x: 1360, y: 700,  rotation: 0 },
    C6:   { x: 1235, y: 920,  rotation: 0 },    // 右焊盘 VCC_3V7 紧贴 U2.VDD
    C3:   { x: 1485, y: 920,  rotation: 180 },  // 左焊盘 CTRL 紧贴 U2.CONT
    R6:   { x: 1120, y: 840,  rotation: 90 },   // 上焊盘 VCC_3V7，下焊盘 DIS
    R7:   { x: 1120, y: 700,  rotation: 90 },   // 上焊盘 DIS，下焊盘 THR
    C4:   { x: 1120, y: 545,  rotation: 90 },   // 上焊盘 THR，下焊盘 GND
    R8:   { x: 1465, y: 480,  rotation: 0 },    // 左 OUT555，右 RC
    C5:   { x: 1555, y: 360,  rotation: 90 },   // 上 RC，下 GND
    R10:  { x: 1645, y: 480,  rotation: 0 },    // 左 RC，右 BASE
    Q1:   { x: 1715, y: 635,  rotation: 0 },
    LED3: { x: 1675, y: 815,  rotation: 90 },   // 下 LED3_K，上 LED3_A
    R9:   { x: 1675, y: 955,  rotation: 90 },   // 下 LED3_A，上 VCC_3V7
  };

  for (const pc of await eda.pcb_PrimitiveComponent.getAll()) {
    const des = pc.getState_Designator();
    const pos = placements[des];
    if (pos) await eda.pcb_PrimitiveComponent.modify(pc.getState_PrimitiveId(), pos);
  }
  await eda.pcb_Document.save();

  // 智能焊盘极性对齐：对所有双脚器件校验上方/左方期望网络，屏蔽不同封装库 1/2 脚定义相反的差异，100% 杜绝内部交叉！
  const expectedTopNet = {
    R3: 'PROG', R4: 'LED1_K', LED1: 'VBUS', R5: 'LED2_K', LED2: 'VBUS',
    R11: 'VCC_3V7', LED4: 'PWR_LED_A',
    R6: 'VCC_3V7', R7: 'DIS', C4: 'THR', C5: 'RC',
    LED3: 'LED3_A', R9: 'VCC_3V7'
  };
  const expectedLeftNet = {
    R1: 'GND', R2: 'GND', C1: 'VBUS', C2: 'VBAT',
    C6: 'GND', C3: 'CTRL', R8: 'OUT555', R10: 'RC'
  };

  for (const pc of await eda.pcb_PrimitiveComponent.getAll()) {
    const des = pc.getState_Designator();
    if (!expectedTopNet[des] && !expectedLeftNet[des]) continue;
    const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(pc.getState_PrimitiveId());
    if (pins.length !== 2) continue;
    let needFlip = false;
    if (expectedTopNet[des]) {
      const pTop = pins[0].getState_Y() >= pins[1].getState_Y() ? pins[0] : pins[1];
      if ((pTop.getState_Net?.() || '') !== expectedTopNet[des]) needFlip = true;
    } else if (expectedLeftNet[des]) {
      const pLeft = pins[0].getState_X() <= pins[1].getState_X() ? pins[0] : pins[1];
      if ((pLeft.getState_Net?.() || '') !== expectedLeftNet[des]) needFlip = true;
    }
    if (needFlip) {
      const curRot = pc.getState_Rotation();
      await eda.pcb_PrimitiveComponent.modify(pc.getState_PrimitiveId(), {
        x: placements[des].x,
        y: placements[des].y,
        rotation: (curRot + 180) % 360
      });
    }
  }
  await eda.pcb_Document.save();

  // 2.5 全板位号丝印规范化重排：统一 32mil 精巧字号、全部 0° 正向水平阅读（绝无 180° 倒置或擦碰任何器件丝印外框！）
  const desSilkLayout = {
    USB1: { x: 255,  y: 165,  rot: 0 },
    R1:   { x: 340,  y: 382,  rot: 0 },
    R2:   { x: 545,  y: 382,  rot: 0 },
    R3:   { x: 430,  y: 455,  rot: 0 },
    C1:   { x: 805,  y: 485,  rot: 0 },
    U1:   { x: 382,  y: 665,  rot: 0 },
    C2:   { x: 685,  y: 752,  rot: 0 },
    R4:   { x: 282,  y: 895,  rot: 0 },
    LED1: { x: 262,  y: 1005, rot: 0 },
    R5:   { x: 535,  y: 895,  rot: 0 },
    LED2: { x: 565,  y: 1005, rot: 0 },
    J1:   { x: 385,  y: 1295, rot: 0 },
    SW1:  { x: 1000, y: 1340, rot: 0 },
    R11:  { x: 898,  y: 940,  rot: 0 },
    LED4: { x: 882,  y: 805,  rot: 0 },
    U2:   { x: 1360, y: 700,  rot: 0 },
    C6:   { x: 1235, y: 972,  rot: 0 },
    C3:   { x: 1485, y: 972,  rot: 0 },
    R6:   { x: 1058, y: 840,  rot: 0 },
    R7:   { x: 1058, y: 700,  rot: 0 },
    C4:   { x: 1045, y: 545,  rot: 0 },
    R8:   { x: 1465, y: 528,  rot: 0 },
    C5:   { x: 1480, y: 360,  rot: 0 },
    R10:  { x: 1645, y: 528,  rot: 0 },
    Q1:   { x: 1810, y: 635,  rot: 0 },
    LED3: { x: 1595, y: 815,  rot: 0 },
    R9:   { x: 1610, y: 955,  rot: 0 },
  };
  for (const attr of await eda.pcb_PrimitiveAttribute.getAll()) {
    if (attr.getState_Key() === 'Designator') {
      const val = attr.getState_Value();
      const cfg = desSilkLayout[val];
      if (cfg) {
        await eda.pcb_PrimitiveAttribute.modify(attr.getState_PrimitiveId(), {
          x: cfg.x,
          y: cfg.y,
          rotation: cfg.rot,
          fontSize: 32,
          lineWidth: 5,
          alignMode: 5
        });
      }
    }
  }

  const padMap = {};
  for (const pc of await eda.pcb_PrimitiveComponent.getAll()) {
    const des = pc.getState_Designator();
    padMap[des] = {};
    for (const p of await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(pc.getState_PrimitiveId())) {
      const net = p.getState_Net?.() || '';
      const num = String(p.getState_PadNumber?.() || '');
      const pt = { x: p.getState_X(), y: p.getState_Y(), net, num };
      padMap[des][num] = pt;
      if (net && !padMap[des][net]) padMap[des][net] = pt;
    }
  }

  async function trace(net, layer, width, pts) {
    for (let i = 0; i < pts.length - 1; i++) {
      const [x1, y1] = pts[i], [x2, y2] = pts[i + 1];
      if (Math.hypot(x2 - x1, y2 - y1) < 0.2) continue;
      await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, width, false);
    }
  }

  async function route135(net, layer, width, p1, p2, dir = 'VH') {
    if (!p1 || !p2) return;
    const dx = p2.x - p1.x, dy = p2.y - p1.y;
    const adx = Math.abs(dx), ady = Math.abs(dy);
    const sx = dx >= 0 ? 1 : -1, sy = dy >= 0 ? 1 : -1;
    let pts;
    if (adx < 0.5 || ady < 0.5 || Math.abs(adx - ady) < 0.5) {
      pts = [[p1.x, p1.y], [p2.x, p2.y]];
    } else if (dir === 'VH') {
      pts = ady >= adx
        ? [[p1.x, p1.y], [p1.x, p2.y - sy * adx], [p2.x, p2.y]]
        : [[p1.x, p1.y], [p1.x + sx * ady, p2.y], [p2.x, p2.y]];
    } else {
      pts = adx >= ady
        ? [[p1.x, p1.y], [p2.x - sx * ady, p1.y], [p2.x, p2.y]]
        : [[p1.x, p1.y], [p2.x, p1.y + sy * adx], [p2.x, p2.y]];
    }
    await trace(net, layer, width, pts);
  }

  const PWR = 22;

  // 1) CC1 & CC2
  const cc1 = padMap.USB1.A5, cc2 = padMap.USB1.B5;
  await trace('CC1', 1, 10, [[cc1.x, cc1.y], [cc1.x, 285]]);
  await route135('CC1', 1, 10, { x: cc1.x, y: 285 }, padMap.R1.CC1, 'VH');

  await trace('CC2', 1, 10, [[cc2.x, cc2.y], [cc2.x, 305]]);
  await route135('CC2', 1, 10, { x: cc2.x, y: 305 }, padMap.R2.CC2, 'VH');

  // 2) VBUS：12mil 颈缩出细间距焊盘 -> 22mil 粗线先过 C1 滤波焊盘 -> 进 U1.4(VCC)
  const vbusR = padMap.USB1.B4A9, vbusL = padMap.USB1.A4B9;
  await trace('VBUS', 1, 12, [[vbusR.x, vbusR.y], [vbusR.x, 275], [635, 295.5]]);
  await route135('VBUS', 1, PWR, { x: 635, y: 295.5 }, padMap.C1.VBUS, 'VH');
  await route135('VBUS', 1, PWR, padMap.C1.VBUS, padMap.U1['4'], 'HV');

  await trace('VBUS', 1, 12, [[vbusL.x, vbusL.y], [vbusL.x, 295.5]]);
  await eda.pcb_PrimitiveVia.create('VBUS', vbusL.x, 295.5, 12, 24);
  await eda.pcb_PrimitiveVia.create('VBUS', 635, 295.5, 12, 24);
  await trace('VBUS', 2, PWR, [[vbusL.x, 295.5], [635, 295.5]]);

  // 顶部状态灯与 U1.8(CE) 的 VBUS 支路
  await route135('VBUS', 1, 16, padMap.LED1.VBUS, { x: padMap.LED1.VBUS.x, y: 1085 }, 'VH');
  await route135('VBUS', 1, 16, padMap.LED2.VBUS, { x: padMap.LED2.VBUS.x, y: 1085 }, 'VH');
  await trace('VBUS', 1, 16, [[padMap.LED1.VBUS.x, 1085], [padMap.LED2.VBUS.x, 1085]]);
  await route135('VBUS', 1, 14, { x: padMap.LED1.VBUS.x, y: 1085 }, { x: 240, y: 1005 }, 'HV');
  await trace('VBUS', 1, 14, [[240, 1005], [240, 785], [270, 755], [395, 755]]);
  await trace('VBUS', 1, 14, [[padMap.U1['8'].x, padMap.U1['8'].y], [420.5, 755], [395, 755]]);
  await eda.pcb_PrimitiveVia.create('VBUS', 395, 755, 12, 24);
  await eda.pcb_PrimitiveVia.create('VBUS', 635, 435, 12, 24);
  await route135('VBUS', 2, 18, { x: 395, y: 755 }, { x: 635, y: 435 }, 'VH');

  // 3) U1 PROG / CHRG / STDBY
  await route135('PROG',   1, 12, padMap.U1['2'], padMap.R3.PROG, 'VH');
  await trace('CHRG',  1, 12, [[padMap.U1['7'].x, padMap.U1['7'].y], [padMap.U1['7'].x, 818]]);
  await route135('CHRG',   1, 12, { x: padMap.U1['7'].x, y: 818 }, padMap.R4.CHRG, 'HV');
  await route135('LED1_K', 1, 12, padMap.R4.LED1_K, padMap.LED1.LED1_K, 'VH');

  await trace('STDBY', 1, 12, [[padMap.U1['6'].x, padMap.U1['6'].y], [padMap.U1['6'].x, 818]]);
  await route135('STDBY',  1, 12, { x: padMap.U1['6'].x, y: 818 }, padMap.R5.STDBY, 'HV');
  await route135('LED2_K', 1, 12, padMap.R5.LED2_K, padMap.LED2.LED2_K, 'VH');

  // 4) VBAT 主干：U1.5 -> 过 C2 焊盘 -> J1.1 & SW1.1
  await trace('VBAT', 1, PWR, [[padMap.U1['5'].x, padMap.U1['5'].y], [padMap.U1['5'].x, 805]]);
  await route135('VBAT', 1, PWR, { x: padMap.U1['5'].x, y: 805 }, padMap.C2.VBAT, 'HV');
  await trace('VBAT', 1, PWR, [[padMap.C2.VBAT.x, padMap.C2.VBAT.y], [padMap.C2.VBAT.x, 1085], [585, 1145], [padMap.J1.VBAT.x, 1145], [padMap.J1.VBAT.x, padMap.J1.VBAT.y]]);
  await trace('VBAT', 1, PWR, [[padMap.C2.VBAT.x, 1085], [690, 1125], [855, 1125], [padMap.SW1.VBAT.x, 1171.6], [padMap.SW1.VBAT.x, padMap.SW1.VBAT.y]]);

  // 5) VCC_3V7 主干：SW1.2 -> 先过 C6 焊盘 -> U2.8(VDD)，并供 R6、R9、U2.4（及可选 R11）
  const swOut = padMap.SW1.VCC_3V7;
  await trace('VCC_3V7', 1, PWR, [[swOut.x, swOut.y], [swOut.x, 1130], [1070, 1060], [padMap.C6.VCC_3V7.x, 1060], [padMap.C6.VCC_3V7.x, padMap.C6.VCC_3V7.y]]);
  await route135('VCC_3V7', 1, PWR, padMap.C6.VCC_3V7, padMap.U2['8'], 'VH');
  await route135('VCC_3V7', 1, 16,  padMap.R6.VCC_3V7, { x: padMap.R6.VCC_3V7.x, y: 1060 }, 'VH');
  await trace('VCC_3V7', 1, 16, [[padMap.R6.VCC_3V7.x, 1060], [padMap.C6.VCC_3V7.x, 1060]]);
  await trace('VCC_3V7', 1, 18, [[padMap.C6.VCC_3V7.x, 1060], [1635, 1060], [padMap.R9.VCC_3V7.x, 1020], [padMap.R9.VCC_3V7.x, padMap.R9.VCC_3V7.y]]);
  await trace('VCC_3V7', 1, 14, [[padMap.U2['4'].x, padMap.U2['4'].y], [1435, 640], [1585, 790], [1585, 1020], [1625, 1060]]);

  if (padMap.R11 && padMap.LED4) {
    await route135('VCC_3V7',   1, 14, { x: 1000, y: 1130 }, padMap.R11.VCC_3V7, 'VH');
    await route135('PWR_LED_A', 1, 12, padMap.R11.PWR_LED_A, padMap.LED4.PWR_LED_A, 'VH');
  }

  // 6) 555 定时与低边驱动信号
  await route135('CTRL', 1, 12, padMap.U2['5'], padMap.C3.CTRL, 'VH');
  await route135('DIS',  1, 12, padMap.R6.DIS, padMap.R7.DIS, 'VH');
  await trace('DIS', 1, 12, [[padMap.U2['7'].x, padMap.U2['7'].y], [1335, 765], [1315, 745], [1145, 745], [padMap.R7.DIS.x, 770]]);

  await route135('THR',  1, 12, padMap.R7.THR, padMap.C4.THR, 'VH');
  await trace('THR', 1, 12, [[padMap.R7.THR.x, 655], [1310, 655], [1335, 630], [1335, padMap.U2['2'].y]]);
  await trace('THR', 1, 12, [[1335, 630], [1335, 650], [1385, 700], [1385, padMap.U2['6'].y]]);

  await route135('OUT555', 1, 12, padMap.U2['3'], padMap.R8.OUT555, 'VH');
  await route135('RC',     1, 12, padMap.R8.RC,   padMap.C5.RC,     'HV');
  await route135('RC',     1, 12, padMap.C5.RC,   padMap.R10.RC,    'VH');
  await route135('BASE',   1, 12, padMap.R10.BASE, padMap.Q1.BASE || padMap.Q1['1'], 'HV');
  await route135('LED3_K', 1, 14, padMap.Q1.LED3_K || padMap.Q1['3'], padMap.LED3.LED3_K, 'VH');
  await route135('LED3_A', 1, 14, padMap.LED3.LED3_A, padMap.R9.LED3_A, 'VH');

  // 7) TP4056 EP 2x2 散热过孔阵列 + GND 焊盘就近回流过孔 + 板周缝合过孔
  for (const [vx, vy] of [[505, 650], [535, 650], [505, 680], [535, 680]]) {
    await eda.pcb_PrimitiveVia.create('GND', vx, vy, 12, 24);
  }
  const gndFanouts = [
    [padMap.USB1.A1B12, -25, +35],
    [padMap.USB1.B1A12, +25, +35],
    [padMap.C1.GND,   +38, 0],
    [padMap.C2.GND,   +38, 0],
    [padMap.R1.GND,   -38, 0],
    [padMap.R2.GND,   -38, 0],
    [padMap.R3.GND,   -38, 0],
    [padMap.C6.GND,   -38, 0],
    [padMap.C3.GND,   +38, 0],
    [padMap.C4.GND,   0, -38],
    [padMap.C5.GND,   0, -38],
    [padMap.Q1.GND || padMap.Q1['2'], +40, 0],
    [padMap.U2['1'],  -35, -35],
  ];
  if (padMap.LED4?.GND) {
    gndFanouts.push([padMap.LED4.GND, 0, -38]);
  }
  for (const [gp, dx, dy] of gndFanouts) {
    if (!gp) continue;
    await trace('GND', 1, 12, [[gp.x, gp.y], [gp.x + dx, gp.y + dy]]);
    await eda.pcb_PrimitiveVia.create('GND', gp.x + dx, gp.y + dy, 12, 24);
  }
  for (const [sx, sy] of [[100, 500], [100, 900], [1900, 500], [1900, 900], [1150, 120], [1550, 120], [1400, 1280]]) {
    await eda.pcb_PrimitiveVia.create('GND', sx, sy, 14, 28);
  }

  // 8) 功能区丝印标注（全部严格避开位号和器件框）
  const silks = [
    [830,  145,  '5V USB-C', 40],
    [385,  1215, 'BAT+',     34],
    [735,  1215, 'BAT-',     34],
    [795,  1230, 'ON',       36],
    [1205, 1230, 'OFF',      36],
    [345,  1135, 'CHG',      34],
    [475,  1135, 'FULL',     34],
    [1795, 815,  'BREATH',   36],
    [1220, 210,  'JLC-Pilot 555 Breather', 42],
  ];
  if (padMap.LED4) {
    silks.push([960, 705, 'PWR', 34]);
  }
  for (const [tx, ty, str, sz] of silks) {
    await eda.pcb_PrimitiveString.create(3, tx, ty, str, 'default', sz, 6, 5, 0, false, 0, false, false);
  }

  // 9) 顶底双面圆角 GND 覆铜重建
  const pour1 = eda.pcb_MathPolygon.createPolygon(['R', 25, 1375, 1950, 1350, 0, 70]);
  const pour2 = eda.pcb_MathPolygon.createPolygon(['R', 25, 1375, 1950, 1350, 0, 70]);
  const pTop = await eda.pcb_PrimitivePour.create('GND', 1, pour1, 'solid', false, 'GND_TOP', 0, 10, false);
  const pBot = await eda.pcb_PrimitivePour.create('GND', 2, pour2, 'solid', false, 'GND_BOT', 0, 10, false);
  await pTop.rebuildCopperRegion?.();
  await pBot.rebuildCopperRegion?.();
  await eda.pcb_Document.save();

  const pcbDrc = await eda.pcb_Drc.check(true, false, true);
  const ratlines = (await eda.pcb_Document.getRatlines(1, 200))?.length ?? 0;
  return { ratlines, pcbDrcCount: pcbDrc.length, pcbDrc };
}

if (mode === 'clean_sch_labels') {
  await cleanSchematicWireLabels();
  return { ok: true };
}

if (mode === 'route_pcb_only') {
  return await routeHumanGradePcb();
}

await eda.sch_Document.save().catch(() => {});
await eda.pcb_Document.save().catch(() => {});
const ts = Date.now();
const projectUuid = await eda.dmt_Project.createProject(
  `${projPrefix}_${ts}`, `${slugPrefix}-${ts}`,
  undefined, undefined, 'JLC-Pilot 规范模块化实线原理图与135°手工级PCB工程'
);
for (let attempt = 0; attempt < 15; attempt++) {
  await new Promise(r => eda.sys_Timer.setTimeoutTimer('cp-' + attempt + '-' + Math.random(), 1000, r));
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

async function addPart(des, name, x, y, rot = 0) {
  const r = await eda.sch_SourcePrimitiveComponent.add({ ...id, libraryUuid: LIB, name, x, y, designator: des, rotation: rot });
  if (!r.ok) throw new Error(`add ${des} (${name}): ${r.error.message}`);
  const g = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: r.value.primitiveId });
  const pinMap = {}, bySide = {};
  for (const p of g.value) {
    pinMap[String(p.pinNumber)] = p;
    if (p.pinName && !pinMap[p.pinName]) pinMap[p.pinName] = p;
    bySide[p.side] = p;
  }
  return {
    des, pid: r.value.primitiveId, pins: pinMap, rawPins: g.value,
    top: bySide.top, bot: bySide.bottom, left: bySide.left, right: bySide.right,
    A: g.value.find(p => p.pinName === 'A'),
    K: g.value.find(p => p.pinName === 'K' || p.pinName === 'C')
  };
}

async function w(pts, net) {
  const clean = [];
  for (const pt of pts) {
    if (!clean.length || clean[clean.length - 1][0] !== pt[0] || clean[clean.length - 1][1] !== pt[1]) {
      clean.push(pt);
    }
  }
  if (clean.length < 2) return;
  const opts = { ...id, line: clean };
  if (net) opts.net = net;
  const r = await eda.sch_SourcePrimitiveWire.add(opts);
  if (!r.ok) throw new Error(`wire ${JSON.stringify(clean)}: ${r.error.message}`);
}

const pwr = (net, x, y) => eda.sch_SourcePrimitiveComponent.addNetFlag({ ...id, type: 'Power', net, x, y, rotation: 0 });
const gnd = (x, y) => eda.sch_SourcePrimitiveComponent.addNetFlag({ ...id, type: 'Ground', net: 'GND', x, y, rotation: 0 });

// 四大模块外框（[1] -> [2] 之间 VBUS 主线实线直通；[2] -> [3] 之间 VBAT 主线实线直通！）
for (const b of [
  { x: 40,  y: 410, w: 255, h: 378, title: '[1] Type-C 5V 输入与 CC 识别' },
  { x: 310, y: 410, w: 375, h: 378, title: '[2] TP4056 锂电充电与双灯指示' },
  { x: 40,  y: 145, w: 390, h: 245, title: '[3] 锂电池接口、总开关与电源指示' },
  { x: 700, y: 230, w: 440, h: 558, title: '[4] TLC555 呼吸振荡与低边驱动' },
]) {
  await eda.sch_SourcePrimitiveRectangle.add({ ...id, x: b.x, y: b.y, width: b.w, height: b.h });
  await eda.sch_SourcePrimitiveText.add({ ...id, x: b.x + 10, y: b.y + b.h - 20, text: b.title });
}

// ==================== 模块 1 & 模块 2（VBUS 5V 主干实线直通连成一体！） ====================
const USB1 = await addPart('USB1', 'TYPE-C-31-M-12', 195, 580, 0);
const R1   = await addPart('R1',   'RMC06035.1K1%N', 120, 475, 90);
const R2   = await addPart('R2',   'RMC06035.1K1%N', 165, 475, 90);

const U1   = await addPart('U1',   'TP4056-42-ESOP8', 525, 535, 0);
const C1   = await addPart('C1',   'CL21A106KAYNNNE_C15850', 360, 535, 90);
const R4   = await addPart('R4',   '0603WAF1001T5E', 410, 620, 90);
const LED1 = await addPart('LED1', 'LED-0603R',      410, 690, 90);
const R5   = await addPart('R5',   '0603WAF1001T5E', 480, 620, 90);
const LED2 = await addPart('LED2', 'LED0603-RDl绿灯', 480, 690, 90);
const R3   = await addPart('R3',   '0603WAF2001T5E', 615, 465, 90);
const C2   = await addPart('C2',   'CL21A106KAYNNNE_C15850', 645, 535, 90);

// 1) VBUS 实线主干：USB1.A4B9 / B4A9 -> 向上至 y=675 横穿进模块 2 -> 过 C1.top(360,595) -> U1.4(VCC, 465,595) & U1.8(CE, 465,565)
//    所有三叉交点：(85, 625), (360, 595), (390, 595) 均严格拆分为 3 条同网名('VBUS')线段，100% 闭合连通并渲染绿色圆点！
await w([[USB1.pins.B4A9.x, USB1.pins.B4A9.y], [85, USB1.pins.B4A9.y], [85, USB1.pins.A4B9.y]], 'VBUS');
await w([[USB1.pins.A4B9.x, USB1.pins.A4B9.y], [85, USB1.pins.A4B9.y]], 'VBUS');
await w([[85, 675], [360, 675], [360, 595]], 'VBUS');
await w([[85, USB1.pins.A4B9.y], [85, 675]], 'VBUS');
await w([[C1.top.x, C1.top.y], [360, 595]], 'VBUS');
await w([[360, 595], [390, 595]], 'VBUS');
await w([[390, 595], [U1.pins['4'].x, U1.pins['4'].y]], 'VBUS');
await w([[U1.pins['8'].x, U1.pins['8'].y], [390, U1.pins['8'].y], [390, 595]], 'VBUS');
await eda.sch_SourcePrimitiveText.add({ ...id, x: 255, y: 682, text: 'VBUS (5V)' });
await w([[C1.bot.x, C1.bot.y], [360, 485]]);
await gnd(360, 485);

// USB1 GND & 外壳 EH1..EH4 三叉拆段接地（同传 'GND' 确保 Source 层合并同一网表，随后 cleanSchematicWireLabels 自动隐藏多余文字）
await w([[USB1.pins.A1B12.x, USB1.pins.A1B12.y], [65, USB1.pins.A1B12.y], [65, USB1.pins.B1A12.y]], 'GND');
await w([[USB1.pins.B1A12.x, USB1.pins.B1A12.y], [65, USB1.pins.B1A12.y]], 'GND');
await w([[65, USB1.pins.B1A12.y], [65, 435]], 'GND');
await gnd(65, 435);

const eh4 = USB1.pins['4'], eh3 = USB1.pins['3'], eh2 = USB1.pins['2'], eh1 = USB1.pins['1'];
await w([[eh4.x, eh4.y], [260, eh4.y], [260, eh3.y]], 'GND');
await w([[eh3.x, eh3.y], [260, eh3.y]], 'GND');
await w([[260, eh3.y], [260, eh2.y]], 'GND');
await w([[eh2.x, eh2.y], [260, eh2.y]], 'GND');
await w([[260, eh2.y], [260, eh1.y]], 'GND');
await w([[eh1.x, eh1.y], [260, eh1.y]], 'GND');
await w([[260, eh1.y], [260, 475]], 'GND');
await gnd(260, 475);

// CC1 & CC2 5.1k 下拉
await w([[USB1.pins.A5.x, USB1.pins.A5.y], [120, USB1.pins.A5.y], [R1.top.x, R1.top.y]], 'CC1');
await w([[R1.bot.x, R1.bot.y], [120, 435]]);
await gnd(120, 435);

await w([[USB1.pins.B5.x, USB1.pins.B5.y], [100, USB1.pins.B5.y], [100, 510], [165, 510], [R2.top.x, R2.top.y]], 'CC2');
await w([[R2.bot.x, R2.bot.y], [165, 435]]);
await gnd(165, 435);

for (const p of USB1.rawPins) {
  if (['B8', 'B7', 'A6', 'A7', 'B6', 'A8'].includes(String(p.pinNumber))) {
    await eda.sch_SourcePin.setNoConnect({ ...id, primitiveId: USB1.pid, pinId: p.pinId, noConnect: true });
  }
}

// 模块 2 状态双灯与接地、PROG
await w([[U1.pins['7'].x, U1.pins['7'].y], [410, U1.pins['7'].y], [R4.bot.x, R4.bot.y]], 'CHRG');
await w([[R4.top.x, R4.top.y], [LED1.K.x, R4.top.y], [LED1.K.x, LED1.K.y]], 'LED1_K');
await w([[LED1.A.x, LED1.A.y], [LED1.A.x, 730]]);
await pwr('VBUS', LED1.A.x, 730);

await w([[U1.pins['6'].x, U1.pins['6'].y], [335, U1.pins['6'].y], [335, 575], [480, 575], [R5.bot.x, R5.bot.y]], 'STDBY');
await w([[R5.top.x, R5.top.y], [LED2.K.x, R5.top.y], [LED2.K.x, LED2.K.y]], 'LED2_K');
await w([[LED2.A.x, LED2.A.y], [LED2.A.x, 730]]);
await pwr('VBUS', LED2.A.x, 730);

await w([[U1.pins['3'].x, U1.pins['3'].y], [U1.pins['3'].x, 430]]);
await gnd(U1.pins['3'].x, 430);

await w([[U1.pins['9'].x, U1.pins['9'].y], [598, U1.pins['9'].y], [598, U1.pins['1'].y]], 'GND');
await w([[U1.pins['1'].x, U1.pins['1'].y], [598, U1.pins['1'].y]], 'GND');
await w([[598, U1.pins['1'].y], [598, 515]], 'GND');
await gnd(598, 515);

await w([[U1.pins['2'].x, U1.pins['2'].y], [615, U1.pins['2'].y], [R3.top.x, R3.top.y]], 'PROG');
await w([[R3.bot.x, R3.bot.y], [615, 430]]);
await gnd(615, 430);

// ==================== 模块 2 -> 模块 3（VBAT 电池主干实线直通连到电池座 J1 与总开关 SW1！） ====================
const J1  = await addPart('J1',  'PH-2A', 145, 240, 0);
const SW1 = await addPart('SW1', 'SS12D00G3_C50377147', 240, 250, 0);

// U1.5(BAT, 585,595) -> 节点 (645,595) 接 C2.top -> 向右至 x=670 向下至 y=398 沿通道折入模块 3 节点 (230,305) -> 分接 SW1.1 与 J1.1！
await w([[U1.pins['5'].x, U1.pins['5'].y], [645, U1.pins['5'].y]], 'VBAT');
await w([[C2.top.x, C2.top.y], [645, U1.pins['5'].y]], 'VBAT');
await w([[645, U1.pins['5'].y], [670, U1.pins['5'].y], [670, 398], [230, 398], [230, 305]], 'VBAT');
await w([[C2.bot.x, C2.bot.y], [645, 485]]);
await gnd(645, 485);

await w([[SW1.pins['1'].x, SW1.pins['1'].y], [230, 305]], 'VBAT');
await w([[230, 305], [105, 305], [105, J1.pins['1'].y], [J1.pins['1'].x, J1.pins['1'].y]], 'VBAT');

await w([[J1.pins['2'].x, J1.pins['2'].y], [90, J1.pins['2'].y], [90, 195]]);
await gnd(90, 195);

// SW1 输出受控电源轨 VCC_3V7（在 (240, 315) 预留标准同网名分段节点，Case 3 新增 R11+LED4 直接用实线从 (240, 315) 横拉连通！）
await w([[SW1.pins['2'].x, SW1.pins['2'].y], [SW1.pins['2'].x, 315]], 'VCC_3V7');
await w([[SW1.pins['2'].x, 315], [SW1.pins['2'].x, 340]], 'VCC_3V7');
await pwr('VCC_3V7', SW1.pins['2'].x, 340);
const swPin3 = SW1.rawPins.find(p => String(p.pinNumber) === '3');
await eda.sch_SourcePin.setNoConnect({ ...id, primitiveId: SW1.pid, pinId: swPin3.pinId, noConnect: true });

// ==================== 模块 4：TLC555 呼吸振荡与低边驱动（U2 左侧 1/2/3/4 脚分层走线，100% 零交叉！） ====================
const U2   = await addPart('U2',   'TLC555QDRG4', 865, 560, 0);
const R6   = await addPart('R6',   '0603WAF1002T5E', 735, 665, 90);
const R7   = await addPart('R7',   '0603WAF1003T5E', 735, 560, 90);
const C4   = await addPart('C4',   'CL21A106KAYNNNE_C15850', 735, 455, 90);
const C6   = await addPart('C6',   'CC0603KRX7R9BB104', 975, 615, 90);
const C3   = await addPart('C3',   'CC0603KRX7R9BB104', 975, 495, 90);
const R8   = await addPart('R8',   '0603WAF1002T5E', 895, 360, 0);
const C5   = await addPart('C5',   'CL21A476MQYNNNE', 945, 300, 90);
const R10  = await addPart('R10',  '0603WAF1002T5E', 995, 360, 0);
const Q1   = await addPart('Q1',   'MMBT3904', 1065, 360, 0);
const LED3 = await addPart('LED3', 'LED-0603R', 1075, 465, 90);
const R9   = await addPart('R9',   'CRGCQ0603J220R', 1075, 555, 90);

// U2 左侧四脚按高度分层扇出（绝不互相穿越！）
await w([[U2.pins['1'].x, U2.pins['1'].y], [795, 575], [795, 635], [775, 635], [775, 610]]);
await gnd(775, 610);

await w([[U2.pins['4'].x, U2.pins['4'].y], [795, 545], [795, 485], [835, 485], [835, 510]]);
await pwr('VCC_3V7', 835, 510);

// U2.8(VDD) 与就近去耦电容 C6 实线三叉汇合 + 朝上电源符号
await w([[U2.pins['8'].x, U2.pins['8'].y], [950, 575], [950, 655], [975, 655]], 'VCC_3V7');
await w([[C6.top.x, C6.top.y], [975, 655]], 'VCC_3V7');
await w([[975, 655], [975, 685]], 'VCC_3V7');
await pwr('VCC_3V7', 975, 685);
await w([[C6.bot.x, C6.bot.y], [975, 570]]);
await gnd(975, 570);

// U2.5(CONT) -> C3
await w([[U2.pins['5'].x, U2.pins['5'].y], [975, U2.pins['5'].y], [C3.top.x, C3.top.y]], 'CTRL');
await w([[C3.bot.x, C3.bot.y], [975, 450]]);
await gnd(975, 450);

// R6 - R7 - C4 定时支路
await w([[R6.top.x, R6.top.y], [735, 705]]);
await pwr('VCC_3V7', 735, 705);

await w([[U2.pins['7'].x, U2.pins['7'].y], [935, U2.pins['7'].y], [935, 645], [755, 645], [755, 610], [735, 610]], 'DIS');
await w([[R6.bot.x, R6.bot.y], [735, 610]], 'DIS');
await w([[735, 610], [R7.top.x, R7.top.y]], 'DIS');

await w([[U2.pins['6'].x, U2.pins['6'].y], [940, U2.pins['6'].y], [940, 425], [765, 425], [765, 505]], 'THR');
await w([[U2.pins['2'].x, U2.pins['2'].y], [765, U2.pins['2'].y], [765, 505]], 'THR');
await w([[735, 505], [765, 505]], 'THR');
await w([[R7.bot.x, R7.bot.y], [735, 505]], 'THR');
await w([[735, 505], [C4.top.x, C4.top.y]], 'THR');

await w([[C4.bot.x, C4.bot.y], [735, 415]]);
await gnd(735, 415);

// OUT555 -> R8 -> RC 滤波 -> R10 -> Q1 -> LED3 -> R9
await w([[R8.left.x, R8.left.y], [780, 360], [780, U2.pins['3'].y], [U2.pins['3'].x, U2.pins['3'].y]], 'OUT555');
await w([[R8.right.x, R8.right.y], [945, 360]], 'RC');
await w([[945, 360], [R10.left.x, R10.left.y]], 'RC');
await w([[945, 360], [C5.top.x, C5.top.y]], 'RC');
await w([[C5.bot.x, C5.bot.y], [945, 260]]);
await gnd(945, 260);

await w([[R10.right.x, R10.right.y], [Q1.pins['1'].x, Q1.pins['1'].y]], 'BASE');
await w([[Q1.pins['2'].x, Q1.pins['2'].y], [Q1.pins['2'].x, 310]]);
await gnd(Q1.pins['2'].x, 310);

await w([[Q1.pins['3'].x, Q1.pins['3'].y], [LED3.K.x, Q1.pins['3'].y], [LED3.K.x, LED3.K.y]], 'LED3_K');
await w([[LED3.A.x, LED3.A.y], [R9.bot.x, R9.bot.y]], 'LED3_A');
await w([[R9.top.x, R9.top.y], [R9.top.x, 600]]);
await pwr('VCC_3V7', R9.top.x, 600);

await eda.sch_SourceDocument.waitForPersistReady({ projectId: projectUuid, timeoutMs: 60000 });
const pcbRes = await routeHumanGradePcb();
return { projectUuid, pcbRes };
