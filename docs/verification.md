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

At bootstrap, onboarding UI and browser acceptance had not been performed. Current wizard evidence is recorded below. Debian VM provisioning/runtime, HA companion installation, a native Windows build and physical ESP32 acceptance remain separate roadmap work.

Source commit/provenance and per-file hashes are in reuse-manifest.json. The initial repository audit and source-preservation check are recorded during bootstrap; private raw outputs stay under ignored .local.


## Account and wizard verification - 2026-10-09

- Full Python regression: 234 tests run, OK, two optional HA-reference skips.
- After final MQTT identity/anonymous-broker and native timezone changes, 47 focused tests passed, including all 19 onboarding tests and existing MQTT/native-weather regressions.
- All 12 JavaScript suites passed, including expanded account confirmation/resume and independent clock/forecast timezone checks.
- Chrome with a loopback simulated HA: existing-account sign-in, code-free fresh account screen, player discovery/availability, suggested rooms, confirmed TV association, Save and exit, refresh/resume, live and labelled sample previews, two independently assigned displays, generated display launch and the correct Apple TV playback in the viewer.
- Optional Honolulu weather saved with Pacific/Honolulu forecast and Europe/Stockholm display clock. Extras appeared only after media success.
- Screenshot artifact: .local/wizard-browser-test/wizard-display.jpg. Synthetic fixture details are not household state.
- Fresh user test: loopback 127.0.0.1:8081, .local/onboarding-wizard/data, no imported provider credentials or placeholder players/displays. Original test data was retained separately. Background media reads wait for a configured display; plant reads wait for the Plants module.
- No production deployment, HA configuration change or physical panel operation was performed.

The HA companion is not packaged; HA/Windows target instructions currently offer the web viewer. City search/Open-Meteo and per-display plant subsets remain future work.

## Ordered roadmap recheck - 2026-10-11

- Section 0 provenance audit: all 320 imported paths exist; 295 retain their initial raw hashes and 25 have evolved in the existing project working tree. Historical source/initial hashes were preserved. No production checkout was read or changed for this recheck.
- Git-visible source candidates (including new project files): no excluded private/runtime/compiled paths or private-key/GitHub-token/JWT pattern matches. This bounded scan is not a guarantee against every possible secret format. Ignored report: .local/roadmap-20261011/baseline-audit.json.
- Project-local Python regression: 243 tests in 45.002 seconds, OK, two intentional optional HA-reference skips. No mounted HA share or production service was required.
- All 13 current JavaScript suites passed; pip check found no broken requirements. All native deployment shell scripts passed Bash syntax checks through Git for Windows; no installation/systemd operations were executed.
- Section 1 Chrome acceptance used a newly created synthetic fixture on loopback ports 8082/8083. Verified all four permanent tabs, first-run navigation prerequisites, home-default persistence, player discovery including an unavailable player, Save and exit/refresh resume, selected-player artwork preview and initial display creation.
- After completion, revisited Base setup, Connections and Homes & rooms; applied clock-format and player-name changes. Edited the existing display, saved an unfinished draft, stopped/restarted the fixture process with the same data, and verified the existing session and draft survived. Save display updated the existing display rather than creating another. Local readback confirmed unchanged display ID, access token and player assignments.
- Browser screenshot: .local/roadmap-20261011/four-tabs-accepted.png. Browser proof and synthetic readback do not establish Debian systemd or physical-device acceptance.

## Source release and local Docker acceptance - 2026-10-11

