"""Regression tests for issues #1, #2 and #3, plus the cross-platform audit.

Each test feeds the data exactly as the real OS returns it (a bare object from
PowerShell 5.1, raw `diskutil` text, a /sys tree), because hand-built "ideal"
data is how issue #2 slipped past the original tests.
"""

import json
from pathlib import Path

import pytest

from pcbench.benchmarks import disk_media
from pcbench.gui.view_model import build_view
from pcbench.reports.metrics import _disk_score
from pcbench.security import audit
from pcbench.security.macos_audit import build_macos_findings

ADMIN = {"is_admin": True}
FIREWALL_ON = {"status": "passed", "data": [{"Name": "Public", "Enabled": True}]}
DEFENDER_ON = 397568  # productState: enabled, definitions up to date


def _ids(findings):
    return {f["id"]: f["severity"] for f in findings}


# --- Issue #2: PowerShell 5.1 unwraps one-item arrays -------------------------

def test_single_antivirus_as_bare_object_does_not_crash() -> None:
    # This is the literal shape Windows PowerShell 5.1 printed on Andrés' PC.
    posture = json.loads('{"antivirus_products": {"name": "Windows Defender", "state": %d}}' % DEFENDER_ON)
    findings = audit.build_windows_findings(ADMIN, posture, FIREWALL_ON, {}, [])
    assert _ids(findings)["av_ok"] == "ok"
    assert "check_failed" not in _ids(findings)


def test_single_firewall_product_and_single_profile_as_objects() -> None:
    posture = {"firewall_products": {"name": "ESET", "state": DEFENDER_ON}}
    findings = audit.build_windows_findings(ADMIN, posture, {"status": "passed", "data": {"Name": "Public"}}, {}, [])
    assert "Active: ESET." in [f["message"] for f in findings]


@pytest.mark.parametrize("value, expected", [
    (None, []), ({"a": 1}, [{"a": 1}]), ([{"a": 1}, "junk", 3], [{"a": 1}]), ("text", []),
])
def test_as_list_normalizes_every_powershell_shape(value, expected) -> None:
    assert audit._as_list(value) == expected


def test_one_broken_check_does_not_hide_the_others(monkeypatch) -> None:
    def boom(_posture):
        raise RuntimeError("unexpected data")

    monkeypatch.setattr(audit, "_antivirus_findings", boom)
    posture = {"uac_enabled": 0}
    findings = audit.build_windows_findings(ADMIN, posture, FIREWALL_ON, {}, [])
    ids = _ids(findings)
    assert ids["check_failed"] == "warning"  # antivirus shown as "could not check"
    assert ids["uac_off"] == "critical"      # ...and the rest still ran
    assert ids["firewall_ok"] == "ok"


def test_unreadable_antivirus_is_not_silently_skipped() -> None:
    findings = audit.build_windows_findings(ADMIN, {}, FIREWALL_ON, {}, [])
    assert any(f["id"] == "check_failed" and f["area"] == "Antivirus" for f in findings)


def test_posture_script_keeps_product_lists_as_arrays() -> None:
    script = Path(audit.POSTURE_SCRIPT).read_text(encoding="utf-8")
    assert script.count(",@(Get-CimInstance -Namespace root/SecurityCenter2") == 2


# --- Issue #1: a failed audit must never read as "well protected" -----------

def _report(audit_result, disk=None, rows=None):
    return {"finished_at": "2026-11-27T10:00:00-05:00",
            "results": {"security_audit": audit_result, "system_info": {}, "disk_benchmark": disk or {}},
            "dashboard": {"rows": rows or []}}


def test_failed_audit_gives_unknown_verdict_not_ok() -> None:
    failed = {"status": "failed", "error": "AttributeError: 'str' object has no attribute 'get'"}
    view = build_view(_report(failed), None, "es")
    assert view["verdict"]["level"] == "unknown"
    assert view["verdict"]["title"] == "No pudimos revisar tu seguridad"
    line = view["security"][0]["lines"][0]
    assert line["light"] == "grey" and "AttributeError" in line["detail"]


