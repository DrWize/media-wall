# Reuse provenance

Created 2026-10-09 as a current-working-tree snapshot of esp32-nowplaying beyond commit 25ac770e724d26a31fcc1d1dfd6dfbc2dcea9479. Cloning only the commit would omit later native deployment/menu/Plants/settings work.

reuse-manifest.json records source SHA-256 and initial project SHA-256 per imported file. Existing import paths and native deployment names are retained so the baseline remains usable. This project's guides and TODO do not import production operation history.

Hashes describe raw snapshot working-tree bytes. Git's inherited text attributes normalize line endings to LF in the repository; exported checkout bytes can differ from the raw source snapshot for that reason.

Excluded: old Git history/remotes, .local/.venv, private device/service config, secrets, runtime/auth data, compiled downloads/builds and production captures. The root-SSH enabling helper is excluded. Optional desktop/firmware source and asset attribution/license notices are retained.

Future reuse is an explicit reviewed change, not a runtime link to the old project. No project distribution license is invented; decide licensing before publication and preserve third-party notices.

The manifest's project_changes section records independent project additions and reuse after bootstrap. Original source/initial hashes are retained rather than rewritten to match later features. VM source bundles include a separate release-manifest.json containing the exact packaged file hashes after Linux text normalization.

Bootstrap adjustments: disable automatic live HA-share reference tests and the legacy prototype's mounted-share default, add a Web-only VM example, replace desktop README with project-specific status and add guides/git exclusions.
