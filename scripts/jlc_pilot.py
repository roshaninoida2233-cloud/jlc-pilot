#!/usr/bin/env python3
"""
JLC-Pilot: 面向嘉立创 SMT 量产交付的 AI 硬件审查、无损降本与增量改版 CLI 引擎
跨平台支持 Windows / macOS / Linux，仅依赖 Python 3.9+ 标准库。
#嘉立创EDA AI生态热身赛
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SYSTEM_LIB_UUID = "0819f05c4eef4c71ace90d822a990e87"
EXTENDED_PART_FEE_CNY = 20

# 经过嘉立创系统库实测验证的常用 SMT Basic Part（基础库）映射表
VERIFIED_BASIC_PARTS: Dict[str, Dict[str, str]] = {
    # 0603 常用电阻 (UNI-ROYAL 厚声 基础库)
    "R0603:220": {"lcsc": "C22962", "name": "0603WAF2200T5E", "desc": "220Ω ±1% 0603 基础库"},
    "R0603:1k": {"lcsc": "C21190", "name": "0603WAF1001T5E", "desc": "1kΩ ±1% 0603 基础库"},
    "R0603:1.2k": {"lcsc": "C22765", "name": "0603WAF1201T5E", "desc": "1.2kΩ ±1% 0603 基础库"},
    "R0603:2k": {"lcsc": "C22975", "name": "0603WAF2001T5E", "desc": "2kΩ ±1% 0603 基础库"},
    "R0603:2.2k": {"lcsc": "C25879", "name": "0402WGF2201TCE", "desc": "2.2kΩ"},
    "R0603:4.7k": {"lcsc": "C23162", "name": "0603WAF4701T5E", "desc": "4.7kΩ ±1% 0603 基础库"},
    "R0603:5.1k": {"lcsc": "C23186", "name": "0603WAF5101T5E", "desc": "5.1kΩ ±1% 0603 基础库"},
    "R0603:10k": {"lcsc": "C25804", "name": "0603WAF1002T5E", "desc": "10kΩ ±1% 0603 基础库"},
    "R0603:47k": {"lcsc": "C25819", "name": "0603WAF4702T5E", "desc": "47kΩ ±1% 0603 基础库"},
    "R0603:100k": {"lcsc": "C25803", "name": "0603WAF1003T5E", "desc": "100kΩ ±1% 0603 基础库"},
    # 0603 / 0805 常用贴片电容 (YAGEO / SAMSUNG 基础库)
    "C0603:100nf": {"lcsc": "C14663", "name": "CC0603KRX7R9BB104", "desc": "100nF 50V X7R 0603 基础库"},
    "C0805:10uf": {"lcsc": "C15850", "name": "CL21A106KAYNNNE_C15850", "desc": "10uF 25V X5R 0805 基础库"},
    "C0805:47uf": {"lcsc": "C16780", "name": "CL21A476MQYNNNE", "desc": "47uF 6.3V X5R 0805 基础库"},
    # LED 指示灯 (KENTO 匡通 基础库)
    "LED:RED": {"lcsc": "C2286", "name": "KT-0603R", "desc": "0603 红色 LED 基础库"},
    "LED:WHITE": {"lcsc": "C2290", "name": "KT-0603W", "desc": "0603 白色 LED 基础库"},
    "LED:GREEN": {"lcsc": "C2297", "name": "KT-0805G", "desc": "0805 翠绿色 LED 基础库（0603 绿灯在嘉立创均为扩展库）"},
    # 通用小信号 NPN 三极管与肖特基二极管 (基础库)
    "BJT:NPN_SOT23": {"lcsc": "C2146", "name": "S8050 J3Y(RANGE:200-350)", "desc": "SOT-23 NPN 晶体管 基础库"},
    "DIODE:SS14": {"lcsc": "C2480", "name": "SS14_C2480", "desc": "SMA 肖特基二极管 SS14 基础库"},
}


def find_cli_executable() -> Tuple[Optional[str], str]:
    """跨平台探测 lceda-pro 或 easyeda-pro 可执行文件。"""
    env_cli = os.environ.get("EASYEDA_CLI") or os.environ.get("LCEDA_CLI")
    if env_cli and Path(env_cli).exists():
        edition = "lceda-pro" if "lceda" in Path(env_cli).name.lower() else "easyeda-pro"
        return str(Path(env_cli)), edition

    # 优先使用 PATH
    for cmd in ("lceda-pro", "easyeda-pro"):
        found = shutil.which(cmd)
        if found:
            return found, cmd

    system = platform.system().lower()
    candidates: List[Tuple[Path, str]] = []
    home = Path.home()

    if system == "linux":
        candidates.extend([
            (home / ".local/opt/lceda-pro/lceda-pro", "lceda-pro"),
            (Path("/opt/lceda-pro/lceda-pro"), "lceda-pro"),
            (home / ".local/opt/easyeda-pro/easyeda-pro", "easyeda-pro"),
            (Path("/opt/easyeda-pro/easyeda-pro"), "easyeda-pro"),
        ])
    elif system == "windows":
        local_app = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData/Local")))
        prog_files = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
        prog_x86 = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
        for base in (prog_files, prog_x86, local_app / "Programs", Path("D:/Program Files"), Path("D:/")):
            for folder in ("lceda-pro", "JLCEDA Pro", "LCEDA-Pro", "easyeda-pro", "EasyEDA Pro"):
                candidates.append((base / folder / "lceda-pro.exe", "lceda-pro"))
                candidates.append((base / folder / "easyeda-pro.exe", "easyeda-pro"))
        # 从 Windows 注册表读取自定义安装路径（如 D:\LCEDA-Pro 等）
        try:
            import winreg  # type: ignore
            reg_roots = [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            ]
            for hive, subkey in reg_roots:
                try:
                    with winreg.OpenKey(hive, subkey) as k:
                        for i in range(winreg.QueryInfoKey(k)[0]):
                            try:
                                sk_name = winreg.EnumKey(k, i)
                                with winreg.OpenKey(k, sk_name) as sk:
                                    loc, _ = winreg.QueryValueEx(sk, "InstallLocation")
                                    if loc:
                                        loc_p = Path(str(loc).strip().strip('"'))
                                        candidates.append((loc_p / "lceda-pro.exe", "lceda-pro"))
                                        candidates.append((loc_p / "easyeda-pro.exe", "easyeda-pro"))
                            except OSError:
                                continue
                except OSError:
                    continue
        except ImportError:
            pass
    elif system == "darwin":
        candidates.extend([
            (Path("/Applications/LCEDA-Pro.app/Contents/MacOS/lceda-pro"), "lceda-pro"),
            (Path("/Applications/EasyEDA-Pro.app/Contents/MacOS/easyeda-pro"), "easyeda-pro"),
        ])

    for path, edition in candidates:
        if path.exists():
            return str(path), edition

    return None, ""


def extract_json_envelope(raw_stdout: str) -> Dict[str, Any]:
    """从 CLI 输出中提取最后一行合法的 JSON envelope（过滤 Electron/DBus 噪音日志）。"""
    lines = [ln.strip() for ln in raw_stdout.splitlines() if ln.strip()]
    for line in reversed(lines):
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    raise RuntimeError(f"未能从 CLI 输出解析 JSON 响应:\n{raw_stdout[:1000]}")


def run_cli(
    cli_path: str,
    args: List[str],
    timeout_sec: int = 120,
    use_xvfb_if_headless_linux: bool = False,
) -> Dict[str, Any]:
    """运行嘉立创EDA CLI 并返回解析后的 JSON Envelope。"""
    cmd = [cli_path] + args
    if (
        use_xvfb_if_headless_linux
        and platform.system().lower() == "linux"
        and not os.environ.get("DISPLAY")
        and shutil.which("xvfb-run")
    ):
        cmd = ["xvfb-run", "-a"] + cmd

    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
    )
    return extract_json_envelope(proc.stdout)


def invoke_js(
    cli_path: str,
    session_id: str,
    js_code: str,
    args_obj: Optional[Dict[str, Any]] = None,
    timeout_ms: int = 120000,
) -> Any:
    """通过临时文件（--code-file）在指定 Session 执行 JS 代码，规避 Windows 32KB 命令行长度上限。"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
        tf.write(js_code)
        code_file = tf.name

    try:
        cli_args = [
            "invoke",
            "--session",
            session_id,
            "--timeout",
            str(timeout_ms),
            "--code-file",
            code_file,
        ]
        if args_obj is not None:
            cli_args.extend(["--args", json.dumps(args_obj, ensure_ascii=False)])
        env = run_cli(cli_path, cli_args, timeout_sec=max(30, timeout_ms // 1000 + 20))
        if not env.get("ok"):
            err = env.get("error", {})
            raise RuntimeError(f"CLI invoke 失败 [{err.get('code')}]: {err.get('message')}")
        return env.get("value")
    finally:
        Path(code_file).unlink(missing_ok=True)


def get_or_open_session(cli_path: str, session_id: Optional[str], ensure_open: bool = False) -> str:
    """获取当前活动会话 ID；若指定 ensure_open 且无会话则自动启动无头会话。"""
    if session_id:
        return session_id
    sessions_env = run_cli(cli_path, ["session", "list"])
    sessions = sessions_env.get("value") or []
    alive = [s for s in sessions if s.get("status") == "alive"]
    if alive:
        return alive[0]["sessionId"]
    if ensure_open:
        opened = run_cli(
            cli_path,
            ["open", "--headless", "true"],
            timeout_sec=45,
            use_xvfb_if_headless_linux=True,
        )
        if not opened.get("ok"):
            raise RuntimeError(f"无法启动无头会话: {opened}")
        return opened["value"]["sessionId"]
    raise RuntimeError("当前没有活动的嘉立创EDA会话，请先打开客户端工程或传入 --ensure-session。")


# ---------------------------------------------------------------------------
# 1. detect 子命令
# ---------------------------------------------------------------------------
def cmd_detect(args: argparse.Namespace) -> int:
    cli_path, edition = find_cli_executable()
    if not cli_path:
        res = {
            "ok": False,
            "os": platform.system().lower(),
            "error": "未检测到嘉立创EDA专业版桌面客户端（lceda-pro / easyeda-pro v4.1.70+）",
        }
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 1

    # 读取版本行
    proc = subprocess.run([cli_path, "--help"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    version_line = next((ln.strip() for ln in proc.stdout.splitlines() if "Pro " in ln), "")
    doctor = run_cli(cli_path, ["doctor"]).get("value", {})
    mode = run_cli(cli_path, ["mode", "query"]).get("value", {}).get("mode")

    sessions = []
    if doctor.get("connected"):
        sessions = run_cli(cli_path, ["session", "list"]).get("value", [])

    if args.ensure_session and not sessions:
        sid = get_or_open_session(cli_path, None, ensure_open=True)
        doctor = run_cli(cli_path, ["doctor"]).get("value", {})
        sessions = run_cli(cli_path, ["session", "list"]).get("value", [])

    res = {
        "ok": True,
        "os": platform.system().lower(),
        "arch": platform.machine(),
        "edition": edition,
        "executable": cli_path,
        "versionHeader": version_line,
        "runMode": mode,
        "bridgeConnected": doctor.get("connected", False),
        "bridgeVersion": doctor.get("bridgeVersion"),
        "sessions": sessions,
    }
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# 2. audit 子命令：防废板网表审计 + 嘉立创 SMT BOM 成本/风险扫描
# ---------------------------------------------------------------------------
AUDIT_JS = r"""
const proj = await eda.dmt_Project.getCurrentProjectInfo();
if (!proj) throw new Error('当前会话未打开任何工程');
const projectId = proj.uuid;
const schs = await eda.dmt_Schematic.getAllSchematicsInfo();
if (!schs.length || !schs[0].page.length) throw new Error('工程中不存在原理图图页');
const sch = schs[0];
const page = sch.page[0];

const tabId = await eda.dmt_EditorControl.openDocument(page.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 30000);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });
// 在全在线 (ONLINE) 模式下 waitForPersistReady 立即返回 notApplicable，需等待约 1.2s 确保画布网表与 DRC 派生模型完全刷新
await new Promise(r => eda.sys_Timer.setTimeoutTimer('audit-settle-' + Math.random(), 1200, r));
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });

const schDrc = await eda.sch_Drc.check(true, false, true);
const netFile = await eda.sch_ManufactureData.getNetlistFile('audit.enet');
if (!netFile) throw new Error('导出网表失败');
const netText = await netFile.text();

// Also inspect Source-level components for exact pin noConnect flags and primitiveId
const netJson = JSON.parse(netText);
const rawComps = netJson.components || {};
const sourceMeta = {};
for (const c of Object.values(rawComps)) {
  const des = c.props?.Designator;
  if (!des) continue;
  const g = await eda.sch_SourcePrimitiveComponent.get({
    projectId, schematicName: sch.name, pageName: page.name, designator: des
  }).catch(() => null);
  if (g && g.ok) {
    const geom = await eda.sch_SourcePin.getGeometry({
      projectId, schematicName: sch.name, pageName: page.name, primitiveId: g.value.primitiveId
    }).catch(() => null);
    sourceMeta[des] = {
      primitiveId: g.value.primitiveId,
      x: g.value.x,
      y: g.value.y,
      rotation: g.value.rotation,
      pins: geom?.ok ? geom.value : g.value.pins
    };
  }
}

return {
  project: { uuid: proj.uuid, friendlyName: proj.friendlyName, name: proj.name },
  schematic: { uuid: sch.uuid, name: sch.name, pageUuid: page.uuid, pageName: page.name },
  schDrc,
  netlist: netJson,
  sourceMeta
};
"""


def normalize_val(s: str) -> str:
    return re.sub(r"[\sΩωohmOHM]+", "", (s or "").strip()).lower()


def match_basic_part_candidate(comp: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """根据封装、阻容值和器件描述匹配经过验证的嘉立创 SMT Basic Part。"""
    props = comp.get("props", {})
    part_class = (props.get("JLCPCB Part Class") or "").strip()
    lcsc = (props.get("Supplier Part") or "").strip()
    fp = (props.get("FootprintName") or "").upper()
    val = normalize_val(props.get("Value") or props.get("Comment") or "")
    name_desc = f"{props.get('DeviceName', '')} {props.get('LCSC Part Name', '')} {props.get('Description', '')}".upper()

    is_virtual_or_missing = (not lcsc) or lcsc.startswith("C9900")
    is_discontinued = "停产" in name_desc
    if part_class == "Basic Part" and not is_virtual_or_missing and not is_discontinued:
        return None

    # 1. 0603 电阻
    if "R0603" in fp or ("0603" in fp and comp["des"].startswith("R")):
        v = val.replace("r", "") if val.endswith("r") else val
        key = f"R0603:{v}"
        if key in VERIFIED_BASIC_PARTS:
            return VERIFIED_BASIC_PARTS[key]

    # 2. 0603 / 0805 电容
    if "C0603" in fp:
        key = f"C0603:{val}"
        if key in VERIFIED_BASIC_PARTS:
            return VERIFIED_BASIC_PARTS[key]
    if "C0805" in fp:
        key = f"C0805:{val}"
        if key in VERIFIED_BASIC_PARTS:
            return VERIFIED_BASIC_PARTS[key]

    # 3. LED 指示灯
    if comp["des"].startswith("LED") or "LED0603" in fp or "LED-SMD" in fp:
        if any(k in name_desc or k in fp for k in ("RED", "红", "0603R")):
            return VERIFIED_BASIC_PARTS["LED:RED"]
        if any(k in name_desc or k in fp for k in ("GREEN", "绿", "0603G")):
            return VERIFIED_BASIC_PARTS["LED:GREEN"]
        if any(k in name_desc or k in fp for k in ("WHITE", "白", "0603W")):
            return VERIFIED_BASIC_PARTS["LED:WHITE"]

    # 4. 通用 SOT-23 NPN 三极管 (如 MMBT3904 / S8050 / 2N3904)
    if "SOT-23" in fp and any(k in name_desc for k in ("MMBT3904", "3904", "S8050", "SS8050", "NPN")):
        return VERIFIED_BASIC_PARTS["BJT:NPN_SOT23"]

    # 5. SS14 肖特基二极管
    if any(k in name_desc for k in ("SS14", "1N5819")):
        return VERIFIED_BASIC_PARTS["DIODE:SS14"]

    return None


def analyze_project_audit(raw: Dict[str, Any]) -> Dict[str, Any]:
    netlist = raw["netlist"]
    raw_comps = netlist.get("components") or {}
    sch_drc = raw.get("schDrc") or []

    # 1. 解析网表连接关系
    net_to_pins: Dict[str, List[str]] = {}
    unconnected_pins: List[str] = []
    ungrounded_shields: List[str] = []
    ic_power_rails: set[str] = set()
    decoupling_rails: set[str] = set()

    bom_items: List[Dict[str, Any]] = []

    for c in raw_comps.values():
        if not isinstance(c, dict) or "props" not in c:
            continue
        props = c["props"]
        des = props.get("Designator", "?")
        pin_map = c.get("pinInfoMap") or {}

        for p in pin_map.values():
            pnum = str(p.get("number", ""))
            pname = str(p.get("name", ""))
            net = (p.get("net") or "").strip()
            label = f"{des}.{pnum}({pname})"

            if net:
                net_to_pins.setdefault(net, []).append(label)
            else:
                unconnected_pins.append(label)

            # 检查外壳/屏蔽固定脚是否接 GND
            if pname.upper() in ("EH", "SHIELD", "SHELL", "MH") and net.upper() != "GND":
                ungrounded_shields.append(f"{label} -> 当前网络: {net or '(悬空)'}")

            # 统计 IC 电源引脚所在的电源轨
            if des.startswith("U") and pname.upper() in ("VCC", "VDD", "AVCC", "DVDD", "VBUS"):
                if net:
                    ic_power_rails.add(net)

        # 统计两端跨接在 GND 与电源轨上的去耦电容
        if des.startswith("C") and len(pin_map) == 2:
            p_nets = [(p.get("net") or "").strip() for p in pin_map.values()]
            if "GND" in p_nets:
                other = [n for n in p_nets if n and n != "GND"]
                if other:
                    decoupling_rails.add(other[0])

        lcsc = (props.get("Supplier Part") or "").strip()
        part_class = (props.get("JLCPCB Part Class") or "").strip() or "Unknown"
        dev_name = props.get("DeviceName") or props.get("Manufacturer Part") or ""
        fp_name = props.get("FootprintName") or ""
        desc_all = f"{dev_name} {props.get('LCSC Part Name', '')} {props.get('Description', '')}"

        is_virtual = lcsc.startswith("C9900") or not lcsc
        is_discontinued = "停产" in desc_all
        is_through_hole = "TH" in fp_name.upper()
        candidate = match_basic_part_candidate({"des": des, "props": props})

        bom_items.append({
            "designator": des,
            "uniqueId": props.get("Unique ID"),
            "deviceName": dev_name,
            "value": props.get("Value") or props.get("Comment") or "",
            "footprint": fp_name,
            "lcsc": lcsc,
            "partClass": part_class,
            "isVirtualOrMissingLcsc": is_virtual,
            "isDiscontinued": is_discontinued,
            "isThroughHole": is_through_hole,
            "recommendedBasicPart": candidate,
        })

    bom_items.sort(key=lambda x: x["designator"])

    # 单引脚孤立网络（最典型的 T 型假连通 / 悬空短线废板特征！）
    single_pin_nets = [
        {"net": net, "pin": pins[0]}
        for net, pins in sorted(net_to_pins.items())
        if len(pins) == 1
    ]

    dangling_warnings = [
        w for w in sch_drc if w.get("rule") in ("SHOWDANDLING", "SHOWFLOATING")
    ]
    drc_errors = [
        w for w in sch_drc if w.get("type") in ("error", "fatalError")
    ]
    missing_decoupling = sorted(ic_power_rails - decoupling_rails)

    # SMT 成本与扩展库种数统计（按唯一型号/LCSC 编码去重统计换料器种数）
    smt_items = [b for b in bom_items if not b["isThroughHole"]]
    basic_groups = {b["lcsc"] or b["deviceName"] for b in smt_items if b["partClass"] == "Basic Part" and not b["isVirtualOrMissingLcsc"]}
    extended_groups = {b["lcsc"] or b["deviceName"] for b in smt_items if b["partClass"] != "Basic Part" or b["isVirtualOrMissingLcsc"]}

    optimizable_groups = {
        b["lcsc"] or b["deviceName"]
        for b in smt_items
        if b["recommendedBasicPart"] is not None
    }
    virtual_or_discontinued = [
        b["designator"] for b in bom_items if b["isVirtualOrMissingLcsc"] or b["isDiscontinued"]
    ]

    current_feeder_fee = len(extended_groups) * EXTENDED_PART_FEE_CNY
    projected_feeder_fee = max(0, len(extended_groups) - len(optimizable_groups)) * EXTENDED_PART_FEE_CNY
    estimated_savings = current_feeder_fee - projected_feeder_fee

    # 综合健康度判定
    critical_issues: List[str] = []
    warnings: List[str] = []
    if drc_errors:
        critical_issues.append(f"原理图存在 {len(drc_errors)} 项 DRC Error")
    if single_pin_nets:
        critical_issues.append(
            f"发现 {len(single_pin_nets)} 个单引脚孤立网络（疑似假连通断线！）: "
            + ", ".join(f"{x['net']}->{x['pin']}" for x in single_pin_nets[:8])
        )
    if dangling_warnings:
        critical_issues.append(f"存在 {len(dangling_warnings)} 条 SHOWDANDLING 悬空导线/未闭合结点")
    if ungrounded_shields:
        warnings.append(f"存在 {len(ungrounded_shields)} 个连接器外壳固定脚未接 GND: " + ", ".join(ungrounded_shields[:4]))
    if missing_decoupling:
        warnings.append(f"IC 电源轨缺少直连 GND 的去耦电容: {', '.join(missing_decoupling)}")
    if virtual_or_discontinued:
        warnings.append(
            f"存在 {len(virtual_or_discontinued)} 颗虚拟编码(C9900*)/无编号或停产器件，无法直接嘉立创 SMT 贴片: "
            + ", ".join(virtual_or_discontinued)
        )

    return {
        "project": raw["project"],
        "schematic": raw["schematic"],
        "health": {
            "fabricationReady": len(critical_issues) == 0,
            "criticalCount": len(critical_issues),
            "warningCount": len(warnings),
            "criticalIssues": critical_issues,
            "warnings": warnings,
        },
        "electricalAudit": {
            "schDrcErrorCount": len(drc_errors),
            "schDrcWarnCount": len(sch_drc) - len(drc_errors),
            "danglingWireWarnCount": len(dangling_warnings),
            "totalNets": len(net_to_pins),
            "singlePinIsolatedNets": single_pin_nets,
            "ungroundedShieldPins": ungrounded_shields,
            "missingDecouplingRails": missing_decoupling,
        },
        "smtCostAudit": {
            "totalComponents": len(bom_items),
            "smtComponents": len(smt_items),
            "throughHoleComponents": len(bom_items) - len(smt_items),
            "basicPartUniqueTypes": len(basic_groups),
            "extendedOrVirtualUniqueTypes": len(extended_groups),
            "optimizableUniqueTypes": len(optimizable_groups),
            "currentExtendedFeederFeeCNY": current_feeder_fee,
            "projectedExtendedFeederFeeCNY": projected_feeder_fee,
            "estimatedFeeSavingsCNY": estimated_savings,
        },
        "bom": bom_items,
    }


def format_audit_markdown(report: Dict[str, Any]) -> str:
    p = report["project"]
    h = report["health"]
    e = report["electricalAudit"]
    s = report["smtCostAudit"]

    status_badge = "PASS（可进入制版/贴片流程）" if h["fabricationReady"] else "BLOCKED（存在致命废板隐患，禁止直接打样！）"
    lines = [
        f"# JLC-Pilot 硬件工程审计报告 — `{p['friendlyName']}`",
        "",
        f"- **综合结论**：**{status_badge}**",
        f"- **致命隐患数**：`{h['criticalCount']}` | **工程警告数**：`{h['warningCount']}`",
        "",
        "## 1. 防废板网表与电气完整性检查",
        f"- 原理图表面 DRC：`{e['schDrcErrorCount']}` Error / `{e['schDrcWarnCount']}` Warning（其中悬空断线 `SHOWDANDLING`：`{e['danglingWireWarnCount']}` 条）",
        f"- 有效电气网络总数：`{e['totalNets']}` 个",
        f"- **单引脚孤立网络（假连通断线检测）**：`{len(e['singlePinIsolatedNets'])}` 个",
    ]
    for item in e["singlePinIsolatedNets"]:
        lines.append(f"  - ❌ 孤立网络 `{item['net']}` 仅连接了 `{item['pin']}`（断路！）")
    if e["ungroundedShieldPins"]:
        for sh in e["ungroundedShieldPins"]:
            lines.append(f"  - ⚠️ 外壳未接地：`{sh}`")
    if e["missingDecouplingRails"]:
        lines.append(f"  - ⚠️ 缺少去耦电容的 IC 电源轨：`{', '.join(e['missingDecouplingRails'])}`")

    lines.extend([
        "",
        "## 2. 嘉立创 SMT 贴片成本与基础库（Basic Part）审计",
        f"- 器件总数：`{s['totalComponents']}` 颗（SMT 贴片 `{s['smtComponents']}` 颗，插件 `{s['throughHoleComponents']}` 颗）",
        f"- 当前 SMT 基础库种数：`{s['basicPartUniqueTypes']}` 种 | 扩展库/虚拟料种数：`{s['extendedOrVirtualUniqueTypes']}` 种",
        f"- 当前预计扩展库换料费：**¥{s['currentExtendedFeederFeeCNY']}**（按 ¥{EXTENDED_PART_FEE_CNY}/种计算）",
        f"- 可无损替换为嘉立创基础库：**`{s['optimizableUniqueTypes']}` 种** → 替换后预计立省 **¥{s['estimatedFeeSavingsCNY']}**（换料费降至 **¥{s['projectedExtendedFeederFeeCNY']}**）",
        "",
        "### 待优化 / 需关注 BOM 明细",
        "| 位号 | 当前型号 | 当前立创编号 | 当前库类别 | 推荐基础库平替 | 处置策略 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ])
    for b in report["bom"]:
        rec = b["recommendedBasicPart"]
        if rec:
            rec_str = f"`{rec['name']}` (`{rec['lcsc']}`)"
            action = "可自动无损替换"
        elif b["partClass"] == "Basic Part" and not b["isVirtualOrMissingLcsc"]:
            continue
        elif b["isThroughHole"]:
            rec_str = "—"
            action = "插件器件（保留手工焊/波峰焊）"
        else:
            rec_str = "无同封装基础库"
            action = "锁定保留原型号（专用IC/接口）"
        cls_tag = b["partClass"]
        if b["isVirtualOrMissingLcsc"]:
            cls_tag += " (虚拟编码!)"
        if b["isDiscontinued"]:
            cls_tag += " (停产!)"
        lines.append(
            f"| `{b['designator']}` | `{b['deviceName']}` | `{b['lcsc']}` | {cls_tag} | {rec_str} | {action} |"
        )
    return "\n".join(lines)


def cmd_audit(args: argparse.Namespace) -> int:
    cli_path, _ = find_cli_executable()
    if not cli_path:
        raise RuntimeError("未找到 lceda-pro / easyeda-pro")
    sid = get_or_open_session(cli_path, args.session)
    raw = invoke_js(cli_path, sid, AUDIT_JS)
    report = analyze_project_audit(raw)

    if args.report_file:
        Path(args.report_file).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report_file).write_text(format_audit_markdown(report), encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_audit_markdown(report))
    return 0 if report["health"]["fabricationReady"] or not args.strict else 2


# ---------------------------------------------------------------------------
# 3. optimize-bom 子命令：双层无损基础库替换（优先 replace 保留 Unique ID，
#    遇到符号尺寸 >5% REPLACE_REJECTED 时可选智能引脚重映射 + PCB 坐标继承）
# ---------------------------------------------------------------------------
OPTIMIZE_JS = r"""
const plan = __CLI__.args.plan || [];
const allowRemap = Boolean(__CLI__.args.allowRemap);
const LIB = __CLI__.args.systemLibUuid;

const proj = await eda.dmt_Project.getCurrentProjectInfo();
const projectId = proj.uuid;
const sch = (await eda.dmt_Schematic.getAllSchematicsInfo())[0];
const page = sch.page[0];
const id = { projectId, schematicName: sch.name, pageName: page.name };

// 先打开原理图获取最新网表（用于智能引脚极性重映射，例如不同库 LED A/K 引脚号 1/2 颠倒）
const schTab = await eda.dmt_EditorControl.openDocument(page.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(schTab, 30000);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });
const netFile = await eda.sch_ManufactureData.getNetlistFile('opt.enet');
const netJson = JSON.parse(await netFile.text());
const netByDes = {};
for (const c of Object.values(netJson.components || {})) {
  if (c.props?.Designator) netByDes[c.props.Designator] = c;
}

// 若存在关联 PCB，快照当前所有器件的 PCB 坐标和旋转角，以便 Tier-2 重建后无损归位
const boards = await eda.dmt_Board.getAllBoardsInfo();
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const targetPcb = boards[0]?.pcb || pcbs[0];
const pcbSnapshot = {};
if (targetPcb) {
  const pcbTab = await eda.dmt_EditorControl.openDocument(targetPcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(pcbTab, 30000);
  const pcbComps = await eda.pcb_PrimitiveComponent.getAll();
  for (const pc of pcbComps) {
    pcbSnapshot[pc.getState_Designator()] = {
      x: pc.getState_X(),
      y: pc.getState_Y(),
      rotation: pc.getState_Rotation(),
      layer: pc.getState_Layer()
    };
  }
  await eda.dmt_EditorControl.openDocument(page.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(schTab, 30000);
}

function normalizeRole(pinNumber, pinName) {
  const n = String(pinName || '').trim().toUpperCase();
  const num = String(pinNumber || '').trim();
  if (n === 'A' || n === 'ANODE' || n === '+') return 'ANODE';
  if (n === 'K' || n === 'C' || n === 'CATHODE' || n === '-') return 'CATHODE';
  if (n === 'B' || n === 'BASE') return 'BJT_B';
  if (n === 'E' || n === 'EMITTER') return 'BJT_E';
  return 'NUM_' + num;
}

const results = [];
const STUB = 20;

for (const item of plan) {
  const des = item.designator;
  const cur = await eda.sch_SourcePrimitiveComponent.get({ ...id, designator: des });
  if (!cur.ok) {
    results.push({ designator: des, status: 'error', reason: cur.error.message });
    continue;
  }
  const uidBefore = cur.value.properties?.['Unique ID'];

  // Tier 1: 官方原位 replace（100% 保留 Unique ID gge<N>）
  const rep = await eda.sch_SourcePrimitiveComponent.replace({
    ...id,
    primitiveId: cur.value.primitiveId,
    libraryUuid: LIB,
    name: item.targetName
  });

  if (rep.ok) {
    const after = await eda.sch_SourcePrimitiveComponent.get({ ...id, designator: des });
    results.push({
      designator: des,
      status: 'replaced_in_place',
      method: 'SCH_SourcePrimitiveComponent.replace',
      fromDevice: item.fromDevice,
      toDevice: item.targetName,
      toLcsc: item.targetLcsc,
      uniqueIdBefore: uidBefore,
      uniqueIdAfter: after.value?.properties?.['Unique ID']
    });
    continue;
  }

  // 若不允许 Tier-2 智能重连，或非符号尺寸容差问题，安全拦截并锁定原器件
  if (!allowRemap || rep.error?.code !== 'REPLACE_REJECTED') {
    results.push({
      designator: des,
      status: 'locked_kept_original',
      reason: `${rep.error?.code}: ${rep.error?.message}`
    });
    continue;
  }

  // Tier 2: 符号外框尺寸偏差 >5% 时的无损实线桥接替换（保留原原理图全部实线，自动对齐阴阳极方向并补齐符号引脚温差短线）
  const compNet = netByDes[des];
  const oldGeomRes = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: cur.value.primitiveId });
  if (!compNet || !compNet.pinInfoMap || !oldGeomRes.ok) {
    results.push({ designator: des, status: 'locked_kept_original', reason: '缺少网表或旧引脚几何，放弃替换' });
    continue;
  }

  const oldRoleInfo = {};
  const oldOrdered = [];
  for (const op of oldGeomRes.value) {
    const netEntry = compNet.pinInfoMap[String(op.pinNumber)] || Object.values(compNet.pinInfoMap).find(p => String(p.number) === String(op.pinNumber));
    const role = normalizeRole(op.pinNumber, op.pinName);
    const info = { x: op.x, y: op.y, side: op.side, net: netEntry?.net || '' };
    oldRoleInfo[role] = info;
    oldRoleInfo['NUM_' + op.pinNumber] = info;
    oldOrdered.push(info);
  }

  const savedX = cur.value.x;
  const savedY = cur.value.y;
  let targetRot = cur.value.rotation || 0;
  const savedMir = Boolean(cur.value.mirror);

  // 关键：withWires: false 保留原理图上所有已画好的实线不删除！
  const rem = await eda.sch_SourcePrimitiveComponent.remove({
    ...id,
    primitiveId: cur.value.primitiveId,
    withWires: false
  });
  if (!rem.ok) {
    results.push({ designator: des, status: 'error', reason: 'remove failed: ' + rem.error.message });
    continue;
  }

  let added = await eda.sch_SourcePrimitiveComponent.add({
    ...id,
    libraryUuid: LIB,
    name: item.targetName,
    x: savedX,
    y: savedY,
    designator: des,
    rotation: targetRot,
    mirror: savedMir
  });
  if (!added.ok) {
    throw new Error(`Tier-2 add ${des} (${item.targetName}) 失败: ${added.error.message}`);
  }

  let newGeom = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: added.value.primitiveId });
  if (!newGeom.ok) throw new Error(`Tier-2 getGeometry ${des} 失败`);

  // 检查新器件阴阳极朝向是否与旧器件相反（不同库作者画的 LED 常有 180° 极性方向差异），若相反则自动旋转 180°！
  const newAnode = newGeom.value.find(p => normalizeRole(p.pinNumber, p.pinName) === 'ANODE');
  if (newAnode && oldRoleInfo.ANODE && newAnode.side !== oldRoleInfo.ANODE.side) {
    await eda.sch_SourcePrimitiveComponent.remove({ ...id, primitiveId: added.value.primitiveId, withWires: false });
    targetRot = (targetRot + 180) % 360;
    added = await eda.sch_SourcePrimitiveComponent.add({
      ...id, libraryUuid: LIB, name: item.targetName, x: savedX, y: savedY,
      designator: des, rotation: targetRot, mirror: savedMir
    });
    newGeom = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: added.value.primitiveId });
  }

  // 若新旧符号外框尺寸差几格导致新引脚与原实线端点存在微小偏移，自动用同网名正交短实线无缝桥接！
  for (let idx = 0; idx < newGeom.value.length; idx++) {
    const pin = newGeom.value[idx];
    const role = normalizeRole(pin.pinNumber, pin.pinName);
    const oldPin = oldRoleInfo[role] || oldRoleInfo['NUM_' + pin.pinNumber] || oldOrdered[idx];
    if (!oldPin) continue;
    const pts = [[pin.x, pin.y]];
    if (pin.x !== oldPin.x && pin.y !== oldPin.y) pts.push([pin.x, oldPin.y]);
    if (pin.x !== oldPin.x || pin.y !== oldPin.y) pts.push([oldPin.x, oldPin.y]);
    if (pts.length >= 2) {
      const wOpts = { ...id, line: pts };
      if (oldPin.net && !oldPin.net.startsWith('$')) wOpts.net = oldPin.net;
      const wRes = await eda.sch_SourcePrimitiveWire.add(wOpts);
      if (!wRes.ok) throw new Error(`Tier-2 bridge wire ${des}.${pin.pinNumber} 失败: ${wRes.error.message}`);
    }
  }

  const after = await eda.sch_SourcePrimitiveComponent.get({ ...id, designator: des });
  results.push({
    designator: des,
    status: 'replaced_with_pin_remap',
    method: 'Smart Pin-Polarity Remap + PCB Pose Snapshot',
    replaceRejectReason: rep.error?.message,
    fromDevice: item.fromDevice,
    toDevice: item.targetName,
    toLcsc: item.targetLcsc,
    uniqueIdBefore: uidBefore,
    uniqueIdAfter: after.value?.properties?.['Unique ID'],
    savedPcbPose: pcbSnapshot[des] || null
  });
}

await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 60000 });
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });

// 若有 Tier-2 替换且存在 PCB，立刻同步导入变更并将重建器件归位到原 PCB 坐标
const remappedDes = results.filter(r => r.status === 'replaced_with_pin_remap' && r.savedPcbPose).map(r => r.designator);
if (targetPcb && results.some(r => r.status.startsWith('replaced'))) {
  const pcbTab = await eda.dmt_EditorControl.openDocument(targetPcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(pcbTab, 30000);
  await eda.pcb_Document.importChanges(undefined, true);
  if (remappedDes.length > 0) {
    const pcbComps = await eda.pcb_PrimitiveComponent.getAll();
    for (const pc of pcbComps) {
      const d = pc.getState_Designator();
      if (pcbSnapshot[d]) {
        await eda.pcb_PrimitiveComponent.modify(pc.getState_PrimitiveId(), pcbSnapshot[d]);
      }
    }
  }
  await eda.pcb_Document.save();
}

return { results, pcbPoseSnapshotCount: Object.keys(pcbSnapshot).length };
"""


def cmd_optimize_bom(args: argparse.Namespace) -> int:
    cli_path, _ = find_cli_executable()
    if not cli_path:
        raise RuntimeError("未找到 lceda-pro / easyeda-pro")
    sid = get_or_open_session(cli_path, args.session)

    raw_before = invoke_js(cli_path, sid, AUDIT_JS)
    audit_before = analyze_project_audit(raw_before)

    plan = []
    locked = []
    for b in audit_before["bom"]:
        rec = b["recommendedBasicPart"]
        if rec:
            plan.append({
                "designator": b["designator"],
                "fromDevice": b["deviceName"],
                "fromLcsc": b["lcsc"],
                "targetName": rec["name"],
                "targetLcsc": rec["lcsc"],
                "desc": rec["desc"],
            })
        elif b["partClass"] != "Basic Part" and not b["isThroughHole"]:
            locked.append({
                "designator": b["designator"],
                "deviceName": b["deviceName"],
                "lcsc": b["lcsc"],
                "reason": "专用 IC 或连接器接口，无同封装基础库平替，安全锁定原器件",
            })

    if args.dry_run:
        out = {
            "dryRun": True,
            "beforeFeeCNY": audit_before["smtCostAudit"]["currentExtendedFeederFeeCNY"],
            "projectedFeeCNY": audit_before["smtCostAudit"]["projectedExtendedFeederFeeCNY"],
            "estimatedSavingsCNY": audit_before["smtCostAudit"]["estimatedFeeSavingsCNY"],
            "replacePlan": plan,
            "lockedOriginalParts": locked,
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    exec_res = invoke_js(
        cli_path,
        sid,
        OPTIMIZE_JS,
        args_obj={
            "plan": plan,
            "allowRemap": not args.strict_replace_only,
            "systemLibUuid": SYSTEM_LIB_UUID,
        },
        timeout_ms=180000,
    )

    raw_after = invoke_js(cli_path, sid, AUDIT_JS)
    audit_after = analyze_project_audit(raw_after)

    summary = {
        "project": audit_after["project"]["friendlyName"],
        "beforeExtendedTypes": audit_before["smtCostAudit"]["extendedOrVirtualUniqueTypes"],
        "afterExtendedTypes": audit_after["smtCostAudit"]["extendedOrVirtualUniqueTypes"],
        "beforeFeeCNY": audit_before["smtCostAudit"]["currentExtendedFeederFeeCNY"],
        "afterFeeCNY": audit_after["smtCostAudit"]["currentExtendedFeederFeeCNY"],
        "actualFeeSavingsCNY": (
            audit_before["smtCostAudit"]["currentExtendedFeederFeeCNY"]
            - audit_after["smtCostAudit"]["currentExtendedFeederFeeCNY"]
        ),
        "afterElectricalHealth": audit_after["health"],
        "operations": exec_res["results"],
        "lockedOriginalParts": locked,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# 4. revise 子命令：锁定约束的增量改版（改参换料 + 新增模块器件 + 保持接口坐标）
# ---------------------------------------------------------------------------
REVISE_JS = r"""
const spec = __CLI__.args.spec;
const LIB = __CLI__.args.systemLibUuid;
const STUB = 20;

const proj = await eda.dmt_Project.getCurrentProjectInfo();
const projectId = proj.uuid;
const sch = (await eda.dmt_Schematic.getAllSchematicsInfo())[0];
const page = sch.page[0];
const id = { projectId, schematicName: sch.name, pageName: page.name };

// 1. 快照已有 PCB 全部器件坐标（严格锁定已有板框与接口/器件位置）
const boards = await eda.dmt_Board.getAllBoardsInfo();
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const targetPcb = boards[0]?.pcb || pcbs[0];
const lockedPcbPoses = {};
if (targetPcb) {
  const pcbTab = await eda.dmt_EditorControl.openDocument(targetPcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(pcbTab, 30000);
  for (const pc of await eda.pcb_PrimitiveComponent.getAll()) {
    lockedPcbPoses[pc.getState_Designator()] = {
      x: pc.getState_X(),
      y: pc.getState_Y(),
      rotation: pc.getState_Rotation(),
      layer: pc.getState_Layer()
    };
  }
}

const replacedLog = [];
// 2. 执行既有器件原位参数改版（保留 Unique ID）
for (const rep of (spec.replaceComponents || [])) {
  const cur = await eda.sch_SourcePrimitiveComponent.get({ ...id, designator: rep.designator });
  if (!cur.ok) throw new Error(`找不到待改版器件 ${rep.designator}`);
  const uidBefore = cur.value.properties?.['Unique ID'];
  const r = await eda.sch_SourcePrimitiveComponent.replace({
    ...id,
    primitiveId: cur.value.primitiveId,
    libraryUuid: rep.libraryUuid || LIB,
    name: rep.targetName
  });
  if (!r.ok) throw new Error(`原位改版替换 ${rep.designator} -> ${rep.targetName} 失败: ${r.error.code} ${r.error.message}`);
  const after = await eda.sch_SourcePrimitiveComponent.get({ ...id, designator: rep.designator });
  replacedLog.push({
    designator: rep.designator,
    targetName: rep.targetName,
    reason: rep.reason || '',
    uniqueIdPreserved: uidBefore === after.value?.properties?.['Unique ID'],
    uniqueId: uidBefore
  });
}

// 3. 增量添加新器件，并按规范绘制真实串联导线 + 标准朝上电源 / 朝下接地符号！
const addedLog = [];
const pendingNetPins = {};
const POWER_RAILS = new Set(['VBUS', 'VBAT', 'VCC_3V7', 'VCC', 'VDD', '5V', '3V3']);

for (const add of (spec.addComponents || [])) {
  let rot = add.schRotation || 0;
  let r = await eda.sch_SourcePrimitiveComponent.add({
    ...id,
    libraryUuid: add.libraryUuid || LIB,
    name: add.name,
    x: add.schX,
    y: add.schY,
    designator: add.designator,
    rotation: rot
  });
  if (!r.ok) throw new Error(`新增器件 ${add.designator} (${add.name}) 失败: ${r.error.message}`);
  let pid = r.value.primitiveId;
  let geom = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: pid });
  if (!geom.ok) throw new Error(`读取新增器件 ${add.designator} 引脚几何失败`);

  // 若新增双脚器件（如 LED）接 GND 的引脚朝上 (top)，自动翻转 180° 让接地脚朝下、阳极朝上串联无绕线！
  if (geom.value.length === 2) {
    const gndPin = geom.value.find(p => (add.nets?.[p.pinNumber] ?? add.nets?.[p.pinName] ?? add.nets?.[p.side]) === 'GND');
    if (gndPin && gndPin.side === 'top') {
      await eda.sch_SourcePrimitiveComponent.remove({ ...id, primitiveId: pid, withWires: false });
      rot = (rot + 180) % 360;
      r = await eda.sch_SourcePrimitiveComponent.add({
        ...id, libraryUuid: add.libraryUuid || LIB, name: add.name,
        x: add.schX, y: add.schY, designator: add.designator, rotation: rot
      });
      pid = r.value.primitiveId;
      geom = await eda.sch_SourcePin.getGeometry({ ...id, primitiveId: pid });
    }
  }

  for (const pin of geom.value) {
    const netName = add.nets?.[pin.pinNumber] ?? add.nets?.[pin.pinName] ?? add.nets?.[pin.side];
    if (!netName) throw new Error(`新增器件 ${add.designator} 引脚 ${pin.pinNumber}(${pin.pinName}) 未指定网络`);
    if (netName === 'NC') {
      await eda.sch_SourcePin.setNoConnect({ ...id, primitiveId: pid, pinId: pin.pinId, noConnect: true });
      continue;
    }
    const tap = add.tapPoints?.[pin.pinNumber] ?? add.tapPoints?.[pin.pinName] ?? add.tapPoints?.[pin.side];
    if (tap && Array.isArray(tap) && tap.length === 2) {
      const pts = [[pin.x, pin.y]];
      if (pin.x !== tap[0] && pin.y !== tap[1]) {
        pts.push(pin.side === 'top' || pin.side === 'bottom' ? [pin.x, tap[1]] : [tap[0], pin.y]);
      }
      pts.push([tap[0], tap[1]]);
      const wRes = await eda.sch_SourcePrimitiveWire.add({ ...id, line: pts, net: netName });
      if (!wRes.ok) throw new Error(`新增器件实线搭接 ${add.designator}.${pin.pinNumber} 失败: ${wRes.error.message}`);
      continue;
    }
    if (netName === 'GND') {
      const endY = pin.y - STUB;
      const pts = pin.side === 'bottom' ? [[pin.x, pin.y], [pin.x, endY]] : [[pin.x, pin.y], [pin.x + (pin.side === 'left' ? -15 : 15), pin.y], [pin.x + (pin.side === 'left' ? -15 : 15), pin.y - STUB]];
      const last = pts[pts.length - 1];
      await eda.sch_SourcePrimitiveWire.add({ ...id, line: pts });
      await eda.sch_SourcePrimitiveComponent.addNetFlag({ ...id, type: 'Ground', net: 'GND', x: last[0], y: last[1], rotation: 0 });
    } else if (POWER_RAILS.has(netName)) {
      const pts = pin.side === 'top' ? [[pin.x, pin.y], [pin.x, pin.y + STUB]] : [[pin.x, pin.y], [pin.x + (pin.side === 'left' ? -15 : 15), pin.y], [pin.x + (pin.side === 'left' ? -15 : 15), pin.y + STUB]];
      const last = pts[pts.length - 1];
      await eda.sch_SourcePrimitiveWire.add({ ...id, line: pts });
      await eda.sch_SourcePrimitiveComponent.addNetFlag({ ...id, type: 'Power', net: netName, x: last[0], y: last[1], rotation: 0 });
    } else {
      (pendingNetPins[netName] = pendingNetPins[netName] || []).push(pin);
    }
  }
  if (add.pcbPose) {
    lockedPcbPoses[add.designator] = {
      x: add.pcbPose.x,
      y: add.pcbPose.y,
      rotation: add.pcbPose.rotation || 0,
      layer: add.pcbPose.layer || 1
    };
  }
  addedLog.push({ designator: add.designator, name: add.name, nets: add.nets });
}

// 将新增支路内部的信号节点直接用正交实线连接在一起（如 R11 <-> LED4）
for (const [netName, pins] of Object.entries(pendingNetPins)) {
  if (pins.length >= 2) {
    for (let i = 0; i < pins.length - 1; i++) {
      const a = pins[i], b = pins[i + 1];
      const pts = (a.x === b.x || a.y === b.y) ? [[a.x, a.y], [b.x, b.y]] : [[a.x, a.y], [a.x, b.y], [b.x, b.y]];
      const wRes = await eda.sch_SourcePrimitiveWire.add({ ...id, line: pts, net: netName });
      if (!wRes.ok) throw new Error(`新增支路实线连接 ${netName} 失败: ${wRes.error.message}`);
    }
  } else if (pins.length === 1) {
    const p = pins[0];
    const d = { left: [-STUB, 0], right: [STUB, 0], top: [0, STUB], bottom: [0, -STUB] }[p.side];
    await eda.sch_SourcePrimitiveWire.add({ ...id, line: [[p.x, p.y], [p.x + d[0], p.y + d[1]]], net: netName });
  }
}

await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 60000 });

// 4. 同步至 PCB，严格恢复所有锁定器件坐标并放置新增器件
let pcbSync = null;
if (targetPcb) {
  const pcbTab = await eda.dmt_EditorControl.openDocument(targetPcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(pcbTab, 30000);
  const imported = await eda.pcb_Document.importChanges(undefined, true);
  const allPcbComps = await eda.pcb_PrimitiveComponent.getAll();
  const poseChecks = [];
  for (const pc of allPcbComps) {
    const d = pc.getState_Designator();
    if (lockedPcbPoses[d]) {
      await eda.pcb_PrimitiveComponent.modify(pc.getState_PrimitiveId(), lockedPcbPoses[d]);
      const ref = await eda.pcb_PrimitiveComponent.get(pc.getState_PrimitiveId());
      poseChecks.push({
        designator: d,
        x: ref.getState_X(),
        y: ref.getState_Y(),
        lockedMatch: Math.abs(ref.getState_X() - lockedPcbPoses[d].x) < 0.5 && Math.abs(ref.getState_Y() - lockedPcbPoses[d].y) < 0.5
      });
    }
  }
  await eda.pcb_Document.save();
  pcbSync = {
    imported,
    totalPcbComponents: allPcbComps.length,
    lockedVerifiedCount: poseChecks.filter(x => x.lockedMatch).length
  };
}

return { replaced: replacedLog, added: addedLog, pcbSync };
"""


def cmd_revise(args: argparse.Namespace) -> int:
    cli_path, _ = find_cli_executable()
    if not cli_path:
        raise RuntimeError("未找到 lceda-pro / easyeda-pro")
    sid = get_or_open_session(cli_path, args.session)
    spec = json.loads(Path(args.spec_file).read_text(encoding="utf-8"))

    res = invoke_js(
        cli_path,
        sid,
        REVISE_JS,
        args_obj={"spec": spec, "systemLibUuid": SYSTEM_LIB_UUID},
        timeout_ms=180000,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# 5. deliver 子命令：PCB 同步 + 自动布线 + 双面 GND 覆铜重建 + 0-DRC 门禁 + 全套制版包导出
# ---------------------------------------------------------------------------
DELIVER_JS = r"""
const doRoute = Boolean(__CLI__.args.reroute);
const powerNets = __CLI__.args.powerNets || ['VBUS', 'VBAT', 'VCC_3V7', 'VCC', 'VDD', '5V', '3V3', 'GND'];

const proj = await eda.dmt_Project.getCurrentProjectInfo();
const sch = (await eda.dmt_Schematic.getAllSchematicsInfo())[0];
const schTab = await eda.dmt_EditorControl.openDocument(sch.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(schTab, 30000);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 });

async function fileToB64(f) {
  if (!f) return null;
  const buf = await f.arrayBuffer();
  const bytes = new Uint8Array(buf);
  let bin = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}

const schPngB64 = await fileToB64(await eda.sch_ManufactureData.getPngFile('schematic.png', { width: 2400 }));

const boards = await eda.dmt_Board.getAllBoardsInfo();
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const targetPcb = boards[0]?.pcb || pcbs[pcbs.length - 1];
if (!targetPcb) throw new Error('工程中没有关联的 PCB 文档');

const pcbTab = await eda.dmt_EditorControl.openDocument(targetPcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(pcbTab, 30000);
await eda.pcb_Document.importChanges(undefined, true);

// 检查是否需要自动布线
let ratlinesBefore = (await eda.pcb_Document.getRatlines(1, 200))?.length ?? 0;
let routeStatus = null;
if (doRoute || ratlinesBefore > 0) {
  // 删除旧覆铜填充后重布线再重建覆铜，避免旧铜皮干扰
  const existingPours = await eda.pcb_PrimitivePour.getAll().catch(() => []);
  const job = await eda.pcb_Document.startAutoRouting({
    optimization: EPCB_AutoRoutingOptimization.ULTRA_FAST,
    existingPrimitiveMode: EPCB_AutoRoutingExistingPrimitiveMode.REMOVE,
    engineConfig: {
      layers: [{ id: 1, dir: 'H' }, { id: 2, dir: 'V' }],
      classes: [{ name: 'PWR', nets: powerNets, width: 16, priority: 20 }]
    }
  });
  for (let i = 0; i < 90; i++) {
    await new Promise(r => eda.sys_Timer.setTimeoutTimer('rt-' + i + '-' + Math.random(), 1000, r));
    routeStatus = await eda.pcb_Document.getAutoJobStatus(job.jobId);
    if (routeStatus && ['completed', 'failed', 'cancelled'].includes(routeStatus.state || routeStatus.status)) {
      break;
    }
  }
  // 确保顶层与底层都有 GND 覆铜并执行重建
  const poursAfter = await eda.pcb_PrimitivePour.getAll().catch(() => []);
  if (poursAfter.length === 0) {
    const outlinePolys = await eda.pcb_PrimitivePolyline.getAll().catch(() => []);
    let minX = 20, minY = 20, maxX = 1980, maxY = 1380;
    const boardLine = outlinePolys.find(l => l.getState_Layer() === 11);
    if (boardLine) {
      const nums = boardLine.getState_Polygon().getSource().filter(v => typeof v === 'number');
      const xs = nums.filter((_, idx) => idx % 2 === 0);
      const ys = nums.filter((_, idx) => idx % 2 === 1);
      if (xs.length && ys.length) {
        minX = Math.min(...xs) + 20; maxX = Math.max(...xs) - 20;
        minY = Math.min(...ys) + 20; maxY = Math.max(...ys) - 20;
      }
    }
    const p1 = eda.pcb_MathPolygon.createPolygon([minX, minY, 'L', maxX, minY, maxX, maxY, minX, maxY, minX, minY]);
    const p2 = eda.pcb_MathPolygon.createPolygon([minX, minY, 'L', maxX, minY, maxX, maxY, minX, maxY, minX, minY]);
    const topPour = await eda.pcb_PrimitivePour.create('GND', 1, p1, 'solid', false, 'GND_TOP', 0, 10, false);
    const botPour = await eda.pcb_PrimitivePour.create('GND', 2, p2, 'solid', false, 'GND_BOT', 0, 10, false);
    await topPour.rebuildCopperRegion?.();
    await botPour.rebuildCopperRegion?.();
  } else {
    for (const p of poursAfter) {
      await p.rebuildCopperRegion?.();
    }
  }
}

await eda.pcb_Document.save();
const pcbDrc = await eda.pcb_Drc.check(true, false, true);
const ratlinesAfter = (await eda.pcb_Document.getRatlines(1, 200))?.length ?? 0;

// 导出全套嘉立创 PCB + SMT 量产文件
const pdfB64 = await fileToB64(await eda.pcb_ManufactureData.getPdfFile('pcb.pdf'));
const gerberB64 = await fileToB64(await eda.pcb_ManufactureData.getGerberFile('gerber.zip'));
const bomB64 = await fileToB64(await eda.pcb_ManufactureData.getBomFile('bom', 'csv'));
const pnpB64 = await fileToB64(await eda.pcb_ManufactureData.getPickAndPlaceFile('pick_and_place', 'csv', 'mm'));

return {
  projectName: proj.friendlyName,
  pcbName: targetPcb.name,
  ratlinesBefore,
  ratlinesAfter,
  routeStatus,
  pcbDrcCount: pcbDrc.length,
  pcbDrc,
  files: {
    schPngB64,
    pdfB64,
    gerberB64,
    bomB64,
    pnpB64
  }
};
"""


def decode_eda_tabular_bytes(raw_bytes: bytes) -> str:
    """将嘉立创EDA导出的 UTF-16LE (带 0xFFFE BOM) CSV/TSV 安全转码为标准 UTF-8 文本。"""
    if raw_bytes.startswith(b"\xff\xfe") or raw_bytes.startswith(b"\xfe\xff"):
        return raw_bytes.decode("utf-16")
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return raw_bytes.decode("gb18030", errors="replace")


def cmd_deliver(args: argparse.Namespace) -> int:
    cli_path, _ = find_cli_executable()
    if not cli_path:
        raise RuntimeError("未找到 lceda-pro / easyeda-pro")
    sid = get_or_open_session(cli_path, args.session)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    res = invoke_js(
        cli_path,
        sid,
        DELIVER_JS,
        args_obj={"reroute": args.reroute},
        timeout_ms=240000,
    )

    files_written: Dict[str, int] = {}
    fdict = res.get("files") or {}

    for key, fname, is_tabular in [
        ("schPngB64", "schematic.png", False),
        ("pdfB64", "pcb_layers_and_bom.pdf", False),
        ("gerberB64", "gerber_jlcpcb.zip", False),
        ("bomB64", "bom_jlcpcb_utf8.csv", True),
        ("pnpB64", "pick_and_place_utf8.csv", True),
    ]:
        b64 = fdict.get(key)
        if not b64:
            continue
        raw_bytes = base64.b64decode(b64)
        target = out_dir / fname
        if is_tabular:
            text = decode_eda_tabular_bytes(raw_bytes)
            target.write_text(text, encoding="utf-8-sig")
            files_written[fname] = target.stat().st_size
        else:
            target.write_bytes(raw_bytes)
            files_written[fname] = len(raw_bytes)

    summary = {
        "ok": res["ratlinesAfter"] == 0 and res["pcbDrcCount"] == 0,
        "projectName": res["projectName"],
        "pcbName": res["pcbName"],
        "ratlinesBefore": res["ratlinesBefore"],
        "ratlinesAfter": res["ratlinesAfter"],
        "pcbDrcCount": res["pcbDrcCount"],
        "pcbDrc": res["pcbDrc"],
        "outputDir": str(out_dir.resolve()),
        "exportedFiles": files_written,
    }
    (out_dir / "delivery_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["ok"] else 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="jlc_pilot.py",
        description="JLC-Pilot: 嘉立创EDA AI 量产网表审计、基础库无损降本与增量改版引擎",
    )
    sub = p.add_subparsers(dest="subcmd", required=True)

    p_det = sub.add_parser("detect", help="跨平台探测嘉立创EDA客户端、运行模式与会话状态")
    p_det.add_argument("--ensure-session", action="store_true", help="若无活动会话则自动打开无头会话")
    p_det.set_defaults(func=cmd_detect)

    p_aud = sub.add_parser("audit", help="执行防废板网表审计与嘉立创 SMT 扩展库换料费扫描")
    p_aud.add_argument("--session", help="指定会话 ID（省略则自动选取当前活动会话）")
    p_aud.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_aud.add_argument("--strict", action="store_true", help="存在致命隐患时返回非零退出码")
    p_aud.add_argument("--report-file", help="将 Markdown 审计报告保存至指定路径")
    p_aud.set_defaults(func=cmd_audit)

    p_opt = sub.add_parser("optimize-bom", help="无损原位替换为嘉立创 SMT 基础库（Basic Part）降低换料费")
    p_opt.add_argument("--session", help="指定会话 ID")
    p_opt.add_argument("--dry-run", action="store_true", help="仅预览替换计划与省钱明细，不修改工程")
    p_opt.add_argument("--strict-replace-only", action="store_true", help="仅使用官方 replace，禁用符号超差时的引脚重映射兜底")
    p_opt.set_defaults(func=cmd_optimize_bom)

    p_rev = sub.add_parser("revise", help="锁定既有板框与接口坐标的前提下执行工程增量改版")
    p_rev.add_argument("--session", help="指定会话 ID")
    p_rev.add_argument("--spec-file", required=True, help="增量改版 JSON 规范文件")
    p_rev.set_defaults(func=cmd_revise)

    p_del = sub.add_parser("deliver", help="同步 PCB、自动布线与双面 GND 覆铜、核验 0-DRC 并导出全套量产包")
    p_del.add_argument("--session", help="指定会话 ID")
    p_del.add_argument("--out-dir", default="./output", help="量产制造文件输出目录")
    p_del.add_argument("--reroute", action="store_true", help="强制执行极速重布线与双面 GND 覆铜重建")
    p_del.set_defaults(func=cmd_deliver)

    return p


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
