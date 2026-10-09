# Bootstrap verification - 2026-10-09

Validated in the new project with its own newly created Python 3.14 virtual environment; the source project's environment is not needed for normal operation.

## Passed

- Python unittest discovery: 217 tests run in 48.906 seconds, OK, two optional legacy HA-reference skips. These skips are intentional unless MEDIA_WALL_TEST_HA_ROOT is explicitly configured.
- JavaScript: all 12 test_*.js suites passed.
- Dependency consistency: pip check found no broken requirements.
- Native deployment scripts: Bash syntax checks passed; no VM scripts were executed.
- Source preservation: every imported source hash and the original project's Git status matched the pre-copy snapshot. Eleven local guide links resolved.
- Isolated CLI preview: fresh local runtime and loopback ephemeral port, protected Admin redirect, first-run setup/account, authenticated settings, Web-only display, no native panels, simulated preview and PNG artwork passed. HA/MQTT workers were not started. Preview process was confirmed stopped afterward.
- Initial candidate-file scan: no excluded private/runtime/compiled files or JWT/private-key/GitHub credential pattern hits. This is an explicit selected-source snapshot, not an import of production state.

The smoke helper initially reported a Windows file-lock error while removing its temporary timing log after process termination. The functional assertions had passed; the remaining ignored runtime files do not belong to the release. This was cleanup evidence, not a service assertion failure.

The full initial Git whitespace check reports inherited trailing whitespace in vendor SVGs and a few copied source/test files. Those source bytes are preserved deliberately. Bootstrap-authored documents and examples pass the scoped whitespace check; vendor formatting is not changed as part of project creation.

## Not yet verified

No Debian VM provisioning/installation/runtime acceptance, HA companion installation, new onboarding UI, browser visual acceptance, native Windows build or physical ESP32 acceptance was performed. They remain explicit roadmap work. Inherited suite success does not establish those features.

Source commit/provenance and per-file hashes are in reuse-manifest.json. The initial repository audit and source-preservation check are recorded during bootstrap; private raw outputs stay under ignored .local.