- Added a project-local source bundle builder and five tests for private-path/credential rejection, Linux text normalization, binary preservation, hashes, file modes, output guards and deterministic archives. Generated artifacts remain ignored under .local/releases.
- Extracted acceptance bundle: all per-file hashes and the archive checksum matched. Full Python regression from extracted source: 248 tests in 44.135 seconds, OK, two intentional optional HA-reference skips. All 13 JS suites and native Bash syntax checks passed from the extracted source.
- Fresh CLI preview from the extracted bundle verified empty providers/players/displays, four tabs, authentication, CSRF/cross-site protections, settings backup, persistent session/setup/settings/MQTT identity across process restart and logout revocation after restart. Ignored evidence: .local/roadmap-20261011/release-preview-smoke.json.
- User authorized the local Docker installation as the isolated Linux target. Built the shared engine with Python 3.14.8 on Debian 13 amd64 using a digest-pinned official base and hash-locked Python dependencies. The dedicated media-wall-platform-preview Compose project binds 127.0.0.1:8084 and mounts only this project's ignored .local/docker-preview/data; no Docker socket, production data or credentials are mounted.
- The first read-only container regression exposed an inherited preview test writing timing logs under the source tree. Changed only that test to own a temporary timing directory and close it. Full Linux regression then passed: 248 tests in 29.885 seconds, two intentional skips, network disabled and source read-only. Windows focused preview/release checks: 11 passed. Dependency consistency and Debian Bash syntax checks passed.
- Separate disposable Docker fixture verified fresh setup, four tabs, empty provider/player/display configuration, account/CSRF/cross-site protections, settings export, session/progress/settings/MQTT identity across container recreation, stopped-runtime backup/restore and persistent logout revocation. Ignored evidence: .local/roadmap-20261011/docker-preview-smoke.json and docker-python-regression.log. The user-facing preview remains fresh with no account configured.
- This is container/CLI/browser evidence, not acceptance of a new VM, systemd installation, native release activation/rollback, VM boot, a real HA companion or physical displays. Production Media Wall and Home Assistant were not accessed or changed.

## Native helper recovery regression - 2026-10-11

- User chose continued local isolated testing; no VM target was supplied.
- Four backup-validation unit tests passed: native interpreter links, exact path boundaries, traversal/external links/devices/link children, duplicate paths and incomplete archives.
- `scripts/verify-native-recovery.py` passed in a disposable, network-disabled Linux container with read-only source and tmpfs native directories. Actual Bash/tar/checksum/permissions/file ownership/symlink operations ran; `systemctl` was simulated. Checked preview activation, invalid-mode rejection before mutation, private backup/checksum permissions, running and stopped backup/restore, restored settings/sessions and removal of later config, failed-backup state recovery, checksum/path failure before service stop, release switching and preview-preserving rollback.
- Corrected restore's unconditional service start/timer activation, broad archive prefix validation and stale private config retention. Fresh environment example no longer imports placeholder credentials. Native dependency installation, real systemd, VM boot and hardware remain unverified.

## Companion and channel-logo implementation - 2026-10-11

- Engine companion protocol 1 provides display-bearer-only info/state/PNG artwork, stable installation identity, assigned-source filtering and existing link revocation. Three engine HTTP tests passed; Admin/display cookies cannot replace the bearer grant, arbitrary operations and cross-display/unassigned sources are rejected, and frame security remains unchanged.
- Extracted canonical `service/renderer.js` for standalone Web and companion card use. New independent-root regression covers separate Auto/Next state, artwork failure/retry, hidden prior-source artwork, late-result disposal and timer/listener cleanup. All existing Web/Weather/Plants renderer suites passed after extraction.
- Built local companion runtime ZIP under one custom_components/media_wall directory. Canonical renderer/menu/CSS/template/gear are copied by `scripts/build-companion.py`; generated outputs remain ignored. Added English config/reconfigure/reauth flows, protocol validation, redacted diagnostics, fixed HA WebSocket operations, unload, media card and graphical paired-display selector. Admin/provider credentials and display grants are absent from browser card configuration.
- Clean Home Assistant 2026.10.1 container (official image digest sha256:130241f28d01fa80dfa3b44f7d89781c188d8642ecab9024f079f19f9f82baa0) and synthetic engine used a dedicated internal Docker network and fresh ignored config/data. Real HA API acceptance passed UI config-flow schema/submission/duplicate detection, authenticated WebSocket state/PNG artwork, source/operation/URL rejection, restart persistence, engine outage/reconnect, link revocation, reconfiguration and entry unload. Final built package repeated pairing/state/artwork/unload checks. Only this project's disposable test services were operated.
- Channel/app logo UI adds a ready TV4 / TV4 Play slot plus observed exact identities/custom name. Server validates JPG format/size/pixels, strips metadata, stores private normalized images, and supports replacement/removal. Eight Python checks cover persistence, malformed/non-JPG/oversized images, exact brand/channel matching, title/unknown-app isolation, failed native decode Ã¢â€ â€™ logo Ã¢â€ â€™ native recovery, conservative TV4 service-title TMDB behavior, Admin/CSRF boundaries, image preview and unrelated-settings preservation. Candidate cache keys include app/channel identity so a player using the same title/proxy URL cannot retain previous-app artwork. An explicit TV4 channel shares the default TV4 logo slot. Native backup includes the asset directory; settings-only export does not.
- Final Windows regression: 265 Python tests in 48.672 seconds, OK, two intentional optional HA-reference skips. All 15 JavaScript suites and dependency consistency passed. A logo UI interaction test covers TV4 defaults, upload encoding, validation/error recovery and detached tabs; it is simulated DOM evidence, not a browser/file-picker acceptance test.
- After the app-change cache guard, 46 focused Windows checks and full read-only, network-disabled Linux regression passed: 266 Python tests in 32.859 seconds, two intentional skips. The final explicit-TV4-channel alias also passed all eight logo checks; final image repeated logo/companion checks. Disposable clean-HA services/network were removed after acceptance, while ignored private fixture data was retained. Local user-facing preview is updated in preview-only mode on port 8084; no production services were operated.
- Browser-control inventory contained no connected browsers (Chrome was unavailable). No new screenshot, actual browser rendering, HA card/editor or reauth UI acceptance was obtained. The old household TV4 SVG frontend cause remains unconfirmed; no production HA/artwork was read. Physical/TV4-provider acceptance and native VM/systemd/reboot remain open.