def test_empty_findings_gives_unknown_verdict() -> None:
    assert build_view(_report({"findings": []}), None, "en")["verdict"]["level"] == "unknown"


def test_red_still_wins_over_a_failed_check() -> None:
    findings = [{"id": "av_off", "severity": "critical", "area": "Antivirus", "message": ""},
                {"id": "check_failed", "severity": "warning", "area": "Firewall", "message": ""}]
    view = build_view(_report({"findings": findings}), None, "es")
    assert view["verdict"]["level"] == "critical"
    titles = [line["title"] for group in view["security"] for line in group["lines"]]
    assert "No se pudo revisar: firewall" in titles


# --- Issue #3: disk scale and SSD advice -------------------------------------

ISSUE_NVME = {"read": {"mib_per_second": 1385, "cache_bypassed": True},
              "write": {"mib_per_second": 256}, "latency": {"average_ms": 2.6}}
HDD = {"read": {"mib_per_second": 140, "cache_bypassed": True},
       "write": {"mib_per_second": 110}, "latency": {"average_ms": 12}}


def test_everyday_nvme_from_issue_is_not_slow() -> None:
    assert _disk_score(ISSUE_NVME)["status"] in ("OK", "GOOD")


def test_hdd_still_scores_slow() -> None:
    assert _disk_score(HDD)["status"] in ("WARN", "LOW")


def test_faster_disk_always_scores_higher() -> None:
    scores = [_disk_score({"read": {"mib_per_second": r, "cache_bypassed": True},
                           "write": {"mib_per_second": r / 2}, "latency": {"average_ms": 1}})["score"]
              for r in (100, 300, 600, 1200, 2400)]
    assert scores == sorted(scores)


@pytest.mark.parametrize("media, must_say, must_not_say", [
    ("ssd", "ya es SSD", "Cambiar a un SSD"),
    ("hdd", "Cambiar a un SSD", "ya es SSD"),
])
def test_ssd_advice_depends_on_disk_type(media, must_say, must_not_say) -> None:
    rows = [{"area": "DISK", "score": 30, "status": "LOW", "detail": ""}]
    view = build_view(_report({"findings": []}, disk={**HDD, "media": {"media": media}}, rows=rows), None, "es")
    line = next(line for line in view["performance"][0]["lines"] if line["id"] == "disk")
    assert must_say in line["why"] and must_not_say not in line["why"]


@pytest.mark.parametrize("media, bus, model, expected", [
    ("SSD", "SATA", "Crucial", "ssd"), ("Unspecified", "NVMe", "SAMSUNG MZVLQ512HALU", "ssd"),
    ("HDD", "SATA", "WDC WD10", "hdd"), ("Unspecified", "USB", "Generic", "unknown"),
])
def test_windows_media_type_classification(media, bus, model, expected) -> None:
    assert disk_media.classify(media, bus, model) == expected


def test_macos_diskutil_parsing() -> None:
    text = "   Device / Media Name:      APPLE SSD AP0512Q\n   Protocol:                 Apple Fabric\n   Solid State:              Yes\n"
    assert disk_media.parse_diskutil(text)["media"] == "ssd"
    assert disk_media.parse_diskutil("   Solid State:   No\n")["media"] == "hdd"


def _fake_sys(tmp_path: Path, disk: str, partition: str, rotational: str) -> Path:
    block = tmp_path / "block" / disk
    (block / partition).mkdir(parents=True)
    (block / partition / "partition").write_text("1")
    (block / "queue").mkdir()
    (block / "queue" / "rotational").write_text(rotational)
    (tmp_path / "class" / "block").mkdir(parents=True)
    (tmp_path / "class" / "block" / partition).symlink_to(block / partition)
    return tmp_path


