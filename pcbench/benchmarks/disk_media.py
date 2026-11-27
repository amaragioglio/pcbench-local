"""Is the system disk an SSD or a spinning HDD? Read-only, best effort, per OS.

The answer decides the advice: telling someone to "upgrade to an SSD" when the
PC already has one is wrong (issue #3). When the type cannot be read we say
"unknown" and the advice stays neutral.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import psutil

POWERSHELL = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")
DISKUTIL = "/usr/sbin/diskutil"
VIRTUAL_PREFIXES = ("vd", "xvd")  # virtio and Xen disks
WINDOWS_QUERY = r"""
$ErrorActionPreference = 'Stop'
$number = (Get-Partition -DriveLetter ($env:SystemDrive.TrimEnd(':')) | Get-Disk).Number
$disk = Get-PhysicalDisk | Where-Object { [string]$_.DeviceId -eq [string]$number } | Select-Object -First 1
[ordered]@{ media = [string]$disk.MediaType; bus = [string]$disk.BusType; model = [string]$disk.FriendlyName } |
  ConvertTo-Json -Compress
"""


def detect_system_disk_media() -> dict[str, Any]:
    """{"media": "ssd" | "hdd" | "unknown", "bus": ..., "model": ..., "source": ...}"""
    try:
        if sys.platform == "win32":
            return _windows()
        if sys.platform == "darwin":
            return _macos()
        if sys.platform.startswith("linux"):
            return _linux()
    except Exception as error:  # noqa: BLE001 - detection is a hint, never a reason to fail the scan
        return {"media": "unknown", "source": "error", "error": f"{type(error).__name__}: {error}"}
    return {"media": "unknown", "source": "unsupported"}


def classify(media: str | None, bus: str | None = None, model: str | None = None) -> str:
    """Normalize whatever the OS reports into ssd / hdd / unknown."""
    text = " ".join(str(x or "") for x in (media, bus, model)).lower()
    if "nvme" in text or "ssd" in text or "solid" in text:
        return "ssd"
    if "hdd" in text or "rotational" in text:
        return "hdd"
    return "unknown"


def _windows() -> dict[str, Any]:
    completed = subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", WINDOWS_QUERY],
        capture_output=True, text=True, timeout=20, check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    data = json.loads(completed.stdout.strip() or "{}") if completed.returncode == 0 else {}
    if isinstance(data, list):
        data = data[0] if data else {}
    media = classify(data.get("media"), data.get("bus"), data.get("model"))
    return {"media": media, "bus": data.get("bus"), "model": data.get("model"), "source": "Get-PhysicalDisk"}


def _macos() -> dict[str, Any]:
    if not os.path.exists(DISKUTIL):
        return {"media": "unknown", "source": "diskutil missing"}
    completed = subprocess.run([DISKUTIL, "info", "/"], capture_output=True, text=True, timeout=10, check=False)
    return {**parse_diskutil(completed.stdout), "source": "diskutil"}


def parse_diskutil(text: str) -> dict[str, Any]:
    fields = {}
    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip().lower()] = value.strip()
    solid = fields.get("solid state", "").lower()
    media = "ssd" if solid == "yes" else ("hdd" if solid == "no" else classify(fields.get("protocol")))
    return {"media": media, "bus": fields.get("protocol"), "model": fields.get("device / media name")}


def _linux(sys_root: Path = Path("/sys")) -> dict[str, Any]:
    device = _root_device()
    if not device:
        return {"media": "unknown", "source": "no root device"}
    name = Path(device).name
    for base in _base_devices(name, sys_root):
        rotational = sys_root / "block" / base / "queue" / "rotational"
        if base.startswith(VIRTUAL_PREFIXES):
            # Virtual machine disks report whatever the hypervisor says (often
            # "rotational" on top of a fast SSD), so their type is not trustworthy.
            return {"media": "unknown", "bus": "virtual", "model": base, "source": "virtual disk"}
        if rotational.exists():
            value = rotational.read_text(encoding="utf-8").strip()
            media = "hdd" if value == "1" else "ssd"
            if base.startswith("nvme"):
                media = "ssd"
            return {"media": media, "bus": "nvme" if base.startswith("nvme") else None, "model": base,
                    "source": "/sys/block rotational"}
    return {"media": classify(name), "source": "device name"}


def _root_device() -> str | None:
    for partition in psutil.disk_partitions(all=False):
        if partition.mountpoint == "/":
            return os.path.realpath(partition.device)
    return None


def _base_devices(name: str, sys_root: Path) -> list[str]:
    """nvme0n1p2 -> nvme0n1, sda1 -> sda; LVM/LUKS (dm-0) -> the disks underneath."""
    entry = sys_root / "class" / "block" / name
    if not entry.exists():
        return [name]
    real = entry.resolve()
    if (real / "partition").exists():
        return [real.parent.name]
    slaves = real / "slaves"
    if slaves.is_dir():
        found = []
        for slave in sorted(slaves.iterdir()):
            found.extend(_base_devices(slave.name, sys_root))
        if found:
            return found
    return [real.name]