## Four-step screen setup - 2026-10-12

- Implemented Name Ã¢â€ â€™ Room Ã¢â€ â€™ Media Ã¢â€ â€™ Preview and create. Required name/room, inline room creation, multiple Video/Music selections, explicit source union, saved setup step, cancellation and existing-screen editing use the existing Admin/CSRF boundary. Video/Music are presentation metadata; playback kinds, TV/speaker associations and provider matching remain in the shared engine.
- Read-only picker uses one HA state scan, including active players outside the selected room, with state/title/app/artist search and native HA thumbnails. Scan failures invalidate checked output and preserve selections. Raw artwork URLs/provider credentials stay server-side; external artwork origins and redirects receive no HA credentials. No playback/control service calls are made.
- Final full regression: 273 Python tests, OK (two intentional HA-reference skips); all 16 JavaScript suites passed, including the new screen setup suite. JavaScript syntax checks passed. Legacy paired-source editing retains both inherited players, display token, modules, weather timezone and association. Completed draft metadata does not block excluding one of several display players, while removing the final player is rejected atomically.
- Chrome acceptance against isolated synthetic HA (UI 8085 / HA 8086): name/room/media/create; active Kitchen player visible while choosing Living room; manual Video/Music addition, disabled Added states, native artwork and unavailable player; live preview mounted the shared viewer renderer; ready screen; second draft, inline room creation, cancel without a new display; editing, existing choices and media-step reload persistence. Private synthetic runtime and screenshot evidence are under ignored .local/screen-setup-browser. Failure/empty/duplicate-name and music/video-only behavior has automated coverage; physical/mobile device acceptance is not claimed.
- Local Docker preview rebuilt and recreated at loopback port 8084 after a stopped byte-for-byte private data backup under ignored .local/docker-preview-backups. Container healthy; nine relevant deployed source/UI files matched workspace SHA-256 hashes. Account/setup data was preserved. No production engine or HA configuration was changed.
- Manifest JSON/new/reused path references, changed Markdown links and scoped whitespace checks passed. Existing tracked changes were preserved; no commit, staging or publication was performed.


## Media picker activity groups - 2026-10-12

