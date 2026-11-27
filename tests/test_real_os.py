"""Integration tests that run the real audit on the real OS.

They are skipped locally on other systems and run in CI on each runner
(windows-latest, macos-latest, ubuntu-latest). Unlike the unit tests, the
data here comes from the actual OS tools, which is what would have caught
issue #2 (PowerShell's real output shape) before it reached a user.
"""

import sys

import pytest

from pcbench.benchmarks.disk_media import detect_system_disk_media
from pcbench.security import audit


def _assert_usable(result):
    assert result.get("status") != "failed", result.get("error")
    assert result["findings"], "the audit must report something"
    for finding in result["findings"]:
        assert {"id", "severity", "area", "message"} <= set(finding)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_real_windows_posture_script_returns_lists() -> None:
    posture = audit._collect_posture()
    assert posture["status"] == "passed", posture.get("error")
    data = posture["data"]
    for key in ("antivirus_products", "firewall_products"):
        # Server runners have no Security Center; when present it must be a JSON array.
        assert data.get(key) is None or isinstance(data[key], list), (key, data.get(key))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_real_windows_audit_completes() -> None:
    _assert_usable(audit.run_security_audit())


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")
def test_real_macos_audit_completes() -> None:
    result = audit.run_security_audit()
    assert result["platform"] == "macos"
    _assert_usable(result)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux only")
def test_real_linux_audit_completes() -> None:
    _assert_usable(audit.run_security_audit())


def test_real_disk_media_detection_does_not_crash() -> None:
    assert detect_system_disk_media()["media"] in ("ssd", "hdd", "unknown")