@pytest.mark.parametrize("disk, partition, rotational, expected", [
    ("nvme0n1", "nvme0n1p2", "0", "ssd"), ("sda", "sda1", "1", "hdd"), ("sdb", "sdb1", "0", "ssd"),
    ("vda", "vda1", "1", "unknown"),  # VM disk claiming to spin: not trusted
])
def test_linux_rotational_detection(tmp_path, monkeypatch, disk, partition, rotational, expected) -> None:
    sys_root = _fake_sys(tmp_path, disk, partition, rotational)
    monkeypatch.setattr(disk_media, "_root_device", lambda: f"/dev/{partition}")
    assert disk_media._linux(sys_root)["media"] == expected


def test_media_detection_never_raises(monkeypatch) -> None:
    def boom():
        raise OSError("no access")

    monkeypatch.setattr(disk_media, "_linux", boom)
    monkeypatch.setattr(disk_media, "_windows", boom)
    monkeypatch.setattr(disk_media, "_macos", boom)
    assert disk_media.detect_system_disk_media()["media"] == "unknown"


# --- Cross-platform: each OS gets its own audit -------------------------------

def test_macos_is_not_audited_as_windows(monkeypatch) -> None:
    monkeypatch.setattr(audit.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(audit, "run_macos_security_audit", lambda: {"platform": "macos"})
    monkeypatch.setattr(audit, "_collect_posture", lambda: pytest.fail("ran the Windows audit on macOS"))
    assert audit.run_security_audit()["platform"] == "macos"


def test_unknown_os_fails_closed(monkeypatch) -> None:
    monkeypatch.setattr(audit.platform, "system", lambda: "FreeBSD")
    assert audit.run_security_audit()["status"] == "failed"


def _out(stdout, status="passed"):
    return {"status": status, "stdout": stdout, "stderr": ""}


def test_macos_findings_from_real_tool_output() -> None:
    raw = {
        "firewall": _out("Firewall is enabled. (State = 1)"),
        "filevault": _out("FileVault is Off."),
        "gatekeeper": _out("assessments enabled"),
        "sip": _out("System Integrity Protection status: enabled."),
        "auto_check": _out("1"),
        "auto_security": _out("0"),
    }
    ids = _ids(build_macos_findings(raw, [{"port": 5900, "ip": "0.0.0.0", "is_common_exposed_port": True}], False))
    assert ids == {"firewall_ok": "ok", "mac_filevault_off": "warning", "mac_gatekeeper_ok": "ok",
                   "mac_sip_ok": "ok", "mac_autoupdate_off": "warning", "ports_exposed": "info",
                   "partial_scan": "info"}


def test_macos_missing_tools_are_unknown_not_safe() -> None:
    missing = {"status": "missing", "stdout": "", "stderr": ""}
    raw = dict.fromkeys(["firewall", "filevault", "gatekeeper", "sip", "auto_check", "auto_security"], missing)
    findings = build_macos_findings(raw, [], True)
    assert [f["area"] for f in findings if f["id"] == "check_failed"] == ["Firewall", "Disk"]


def test_every_finding_id_has_spanish_and_english_advice() -> None:
    import re

    from pcbench.security.advice import ADVICE

    sources = "".join(Path(audit.__file__).with_name(name).read_text(encoding="utf-8")
                      for name in ("audit.py", "macos_audit.py"))
    ids = set(re.findall(r'_f(?:inding)?\("([a-z_0-9]+)"', sources)) - {"partial_scan"}
    missing = {fid for fid in ids if not {"es", "en"} <= set(ADVICE.get(fid, {}))}
    assert not missing, missing


def test_cpu_frequency_error_on_apple_silicon_is_not_fatal(monkeypatch) -> None:
    import psutil

    from pcbench.benchmarks import cpu, system_info

    def boom():
        raise RuntimeError("'pmgr' entry was not found in AppleARMIODevice service")

    monkeypatch.setattr(psutil, "cpu_freq", boom)
    assert cpu._safe_frequency() is None
    assert system_info._safe_cpu_frequency() is None