- Sources across all rooms are grouped Active with stream (playing/paused/buffering), Active (idle/on/standby/other available states), then Inactive (off/unavailable/unknown), with per-group counts. Search retains this ordering, refresh reclassifies current states, and stale titles/artwork alone never indicate a stream. The previous room-based sections and Show other players gate were removed. Loading/failed scans do not render unchecked devices as fresh activity results.
- All 16 JavaScript suites and screen-setup syntax checks passed. Classification checks include paused/buffering streams, idle/off devices with old titles/artwork, unknown/unavailable states, cross-room/search membership, empty results, unique membership and changed states after refresh. This frontend grouping change does not alter the Python HA scan or playback engine.
- Chrome on an isolated synthetic HA fixture verified all three groups in order (two streaming, one idle with an old title, one unavailable), search narrowing to the Active group and refresh retaining the order. Evidence is under ignored .local/screen-grouping-browser. No production or physical acceptance is claimed.
- Local Docker preview on loopback port 8084 rebuilt/recreated successfully and reported healthy. Deployed picker SHA-256 matched the workspace; manifest references and scoped whitespace checks passed. The synthetic fixture was stopped after verification.


## Guided player confirmation - 2026-10-12

- Replaced Video/Music UI with one explicit Players on this screen list and the approved play-your-usual-show/music guidance. Check what is playing uses the existing read-only HA probe and shows a confirmation card for each reported stream across rooms. Confirmation adds only the chosen player. Add another player supports sequential TV/music setup; manual selection works before a scan, for idle/unavailable players and after a failed check. Search and Check again retain selections; late responses cannot reopen a dismissed picker.
- Internal media_selections remains compatible; additions derive categories from existing player kinds, the UI/source_ids union is deduplicated, and removal clears both legacy categories. Existing display settings, identity, access, modules, exclusions and TV/speaker associations remain in the existing backend. No new API or provider logic.
- All 17 JavaScript suites and both changed JavaScript syntax checks passed. The added interaction suite covers explicit confirmation, multiple/cross-room streams, sequential TV/music, no automatic scan/add, manual/offline selection, excluded/duplicate actions, empty and failed checks, late responses and resumed drafts. Existing model checks cover removing a legacy player present in both categories.
- 57 focused Python tests passed in 11.496 seconds: tests.test_onboarding, tests.test_playback_probe, tests.test_displays, tests.test_preview and tests.test_source_pairs. These include Admin/CSRF, read-only scans/artwork boundaries, existing screen identity/extras and preview behavior. Expected HTTP-error ResourceWarnings occurred; no test failures.
- Chrome against isolated synthetic HA (UI 127.0.0.2:8095, HA 127.0.0.1:8096) verified two independent confirmation cards across rooms, adding only the TV, disabled Added state, manual unscanned/checked lists, idle and unavailable status, adding an unavailable speaker, Back/room change, reload persistence, shared live preview showing the selected fixture movie, screen creation with two players and editing with both retained. Inspected screenshot: ignored .local/guided-player-browser/guided-setup.png.
- Rebuilt only media-wall-platform-preview and recreated its preview container on loopback port 8084. Before recreation, stopped and copied all 94 private runtime files under ignored .local/docker-preview-backups; every backup file matched by SHA-256. All 94 files remained byte-identical after restart and authenticated browser inspection. Container reported healthy; deployed screen-setup.js and setup.js SHA-256 matched workspace files. Unauthenticated script requests correctly redirect to login; authenticated Chrome rendered the new UI.
- User-facing local Admin resumed the existing draft. Its read-only playback check showed a playing TV movie with app, title and artwork; search narrowed to that TV and the confirmation was left open for user review. No player was added/removed, no display was applied, and no playback or production configuration was controlled. Private live screenshot remains ignored at .local/guided-player-browser/local-admin-confirmation.png. Physical acceptance remains with the user.
- Manifest/new/reused references, changed Markdown links and scoped tracked/untracked whitespace checks passed. No staging, commit or publication.


## Advanced settings weather dropdown - 2026-10-13

