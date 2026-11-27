# Changelog

## Unreleased

### Fixes

- Security audit no longer crashes when only one antivirus is installed: Windows PowerShell 5.1 returned a bare object instead of a one-item list (#2). The posture script now always emits arrays, Python normalizes every shape, and each area (antivirus, firewall, updates...) runs on its own so one bad field shows "could not check" instead of stopping the whole audit.
- A failed or empty security audit now shows "We could not check your security" instead of "Your PC is well protected" (#1). Checks that cannot run are counted as "to review", never as fine.
- Disk score recalibrated on real hardware (HDD, SATA SSD, NVMe) with logarithmic scales; an everyday NVMe is no longer "very slow" (#3). PCBench now detects whether the system disk is an SSD or HDD (Windows `Get-PhysicalDisk`, macOS `diskutil`, Linux `/sys/block`) and only suggests an SSD when the disk is a hard drive.

### Cross-platform

- New read-only macOS security audit: firewall, FileVault, Gatekeeper, System Integrity Protection, automatic security updates and exposed ports, with fix steps in Spanish and English. macOS previously ran the Windows checks by mistake.
- CI runs the test suite and a real security audit on Windows, macOS and Linux.

### 0.4.0 — desktop window for everyone

- Add desktop window (`PCBench.exe`, `main.py app`): one button, plain-language results in Spanish and English, security first, three-light inspection sheet, fix steps per finding, "fixed since last check", sanitized report by default.
- Expand Windows security audit: Security Center antivirus/firewall (no false alarm with third-party antivirus), Defender tamper protection and definition age, Windows Update age and pending restart, UAC, Guest account, automatic sign-in, Remote Desktop/NLA, SMBv1, Secure Boot, BitLocker, SmartScreen.
- Harden: PowerShell called by absolute path; new `critical` severity; missing admin rights is info, not a security warning; loopback-only ports are not reported as exposed.
- Improve accuracy: CPU warm-up and median of three trials with process start-up excluded; RAM measured with memcpy/memchr instead of a Python loop; disk reads bypass the OS cache; each result has a confidence level. RAM and disk scores rescaled; scores from 0.3.x are not directly comparable.
- Build two executables: `PCBench.exe` (window) and `pcbench-cli.exe` (terminal). UPX disabled to reduce antivirus false positives.

### Earlier unreleased changes

- Harden `--sanitize`: tokens are now keyed per run (HMAC) instead of plain truncated SHA-256, which allowed recovering private IP addresses by brute force. Also redacts MAC addresses and user profile folders found in free text.
- Improve HTML report: overall score with per-area bars, color-coded OK/WARN/FAIL, security findings listed by severity, readable timestamps, mobile layout without horizontal scroll.
- Show only the JSON file name in the HTML report; full paths could expose the account name.
- Audit Windows-only dependencies on a Windows CI runner.
- Rewrite README introduction, quick start and privacy section for public release.

## 0.3.0

- Added normalized dashboard scores.
- Added Markdown report export.
- Added explicit compare options for base/current reports and profile filtering.
- Added interactive wizard command.
- Added Supabase-optimized JSON export.
- Added Windows launcher script.
- Added wizard presets and execution confirmation.
- Added Linux read-only security audit.
- Added `--sanitize` report mode for shareable reports without raw hostnames, IPs, users, commands, or endpoints.
- Added privilege-scope detection and partial security audit markers.
- Added local rotating runtime log at `reports/pcbench.log`.
- Added `Ctrl+C` cleanup for disk benchmark temporary files.
- Hardened Docker runtime with a non-root user.
- Expanded CI dependency audit to all requirements files.
- Documented outbound network targets.
- Added Phase 3 foundation: version flag, output directory, report retention and English UI/report strings.
- Added Phase 4 UX: numbered wizard, Windows setup launcher, HTML open prompt and optional UAC elevation.
- Replaced GPUtil/py3nvml with NVIDIA NVML bindings through `nvidia-ml-py`.
- Removed `speedtest-cli` from core dependencies; `--speedtest` is now optional.
- Added PyInstaller spec and tag-driven Windows release workflow.
- Added local SQLite run history with `pcbench history`.
- Added inline HTML score trend charts backed by SQLite history.
- Added weekly schedule command with Windows Scheduled Task support and cron guidance.

## 0.1.0

- Added terminal-first CLI.
- Added system inventory.
- Added RAM, CPU, disk, network, and GPU diagnostics.
- Added read-only local security audit.
- Added JSON, HTML, and DOCX reports.
- Added report comparison.
- Added Dockerfile and GitHub Actions CI.
- Added project packaging metadata.
