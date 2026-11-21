# Media Wall documentation

## Set up and operate

- [Docker preview and live mode](docker-preview.md) covers startup, persistent data, and a manual stopped-data backup.
- [Onboarding](onboarding.md) explains accounts, Home Assistant connections, homes, rooms, and display setup. The [menu map](navigation-priorities.md) lists the bookmarkable pages.
- [Native Debian installation](vm-installation.md) covers systemd deployment and account recovery. The current test guest is a VM. Fresh Proxmox LXC acceptance is tracked separately.
- [Upgrades and recovery](upgrades.md) covers the Windows updater, the maintenance worker, full backups, backup transfer, and matching-data rollback.
- [Windows viewer](../desktop/README.md) and the [Home Assistant companion](../integrations/home_assistant/README.md) cover optional clients. The companion has its own release lifecycle.

## Develop and verify

With a project-local Python 3.14 environment and Node.js installed, run from the repository root:

~~~powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-service.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
Get-ChildItem tests -Filter 'test_*.js' | ForEach-Object {
    node $_.FullName
    if ($LASTEXITCODE) { throw "Failed: $($_.Name)" }
}
~~~

Use synthetic data and ignored local output for development. The standard tests need no household services. Optional legacy Home Assistant-reference tests require an explicit MEDIA_WALL_TEST_HA_ROOT.

- [Architecture](architecture.md) describes the engine, clients, and shared renderer.
- [Manual testing](manual-testing.md) and the [verification log](verification.md) distinguish automated checks, browser tests, and hardware acceptance.
- [Reuse and provenance](reuse.md) records inherited components and attribution.

## Follow the project

- [Roadmap](../TODO.md) lists open work and acceptance targets.
- [Implementation history](implementation-history.md) keeps completed checklist items and dated notes.
- [November 2026 release candidate](release-candidate-20261120.md) records the earlier candidate and its verification.