- Replaced the Advanced settings free-text weather entity with a dropdown populated from the saved HA connection via GET /api/settings/weather-entities. Lists friendly names and IDs, labels unavailable entities, preserves saved/unlisted values and offers None. Automatic discovery on opening the editor plus explicit refresh; empty/failure messages do not erase selections. Discovery requires Admin access; display-only access cannot read the HA entity list or credentials.
- Browser acceptance exposed a pre-existing screen-save bug: posting public display metadata (including id) was rejected by the update API. Screen saves now send only editable fields; existing server merge retains other metadata and the access token.
- 40 focused Python tests passed (test_admin, test_displays, test_display_preferences with tests on PYTHONPATH). Node syntax and test_weather_picker_ui.js passed, covering saved/unlisted values, unavailable labels, refresh preservation, empty/error states, None and editable-only save payload. Initial module invocation lacked the inherited tests path; rerun with that path passed.
- Isolated Chrome fixture at loopback 8087 verified saved/missing option, available/unavailable dropdown entries, selection, successful Save screen and reload persistence. Synthetic data only; screenshot in ignored .local/weather-picker/dropdown.jpg. No household HA or physical acceptance claimed. Local Docker 8084 rebuilt with the changes; preview-only runtime retained.


## Authorized local Docker live playback - 2026-10-13

- User explicitly named their local Docker as the live test target. Inspected existing private settings: LivingroomTest1 is Web/browser only; no ESP32 targets and no MQTT credentials. Took a stopped-runtime copy under ignored .local/docker-preview-backups before activation. No production engine or HA configuration/control changes.
- compose.live.yaml overrides only the command, removing --preview-only. Same private data directory, loopback 8084, read-only image and security/resource limits. Start helper supports -Live; base Compose remains preview-only.
- Local container healthy; wall API returned stale=false, nonzero updated_at and Spa Weekend (2026) playing on its assigned player with TMDB artwork. Chrome decoded the actual poster at 960 x 1440, displayed it and reported movie.total ready. Screenshot: ignored .local/docker-preview/live-media.jpg.
- Advanced settings on the same Docker loaded Forecast Home (weather.forecast_home_2) into the dropdown and retained the existing selection. No weather assignment or display changes saved during this acceptance. Weather idle rendering and physical hardware remain separate acceptance.


## Weather layout update - 2026-10-13

- Shared web renderer groups location/date, clock and current conditions in a three-column header. Date is 14px below the location; humidity appears only in the second of five detail cards. Wide details occupy one left column; hourly and daily forecasts use the right side. Replaced accumulated CSS overrides with one base layout and container-width breakpoints. API, localization/timezone logic and physical-panel renderer unchanged.
- Node syntax and weather UI, weather wall and shared-renderer suites passed. Rendering checks cover date placement, current-summary grouping, five detail cards, humidity isolation, location edits and retained readings on outage. All 19 Python idle-weather checks passed.
- Synthetic browser checks at 1280x800, 701x900, 700x800, 320x700 and 1280x480 verified the breakpoint, aligned five-box column, compact three-plus-two cards, long location wrapping, smaller date, missing readings and no horizontal overflow. Short/narrow views scroll vertically. Screenshots under ignored .local/weather-layout. Browser shortcut zoom inspection retained a wide CSS viewport; reduced CSS viewport checks verified the layout change expected when zoom crosses the 700px threshold. Native browser zoom across that threshold was not independently confirmed.
- Authorized local Docker rebuilt using both Compose files, keeping live updates enabled on loopback 8084. Actual Solna weather verified in the wide layout and at 640px (three-plus-two cards, no horizontal overflow), with deployed CSS/JS byte checks and healthy container. No production settings/control or hardware acceptance. Docker screenshots: .local/weather-layout/docker-wide.jpg and docker-narrow.jpg. Temporary viewport override reset.


## Admin GitHub footer - 2026-10-13

- Added a small Media Wall on GitHub footer to setup and Advanced settings, using the user-supplied https://github.com/DrWize/media-wall URL. Opens a new tab with noopener/noreferrer; scoped styles include hover/focus treatment. No Git remote or publication changes.
- Checked single footer/link and exact attributes in both source pages. Local Docker rebuilt with the live override; Chrome verified both deployed link hrefs and the Advanced settings footer at the bottom. Screenshot: ignored .local/docker-preview/github-footer.jpg. Scoped diff whitespace check passed. Static markup/styles only; no additional regression tests introduced.


## Admin footer build metadata - 2026-10-13

- Both admin footers now render DrWize - YEAR - Version VERSION "BUILD DATE", above the existing GitHub link. Year follows Europe/Stockholm; version uses service/version.py. Docker generates build-info.json inside the image at build time; the timestamp is displayed as its Stockholm calendar date and stays fixed across restarts. Source-only runs without metadata display unavailable. Generated metadata excluded from Git and Docker input.
- Focused test passed for both rendered templates, no unreplaced placeholders, midnight UTC-to-Stockholm conversion and missing build metadata. Local Docker rebuilt with live override and Chrome confirmed both pages show DrWize - 2026 - Version 0.1.0 "2026-10-13". Screenshot: ignored .local/docker-preview/github-build-footer.jpg. Container healthy and scoped whitespace check passed.


## Cleaner shared admin footer - 2026-10-13

- Implemented agreed three-area footer on setup and Advanced settings: emphasized Media Wall over DrWize/year, Version over Built date, and GitHub with a decorative inline icon/external-link arrow. Removed quotation marks; retained dynamic year/version/build metadata and URL. Shared project-footer.css replaces old page-specific footer styles, aligns with page content and stacks at 600px; navigation/save controls unaffected.
- User requested file-only verification and will perform visual acceptance. No GUI tools or screenshots used. Focused test_project_footer_uses_version_and_build_metadata passed: both rendered pages, metadata/placeholders, absence of quotation marks, shared CSS route/content type, icon/link safety and missing build metadata. Scoped whitespace checks passed.
- Local Docker rebuilt using base plus live Compose override on loopback 8084. Checked healthy runtime, live command and deployed shared CSS bytes; retained private data and existing live settings. Visual layout/keyboard acceptance remains with the user.


## Per-screen extras lifecycle and packaged desktop installer - 2026-10-13

- Shared screen-extras.js/CSS provides Plants and Weather Not added/Enabled/Disabled states and Add, Enable/Disable, Remove. Saved Displays actions update immediately with feature-scoped patches; Advanced settings and the final step of existing-screen editing use their normal Save action. Plants is the full HA overview. Weather retains its entity/place/forecast timezone when disabled, clears entity/place when removed, and requires an entity when added. Missing/saved entities and HA failure/empty discovery are handled without silent configuration loss.
- Optional per-screen plants_enabled/weather_enabled booleans validated and preserved through onboarding/edit/readback/reopen. Existing configured extras default enabled. One display_feature_enabled helper gates Web presentation, display-only APIs, worker demand, native menu/layout predicates and idle selection. Disabled features retain their assignment but are excluded from navigation/rotation; other screens and media continue. No production configuration or physical acceptance.
- Full final local Python discovery: 283 tests passed, two intentional HA-reference skips (.local/extras-python-final.log). All 19 JS suites passed. Added lifecycle/API/worker/role tests and DOM-fixture action tests; updated existing editor/weather-picker and onboarding tests. Final demand guards also recheck active screens between weather forecast sections and plant photo rows (an already running request can complete). Final focused checks cover editor removal/re-add enabling, disabled configuration edits retaining disabled state, feature-scoped patches, two-screen isolation, persistence, cached-data access denial, legacy defaults, idle selection/media return and empty/failed discovery. Syntax/dependency-order checks and scoped whitespace checks passed. No GUI tools or screenshots; visual acceptance belongs to the user.
- Built with installed .NET 10.0.303 via scripts/Build-Desktop.ps1 (process-local execution-policy override for that build invocation). Existing non-GUI desktop self-test passed. Generated ignored service/downloads/MediaWallDisplay-Setup.exe, 82,113,994 bytes; SHA-256 6bf7ff5213bfdac0d128bf254a15d76d5c6d3f51c5a12ac4c942aa04fd10ac76. No installation, protocol registration or native viewer/window acceptance performed.
- Docker's exact installer exception follows broad executable exclusions; Git ignore and source-bundle binary exclusion remain in force. Authenticated /api/auth/status reports desktop_installer_available; anonymous/display-only status does not expose it. Admin hides an absent download and offers Open in browser. Anonymous and display-only download access rejected in regression checks.
- Local live Docker 8084 rebuilt. Verified packaged executable's authenticated streamed download using a separate temporary in-container test service/account, without altering /data sessions/settings. Download size/hash matched the packaged and host artifacts; unauthenticated download rejected. Container healthy, live command retained, generated installer included and shared resources deployed. Current local target inspected as two Web displays; private runtime settings and concurrent user changes retained. Optional flags/new controls are API/fixture verified; user visual and Windows installation acceptance remain separate.


## GitHub source replacement - 2026-11-17

- Source: current Media Wall Platform working tree, version 1.2.0, replacing GitHub main at 25ac770e724d26a31fcc1d1dfd6dfbc2dcea9479. Existing Git history retained. 386 source files passed the source-bundle path/credential-pattern audit; private runtime, sessions, credentials, caches and installers excluded.
- Deleted 13 obsolete GitHub-only paths, including the retired docker deployment. Rewrote README for fresh Docker preview/live setup, persistence/backups, optional clients and companion limitations. Updated related publication guidance and reuse manifest.
- Built isolated media-wall-platform:publication-check from the replacement checkout. No private data mount or production network was used in acceptance.
- Python: `docker run --rm --network none --read-only --tmpfs /tmp --entrypoint python media-wall-platform:publication-check -m unittest discover -s tests`: 283 tests, OK, two intentional external HA-reference skips.
- JavaScript: all 19 test_*.js suites passed from the replacement checkout. Live Compose configuration validated; relative Markdown links in README/docs/integration/desktop guides resolved.
- Fresh CLI smoke inside the network-isolated image: service boot, empty initial state, account creation, authenticated setup, all four tab labels and footer version 1.2.0 / build date 2026-11-17 passed. This is API/template evidence, not graphical or hardware acceptance.
- No running local container, remote guest, Home Assistant or production checkout was changed. No release/image publication or repository visibility change is included.

## Native SSH administrator reset - 2026-11-17

- Added the root-only `media-wall-reset-admin` native command and installation through release activation. It stops the service only when it was running, invokes the existing application reset as the `media-wall` service user with the canonical config/data paths, and restores the prior running/stopped state.
- Disposable network-disabled native-helper regression passed both initial service states and checked the exact application arguments and service-user identity. Existing activation, backup, restore and rollback cases continued to pass.
- All 25 `tests.test_admin` checks passed in the isolated 1.3.0 image, including administrator reset/session invalidation and retained configuration behavior. Shell parsing is exercised by the native-helper regression. No password or private configuration entered test output.
- Named LXC 192.168.1.97: installed the committed helper at `/usr/local/sbin/media-wall-reset-admin`; shell parsing, byte-for-byte installation, root-only refusal and unchanged active 1.3.0 API health passed. The reset action itself was deliberately not invoked during deployment.

## Legacy onboarding and screen-step repair - 2026-11-17

- Live read-only diagnosis on the named LXC found one existing display, no onboarding record in the pre-upgrade backup, and a post-reset incomplete onboarding record with no rooms and an empty Plex playback type. Secrets were not printed or copied.
- Account creation now derives onboarding after adding the new administrator. Saved configured installs with an existing display and no active display draft recover as completed. Empty/unknown inherited player types normalize to generic media.
- The screen wizard now renders each locally validated step immediately. An empty room list reaches Step 2 and exposes `Create room`, rather than leaving Step 1 visible with Step 2 validation.
- Full isolated regression: 285 Python tests passed with two intentional external-reference skips; all 19 JavaScript suites and Compose validation passed. Focused tests cover reset/recreate on a legacy configured install, incomplete-model recovery, invalid player normalization, save persistence, and empty-room step rendering.
- Named LXC rollout: staged source commit `58a6f999e614c9b5c42830af922d7adb06106e0b` as `/opt/media-wall/releases/1.3.0-58a6f99`. Checksum-verified backup `/root/media-wall-backups/pre-onboarding-fix-58a6f99.tar.gz` completed before activation. The exact private settings copy passed recovery/persistence with one display and three normalized players.
- Post-activation: internal and external status report 1.3.0 with onboarding no longer required; account, connections, displays and media settings match the backup exactly; existing display-scoped pairing/state access passed without exposing its token. The service is active/running with zero restarts and data remains owned by `media-wall` at mode 0600. Browser refresh and physical/visual acceptance remain separate.
