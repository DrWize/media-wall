# Media Wall release candidate — 20 November 2026

Candidate ID: `1.3.0-rc.20261120.1`. Application version remains `1.3.0`; the candidate ID identifies this source snapshot. No GitHub release/tag, image publication or runtime activation is included.

## Changes

- Estimated fresh snowfall in cm for complete hourly local days, including DST. Estimates use a rough 10:1 snow/water ratio; incomplete coverage is unavailable. Mixed days retain total liquid precipitation in mm.
- UV today/tomorrow, conditional precipitation icons, distinct dry/missing messages, English/Swedish viewer text and corrected compact weather layouts.
- Docker upgrade/rollback with immutable image IDs and matching-data backups. Native staged upgrade and recovery helpers; real LXC installation/reboot acceptance remains pending.
- Preserve the published home/room-grouped interface, device metadata and plain-HTTP Add room/Add home fixes. Review found these were absent from the working tree; nine setup, test and documentation files were reconciled from local publication checkout commit `b7d38d0`. No remote lookup was used to establish the baseline.

## Verification before packaging

- Combined source: 295 Python tests run in a network-disabled disposable Docker container, two intentional external-HA-reference skips, no failures.
- All 19 JavaScript suites passed, including plain-HTTP identifier fallback tests.
- Sixteen synthetic Chromium weather scenarios passed across both languages, UV visibility states and four display sizes. Initial browser discovery failed because the expected Playwright browser revision was absent; rerun with the installed Chromium 1228 executable passed.
- Base and live Compose configurations validate.
- Previous real Docker lifecycle recovery evidence is dated November 19 in [verification](verification.md). Newly generated image smoke results and archive/image hashes are recorded separately in the ignored `.local/release-review-20261120` delivery report.

## Packaging and acceptance

The source builder rejects private/generated paths and credential patterns, normalizes text line endings and creates a per-file SHA-256 manifest plus an archive checksum. Build the candidate Docker image from the extracted archive to keep the source and image aligned. This source-only image omits the optional compiled Windows installer.

Release artifacts and test evidence remain under ignored `.local`; existing installations and their data are not upgrade targets for this task. The reviewed archive is a working-tree snapshot, not a new commit on this checkout's old bootstrap branch.

Before production activation, select the named target and follow [upgrades](upgrades.md), including stopped-data backup and recovery retention. Physical weather rendering, live provider acceptance, setup visual acceptance and real LXC installation/reboot/recovery remain distinct from automated evidence. Publication and deployment require their own requested scope.
