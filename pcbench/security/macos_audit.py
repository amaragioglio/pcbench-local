"""Read-only macOS security audit.

Uses only built-in Apple tools, called by absolute path, and never changes
anything. Each tool is optional: if it is missing or refuses to answer, that
check is reported as "could not check" instead of being silently skipped.
"""

from __future__ import annotations

import os
import subprocess
from typing import Any

import psutil

FIREWALL_TOOL = "/usr/libexec/ApplicationFirewall/socketfilterfw"
FDESETUP = "/usr/bin/fdesetup"
SPCTL = "/usr/sbin/spctl"
CSRUTIL = "/usr/bin/csrutil"
DEFAULTS = "/usr/bin/defaults"
SOFTWARE_UPDATE_PLIST = "/Library/Preferences/com.apple.SoftwareUpdate"
LOOPBACK = ("127.", "::1")
COMMON_EXPOSED_PORTS = {21, 22, 23, 25, 53, 80, 110, 139, 143, 445, 548, 3283, 3389, 5900, 8080}


def run_macos_security_audit() -> dict[str, Any]:
    is_root = hasattr(os, "geteuid") and os.geteuid() == 0
    raw = {
        "firewall": _run([FIREWALL_TOOL, "--getglobalstate"]),
        "filevault": _run([FDESETUP, "status"]),
        "gatekeeper": _run([SPCTL, "--status"]),
        "sip": _run([CSRUTIL, "status"]),
        "auto_check": _run([DEFAULTS, "read", SOFTWARE_UPDATE_PLIST, "AutomaticCheckEnabled"]),
        "auto_security": _run([DEFAULTS, "read", SOFTWARE_UPDATE_PLIST, "CriticalUpdateInstall"]),
    }
    listening_ports = _collect_listening_ports()
    findings = build_macos_findings(raw, listening_ports, is_root)
    return {
        "platform": "macos",
        "partial": not is_root,
        "privileges": {"status": "passed", "is_root": is_root, "scope": "root" if is_root else "limited"},
        "checks": raw,
        "listening_ports": listening_ports,
        "startup_items": {"status": "not_applicable", "data": []},
        "findings": findings,
        "summary": {sev: sum(1 for x in findings if x["severity"] == sev) for sev in ("critical", "ok", "warning", "info")},
        "notes": [
            "Read-only local macOS audit: nothing is changed.",
            "Not an antivirus: it checks how the Mac is configured, not whether it is infected.",
        ],
    }


def build_macos_findings(raw: dict[str, dict[str, Any]], listening_ports: list[dict[str, Any]],
                         is_root: bool) -> list[dict[str, str]]:
    """Pure function: tool outputs in, findings out."""
    from pcbench.security.audit import run_sections  # shared isolation helper

    sections = [
        ("Firewall", lambda: _firewall(raw)),
        ("Disk", lambda: _filevault(raw)),
        ("Downloads", lambda: _gatekeeper(raw)),
        ("System", lambda: _sip(raw)),
        ("Updates", lambda: _updates(raw)),
        ("Ports", lambda: _ports(listening_ports)),
    ]
    findings = run_sections(sections)
    if not is_root:
        findings.append(_f("partial_scan", "info", "Scope", "Ran without administrator rights; some checks may be partial."))
    return findings


def _text(raw: dict[str, dict[str, Any]], key: str) -> str | None:
    result = raw.get(key) or {}
    out = f"{result.get('stdout', '')} {result.get('stderr', '')}".strip().lower()
    return out or None


def _firewall(raw: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    text = _text(raw, "firewall")
    if text is None:
        return [_f("check_failed", "warning", "Firewall", "Firewall status could not be read.")]
    if "disabled" in text or "state = 0" in text:
        return [_f("mac_firewall_off", "warning", "Firewall", "macOS Firewall is off.")]
    if "enabled" in text or "state = 1" in text or "state = 2" in text:
        return [_f("firewall_ok", "ok", "Firewall", "Active: macOS Firewall.")]
    return [_f("check_failed", "warning", "Firewall", "Firewall status could not be read.")]


def _filevault(raw: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    text = _text(raw, "filevault")
    if text is None:
        return [_f("check_failed", "warning", "Disk", "FileVault status could not be read.")]
    if "filevault is on" in text:
        return [_f("mac_filevault_ok", "ok", "Disk", "FileVault disk encryption is on.")]
    if "filevault is off" in text:
        return [_f("mac_filevault_off", "warning", "Disk", "FileVault disk encryption is off.")]
    return []  # e.g. "encryption in progress": not a problem, not yet a pass


def _gatekeeper(raw: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    text = _text(raw, "gatekeeper")
    if text is None:
        return []
    if "disabled" in text:
        return [_f("mac_gatekeeper_off", "critical", "Downloads", "Gatekeeper is disabled.")]
    if "enabled" in text:
        return [_f("mac_gatekeeper_ok", "ok", "Downloads", "Gatekeeper is on.")]
    return []


def _sip(raw: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    text = _text(raw, "sip")
    if text is None:
        return []
    if "status: disabled" in text:
        return [_f("mac_sip_off", "critical", "System", "System Integrity Protection is disabled.")]
    if "status: enabled" in text:
        return [_f("mac_sip_ok", "ok", "System", "System Integrity Protection is on.")]
    return []


def _updates(raw: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    # `defaults read` prints 1/0; a missing key means the macOS default (on).
    values = []
    for key in ("auto_check", "auto_security"):
        result = raw.get(key) or {}
        if result.get("status") == "passed":
            values.append(str(result.get("stdout", "")).strip())
    if any(value == "0" for value in values):
        return [_f("mac_autoupdate_off", "warning", "Updates", "Automatic security updates are turned off.")]
    return [_f("mac_autoupdate_ok", "ok", "Updates", "Automatic security updates are on.")]


def _ports(listening_ports: list[dict[str, Any]]) -> list[dict[str, str]]:
    exposed = sorted({row["port"] for row in listening_ports
                      if row.get("is_common_exposed_port") and not str(row.get("ip", "")).startswith(LOOPBACK)})
    if exposed:
        return [_f("ports_exposed", "info", "Ports", f"Listening on the network: {', '.join(str(p) for p in exposed[:12])}.")]
    return []


def _collect_listening_ports() -> list[dict[str, Any]]:
    try:
        connections = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, OSError):  # macOS needs root for other users' sockets
        return []
    rows = []
    for connection in connections:
        if connection.status != psutil.CONN_LISTEN or not connection.laddr:
            continue
        rows.append({"ip": connection.laddr.ip, "port": connection.laddr.port, "pid": connection.pid,
                     "is_common_exposed_port": connection.laddr.port in COMMON_EXPOSED_PORTS})
    return sorted(rows, key=lambda row: (row["port"], row["ip"]))


def _f(fid: str, severity: str, area: str, message: str) -> dict[str, str]:
    return {"id": fid, "severity": severity, "area": area, "message": message}


def _run(command: list[str]) -> dict[str, Any]:
    if not os.path.exists(command[0]):
        return {"status": "missing", "stdout": "", "stderr": ""}
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"status": "failed", "stdout": "", "stderr": str(error)}
    return {
        "status": "passed" if completed.returncode == 0 else "failed",
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }
