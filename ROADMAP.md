# PCBench Local — Roadmap to an IT tool for small businesses

Source of truth for the work after `v0.4.0`. It replaces the `v0.3.0` refactor roadmap (closed;
see git history). Tasks are small on purpose: each one is a single loop iteration, ships with tests,
and leaves the app working.

## Where we are going

Today PCBench checks **one PC** and answers **the person sitting at it**. The goal is a tool that also
checks **many PCs** and answers **whoever looks after them**: the owner of a 3–15 PC shop or office,
or the freelance technician who supports several of those businesses.

Same identity in both modes:

- **Read-only.** PCBench observes and explains; it never changes a setting on its own.
- **Local-first.** Data stays on the PC, or on a server the business controls. No PCBench cloud.
- **Plain language, ES/EN parity.** Every finding says why it matters and how to fix it.
- **Fail closed.** "Could not check" is never shown as "safe".
- **Free and open source (MIT).**

### Non-goals (we will say no to these)

- Antivirus, malware scanning or EDR.
- Remote control, remote shell or running commands on other PCs.
- Competing feature-for-feature with RMM suites (NinjaOne, Atera, Tactical RMM). We are the simple,
  honest, Spanish-friendly audit for businesses that have no IT person.

## Architecture (target)

```
 PC (Windows / macOS / Linux)                     Panel (one office PC, a NAS or a small VPS)
 ┌──────────────────────────────┐                ┌──────────────────────────────────────────┐
 │ checks/  (one module per     │                │ pcbench-server  (FastAPI + SQLite)       │
 │  check, same engine as today)│                │  - receives reports, never sends orders  │
 │ app      → desktop window    │   report.json  │  - fleet view, history, change alerts    │
 │ cli      → technicians       │ ─────────────▶ │  - policy per business, monthly report   │
 │ agent    → scheduled scan    │  HTTPS, signed │  - web UI reusing the inspection sheet   │
 │            + optional upload │  device key    │ Docker image, one command to run         │
 └──────────────────────────────┘                └──────────────────────────────────────────┘
        └── or: sealed report file on a USB stick / email, imported by the technician (no server)
```

The contract between both sides is a **versioned report schema** (`schema/report.v1.json`). Agent and
server can be updated separately as long as they speak the same schema version.

## Decisions (approved by Andrés on 2026-11-27, as recommended)

| # | Decision | Recommendation | Why | Needed by |
|---|---|---|---|---|
| D1 | Panel stack | **Python FastAPI + SQLite in Docker**, self-hosted | Same language as the agent; runs on an office PC with no cloud account; SQLite needs no admin. Supabase/Vercel stays possible later as a hosted option. | Phase 3 |
| D2 | Can the panel send commands to PCs? | **No, never in v1.** Agent only pushes reports. | An agent that accepts commands on every PC is the most valuable target an attacker could find. Read-only is our safety story. | Phase 3 |
| D3 | What leaves the PC | **Sanitized report only** (existing HMAC tokens for names/IPs/users) + a stable random device ID | Data minimization: the panel needs states and scores, not usernames or file paths. | Phase 2 |
| D4 | Code signing | Apply to **SignPath Foundation** (free for OSS) | Removes the SmartScreen warning; required before asking businesses to install an agent. | Phase 5 |

## How the loop works

Each iteration of the loop:

1. Read this file. Take the **first unchecked task** whose dependencies are checked and that is not a 🛑 checkpoint.
2. Work on the phase branch (`feat/phase-N-<name>`), branching from up-to-date `main`.
3. Implement the task **with tests** (unit tests with real OS output samples, plus `tests/test_real_os.py`
   when the task touches an OS tool). Run the full suite.
4. Commit (`Add…`, `Fix…`, `Improve…`), push, wait for CI on Windows/macOS/Linux to be green.
5. Tick the task here, add the commit hash, and write a 2–4 line **lesson** for Andrés: the concept
   behind the task and one question to check understanding.
6. Stop and report when: a 🛑 checkpoint is next, CI fails twice on the same task, a task needs a
   decision not listed above, or a phase is complete (Andrés opens the PR and merges).

Rules: one phase = one branch = one PR. No task changes report scores or JSON keys without saying so in
`CHANGELOG.md`. Nothing is published, released or sent on Andrés's behalf.

---

## Phase 0 — Close v0.4.0 · `fix/issues-1-2-3`

- [x] T0.1 Fix issues #1, #2, #3; macOS audit; CI on 3 OSes (`558f13d`, `f48eb6d`)
- [x] T0.2 🛑 Andrés tests the branch on his Windows PC (done 2026-11-27: Defender green, NVMe "adecuado")
- [x] T0.3 🛑 Merged into `main` at Andrés's request (`621009f`, closes #1–#3)
- [x] T0.4 Release workflow: on a `v*` tag, CI builds `PCBench-<ver>-windows.exe` (+ macOS/Linux zips) with PyInstaller and attaches SHA-256 checksums to a **draft** release. Andrés publishes it.

## Phase 1 — More useful on one PC · `feat/phase-1-single-pc`

Goal: the features people notice, before any server exists. Each check works without admin and says
what it could not read.

- [ ] T1.1 **Check modules.** Refactor so each check is a module `pcbench/checks/<name>.py` exposing
      `ID`, `PLATFORMS`, `run() -> list[finding]`; the audit runs them through the existing isolation
      helper. No behavior change; all tests stay green. *(Makes every task below one new file.)*
- [ ] T1.2 **Report schema v1.** `schema/report.v1.json` (JSON Schema) + `"schema_version": 1` in reports +
      test that every generated report validates.
- [ ] T1.3 **Disk health (SMART).** Windows `Get-PhysicalDisk` HealthStatus + `Get-StorageReliabilityCounter`
      (wear, temperature, read errors; admin-only fields marked partial); macOS `diskutil info` SMART Status;
      Linux `smartctl -H -j` if installed, else "could not check". Finding `disk_failing` is red with
      "back up now" first.
- [ ] T1.4 **Startup programs.** Show what starts with the PC (already collected on Windows; add macOS
      LaunchAgents and Linux autostart `.desktop`) as a note with count and names, plus advice on how to disable.
- [ ] T1.5 **Battery health (laptops).** Full-charge vs design capacity: Windows `root\wmi`
      BatteryFullChargedCapacity/BatteryStaticData, macOS `ioreg -rn AppleSmartBattery`, Linux
      `/sys/class/power_supply/BAT*`. Amber below 70%, red below 50%.
- [ ] T1.6 **Installed software inventory.** Windows Uninstall registry keys (HKLM + HKCU, 32/64-bit),
      macOS `/Applications/*.app` Info.plist, Linux `dpkg-query`/`rpm -qa`. Inventory only, kept out of the
      sanitized report except name + version.
- [ ] T1.7 **Outdated risky software.** Curated list `pcbench/data/min_versions.json` (browsers, Java,
      Adobe Reader, 7-Zip, WinRAR, Zoom, VLC…) with the minimum safe version and source link. Below minimum →
      amber, "update it" steps. Honest scope in the UI: "known risky versions of common programs", not a full
      vulnerability scan.
- [ ] T1.8 **Performance vs last check.** Show ↑/↓ per score against the previous saved report.
- [ ] T1.9 **Client report.** One printable HTML/PDF page: verdict, red/amber items with fixes, inventory
      summary, date. Designed to hand to a business owner.
- [ ] T1.10 i18n and docs for everything above; screenshots refreshed; `CHANGELOG.md`.
- [ ] T1.11 🛑 Andrés tests on his PC; PR; release `v0.5.0`.

## Phase 2 — Many PCs without a server · `feat/phase-2-offline-fleet`

Goal: a technician can audit a whole office with a USB stick. Zero infrastructure, already useful.

- [x] T2.1 🛑 Confirm D3 (what leaves the PC). Approved 2026-11-27.
- [ ] T2.2 **Device identity.** Random device ID created once and stored locally; friendly name chosen by
      the user (defaults to a sanitized token, never the real hostname unless the user types it).
- [ ] T2.3 **Sealed report file.** `pcbench export` → `<device>-<date>.pcbench` (sanitized JSON + SHA-256 +
      optional Ed25519 signature with a per-device key). Tamper check on import.
- [ ] T2.4 **Agent mode.** `pcbench agent` runs the scan on a schedule (reuse `scheduler.py`: Task
      Scheduler / launchd / cron), keeps history, exports to a chosen folder (USB, shared folder).
- [ ] T2.5 **Fleet view in the CLI.** `pcbench fleet <folder>` reads many `.pcbench` files and prints/saves a
      single HTML table: one row per PC, worst light first, what changed since the previous file.
- [ ] T2.6 Tests with a fixture fleet (10 fake reports, one tampered) + docs "audit an office in 20 minutes".
- [ ] T2.7 🛑 Andrés tries it on 2+ PCs; PR; release `v0.6.0`.

## Phase 3 — The panel · `feat/phase-3-panel` (new folder `server/`)

Goal: reports arrive by themselves; the owner or technician opens one web page.

- [x] T3.1 🛑 Confirm D1 (stack) and D2 (no commands). Approved 2026-11-27.
- [ ] T3.2 **Threat model** `docs/threat-model.md`: what we protect (reports, enrollment), against whom
      (someone on the office Wi-Fi, a stolen PC, a compromised panel), and the controls below. *Written before code.*
- [ ] T3.3 **Server skeleton.** FastAPI + SQLite, `POST /api/v1/reports` validating schema v1, health
      endpoint, Dockerfile (non-root), tests with `httpx`.
- [ ] T3.4 **Enrollment.** Admin creates a one-time enrollment code (expires in 24 h); the agent exchanges it
      for its own device key; reports are signed with that key; revoking a device is one click. Rate limiting.
- [ ] T3.5 **Agent upload.** `pcbench agent --server URL` uploads after each scan; HTTPS required (refuse plain
      HTTP except `localhost`); offline queue with retry; nothing but the sanitized report is sent.
- [ ] T3.6 **Panel UI.** Login (one admin account, Argon2 password hash), fleet page (one row per PC, worst
      first), PC page reusing the inspection sheet, history chart per score.
- [ ] T3.7 **Change alerts.** Detect transitions (green→red, new exposed port, antivirus off, disk failing,
      PC silent for N days) and send them to a webhook (works with n8n, Slack, email gateways).
- [ ] T3.8 **Security review** of Phase 3 against the threat model + `pip-audit` + dependency pinning; fix
      findings before the PR.
- [ ] T3.9 🛑 Andrés runs the panel on one PC and enrolls two PCs; PR; release `v0.7.0`.

## Phase 4 — IT-grade · `feat/phase-4-it`

- [ ] T4.1 **Policies.** A business picks a baseline (Home / Small office / Strict, inspired by CIS
      Benchmarks) and can override rules ("BitLocker required here"). Findings are judged against the policy.
- [ ] T4.2 **Several businesses in one panel** (technician mode): organizations, each with its own PCs,
      policy and report. Strict data separation tested.
- [ ] T4.3 **Monthly report per business**, generated automatically from the panel (Phase 1 client report,
      fleet edition).
- [ ] T4.4 **Roles.** Owner (read), technician (read + manage devices), admin. Audit log of panel actions.
- [ ] T4.5 Backup/restore of the panel database documented and tested.
- [ ] T4.6 🛑 PR; release `v0.8.0`.

## Phase 5 — Ready for real businesses · `chore/phase-5-distribution`

- [ ] T5.1 🛑 Confirm D4; signed Windows builds (SignPath), notarized macOS build if feasible.
- [ ] T5.2 Installers: Windows MSI that installs the agent as a scheduled task; macOS pkg; Linux `.deb`/script.
- [ ] T5.3 Signed self-update for agent and panel (verify signature before replacing anything).
- [ ] T5.4 Docs site in ES/EN: "for a home PC", "for an office", "for technicians"; privacy page listing
      exactly what is sent.
- [ ] T5.5 🛑 Release `v1.0.0`.

## Later (ideas, not scheduled)

Remediation with explicit approval and a log (only if D2 is ever revisited) · Wi-Fi security of the office
network · Printer and router checks · Hosted panel option on Supabase · Mobile-friendly panel (PWA).
