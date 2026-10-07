# ESP32 Now Playing — project TODO

Status (2026-10-08): Docker `media-wall:0.1.0` is running as `media-wall-display-service-1`. Menus are aligned across saved Web/Windows displays, Admin preview and ESP32, with shared left navigation and service timings. The app icon and current documentation are included. All 202 Python tests and 11 JavaScript suites pass; responsive Web, reduced motion, saved-display preview, four panel rotations and repeated native expiry/readback checks pass. Settings are unchanged. Source is published to private `DrWize/media-wall`; GitHub privacy and matching main commits are verified. Physical touch/power-cycle, iPad hardware, second-panel and timed playback acceptance remain separate and open. Credentials remain local-only.

### Live YouTube issue — 2026-10-07

- [~] User-requested TMDB/Prime matching fix is implemented and deployed: confirmed Swedish/English Prime episode descriptions provide the series identity; existing series-title precedence, TMDB/Plex/HA order and the 30-second retry interval remain. Every failed image now yields the information card instead of dropping playback. All 183 Python tests, nine JavaScript suites and Compose validation pass; saved settings and deployed source are verified. Recorded Prime metadata resolves through the real TMDB API to The Boys (76479), with a decoded 2000 × 3000 poster. **Next checkpoint:** the user needs to start The Boys in Prime and leave it playing so `.local/runtime/verify-tmdb-prime-20261007.py` can verify fresh TMDB selection, authenticated Web artwork and an actual panel capture. Current HA snapshots contain no eligible source; this live/capture acceptance remains open. Rollback: `media-wall:before-tmdb-prime-20261007`.

- [x] Living-room YouTube interruption resolved: Apple TV playback lacked artwork (HA proxy 404), so the service dropped the source. Deployed a clearly labelled title/channel card for absent artwork, preserved playing/paused eligibility and provider failure retries, and excluded YouTube from movie/TV provider matching. All 174 Python tests pass; Compose validates. Authenticated live preview and decoded Web artwork show the current YouTube video, ESP32 is ready and its actual 480 × 800 capture shows the same card. Saved settings are unchanged; deployed source matches and RestartCount=0. Evidence: `.local/runtime/youtube-verification-20261007.json`, `youtube-web-artwork-20261007.png`, `youtube-after-20261007.png`, test/deploy logs. Rollback image: `media-wall:before-youtube-20261007`. API/artwork/capture verification; browser interaction and direct physical observation were not performed.

### Next steps from review — 2026-10-07



Keep the release focused on reliability and existing controls before adding screensaver/Sara2 features. Each completed increment belongs in the evidence archive below; automation and captures must remain distinct from physical acceptance.

User priority override (2026-10-07): inspect ESP32 poster drawing speed and implement automatic idle fallback. When no eligible media poster remains, alternate Watercan and the full-screen Solna Weather page every 30 seconds (user confirmed); return to media when playback resumes. Keep the existing five-minute pause eligibility and last-complete-media retention during HA outages. Reuse Sara2's verified weather entity, show current conditions and forecast, preserve per-display behavior, and record timings/captures separately from optical/touch acceptance. This work precedes direct source selection below.

1. [ ] Close the ESP32 direct source-selection gap. Show only eligible sources assigned to that display; support the configured source count without clipped controls, retain independent selection/Auto state, ten-second menu expiry and Media/Watercan navigation. Verify portrait/landscape bounds and expired/unavailable-source handling before deployment and panel readback. This is the next implementation increment.
2. [ ] Complete the signed-in browser matrix already listed in milestone 8: simulation/live, sizes, provider attribution, decoded PNG exports and independent Web instances. Investigate the original post-restart Admin timeout with foreground/background browser and network evidence; bounded reporting retries are deployed, but the historical cause is not proven. Record reproducible evidence and fix concrete failures; leave iPad/native mouse/touch acceptance explicitly open.
3. [ ] Run a bounded reliability pass: expired pause through interaction/outage/restart, playing-artwork retention, MQTT reconnect and sustained repeated media changes with RAM/PSRAM samples. Record scenario count/duration, recovery time, final settings hash and cleanup. Reuse the accepted sub-nine-second panel baseline; do not shorten cover delays without physical redraw acceptance.
4. [ ] Finish the user/device acceptance checklist: portrait then landscape/inverted touch, physical power-cycle, Windows widget, iPad and second panel when available. Keep Android Wi-Fi verification deferred as requested. Obtain the brightness/dim/sleep preference before implementing power behavior.

## Current priority and remaining work

- [ ] Weather: make the clock larger and center it at the top on Web, Windows, Admin preview and ESP32. Keep the location/date readable, preserve Swedish/English and 12/24-hour settings, and check portrait/landscape layouts without clipping the forecasts.

- [ ] Android Wi-Fi verification of `http://nowplaying-7.home.arpa`: user requested leaving this pending. DHCP reservation, AdGuard rewrite, Windows/Docker DNS, Media Wall URL migration, artwork transfer and panel reboot recovery are verified; see the completed local-DNS record below.

- [ ] User acceptance of the shared Web menu: refresh/reopen the Web viewer and check Media/Watercan switching, all buttons hiding after ten seconds, touch scrolling and native click-versus-drag feel. Rendered fixture and deployed-browser checks pass. The shared ESP32 menu is also deployed at the user's request; simulated MQTT interaction and real captures pass menu visibility checks, while finger-touch acceptance remains open.

- [ ] Hands-on acceptance of whole-window Web display/drag changes: refresh Web viewers; close the old Windows widget, install the updated package from Admin and reopen. Check left-button content drag versus short-click controls, Next/Auto, touch scrolling, edge resize and controls hiding without hover. Native/gesture automation passes; direct mouse feel remains unverified.

- [ ] Complete physical-touch and optical acceptance for correlated totals. Fresh Hijack/Mad Men/The Burbs/Seven Dials Web and panel totals are recorded; the user accepted the latest sub-nine-second panel results as within limits. Automated lifecycle/acknowledgement coverage and simulated MQTT navigation do not establish finger touch or the optical display instant.

- [ ] Finish Windows widget hands-on acceptance: run the unsigned installer, verify browser → protocol → window launch, direct mouse dragging/edge resize, F11/Escape and Web fullscreen, maximize/restore, mixed-DPI monitor changes and uninstall/reinstall. Automated native tests do not close these checks. The updated Admin screen-card regression suite passes.

### Phase 4: web-driven display setup — implemented, final user acceptance open

- [ ] User acceptance on a real iPad and final physical touch/menu check. Automated commands and panel readback do not establish touch alignment or subjective visual acceptance.

### Multiple screens and shared media sources — 2026-10-01

- [ ] Physical second-panel acceptance once another panel's URL/node and room source are supplied.

### Codex model preference

- [ ] Default to **GPT-5.6 Sol + Medium** for routine coding and small edits.
- Use **GPT-5.6 Sol + High** for debugging, architecture changes, concurrency or memory issues, build failures, and changes spanning several files.
- Use **GPT-5.6 Sol + Extra High** only for genuinely difficult problems; it generally uses more reasoning budget.
- Use **GPT-5.6 Luna** when speed and lower token or usage cost matter most for straightforward edits.
- Before starting work that calls for a different model or reasoning level, ask me to switch to the appropriate one.

### Browser scaling and settings roadmap - 2026-09-30

- [~] Verify both modes, resize behavior, source controls, PNG exports and physical capture. Login, secret redaction, imported values, Home Assistant/MQTT tests, unchanged Save/apply, Live default, Simulation and browser-local Next passed functional browser checks. The user retains visual acceptance, including resize, exports and physical capture.

Settings first release:

- [~] Sources: named pairs, labels, assignments and artwork preferences are implemented; finish enabled flags and list ordering with save/reload acceptance.
- [~] Finish provider acceptance: conservative TMDB matching, TMDB/Plex/HA fallback, Plex music album/track ordering and public/local artwork provenance are implemented. Successful live TMDB selection was verified on 2026-10-05; detailed checkpoints are in the completed record.
  - [ ] Verify provider label, TMDB attribution, public TMDB/CDN links and authenticated local original links in the signed-in browser; check resize and PNG export in the milestone checklist below.
  - [ ] Observe a live provider-failure transition to Plex/HA and recovery, recording provider changes and MQTT traffic without exposing credentials. Automated fallback coverage is already recorded.
  - [ ] Obtain physical poster and touch-menu acceptance.
- [~] Displays: addresses, MQTT nodes and portrait/landscape settings are implemented; finish physical/iPad acceptance and inverted-orientation support in section 2.
- [ ] Appearance and timing: browser defaults, overlay duration and source rotation; add artwork-history/screensaver preferences with that feature.

### Docker parity and web preview milestone details — current focus

Implemented controls, overlay, authenticated live/simulated preview, resolution presets/export, provider selection and background fetching are recorded at the end. The remaining work below is the acceptance gate; `[~]` means implementation or automated checks exist, with the stated verification still open. Original roadmap item numbers are retained.

3. [~] Accept confirmed-pause and outage behavior on live media.
   - Pause a configured source and observe it before and at the fixed 300-second limit in both the authenticated preview and physical panel. After expiry it must remain excluded through metadata changes, Next/Auto interaction, temporary outages and service restart until confirmed `playing` resumes. These transitions have automated coverage; record real timings and visual results.
   - Check playing → pause → seek/resume progress, stopped/unavailable/no-active-source states and unchanged-poster resume. Verify expiry selects another eligible source or idle, without playback commands.
   - During a controlled HA outage, verify retained last-complete artwork, frozen progress and stale indication; on recovery verify fresh metadata, correct eligibility and redraw without reopening the menu.
7. [ ] Implement playback-artwork screensaver after live-source and preview acceptance. Retain only artwork actually displayed, choose randomly every 30 seconds without immediate repeats, resume live artwork immediately, cap history at 200 items, and provide enable/clear controls. Keep this separate from the existing SD cache limits.
8. [~] Complete Docker and web preview acceptance with explicit evidence.
   - [ ] Confirm Docker parity gaps: implement/verify an ESP32 direct source-selection page, retaining independent display assignments, Next/Auto, ten-second overlay expiry and display-only behavior. Background HA/provider/image fetching is implemented; measure touch/menu responsiveness during slow panel HTTP/SD operations, which can still block the display thread.
   - [ ] In the signed-in preview, check Live default plus simulated music/movie/TV/idle, Browser view and Panel preview, resize, fit/actual size, 480 × 800, 800 × 480 and custom 937 × 641. Artwork must preserve aspect ratio and long/Swedish/missing metadata must remain readable. Verify provider links/attribution and paused/stale status.
   - [ ] Exercise preview Next/Auto/direct selection and two saved Web display instances. Preview selection must remain request-local; instances must retain independent selection/Auto and closing Admin must leave viewers running. Check the ten-second menu and 15-second source rotation without polling reopening the menu.
   - [ ] Click PNG export and decode the download: Panel preview uses the selected output size; Browser view uses measured CSS-pixel dimensions. Artwork export excludes metadata/controls. Capture panel is a separate read-only physical snapshot; record dimensions and what the user sees.
   - [ ] Investigate the black-capture/visible-poster discrepancy after reboot. Compare authenticated capture, page/image/cover MQTT readback and direct physical observation; record firmware revision and whether it reproduces with the current timing firmware. Do not equate a black PNG with a blank physical display.
   - [ ] Verify direct physical touches for overlay, Next, Auto, Settings and orientation in portrait first, then landscape. Observe readable media-specific metadata, black-cut transitions and no touch misalignment; simulated MQTT events do not close this check.
   - [ ] Run controlled power-cycle and repeated HA/MQTT/Wi-Fi outage recovery. Record test count/duration, worker/container health, independent panel retry and settings persistence; restore artwork/layout without manual service restart.
   - [ ] Capture actual movie/episode-start totals in the browser and panel, pairing the operation ID, preparation/selection/render stages, cache counts and final outcome with user visual observation. Firmware flush acknowledgement is not the optical display instant; use the boundaries in `docs/timing.md`.
   - [ ] Complete real iPad/Home Screen/fullscreen/reconnection and Windows widget hands-on checks, then second-panel acceptance when another panel URL/node is available. Existing automation and two-resolution rendering remain supporting evidence.

Next execution order: follow the dated next steps at the top: ESP32 direct selection, signed-in browser matrix/readiness diagnosis, remaining live/recovery checks and physical acceptance. Bounded timing-report retries and the normal pause/expiry/resume observation are already archived; extend live checks to the remaining disruption/seek cases. iPad/second-panel checks require the corresponding devices. Screensaver implementation follows acceptance.

Acceptance evidence should record date, image/firmware versions, scenario and dimensions, expected/observed result, elapsed timing where relevant, API/browser/capture artifacts and a separate physical observation. Recheck saved settings before and after; keep credentials out of artifacts. Use the existing roadmap sections 4 and 5 as the release checklist, not a separate release phase.

First priority is the media wall in **480 × 800 portrait**. Landscape is confirmed as **800 × 480**, but follows portrait acceptance. Keep pages and entity mappings separate so new ideas can be added without redesigning the project.

- [ ] User visual acceptance of the portrait PC prototype.
- [ ] User visual and touch confirmation of the portrait physical panel, including Settings, Portrait and Landscape button alignment.
- [ ] User visual acceptance that the black-cut hides ESP32 redraw tearing.
- [ ] Validate HA/MQTT outage recovery and missing/paused/stopped artwork states on the physical panel.

See README.md for launch instructions, evidence and current limitations. The broader checklist below is retained as the staged roadmap; the portrait prototype does not imply complete media-wall or hardware acceptance.

## Goal and order

Build a touch display for an ESP32-S3 7-inch LCD, starting with the existing Home Assistant media wall. Support user-selectable portrait and landscape layouts. Once the media wall works correctly, add selected features from the other dashboards.

1. Decide how the interface will be rendered and connected to Home Assistant.
2. Make the media wall work reliably in both orientations.
3. Add useful features from Sara2 and Watercan, selected by the user.

Reference dashboards:

- Media wall: http://homeassistant.local:8123/media-wall/0
- Sara2: http://homeassistant.local:8123/dashboard-sara2/0
- Watercan: http://homeassistant.local:8123/dashboard-watercan/0

## 1. Discovery and presentation decision

Discovery review (2026-10-06): presentation and transport decisions are established for development. The user confirms the panel is connected to the computer for development and flashing; a final dedicated power supply and mounting arrangement have not been specified. Historical board/serial evidence confirms Waveshare ESP32-S3-Touch-LCD-7, ESP32-S3 revision 0.2, 800 × 480 RGB, GT911, 16 MB flash and 8 MB PSRAM; this review did not repeat hardware bring-up.

Presentation decision: use the Docker-served Web app as the first place to refine shared menu behavior. Web/iPad render responsive HTML and the Windows widget hosts that same display-only page in WebView2. The ESP32 continues to use native openHASP/LVGL widgets, fitted SD artwork and MQTT layout/control commands; it does not render a browser or Lovelace page. The shared ESP32 menu was deployed at the user's request on 2026-10-06; Web and physical interaction acceptance remain open.

Transport and scope: Docker reads Home Assistant through authenticated REST, obtains media metadata/artwork server-side and controls openHASP over MQTT. Next/Auto/module navigation are display-only. Media and read-only Watercan are implemented; Sara2 remains inventoried pending feature selection. The legacy Windows bridge is a simulator/benchmark tool and must not run alongside Docker against the same panel.

Live review: `media-wall-display-service-1` is running `media-wall:0.1.0`; saved source pairs remain Living room (Sonos Arc music + Apple TV video) and HTPC (video only). The configured panel supports 480 × 800 portrait / 800 × 480 landscape. Home Assistant and MQTT saved-connection tests pass, panel status is ready and live media is not stale. Saved modules are currently `[media, watercan]` from the user-requested panel review; they were not changed here. Evidence: `.local/runtime/discovery-review-20261006.json`.

- [ ] Before permanent installation, record the dedicated power connection/adapter rating and final mounting, cable routing and access for flashing/recovery. The computer-connected development setup is sufficient for current software work; final installation is not accepted yet.

Discovery exit: board identity, native-versus-Web presentation, helper/transport and display-only scope are established. Repeated outage/reconnect behavior remains acceptance work in sections 4/5; physical layout/touch remains section 2/3. Web menu acceptance remains open above. Completed discovery records and the earlier options comparison are at the end.

## 2. Layout and orientation

- [~] Deploy layouts for both rotations; verify physical touch alignment and reflow during user acceptance.
- [~] Support inverted portrait and inverted landscape orientations so users can choose which way the USB port faces. Admin and native Settings now offer all four orientations; inverted profiles retain portrait/landscape dimensions and use the opposite rotation. Saved settings, panel readback and non-overlapping controls have automated coverage. Docker deployment, rendered Admin choices, all four saved rotations/readbacks and correctly sized live panel captures pass (2026-10-06); the native Settings capture shows all four buttons. Original portrait and Keep current preference restored. Evidence: `.local/runtime/orientation-verification-20261006.json` and `orientation-*-20261006.png`; direct physical touch mapping and user layout acceptance remain open. Automatic rotation remains deferred unless requested and supported by hardware.

Orientation behavior: portrait/inverted portrait use 480 × 800; landscape/inverted landscape use 800 × 480. Selecting an orientation saves it and restarts the panel through the existing recovery path. Inverted choices turn the corresponding layout by 180 degrees without changing logical button coordinates. Web/iPad viewers continue to reflow with their viewport.

Layout exit: user layout acceptance and physical touch alignment in all four orientations remain open.

## 3. Hardware and connection foundation

Timing blocker identified (2026-10-06): Docker resolves `nowplaying_7.local` in 3.94–4.00 seconds per HTTP request. The same GUI/SD-status requests through the panel IP complete in 11–13 ms. Repeated resolution explains most of the ~22-second poster preparation and ~8-second index updates. Fixed and deployed with a five-minute shared address cache and invalidation after connection failures; uploads are never automatically replayed. Warm status requests now take 11–15 ms, and a verified 521,697-byte upload plus commit took 2.3539 seconds. Panel/service settings are unchanged. Evidence: `.local/runtime/sd-dns-latency-20261006.json`.

Remaining-stage checkpoint (2026-10-06): decoded-image cache reuse is implemented and flashed app-only with a verified rollback backup. On the same Mad Men poster, confirmation image checking fell from 763.885 ms to 29.803 ms and the MQTT confirmation round trip from 998.299 ms to 261.530 ms; forced refresh remains ~154 ms. Cold PNG decoding still takes ~793 ms. The 950 ms black-swap delay and verified index persistence remain; idle index writes measured 0.16–0.20 s. Fresh The Burbs and Seven Dials transitions completed in 8.4481 and 8.9535 s on the panel; confirmation wait was ~0.628 s. The user accepted these timings as within limits. Keep this performance baseline and obtain physical redraw/touch acceptance before shortening the cover/settle delay. Existing Admin viewer post-restart readiness timed out during verification; investigate its readiness submission separately. Evidence: `docs/timing.md` and `.local/runtime/render-cache-after-20261006/`.

Implementation checkpoint (2026-10-06): flat native backgrounds/buttons/labels are deployed, with artwork preserved. Live Media, Settings and loaded Watercan measurements are complete: poster decode 1.603 s / refresh 155 ms; five distinct plant thumbnails across ten rows decode 271 ms / refresh 125 ms; Settings refresh 105 ms. MQTT control readback medians are 49–59 ms. Loaded free heap is about 72 KiB and free PSRAM 5.67 MiB; the sampled free PSRAM during poster decode is about 4.21 MiB. These are three samples per workload, not a soak test or optical/touch latency. See `docs/timing.md` and `.local/runtime/foundation-profile-20261006.json`.

- [ ] User acceptance of LCD/backlight, the deployed flat native palette and physical GT911 touch accuracy. Dark solid controls, white/grey labels and green/amber plant status are implemented; gradients and translucent label backgrounds are removed. A live poster capture remains pixel-for-pixel unchanged. Captures were visually inspected; full-panel colour and direct touch acceptance remain open.
- [ ] Physical touch mapping and perceived responsiveness acceptance in portrait/landscape and both inverted positions. All four saved rotations/readbacks and live artwork captures passed in section 2; MQTT/control and driver-refresh measurements do not establish finger-to-display latency.

## 4. Media wall — first complete release

Current focus (2026-10-07): Admin regression checks, native long/Swedish/missing-text fixes and persistent HA outage indication are deployed. Two controlled idle HA-connection recovery cycles and the normal real five-minute pause/expiry/resume observation are recorded below; the release remains open. Follow the next steps at the top for software work. Remaining live checks are seek, expired-state interaction/outage/restart and playing-artwork outage retention, followed by portrait/landscape touch, sustained multi-source operation and Wi-Fi/MQTT/power-cycle recovery. Brightness, screen timeout and touch-to-wake await the user's choice; keep the existing behavior meanwhile.

- [~] Show available media title, artist/album or programme information, artwork and playback state. Title, artwork and Plex episode/source metadata are deployed. Paused status and pause/resume redraw have automated coverage; live physical state/readability acceptance remains open.
- [~] Handle changing artwork URLs, authenticated/relative image URLs, scaling, caching and missing images. Provider fallback and SD count/capacity limits are implemented and tested; sustained memory and repeated-change acceptance remains below.
- [~] Handle idle, paused, stopped, unavailable and no-active-player states deliberately. Playing/paused selection, five-minute confirmed-pause expiry, idle/resume redraw and outage snapshot retention have automated coverage. Normal real pause/expiry/resume has API/capture evidence; complete seek, expired-state disruption and physical acceptance.
- [x] Implement bounded wrapping/ellipsis for native metadata, NFC-normalized Swedish text and omission of missing fields; remove source/time-row overlap. Actual portrait fixture captures and MQTT readback pass; landscape visual/touch acceptance remains below.
- [~] Recover after Wi-Fi loss, Home Assistant unavailability and source changes without retaining misleading stale content. Failed HA polls retain the last complete snapshot and expose stale status; recovery forces metadata redraw and reapplies pause expiry. Panel failures retry independently. Two controlled service-to-HA connection losses while idle passed on 2026-10-06: stale indication at 21.09/21.11 seconds, automatic recovery 3.11/3.16 seconds after connectivity returned, no controller restart or settings change. Native warning survives menu expiry. Playing-artwork retention and physical HA/MQTT/Wi-Fi outage acceptance remain open.
- [ ] Decide and add agreed brightness, screen timeout and touch-to-wake behavior. The user was asked whether to keep always-on, dim or sleep; the choice is pending. Current behavior is retained.

Media wall acceptance:

- [ ] Live content matches Home Assistant for the agreed sources and scenarios.
- [ ] Artwork changes reliably and any enabled controls operate the intended source.
- [ ] Portrait and landscape remain readable, unclipped and correctly touch-mapped.
- [ ] Orientation persists after a power cycle.
- [ ] Reconnect and repeated media changes work without crashes or steadily growing memory use; record the test duration and results.
- [ ] User approves the physical display in both orientations before expanding dashboard support.

## 5. Docker display service — deployed, parity and acceptance in progress

A local Docker service currently drives the portrait panel. It has not passed all physical acceptance checks; continue validating and adding parity before calling it complete.

- [~] Complete remaining Docker behavior: background media/artwork worker is implemented and deployed (2026-10-05); HA/Plex/TMDB reads and image downloads use a separate HTTP session, and a bounded queue hands complete snapshots to the panel loop. Tests verify touch events during a blocked fetch, failure/recovery and discarded shutdown results. Panel-event checks run every 200 ms, with panel polling still at the configured interval; panel HTTP/SD requests can still block the display thread. Timestamp-aware progress resynchronization is implemented/deployed (2026-10-05); live physical acceptance and a direct source-selection page remain open. Confirmed-pause grace and stale recovery have automated coverage; timed live and physical acceptance remain in roadmap stage 8.
- [~] Make Docker tolerate the ESP32 reboot window: panel API/layout/SD failures are caught per display and retried after 30 seconds, while the worker continues. Two consecutive authenticated reboot requests on 2026-10-05 returned the panel to ready. The first capture shows the live TMDB poster; the second and subsequent captures are black even though MQTT readback confirms page=1, correct SD image path, image hidden=false and black cover hidden=true. The user explicitly confirmed the poster is visible on the physical panel after the second reboot. This establishes displayed-artwork recovery for these two reboots, while revealing a separate capture inconsistency. Container ID, RestartCount=0 and settings stayed unchanged; live data was not stale. Evidence: `.local/runtime/phase5-repeated-reboot-20261005.json` and `phase5-reboot-1/2-20261005.png`. Recorded round durations include capture time. Physical power-cycle and repeated network-outage acceptance remain open.
- [ ] Diagnose panel screenshot returning a black 480 × 800 image while the physical poster remains visible after a reboot. Do not interpret a black capture as a blank physical display without user confirmation.
- [~] Complete independent dashboard modules: Media and opt-in Watercan are implemented with shared service access and separate photo/cache handling. Sara2 remains pending feature selection; verify shared reconnect behavior as modules expand.
- [~] Verify the portrait panel after Docker deployment: live Sonos music/TV artwork and controlled 10-second timeout replay are confirmed; direct touch, outage recovery and full parity remain open.
- [~] Verify two configured displays at different resolutions: controlled service-rendering test shares one fetch across distinct nodes/SD stores and verifies 480 × 800 and 800 × 480 PNGs/layouts. Existing tests cover independent source rotation and failed-panel isolation. A real second panel is still needed for physical acceptance.
2026-10-05 deployment evidence: `.local/runtime/docker-phase5-verification-20261005.json` and `docker-phase5-panel-20261005.png` captured initial idle readiness. After the user started HTPC playback, successful live TMDB artwork and two reboot recoveries were captured in `phase5-live-tmdb-20261005.json` and `phase5-repeated-reboot-20261005.json`. Container uses version 0.1.0 with RestartCount=0; saved settings compare unchanged. Controlled multi-panel rendering and 96 tests do not close physical second-panel, touch, power-cycle, timed-pause or outage acceptance.

## 6. Additional dashboards — after Docker service acceptance

Checkpoint (2026-10-06): Watercan implementation and deployment are recorded at the end. A temporary portrait panel review and actual browser readiness measurements have since been recorded; these do not close the full responsive browser/iPad or physical-touch matrix. Keep production enablement gated on Docker acceptance and preserve the prior `[media]` selections for restoration after review.

- [ ] Review Sara2 with the user and select the useful information and actions to reproduce.
- [ ] Finish rendered browser validation at phone, portrait/landscape iPad and desktop sizes, including long names/statuses, scrolling and Admin save/disable behavior; recheck available browser surfaces when running this matrix.
- [ ] Record outstanding Docker physical acceptance, then enable Watercan on the production display through Admin.
- [ ] Verify Watercan physically in both orientations: fonts/readability, native text colour, touch, 11+ plant pagination, Media return, SD failure, sustained memory use and reboot/network recovery. Automated layout bounds and MQTT/SD mocks do not establish physical acceptance.
- [~] Live ESP32 portrait test (2026-10-06, user requested): Watercan temporarily enabled on the existing panel; all ten native rows/photos captured at 480 × 800. MQTT readback confirms species/number text and green OK/amber Low moisture. Initial SD population was slow, and early captures were black/Connecting; the subsequent capture shows the complete view. The test view remains displayed for user review; prior modules `[media]` are saved for restoration. Physical touch/visual feedback, landscape and 11+ plant pagination remain open. Evidence: `.local/runtime/watercan-esp32-portrait-20261006.png`, `watercan-esp32-readback-20261006.json`, `watercan-esp32-test-20261006.json` and `watercan-panel-settings-before-20261006.json`.
- [ ] Verify the Watercan display on a real iPad, including Home Screen/fullscreen, scrolling and reconnection.
- [ ] Add Sara2 navigation after its first selected screen exists; Media/Watercan navigation is implemented.
- [ ] Add further selected features incrementally, checking readability, stale-data behavior and memory use.

## 7. Delivery and maintenance

- [ ] Decide on OTA updates and retain a recovery path over USB.

## Remaining roadmap after TODO review (2026-10-07)

Work proceeds in phase order. These larger or externally dependent tickets remain open:

1. Phase 1: confirm final power supply and mounting details with the physical installation. Phase 2: all four rotations are implemented with saved-setting/readback/capture evidence; obtain physical touch/layout acceptance, portrait first, including USB-port direction.
2. Phase 3: record RAM/PSRAM, image-decode latency and response time during sustained real playback. Keep the 65K-colour UI palette simplification with the physical appearance review.
3. Phase 4 (release acceptance): verify timestamp-aware progress, confirmed-pause grace, deliberate missing-state behavior and stale recovery on live media and the panel, then run a sustained multi-source/power-cycle acceptance pass. Brightness, timeout and touch-to-wake need an agreed behavior before implementation.
4. Phase 5 (current Docker/preview focus): follow the milestone checklist above; complete physical power-cycle/network-outage recovery and test two actual panels at different resolutions. Background artwork work, a versioned multi-panel image and clean-install tests are completed; retain screenshot inconsistency and physical acceptance as open items.
5. Phase 6: automatic Watercan discovery, native ESP32 rows and Web/Admin APIs/UI are implemented and deployed; Watercan remains enabled for the user-requested review. Complete rendered browser/iPad and physical validation; production acceptance follows Docker physical acceptance. Review Sara2 and later Watercan history/details separately. Phase 7: choose the OTA policy while retaining USB recovery.

## Completed tasks and deployment record

### 6. Watercan discovery and first read-only module — 2026-10-06

- [x] User selected Watercan first, then agreed image → number → HA species name → coloured status, without percentages/dots; show all HA warnings and discover the plant list from HA automatically. This supersedes the earlier fixed-ten/current-moisture proposal.
- [x] Independent ten-second discovery, atomic latest snapshots, bounded separate photo work, stable persisted numbering, additions/removals, placeholders, thirty-second stale notices and HA-authoritative warning normalization.
- [x] Opt-in per-display modules, Admin checkbox/discovered preview, administrator/display-cookie APIs with thumbnail membership checks and no HA secrets/source URLs in public data.
- [x] Native page-3 ESP32 rows in portrait/landscape, independent pagination after ten plants, changed-property updates, warning cycling and Media return preserving media selection/Auto.
- [x] HTML/CSS Web/iPad rows, responsive columns/scrolling, native browser text, shared status semantics, disabled-module fallback and revoked-access handling.
- [x] sd-v1-compatible isolated plant filenames/index, verified lazy SD commits, visible-thumbnail protection and bounded eviction excluding media/user files. No firmware or HA configuration change.
- [x] 127 Python tests and auth/preview/wall/Watercan UI checks pass; Compose validates. Watercan tests also pass in an isolated network-disabled image. Existing settings UI failure remains at `tests/test_settings_ui.js:61`.
- [x] Live authenticated discovery verified ten plants and ten actual 48 × 48 photos sharing five thumbnail versions. Production deploy reports ready panel, fresh media/plant data, RestartCount=0, unchanged settings and Watercan disabled. Admin assets/checkbox and API 401/disabled-display 403 are verified. Browser surfaces are unavailable; physical/iPad/rendered visual acceptance remains open above.
- Evidence: `.local/runtime/watercan-live-discovery-20261006.json`, `watercan-deployment-20261006.json` and the verification script. Local backups are under `.local/backups/watercan-20261006`; rollback image is `media-wall:before-watercan-20261006`. Secrets remain local-only.

### Windows WebView2 widget and installer — 2026-10-05

- Built `desktop/MediaWallDisplay` with .NET 10/WPF and pinned WebView2 SDK. The compressed self-contained x64 executable also provides per-user installation, Start menu shortcut, `mediawall://` registration and uninstall. No auto-start is enabled. The Windows installer is unsigned and its interactive installation has not been automated.
- Reuse Admin's 60-second single-use display handoff. Native navigation is restricted to the chosen display/server, browser popups/downloads are blocked, no Admin cookie is imported and no playback/MQTT actions are added. Cookies are held by WebView2's persistent profile; preferences contain no access tokens or launch codes. Added launch expiry/replay/revocation/auth/CSRF and streamed installer-download tests.
- `scripts/Build-Desktop.ps1` publishes and checks the application, then writes `service/downloads/MediaWallDisplay-Setup.exe`. Docker serves the installer by authenticated streaming download (82,113,371 bytes); production download SHA256 matches the local package. Saved settings are byte-for-byte unchanged. A retained rollback image is `media-wall:before-desktop-20261005`.
- Evidence: `.local/runtime/desktop-smoke-20261005.json`, `desktop-smoke-20261005.png` (WebView content), `desktop-smoke-20261005.window.png` (WPF visual including toolbar), and `desktop-deployment-20261005.json`. Actual native WebView2 rendering, display-only access, programmatic resize/fullscreen restore/pin/preferences, cookie reuse after application restart and two simultaneous processes pass. These establish automated native behavior, not manual mouse, keyboard, installer/protocol or monitor acceptance.

### 4. Timestamp-aware playback progress — 2026-10-05

- [x] Resolve Home Assistant position from `media_position_updated_at` only while playing; preserve paused position, clamp to duration and resynchronize from each successful poll after seek/resume/recovery. Missing, malformed, nonfinite or timezone-free values cannot invent elapsed progress. Hide the panel progress line when position/duration are unavailable. Prefer valid HA progress over Plex enrichment; use Plex position when HA omits it. Last-known progress remains frozen during failed polls.
- Validation: all 102 Python tests pass, including playing/pause/seek/clamping, timestamp offsets/future/missing values, missing progress and Plex fallback. Auth, preview and Web display UI checks pass; the existing Admin settings UI failure remains at `tests/test_settings_ui.js:61`. Compose validation passes. Deployment/live evidence is in `.local/runtime/phase4-progress-verification-20261005.json`; timed physical pause/seek/outage and visual acceptance remain open.
- Docker rebuilt/deployed with unchanged saved-settings SHA256 and RestartCount=0. Panel status is ready. Three live HTPC samples over 20 seconds remain playing, stale=false and TMDB-backed, with progress advancing from approximately 425 to 446 seconds. This verifies API progress during playback, not physical pause/seek/outage acceptance. Previous image retained locally as `media-wall:phase4-before-progress-20261005`.

### SD-only artwork storage and bounded cache — 2026-10-01

- [x] Store artwork on the SD card only; stop saving image files to ESP32 internal flash. Enable SD mounting, separate SD uploads and SD image paths.
- [x] Create `/poster/movies`, `/poster/tv`, `/poster/music`, `/poster/screensaver`; use readable title/year/provider-ID or artist/album/year/hash names and a shared metadata/screensaver index.
- [x] Retain at most 200 artwork items and use at most 80% of SD capacity. Evict least recently displayed unreferenced artwork, protect current images, reuse unchanged files, verify temporary uploads before atomic rename, and clean interrupted uploads on startup.
- [x] On missing/full/unwritable SD, retain the current decoded image where possible and show status without writing fallback artwork to internal flash.
- [x] Verify SD upload/readback, physical playback, reboot, reuse, interrupted writes and both eviction limits. Back up and remove legacy flash artwork only after successful SD playback; leave screensaver playback for its separate TODO.

SD acceptance: firmware builds and app-only COM4 flash hash verification passed. Card mounted at 63,831,015,424 bytes without formatting; original non-poster data remains. Dedicated `/sd` endpoints and LVGL `S:` image handling deployed. Physical 480×800 screenshot confirmed SD artwork, and PNG readback matched indexed SHA256. Live digest/path rejection, temporary cleanup and index recovery after reboot passed; SD API exercises left flash file listings unchanged. All 54 automated tests pass, including count/byte limits and controlled missing/full/unwritable responses. Ten legacy flash images were backed up, hash-checked and removed after SD playback confirmation; flash now contains only configuration, layout and command files. Evidence: `.local/runtime/sd-verification.json`, `.local/runtime/sd-build-manifest.json`, `.local/runtime/sd-artwork-panel.png`; rollback/legacy backups: `.local/backups/sd-migration-20261001`. Final deployed browser login/live preview and Capture panel also passed. Automatic physical rotation was paused for a stable final screenshot and restored afterward. Final SD readback verified three retained PNGs, and subsequent artwork changes left the internal-flash image count at zero. Physical card removal/full-card stress is not claimed. Screensaver playback remains in its separate TODO.

### Physical menu timeout - 2026-10-01

- [x] Move the 10-second menu deadline to an independent timer so Home Assistant, artwork downloads, SD writes and polling cannot defer the hide command. Batch visibility/page changes into one MQTT command, keep metadata refreshes from reopening expired menus, and return the settings page to artwork on expiry.
- [x] Keep SD error labels readable without making menu buttons permanent; start new layout buttons hidden and retry unacknowledged MQTT hides.
- [x] Deploy the fix and pass all 70 Python tests, including deadline boundaries, new-touch reset, blocked media work, settings-page return, SD error handling and MQTT delivery failure.
- [x] Physical MQTT readback with controlled touch-event replay: playback menu hidden after 10.049 seconds, settings menu returned to artwork after 9.954 seconds. Hide command intervals were 10.085 / 9.987 seconds. Rotation was temporarily paused for timing, then confirmed restored to Auto: on. All three buttons read back hidden and page 1 active; the final 480x800 panel screenshot shows artwork without the menu. Evidence: `.local/runtime/menu-timeout-verification.json`, `.local/runtime/menu-after.png`.

### API-driven administration - 2026-10-01

- [x] Provide a headless API client for settings, music/video source create/edit/remove, display patches, connection tests/replacements, player discovery, preview, panel capture and Plex authorization polling. Reuse the same authenticated JSON endpoints as Admin; handle cookies/CSRF and logout automatically without printing saved credentials.
- [x] Document commands, JSON inputs and the existing HTTP contract in `docs/admin-api.md`; prefer API calls for configuration and tests instead of Admin clicks.
- [x] Validate with 65 Python tests and the existing UI regression checks; rerun all five API-client tests after fixing Unicode output for Windows pipelines. Live headless settings read, unchanged Save/apply, 80-player discovery (15 available), and Home Assistant/MQTT tests pass. The client is installed in the running container and rebuilt Docker image. Evidence: `.local/runtime/admin-api-settings-after.json`, `admin-api-apply-result.json`, and `admin-api-players.json`. No browser interaction was used.

### Admin source pairs and connection status - 2026-10-01

- [x] Add named music/video pairs with one optional player per slot, Home Assistant dropdowns, source add/edit/remove and staged saves. Active video wins within each pair; rotation between active named sources remains unchanged.
- [x] Back up and migrate persisted schema 1 settings to schema 2. Pair Sonos Arc with Apple TV as Living room; retain HTPC video-only and all player artwork preferences. Migration is idempotent and preserves existing credentials, panel URL and MQTT node.
- [x] Keep green/red/neutral connection test results visible until inputs change or another test runs. Keep credentials configured/missing separate; reject stale test results after input changes.
- [x] Replace First display with Display settings, migrate the existing friendly name to Living room display, explain the physical ESP32 URL versus Docker Admin port 8080, and retain MQTT node nowplaying_7.
- [x] Run 60 Python tests, JavaScript syntax checks and UI logic regression checks for migration, API/CSRF, pair validation and editing, priority/fallback, rotation and connection status.
- [x] Build and deploy Docker with a predeployment settings backup at `.local/backups/settings-before-source-pairs-20261001.json`. Verify live schema 2 migration and unchanged panel URL/node; Home Assistant and MQTT connection checks pass.
- [x] Check source/display layout, green success, red redacted failure, input reset, draft retention, music-only creation, save/reload and removal in a browser using an isolated instance of the same Admin page; no panel commands were sent.
- [x] Verify the deployed authenticated API and browser Save/apply with unchanged settings. Live browser confirmed green Home Assistant/MQTT tests, Living room selections, HTPC video-only and 80 discovered players. Evidence: `.local/runtime/admin-source-pairs.png` and `.local/runtime/admin-connection-green.png`.

### Browser scaling and settings roadmap - 2026-09-30

- [x] Add Browser view as the default, remembering the selected mode locally. Fit original artwork to the measured browser content area without cropping, stretching or fetching resized artwork on window changes.
- [x] Retain Panel preview with portrait/landscape/custom dimensions and fit/actual-size controls. Export browser artwork at measured CSS-pixel dimensions and panel artwork at selected output dimensions.
- [x] Administrator account: first-time username/password setup; changes require the current password; salted password hash only, persistent across Docker updates/restarts; logout and documented local password recovery.
- [x] Connections: Home Assistant URL/token and MQTT credentials; optional Plex sign-in and TMDB token with configured status, replacement and tests.
- [x] Replace the first media source's free-text Entity ID with a Home Assistant populated dropdown. Show available players first and unavailable players separately, preserve a saved entity that is missing from the current HA response, refresh after HA connection changes, and copy the selected entity's friendly name into Label. Keep Source ID and Type editable. Protect the endpoint with login and CSRF, keep HA credentials server-side, and return redacted connection errors.
  - Deployed 2026-10-01: dropdown works for every configured source. Authenticated, CSRF-protected discovery uses saved or entered HA connection details without saving them. Live discovery returned 80 players (15 available / 65 unavailable); grouping, missing saved entity preservation and friendly-name copy passed UI logic checks. All 55 tests and JavaScript syntax check pass. Browser visual acceptance remains open.
- [x] Keep TMDB-first as the movie/TV default and provide a per-source Plex-first override in Admin settings. Implemented and deployed 2026-10-01: TMDB → Plex → Home Assistant or Plex → TMDB → Home Assistant; direct Plex movie/series posters remain server-side. Missing artwork, download errors and decode failures advance automatically. 42 tests pass, including both orders, failure paths, source isolation and safe panel-cache cleanup. Browser save/apply and live Plex poster on the 480×800 physical panel confirmed.
- [x] Protect the preview, capture, settings and APIs with server-side login sessions and CSRF protection for writes before enabling trusted-LAN administration.
- [x] Persist credentials server-side; expose configured status only, with Replace/Test actions and redacted errors. Never return saved secrets to the browser.
- [x] Import YAML/environment settings once, preserve timestamped backups, validate before atomic saves and keep the previous settings when connection validation fails.
Deployment evidence: 36 tests, JavaScript syntax and Compose validation pass. The container is LAN-bound on port 8080 with protected APIs returning HTTP 401 before login. Migration created the persistent settings store and legacy backups. A predeployment copy of the YAML, environment file, Compose file and Docker volume is under `.local/backups/2026-09-30-admin-gui-predeploy` with restricted ACLs. Functional browser testing also found and fixed Paho 2.x MQTT test handling and Chrome autofill of secret replacement fields; secret inputs now require an explicit Replace action.

Admin now edits named music/video source pairs and the initial display. Full list ordering, enabled flags, orientation profiles, appearance and timing remain deferred. LAN access is authenticated plain HTTP and must remain on a trusted network unless a TLS reverse proxy is added.

### Browser preview artwork correction - 2026-09-30

- Changed the simulated Apple TV artwork from a 16:9 landscape still to a 2:3 series poster, matching the portrait-first preview. Artwork fitting still preserves the source aspect ratio without cropping.

### Sonos music artwork fix - 2026-09-30

- Added native Sonos Arc ahead of Apple TV and HTPC in the live display profile. Sonos TV input is excluded to avoid duplicate TV audio.
- Rebuilt and deployed only the display-service container; six service tests and Compose validation passed.
- Panel screenshot verified A Girl Like You, Edwyn Collins and the Gorgeous George album cover at 480 x 800.

### TV playback fix - 2026-09-30

- Added Apple TV to the live Docker profile ahead of HTPC; the profile previously watched only HTPC.
- Validated Compose and service configuration, then restarted only the display-service container.
- Verified the panel screenshot shows TV4 artwork and Apple TV playing at 480 x 800. No Home Assistant configuration changes.
- Docker now deploys the Next/Auto/overlay control logic with 10-second and 15-second settings. A live panel screenshot confirms the current source renders after deployment; physical touch and elapsed-time behavior still need acceptance. The older PC simulator checks do not establish that acceptance.

### Completed Docker parity and web preview implementation details

1. [x] Implement and deploy Docker panel controls: tap artwork to show the current metadata and controls for 10 seconds, Next source, and Auto toggle with 15-second rotation. Physical touch/timing acceptance remains under validation in item 8.
2. [x] Implement the agreed tap-to-show metadata overlay: retain artwork under a readable dark treatment, keep controls at the bottom, avoid scrolling, and omit unavailable or uncertain fields. A physical capture confirmed series, season/episode, episode title, source and progress; unavailable synopsis was hidden. User aesthetic acceptance remains part of item 8.
   - Music: track title, artist, album and year when available; playback source; progress bar with elapsed and total time.
   - Movies: title and release year; synopsis limited to two lines; genre, rating and runtime when available; source and playback progress.
   - TV: series title; season/episode number and episode title; short synopsis; genre, rating, source and progress when available.
   - Use Plex session metadata for playback and episode facts, and verified TMDB matches for movie/show details. Fetch TMDB detail data only when required; never guess a match.
4. [x] Add an authenticated browser preview served by the same Docker service, sharing source cycling and artwork-sizing code. Live media is the default; simulation retains music/movie/TV and idle scenarios. Browser Next/Auto/direct selection remain request-local and cannot issue playback or panel commands. The first-run page is visually verified; post-login browser acceptance remains in item 8.
5. [x] Add preview resolution presets for 480x800 portrait and 800x480 landscape, plus custom sizes from 240 to 2560 pixels per side; include fit/actual-size, artwork PNG export and a web control that captures the physical panel using the existing openHASP screenshot API. Deployed 2026-09-30; 25 tests pass. Browser custom sizing/export verified with a decoded 937x641 download; physical panel capture succeeded. Artwork export excludes browser metadata/controls; captured-panel PNG includes the actual screen.
6. [x] Document current source mapping (Sonos Arc music, Apple TV, Plex HTPC), distinguish Docker production operation from the older PC bridge, and record the physical screenshot endpoint in README.
- [x] Choose openHASP for the first PC feasibility prototype; final hardware acceptance remains pending.
- [x] Install missing PC dependencies and build the native Windows simulator.
- [x] Confirm existing MQTT broker, authenticate and use a dedicated prototype topic.
- [x] Read the existing media wall and reuse its media selection logic without changing HA.
- [x] Display live artwork in portrait, with no cropping, and show/hide touch overlays.
- [x] Implement next-source selection and configurable automatic source rotation.
- [x] Add repeatable setup/build/start/stop scripts and seven automated checks.
- [x] Identify and flash the connected Waveshare ESP32-S3-Touch-LCD-7 on COM4; serial boot confirmed LCD and GT911 touch bring-up.
- [x] Onboard the physical panel to Wi-Fi, persist portrait rotation, and configure its isolated MQTT node; reconnect confirmed after reboot.
- [x] Deploy the portrait page and idle artwork to the physical panel; device screenshot confirmed the 480 × 800 layout.
- [x] Add persistent Portrait/Landscape settings controls and profiles for the Waveshare panel; the selected rotation is stored on the device and matching pages are deployed before reboot.
- [x] Validate controlled portrait → landscape → portrait transitions on the physical panel; both rotation values persisted after reboot and the matching 800 × 480 / 480 × 800 layouts rendered.
- [x] Compare PC-resized artwork with ESP32-side scaling on the active poster: PC resize rendered 3/3; original 2,000 × 3,000 JPEG scaling rendered 0/3 within 20 seconds. Keep PC resizing.
- [x] Replace fade-from-black with a black-cut transition: hide redraw behind black, then show the completed artwork directly after its settle delay.
- [x] Repair the black-cover touch interception and button-event MQTT subscription; screenshot-confirmed that a tap reveals Next, Auto and Settings together after the panel restart.
- [x] Move artwork preparation to a background worker, add a 20-second stale-data watchdog, playback progress and a three-source selection page in the PC bridge.
- [x] Move slow artwork requests off the control loop; add a stale-data watchdog.
- [x] Add playback progress and direct source selection for closer parity with the web wall.
- [x] Prove a live artwork upload to the ESP32 and validate it on the physical display.

### 1. Discovery and presentation decision

- [x] Inspect the Media Wall through the Home Assistant API and record the ESP32 source mapping, artwork behavior and display-only scope.
- [x] Briefly inventory Sara2 and Watercan so the architecture can accommodate their future needs. Read-only inventory of the actual Lovelace definitions is in `docs/dashboard-inventory.md`; feature selection remains in phase 6.
- [x] Recreate selected Media Wall functions natively for openHASP; do not render the Lovelace web page on the ESP32.
- [x] Keep the ESP32 display-only for media playback; panel controls change the displayed source/layout and do not start or stop playback.
- [x] Select openHASP plus a Docker helper: the panel uses MQTT for display control while the helper reads Home Assistant and prepares artwork.
- [x] Choose the data transport: Docker polls Home Assistant over authenticated REST and controls openHASP through MQTT.
- [x] Use the existing Docker display service as the always-on helper; Sara2/Watercan modules remain out of scope.

### 2. Layout and orientation

- [x] Create and physically render initial portrait and landscape layouts with real media artwork; visual approval remains open in the acceptance checklist.
- [x] Agree the initial artwork presentation, metadata hierarchy and controls; the richer media-specific overlay is tracked in roadmap stage 2 implementation.
- [x] Provide portrait/landscape controls and persist the selected orientation across reboot.
- [x] Define orientation changes to update saved rotation and restart the panel; verified both orientations render.

### 3. Hardware and connection foundation

Implementation checkpoint (2026-10-06): flat native backgrounds/buttons/labels are deployed, with artwork preserved. Live Media, Settings and loaded Watercan measurements are complete: poster decode 1.603 s / refresh 155 ms; five distinct plant thumbnails across ten rows decode 271 ms / refresh 125 ms; Settings refresh 105 ms. MQTT control readback medians are 49–59 ms. Loaded free heap is about 72 KiB and free PSRAM 5.67 MiB; the sampled free PSRAM during poster decode is about 4.21 MiB. These are three samples per workload, not a soak test or optical/touch latency. See `docs/timing.md` and `.local/runtime/foundation-profile-20261006.json`.

- [x] Establish a reproducible openHASP build/flash workflow for the confirmed board.
- [x] Connect the Docker service and panel to Wi-Fi, MQTT and Home Assistant; the service displays a stale/unavailable state after HA read failures.
- [x] Prove the end-to-end path with live Sonos music and TV artwork on the physical panel.

### 4. Media wall — first complete release

- [x] Implement the agreed media wall layout and display-source selection behavior. Portrait/landscape layouts, named source pairs, Next and Auto are deployed; physical touch/layout acceptance remains below.
- [x] Keep panel controls display-only: Next, Auto and orientation change the shown source/layout, without issuing Home Assistant playback actions. Physical touch acceptance remains below.

### 5. Docker display service — deployed, parity and acceptance in progress

- [x] Create and build the initial configuration-driven Docker service, image definition, Compose example, environment-variable secrets example and offline tests.
- [x] Create an ignored local YAML profile and environment file, then start the Docker display service against the portrait panel.
- [x] Define a display profile with its name, MQTT node, local URL, orientation, layout and enabled modules; configured portrait/landscape dimensions.
- [x] Resize and cache artwork separately per display profile. Two-panel sizing/independence testing remains pending below.
- [x] Provide Compose, example YAML and environment-variable secret templates; keep personal runtime profile and credentials in ignored local files.
- [x] Document version upgrades, schema migration, backup/recovery and adding another display in `docs/operations.md`; second physical panel acceptance remains open.

### 7. Delivery and maintenance

- [x] Document setup, credentials, build/flash, recovery and everyday use in `README.md`, `docs/admin-api.md` and `docs/operations.md`.
- [x] Record the pinned openHASP/SD firmware revision and a dated snapshot of exact Media Wall entity IDs in `docs/operations.md`; verify current IDs from authenticated settings before changes.
- [x] Keep this TODO current with completed work, unresolved decisions and physical-display feedback; revisit it after each implementation/acceptance step.

### Evidence and references

Initial check on 2026-09-29: project folder was empty and the unauthenticated URL only showed the Home Assistant shell. Later work inspected the Media Wall through the authenticated API and deployed the read-only Docker display service; see the dated status above.

- Confirmed board: Waveshare ESP32-S3-Touch-LCD-7; exact observed revision and bring-up evidence are recorded in README.md. Vendor reference: https://www.waveshare.com/wiki/ESP32-S3-Touch-LCD-7.
- ESPHome LVGL: https://esphome.io/components/lvgl/
- ESPHome LVGL integration examples: https://esphome.io/cookbook/lvgl/

Current implementation scope: the portrait-first Media Wall and opt-in read-only Watercan module, driven by Docker. Watercan production enablement awaits physical acceptance. The older Windows bridge remains available for simulator/benchmark use. Sara2, media playback control and Home Assistant configuration changes remain out of scope.

2026-10-01 artwork-order deployment: panel uploads initially returned HTTP 400 because its filesystem had only 28 KiB free. Backed up all 28 generated `art-*.png` files to `.local/backups/panel-artwork-20261001`, removed that regenerable cache, and confirmed 6.13 MiB free. The service now removes obsolete generated hash-named artwork only after displaying its replacement. Physical Plex evidence: `.local/runtime/artwork-order-plex-panel.png`. TMDB-first restored after the temporary Plex-first override test; normal physical automatic rotation restored by worker restart.

SD-only migration supersedes the earlier same-day internal-flash artwork cache cleanup. The production controller no longer writes image files to internal flash.

### Multiple screens and shared media sources — 2026-10-01

- [x] Full display list in the authenticated settings API, with backwards-compatible first-display alias.
- [x] API client screen creation/editing/removal by MQTT node; Admin screen selector with Add/Remove and source assignments.
- [x] Per-screen source filtering, Next/Auto/rotation, independent menu timers; shared source fetch/artwork pipeline.
- [x] Preserve existing panel URL/node/preferences; validate duplicate hardware targets and invalid/empty assignments.
- [x] Isolate panel errors and retry after 30 seconds without restarting all displays.
- [x] Automated migration, CRUD, headless HTTP, shared data, room isolation, rotation, failed-panel and UI staging checks.

Deployment validation: 75 Python tests and Node UI checks passed. Docker rebuilt
and deployed; authenticated live API confirmed the full display list and new
Admin controls. Existing panel name/URL/node and all source artwork preferences
matched the pre-deployment backup. Evidence:
`.local/runtime/multiple-screens-verification.json`. No second physical panel
was added or claimed tested.

2026-10-01 live artwork recovery: the preview cache now restores an unchanged
image when a media source returns after being inactive. Previously, pruning the
inactive source's image left a stale worker cache marker and caused the
original-artwork endpoint to return 404 with an empty artwork version. Added a
regression check for the inactive/active cycle; panel settings are unchanged.

2026-10-01 API-driven preview recovery: live metadata/artwork versions poll every
3 seconds even with Auto disabled. Auto source rotation remains independent at
15 seconds. Failed images retry automatically, authentication-startup and panel
list failures retry without requesting a page reload, and the panel list updates
every 15 seconds. Background polling and rotation do not reopen the menu.
`node tests/test_preview_ui.js` and existing settings UI checks pass.

2026-10-01 artwork sign-in handoff: navigating to protected artwork without a
valid session now redirects to login and returns to that exact local artwork
URL after sign-in. API/image fetches keep their 401 response. Login return paths
reject external hosts and login loops. Docker restarts invalidate RAM sessions.
Validation: 77 Python tests and `node tests/test_auth_ui.js` passed.

### Completed work moved from the active list — 2026-10-06

#### Current priority and progress

- [x] Hide retained legacy plant cache-hit timing rows in Admin (2026-10-06): live inspection found 70 cache-hit rows among 85 thumbnail timing rows; recent real downloads coincided with service deployments/restarts. History files are preserved, actual downloads remain visible and service-memory/ESP32 SD caching is unchanged. Six focused timing/API checks pass; Docker redeployed and live API confirms legacy cache rows hidden with saved settings unchanged.

- [x] Implement and deploy correlated page/movie totals (2026-10-06): unique navigation/playback IDs, browser all-image/decode readiness with immediate completion upload, ESP32 final-driver-flush acknowledgements, per-display preparation/selection/render summaries, cache counts, supersession cancellation and 30-second timeouts. 139 Python tests and page-timing/log/auth/preview/wall/Watercan browser checks pass; existing settings UI assertion remains at line 61. Reproducible firmware overlay built and installed app-only after a full 16 MiB flash/configuration backup in `.local/backups/render-timing-20261006`. Native Watercan confirmed ready in 16.4798 s; real browser Watercan ready in 0.0608 s, with warm browser samples around 0.018 s. Actual panel capture and firmware missing-image/degraded, mismatched-ID and duplicate-commit checks pass. Final Docker image deployed; history survives replacement and restart, saved settings unchanged and plant/media data fresh. Evidence: `.local/runtime/page-total-verification-20261006.json`; measurement boundaries in `docs/timing.md`.
- [x] Add Admin performance-log viewer and Docker persistence (2026-10-06): newest 200 timing records, poster/plant/media filters, manual/five-second refresh, timestamp/duration/target/origin/outcome columns. Service and validated browser timings rotate in `/data/logs/timing.jsonl` on the existing named volume (about 25 MiB retained); Docker stdout uses bounded local logging. Preserved 523 earlier records and verified history survives container replacement and a real Docker restart. 131 Python tests and timing/auth/preview/wall/Watercan UI checks pass; existing settings UI assertion remains at line 61. Saved settings unchanged. Evidence: `.local/runtime/timing-admin-verification-20261006.json`; usage in `docs/timing.md`.

- [x] Add and deploy performance timings (2026-10-06): monotonic seconds for media lookup, poster download/decode/resize, Web readiness, SD preparation/index, panel command submission, plant discovery/photos/card updates and browser image/DOM/frame timings. 128 Python tests, auth/preview/wall/Watercan UI checks and Compose validation pass; saved settings unchanged, fresh live state and panel ready. Live Watercan sample: SD preparation 12.2753 s, native update commands 0.0053 s, total card-to-command submission 12.2810 s; this does not measure physical paint completion. Watercan review view restored through simulated navigation after deployment. See `docs/timing.md` and `.local/runtime/timing-verification-20261006.json`. User reports Watercan looks good; physical touch, landscape, pagination and iPad checks remain open.

- [x] Record initial user feedback (2026-10-05): “the web app seems to work.” Keep this as general Web app feedback; specific installer/protocol, mouse/keyboard, monitor, iPad and physical-panel checks remain open until individually confirmed.

- [x] Create/package the frameless Windows WebView2 widget (2026-10-05): 600 × 600 initial window, hover controls, drag handle, edge resize, fullscreen/restore, optional always-on-top, per-display geometry and persistent display cookies. Native render/access/resize/fullscreen/preference/restart checks and two simultaneous native processes pass. Per-user installer is built and deployed through Admin's authenticated download; 111 Python tests, auth/preview/Web UI checks and Compose validation pass. Settings hash unchanged, panel ready and fresh media data. See `desktop/README.md` and `.local/runtime/desktop-deployment-20261005.json`.
- [x] Persistent administrator login (2026-10-05): fixed 30-day host-only HttpOnly/SameSite=Strict cookie, random session tokens stored only as SHA256 hashes in private `/data/sessions.json`, atomic persistence, bounded session count and revocation through logout/password change/account reset. Added opt-in HTTPS Secure-cookie configuration. All 108 Python tests, auth/preview/Web UI checks and Compose validation pass; existing settings UI failure remains at `tests/test_settings_ui.js:61`. Docker rebuilt/deployed. A live authenticated client reused the same cookie/CSRF across a real Docker restart without login, read protected settings and verified logout rejects the revoked token. Linux session-file mode is 0600, saved settings unchanged, panel ready and live data fresh. Evidence: `.local/runtime/persistent-login-verification-20261005.json`. Existing browsers need one sign-in after this upgrade. Current LAN HTTP does not encrypt cookies; Secure requires HTTPS.

- [x] Enforce five-minute pause expiry until confirmed playback resumes (2026-10-05). Metadata/timestamp changes and temporary inactive states no longer rearm an observed pause. Playback state now participates in panel redraws so Paused appears/clears with unchanged artwork. All 100 Python tests and auth/preview/Web UI checks pass; the existing settings UI check fails at `test_settings_ui.js:61` in its connection-details assertion, outside this change. Compose validation passed and the display service was rebuilt/deployed: settings hash unchanged, panels ready, live source playing without stale data, 480×800 capture successful. Evidence: `.local/runtime/pause-expiry-verification-20261005.json` and `pause-expiry-panel-20261005.png`. Automated checks cover expiry boundaries, repeated polls, restart timestamps, outage recovery, source-pair fallback, panel idle/resume and Web status/fallback/idle/resume. Timed live physical-panel acceptance remains open.
- [x] Rename the main Docker image to `media-wall:0.1.0` and its OCI title to Media Wall (2026-10-05). Compose and current documentation use the new name. Rebuilt/deployed only the display service; persistent settings are byte-for-byte unchanged. Evidence: `.local/runtime/image-rename-20261005.json`.
- [x] Rename the Docker Desktop Compose group from `docker` to `media-wall`; replace the old container with `media-wall-display-service-1` while retaining `docker_display-cache`. Evidence: `.local/runtime/compose-project-rename-20261005.json`.

#### Resume checkpoint — 2026-10-04

- [x] Polish connection alignment: shared name/status/action columns, consistent status pills, equal-width Test buttons with provider-specific accessible names, clearer expand chevrons and hover/focus states. Narrow screens stack each status beneath its name while preserving the Test column. Settings UI checks and Compose validation pass; isolated desktop and 390px browser checks confirm alignment. Docker rebuilt/deployed. Evidence: `.local/runtime/aligned-connections-20261004.png` and `aligned-connections-mobile-20261004.png`.

- [x] Simplify Admin connection setup: Displays and Media sources first; Connections ordered Home Assistant, TMDB, Plex, MQTT; Service and administrator password last. Configured connections collapse to name/status and Test, with fields available by expanding the name. Missing tokens are enabled immediately; token help links and a TMDB-first setup notice guide setup. Failed saves retain token drafts; successful saves clear and hide them. All 91 Python tests, four UI checks and Compose validation pass; isolated browser checks confirm compact rows, expandable settings and setup-notice scrolling/focus. Docker rebuilt/deployed. Evidence: `.local/runtime/compact-connections-20261004.png` and `missing-token-setup-20261004.png`. Production TMDB is now configured and its connection test passes; current live series still uses Plex fallback, so successful live TMDB poster selection remains open.

- [x] Add Admin **New instance** for saved Web displays: each click requests a separate resizable 480 × 800 viewer with `noopener`, reusing the selected display link and preserving form drafts. Switching displays clears launch state until the current link loads. UI regression checks cover repeated launches, saved/loading/failed-link gating, stale response rejection, correct target and unchanged drafts/settings; existing Web display checks confirm independent Next/Auto. Docker rebuilt/deployed. Desktop window verification stopped because Computer Use could not reliably determine the browser URL; two native windows, mouse resize, maximize/restore, fullscreen and continued playback after closing Admin remain manual acceptance checks.
- [x] Add authenticated/CSRF-protected `POST /api/displays/<id>/reboot` and `POST /api/service/restart`, exposed in Admin as Reboot ESP32 and Restart display worker. Reboot requests use the saved panel ID, retry MQTT delivery and restore layout/artwork after the 30-second startup window. Worker restart uses saved settings and preserves web availability/form drafts. API/security and UI checks pass; live restart returned ready, physical reboot reset uptime from 44 minutes to 47 seconds and returned ready with a nonblank 480 × 800 poster capture. Settings unchanged. Evidence: `.local/runtime/reboot-api-verification-20261004.json` and `reboot-api-panel-20261004.png`.
- [x] Fix HTPC playback remaining black after idle with an unchanged SD poster. Live MQTT readback found the correct poster path with the image still hidden; showing it also required resetting the image source before reloading. Idle now invalidates displayed-artwork state, and transitions reset/reload the source. All 86 Python tests pass, including idle/resume visibility, SD current-reference restoration and cached-PNG reuse; Docker rebuilt/deployed. Panel capture confirms the current HTPC series poster at 480 × 800: `.local/runtime/htpc-restored-after.png`. Physical visual/touch and timed-pause acceptance remain open.
- [x] Restore the existing Docker runtime and rerun the current automated checks: 85 Python tests, auth/preview/settings/web-display JavaScript UI checks and Compose validation pass.
- [x] Verify the deployed authenticated API: Home Assistant and MQTT connection tests succeed; live preview returns zero active sources with `stale: false`. The existing display-service container is running with `RestartCount=0`; no rebuild or settings save was performed.
- [x] Restore panel reachability before physical acceptance. Initial capture returned HTTP 502 and hostname resolution failed. After the user connected the ESP32, authenticated capture succeeded at the unchanged configured address; the 480 × 800 screenshot shows the idle dark screen. Container `RestartCount` remains zero. This confirms capture reachability, not live-artwork, touch or repeated-outage acceptance.

#### Phase 4: web-driven display setup — implemented, final user acceptance open

- [x] Display type first: ESP32 panel or Web / iPad; existing screen types are fixed. Friendly name, source checkboxes and type-specific fields follow.
- [x] Draft retention, unsaved-change/leave warning, named removal confirmation, inline display validation and explicit Save and apply feedback.
- [x] Web / iPad display links, responsive artwork, independent Next/Auto, full-screen support and Safari Home Screen/LAN-address instructions. Web-only saves do not require MQTT or test ESP32 connectivity.
- [x] Optional saved ESP32 orientation, worker apply/retry/ready status and persistence of existing panel orientation shortcuts. Keep current preserves existing installation behavior.
- [x] Retain ESP32 Next, Auto and Settings (Portrait/Landscape/Back), 15-second rotation and ten-second menu timeout. Direct source selection and an on-panel reboot button remain deferred; reboot is available in web Admin.
- [x] Python regression suite (85 checks), JavaScript UI checks, Compose validation, isolated browser create/edit/save/link and portrait/landscape fitting checks.
- [x] Docker deployment and physical orientation round trip: landscape verified, portrait verified, original display preferences restored. Panel capture remains 480 × 800. Evidence: `.local/runtime/phase4-orientation-verification.json`, `phase4-live-verification.json` and `phase4-panel.png`.

#### Browser scaling and settings roadmap - 2026-09-30

- [x] Finish live TMDB-success verification: on 2026-10-05 the active HTPC series resolved to TMDB, with correct public TMDB/CDN provenance, stale=false and a matching 480 × 800 panel capture after reboot. Evidence: `.local/runtime/phase5-live-tmdb-20261005.json` and `phase5-reboot-1-20261005.png`. Provider failure paths remain automated verification; physical visual/touch acceptance is separate.

#### Docker parity and web preview roadmap

1. [x] Docker panel controls: ten-second tap menu, Next and 15-second Auto rotation.
2. [x] Media-specific metadata overlay with verified Plex/TMDB details where available.
4. [x] Authenticated live/simulated browser preview with browser-local source controls.
5. [x] Portrait, landscape and custom preview sizes; PNG artwork export and read-only panel capture.
6. [x] Document source mapping, Docker operation and the panel screenshot endpoint.

#### 5. Docker display service — deployed, parity and acceptance in progress

- [x] Provide one versioned Docker service image for multiple openHASP displays: local `media-wall:0.1.0`, OCI version label and `/api/auth/status` version. Persistent schema-2 settings and per-display assignment/layout/retry state are retained. The legacy PC bridge remains a separate simulator/benchmark tool. No registry publication was performed.
- [x] Verify a clean installation from the shared examples: a container with `--network none`, empty temporary `/data` and only example YAML/environment files passed first-run setup, authentication, protected-settings HTTP 401 and simulated 480 × 800 PNG. Image build context excludes personal config/environment and `.local`. Evidence: `.local/runtime/clean-docker-install-20261005.json`.

#### Provider implementation and dated verification checkpoints

- [~] Use a verified TMDB original portrait poster first for movies and TV series, then fall back to the Home Assistant `entity_picture`. For Spotify and native Sonos music, use the cover exposed by Home Assistant without adding Spotify OAuth. For Plex music, use album artwork (`parentThumb`) first, then track artwork (`thumb`), then Home Assistant, with a per-source **Album first** or **Track first** setting. TMDB is not queried for music. Accept TMDB artwork only after an external-ID match or one unique media-type/title/year match, retain compatibility with HA-first video priority, and fall back immediately on missing posters or provider/download/image failures. In the authenticated web preview, identify the active artwork provider. For TMDB artwork, show **View on TMDB** and the public **Open original poster** CDN link. For Spotify, Plex and Home Assistant artwork, link only to the authenticated local original-artwork endpoint so provider credentials and signed URLs remain server-side. Add the required TMDB attribution notice and approved logo, version the metadata cache, preserve browser/panel aspect-ratio preparation, and leave visual acceptance to the user.
  - Checkpoint 2026-10-01: workspace implementation is saved. It includes ordered provider candidates, server-side Plex image authentication, immediate fallback, versioned TMDB metadata cache keys, preview provenance and links, first-source artwork-order settings, the official TMDB logo/notice, and credential-redaction coverage. Python/JavaScript syntax checks and all 38 automated tests pass.
  - Checkpoint 2026-10-04: focused worker tests cover both video orders, download/decode/missing-image fallback, Plex music album/track ordering, native music isolation, failure cooldown/recovery and public-link removal on provider changes. Provider-only API saves preserve HA/MQTT/display settings and skip connection tests. All 91 Python tests, four JavaScript UI checks and Compose validation pass; Docker build/deploy completed (existing image unchanged, RestartCount=0). Production Plex URL and authorization are configured and live Plex fallback works. User selected TMDB → Plex → Home Assistant for both Living room and HTPC; saved through the authenticated API. Live preview reports Plex artwork with stale=false and the panel capture shows the MobLand poster at 480 × 800. MQTT monitoring during reapply saw only json/jsonl layout traffic, no separate reboot/reset/control commands or retained commands; this is not a test of successful live TMDB artwork. Display status subsequently returned ready. Evidence: `.local/runtime/provider-order-verification-20261004.json`, `provider-order-panel-20261004.png` and `provider-order-original-20261004.png`.
  - Remaining after 2026-10-05 follow-up: TMDB token is configured and successful live TMDB selection/download and provenance are verified. Authenticated browser visual acceptance and physical panel/touch acceptance await the user.
  - Follow-up 2026-10-04: production Plex connection test passed. Authenticated live original artwork is 1400 × 2100. PNG rendering at 480 × 800, 800 × 480, 937 × 641 and 2560 × 2560 matched aspect-preserving contain output pixel-for-pixel. Thirteen live samples over 60 seconds remained playing, stale=false and Plex artwork; panel status ready and settings unchanged. Physical capture remains 480 × 800. Evidence: `.local/runtime/live-artwork-acceptance-20261004.json` and `live-artwork-acceptance-panel-20261004.png`. These API/rendering checks do not close browser resize/export-click or user visual/touch acceptance.
  - [x] Worker candidate order/fallback tests, Docker build/deploy, production Plex connection, live video order decision and saved configuration.
  - [x] Live Plex fallback, original/fitted PNG endpoints, ready panel capture and monitored provider-setting application with unchanged HA/MQTT/display configuration.
  - [x] Configure user-supplied TMDB API Read Access Token; production now reports configured and the authenticated TMDB connection test passes (2026-10-04). Token stays server-side.
  - [ ] Confirm live TMDB artwork after conservative match, public TMDB/CDN links and immediate Plex fallback on provider failure; monitor MQTT during the provider transition.
  - [ ] Complete authenticated browser check: provider label, original link, resize, portrait/landscape preview and PNG export. Chrome is waiting at login.
  - [ ] Obtain user acceptance of the physical poster and touch menu. Capture/rendering evidence cannot establish physical touch or subjective visual acceptance.

#### Earlier resume and Docker parity checkpoints

### Resume checkpoint — 2026-10-04

- [ ] Start playback on a configured Living room or HTPC source, then verify live artwork, the five-minute confirmed-pause expiry and resume. Keep physical outage/reboot recovery, touch/menu and iPad acceptance open.
- Evidence: `.local/runtime/todo-start-settings-20261004.json` (redacted settings), `.local/runtime/todo-start-verification-20261004.json` (initial checks and blockers), `.local/runtime/todo-connected-verification-20261004.json` (connection follow-up) and `.local/runtime/todo-connected-panel-20261004.png` (idle screen).

### Docker parity and web preview roadmap

3. [~] Restore the five-minute confirmed-pause grace period and preserve artwork/state across temporary Home Assistant outages. The controller uses HA's confirmed pause transition, excludes expired pauses until confirmed playback resumes, keeps the last complete live snapshot on a failed poll, and applies expiry/redraw on recovery. Metadata changes, rotation and display interaction cannot rearm the pause. Automated boundary and recovery checks pass; a timed live pause and HA outage still need physical acceptance.
7. [ ] Add a persistent playback-artwork screensaver after live-source and web-preview behavior is accepted: retain artwork actually displayed, select randomly every 30 seconds without immediate repeats, resume live artwork immediately, cap history at 200 items, and expose enable/clear controls.
8. [~] Validate timer, source cycling, pause expiry, reconnects, simulated preview behavior at portrait/landscape/custom resolutions, PNG export and physical screenshots/touch on the ESP32. Existing timer, cycling, custom PNG and screenshot checks remain recorded below. New tests cover pause expiry, recovery redraw and persistent preview stale/paused status; timed live pause, repeated outages and direct physical touch remain open.

2026-10-02 checkpoint: 81 Python tests and the preview UI check pass; Compose validation and a service-only Docker rebuild/recreate pass. The container is running, the unauthenticated status endpoint returns HTTP 200, and an authenticated live preview request reports zero active sources without stale data. A read-only panel capture returns 480×800; it shows the idle dark screen, so it does not establish live artwork, pause expiry or touch behavior. Evidence: `.local/runtime/docker-parity-after.bmp`.


### Whole-window Web content and native dragging — 2026-10-06

- [x] Keep media artwork and Watercan content using the full viewport. Module navigation now appears only with interaction and hides on the existing ten-second timer; Watercan no longer reserves bottom navigation space. Polling does not reveal navigation. Preserve revoked-access handling and native touch scrolling.
- [x] Replace the native Move-only interaction with left-button dragging from artwork/non-button content after a five-pixel threshold; use the Windows move loop while preserving buttons, resize edges and fixed fullscreen. Short clicks reveal controls; hover no longer reveals the native toolbar. Native controls overlay content and hide after two seconds.
- [x] Publish the updated self-contained installer and deploy Docker. All 140 Python tests, desktop gesture, auth/preview/wall/Watercan/timing/page-timing checks and Compose validation pass. Native WebView2 render, resize/fullscreen, persistent cookies and two simultaneous processes pass. Live served assets/package match local hashes, saved settings are unchanged, panel is ready and media data fresh. No installed executable was replaced while the user's old widget was running; install the updated package to use the native changes.
- Evidence: `.local/runtime/webapp-input-deployment-20261006.json`, `desktop-smoke-20261006.json` and associated PNGs. Rollback image: `media-wall:before-webapp-input-20261006`. Hands-on mouse/keyboard/touch acceptance remains open above.

### Shared Web menu — 2026-10-06

- [x] Combine Media/Watercan, current-view controls and fullscreen in one overlay; remove fixed module navigation and the 68-pixel offset. Media retains metadata, Next/Auto; Watercan hides media-only controls. Buttons wrap naturally within the menu and content uses the full viewport when hidden.
- [x] Use one ten-second visibility timer, refreshed by click/touch/menu actions only. Polling, automatic rotation, artwork failures, connection retry/recovery and automatic disabled-module fallback do not reveal controls or restart the timer. Status and expired-access messages remain updated.
- [x] Rendered Edge fixture checks pass at 390 × 844, 600 × 600 and 800 × 480: initial/timeout hiding, touch reveal, one menu, contextual buttons, Watercan scrolling, Next/Auto, fullscreen entry/exit, independent viewers and repeated error/recovery behavior. Screenshots visually inspected. Native WebView2 render/access/resize/fullscreen/cookie/multiwindow checks and desktop gesture checks pass; manual mouse/touch feel remains open.
- [x] All 140 Python tests, auth/preview/wall/Watercan/timing/page-timing and desktop gesture checks pass; Compose validates. Docker rebuilt/deployed; live browser confirms one menu and actual ten-second hiding, served assets match, saved settings and native installer are unchanged, panel ready and media data fresh. No ESP32 layout/firmware, API or settings changes. Existing Admin settings UI failure remains tracked separately.
- Evidence: `.local/runtime/shared-menu-browser-20261006.json`, rendered `shared-menu-*.png`, `shared-menu-deployment-20261006.json`, `shared-menu-live-visible/hidden-20261006.png` and `shared-menu-python-tests-20261006.log`. Rollback image: `media-wall:before-shared-menu-20261006`.

### 1. Discovery and presentation review — 2026-10-06

- [x] Review existing board/serial evidence, pinned build, current native/Web presentation and dashboard inventory. Retain openHASP/LVGL on ESP32, Docker-served HTML for Web/iPad and WebView2 for Windows; use the Web menu as the foundation before ESP32 parity work.
- [x] Record the user's current computer-connected development/flashing setup. Final adapter rating and mounting remain open in active section 1; no permanent-installation acceptance is claimed.
- [x] Recheck authenticated saved-source/display settings and live readiness. Living room Sonos/Apple TV and HTPC video mapping retained; HA/MQTT connection tests pass, panel ready, live data fresh. Record currently enabled Media/Watercan modules without changing selections.
- [x] Confirm secret separation: `.dockerignore` restricts build inputs to service code and dependency requirements; local YAML/environment/`.local` are excluded, and persisted Admin settings expose configured credential status with redaction. Full reconnect/outage acceptance remains in sections 4/5.
- Evidence: `.local/runtime/discovery-review-20261006.json`. This was a configuration/documentation review, not a new firmware flash, physical power measurement or mounting test.

#### Earlier discovery checklist and options comparison (superseded by the review above)

- [~] Board model and core hardware are confirmed: Waveshare ESP32-S3-Touch-LCD-7, ESP32-S3 revision 0.2, 800x480 RGB, GT911, 16 MB flash, 8 MB PSRAM; portrait mounting is deployed. Record/confirm the power supply and final mounting details.

| Option | What appears on the display | Questions to resolve |
| --- | --- | --- |
| ESPHome + LVGL | Native widgets populated from Home Assistant | Board support, artwork, responsive layouts and user-selectable rotation |
| ESP-IDF + LVGL | Custom native application using Home Assistant data | More implementation work; flexibility for images, caching and layout |
| Remote rendering | A server renders the web dashboard and sends images to the ESP32 | Always-on helper, latency, image bandwidth, authentication and touch forwarding |
| Direct web reader/browser | Existing dashboard HTML and JavaScript rendered on the device | Must prove feasibility first; do not assume an ESP32 can run the Home Assistant frontend |

Decision: openHASP runs on the ESP32; the Docker service reads Home Assistant over REST and sends local artwork/layout commands over MQTT. Native screens recreate selected dashboard functions; they do not load Lovelace cards. The Windows bridge remains a simulator/benchmark tool.

- [~] Provision credentials through ignored local environment files and keep secrets out of the image/repository. Define and verify full reconnect/recovery behavior in the Docker parity and acceptance tasks.

Discovery status: board and display/data architecture are identified. Sara2/Watercan are inventoried, while feature selection and some installation details remain open; they do not block the current Media-only work.


### 2. Layout and orientation implementation — 2026-10-06

- [x] Add inverted portrait/landscape profiles, preserving existing normal profiles and saved preferences. Add four choices to Admin and four non-overlapping native Settings buttons. No firmware flash required; shared-menu parity remains separate.
- [x] All 142 Python tests and auth/preview/Web/Watercan/timing/page-timing/desktop-input JavaScript checks pass; Compose validates. Existing Admin settings UI assertion at `tests/test_settings_ui.js:61` still fails and remains open.
- [x] Build/deploy Docker and verify served/container files match. All four orientations save and read back correctly, return ready, and produce live artwork captures at 480 × 800 or 800 × 480. Captures visually inspected; Admin choices rendered and native Settings page captured via MQTT page navigation. Original portrait rotation and Keep current preference restored; media sources unchanged and final panel ready.
- Evidence: `.local/runtime/orientation-verification-20261006.json`, `orientation-python-tests-20261006.log`, `orientation-admin-20261006.json` and `orientation-*-20261006.png`. Rollback image: `media-wall:before-orientation-20261006`. Captures and simulated navigation do not prove direct physical touches or user layout acceptance.

### 3. Hardware foundation and performance baseline — 2026-10-06

- [x] Apply one flat native palette to Media, Settings and Watercan backgrounds, controls and labels. Leave all image widgets and source artwork untouched. Settings/plant captures visually inspected; before/after live poster captures match pixel-for-pixel. Web styling remains unchanged.
- [x] Add decode/refresh/internal-RAM/PSRAM fields to the existing firmware render acknowledgement without changing completion rules. Build the pinned firmware; back up the current 2 MiB application slot and confirm it matches the last recorded app. Flash only `0x10000` on COM4, with esptool hash verification and automatic panel recovery. No filesystem/NVS/card erase.
- [x] Measure three samples each for the live poster, native Settings and loaded ten-row Watercan page (five distinct photos), isolating the normal worker to avoid render-ID races. Separate SD/PNG decode, forced refresh, MQTT readback and sampled memory boundaries; restore the original page and normal Docker controller. Measurements and captures are retained in `.local/runtime/foundation-profile-20261006.json` and associated PNGs.
- [x] All 142 Python tests and focused Web/Watercan JavaScript checks pass; Compose validates. Deployed service files match, saved settings hash is unchanged, portrait Media is restored, panel ready and live data fresh. Existing Admin settings UI assertion at `tests/test_settings_ui.js:61` remains open.
- Evidence: `.local/runtime/foundation-firmware-20261006.json`, `foundation-build-20261006.log`, `foundation-flash-20261006.log`, `foundation-python-tests-20261006.log` and `foundation-deployment-20261006.json`. App rollback: `.local/backups/foundation-20261006/app-before.bin`; Docker rollback: `media-wall:before-foundation-20261006`. Physical colour/touch/optical responsiveness acceptance remains in active section 3.


### Shared ESP32 menu and panel DNS fix — 2026-10-06

- [x] Deploy shared Media/Watercan module tabs and contextual controls, content-touch reveal, ten-second expiry on both pages, Watercan Settings/Back and hidden controls after restart. Simulated MQTT events and actual panel property readback pass; physical finger-touch acceptance remains open.
- [x] Cache panel HTTP address resolution for five minutes, retain the configured hostname/Host header, invalidate after connection failure and let existing recovery retry without replaying writes. HTTPS retains normal certificate handling.
- [x] Rebuild/recreate Docker and reboot the panel with the new native layout. Panel ready, authenticated live data fresh and settings SHA-256 unchanged. All 151 Python tests plus Web and Watercan UI checks pass; the unrelated Admin settings UI failure remains open.
- [x] Verify a real artwork copy upload, commit, byte readback and exact probe cleanup: 521,697 bytes; upload 1.6397 s, commit 0.7142 s. First DNS/status request 4.0197 s; subsequent requests 0.0111–0.0146 s. Live poster SD preparation recorded 2.563 s after deployment. These are HTTP/SD measurements, not optical display timing.
- Evidence: `.local/runtime/esp32-menu-dns-verification-20261006.json`, `esp32-menu-dns-final-status-20261006.json`, `esp32-menu-*-20261006.png` and `esp32-menu-dns-tests-20261006.log`. Captures show menu visibility correctly but reproduce the existing partial/black capture issue after expiry; direct physical observation remains required. Rollback: `media-wall:before-esp32-menu-dns-20261006`; original layout backup: `.local/backups/esp32-menu-dns-20261006/pages-before.jsonl`.


### Decoded-image confirmation optimization — 2026-10-06

- [x] Reuse LVGL's fully decoded immutable PNG cache for render confirmation while checking a fresh file header, decoded buffer, dimensions, errors, active page, operation ID and final driver flush. Cache misses still fully decode.
- [x] Build pinned openHASP firmware and install app-only at COM4 `0x10000`, with a 2 MiB current-app backup matching the prior firmware and esptool hash verification. Wi-Fi/MQTT settings and native layout retained; saved Docker settings SHA-256 unchanged.
- [x] Compare the same actual Mad Men poster with the worker stopped: warm confirmation round trip 998.299 -> 261.530 ms; image checking 763.885 -> 29.803 ms. Cold image checks ~793 ms; PSRAM remains ~5.71 MiB free. These are controlled confirmation timings, not fresh-title/optical totals.
- [x] Live missing/deleted-cache/truncated-PNG/wrong-page checks report degraded; mismatched and duplicate IDs are ignored; subsequent valid render and captured artwork recover. Probe files removed and original page restored in finally. Service recovered ready with fresh live Mad Men data. Living-room browser ready; existing Admin preview post-restart readiness timed out and remains open above.
- Evidence: `.local/runtime/remaining-baseline-20261006/`, `render-cache-after-20261006/`, `render-cache-firmware-20261006.json`, `render-cache-service-check-20261006.json`, build/backup/flash logs and updated `sd-build-manifest.json`. Rollback: `.local/backups/render-cache-20261006/previous-app.bin`.


### Section 4 first release increment — 2026-10-06

- [x] Replace obsolete Admin display-selector tests with current screen-card/editor checks: separate screen drafts, source-draft preservation, discard gating, selection validation, failed/successful saves, independent repeated browser opening, blocked-popup fallback, native launcher setup, reboot/restart, connection version races, secret replacement and final-screen removal guard. All eight JavaScript suites pass.
- [x] Correct seven mojibake punctuation sequences in Admin HTML and verify deployed authenticated HTML equals source.
- [x] Native metadata uses the actual openHASP `mode: dots` attribute: fixed bounds, wrapped text and ellipses. Normalize decomposed Swedish characters to NFC, use font-safe synopsis ellipses and remove the five-pixel source/progress overlap. All 154 Python tests pass, including bounds, Swedish/missing fields and idle/resume behavior.
- [x] Actual 480x800 panel fixture shows Å/Ä/Ö, long-title/detail/synopsis wrapping and omitted missing fields. Device readback confirms mode, fixed positions/heights and no overlap. A temporary Settings-page fixture was cleared and the original Settings objects/page restored; saved layout and settings remain unchanged by the probe. Landscape bounds pass automation; physical landscape acceptance remains open.
- [x] Keep the ESP32 idle message visible when its menu expires, then hide it on playback resume without opening controls. Live Home Assistant currently reports music unavailable, Apple TV off and HTPC unavailable; fresh service state correctly contains no eligible sources. Actual idle capture and ten-second simulated menu/readback check pass.
- [x] Rebuild/deploy Docker, apply native pages through reboot and verify ready recovery, non-stale data and unchanged settings SHA-256. Profiling firmware/performance baseline retained. Rollback image: `media-wall:before-section4-text-20261006`.
- Evidence: `.local/runtime/section4-python-tests-20261006.log`, `section4-text-probe-20261006.json`, `section4-swedish-long-text-20261006.png`, `section4-missing-metadata-20261006.png`, `section4-native-readback-20261006.json`, `section4-final-panel-20261006.png`, `section4-ha-state-check-20261006.json`, `section4-deployment-20261006.json` and deployment log.
- Remaining section 4 acceptance: live five-minute pause/resume/seek, controlled HA/Wi-Fi/MQTT outage recovery, sustained memory/repeated changes, physical touch/readability/orientation power-cycle confirmation and the user's screen-behavior choice. Do not call the release complete from automated or capture evidence alone.


### Section 4 HA connection recovery increment — 2026-10-06

- [x] Keep the native Home Assistant unavailable/stale warning visible after the ten-second menu expires; outage handling does not reopen controls. Add a focused regression check and deploy the service. All 155 Python tests pass; prior eight JavaScript suites remain passed with no JavaScript changes in this increment.
- [x] Run two bounded, 50-second connection-loss cycles affecting only Media Wall-to-HA traffic. Home Assistant itself remains available. Native MQTT readback and actual 480 × 800 captures verify the warning and menu expiry, then restoration of idle content. Stale detection: 21.094/21.109 seconds; automatic fresh/ready recovery: 3.109/3.156 seconds after connectivity returned. Container identity and saved-settings SHA-256 are unchanged; no playback commands sent.
- [x] Remove temporary probe containers and verify the network namespace has no remaining OUTPUT firewall rules. Final authenticated preview is fresh, panel ready and served Admin HTML matches source.
- Evidence: `.local/runtime/section4-ha-outage-recovery-20261006.json`, `section4-ha-outage-1/2-20261006.png`, `section4-ha-recovered-1/2-20261006.png`, `section4-recovery-deployment-20261006.json`, `section4-recovery-tests-20261006.log` and `section4-stale-warning-deploy-20261006.log`. Rollback image: `media-wall:before-stale-warning-20261006`.
- Limits: sources were inactive, so these cycles prove idle-state recovery, not retention of a playing poster/progress. MQTT-generated interaction does not prove finger touch. Live five-minute pause/resume/seek, playing-artwork retention, Wi-Fi/MQTT/power-cycle recovery and sustained memory acceptance remain open.


### Section 4 real pause/expiry/resume observation — 2026-10-06

- [x] Observe real HTPC playback of Seven Dials S1E1, user pause, five-minute exclusion and user resume through authenticated live preview and native panel captures. Paused state first sampled at 16:35:48 UTC; exclusion first sampled at 16:40:50 UTC (301.88 seconds between observations; polling resolution and HA transition time apply). Panel capture at 305 seconds shows Nothing playing. The source remained excluded through the rest of the 15-minute monitor. Resume was confirmed playing at 16:51:02 UTC; subsequent capture shows the correct poster again, fresh data and ready panel.
- Evidence: `.local/runtime/section4-live-pause-20261006.jsonl` and `section4-live-pause-paused/285s/295s/305s/315s/playing-20261006.png`. No playback commands sent. API and capture evidence establish this normal pause/expiry/resume path; seek, interaction/outage/restart while expired and direct physical observation remain separate acceptance checks.

### IPv4-first panel HTTP resolution — 2026-10-06

- [x] Isolate the four-second hostname delay to missing-AAAA resolution through Docker Desktop/Windows. Direct panel mDNS replies contain A only and no observed NSEC negative answer; the evidence points to a responder/resolver interaction rather than a four-second hardware/HTTP response.
- [x] Resolve panel HTTP IPv4 first, falling back to IPv6 after failed/empty IPv4 results. Preserve five-minute caching, Host headers, failure invalidation, no automatic write replay and HTTPS handling. All 158 Python tests pass; Compose validates.
- [x] Rebuild/recreate Docker and verify matching deployed source, unchanged saved-settings SHA-256, ready panel and fresh live data. Five independent cold caches resolve in 1.8–30.9 ms; HTTP status completes in 11.8–105.7 ms versus ~4 seconds through the original combined lookup. Warm HTTP status: 10.4–19.5 ms. An initial 2.2413-second HTTP outlier is retained without assigning a cause; follow-up DNS stages are separately measured.
- Evidence: `docs/dns-investigation-20261006.md`, `.local/runtime/ipv4-dns-verification-20261006.json`, `ipv4-dns-startup-verification-20261006.json` and `ipv4-dns-recovery-20261006.json`. Rollback: `media-wall:before-ipv4-dns-20261006`. No firmware or LAN DNS changes; other clients can still encounter the underlying mDNS behavior.

### Stable panel address and local DNS — 2026-10-06

- [x] Verify UniFi panel client and reserve its existing `192.168.1.230` address. Add enabled AdGuard rewrite `nowplaying-7.home.arpa` → `192.168.1.230`. Same VLAN; no proxy or isolation changes.
- [x] Verify Windows A resolution and prompt empty AAAA response; Docker combined lookup 17.8 ms and HTTP status 12.3 ms. Save Media Wall URL `http://nowplaying-7.home.arpa`; settings comparisons confirm only the panel URL changed.
- [x] Queue panel reboot and confirm automatic ready/fresh recovery (~33.4 s). Initial capture catches connecting during restoration; later inspected 480 × 800 capture shows correct idle content. Verify 289,342-byte actual artwork copy upload, commit and exact byte readback through the new hostname; unique probe cleanup completed.
- Evidence: `docs/dns-investigation-20261006.md`, `.local/runtime/home-arpa-*.json` and reservation/rewrite/panel PNGs. Android Wi-Fi verification remains pending at the user's request; capture evidence does not prove physical observation or mains power-cycle recovery.


### TODO review and browser timing delivery — 2026-10-07

- [x] Reconcile stale priorities with the existing evidence: normal live five-minute pause/expiry/resume is recorded, all four rotations are implemented, and Watercan remains enabled for the requested review. Keep remaining physical/disruption checks open and put concrete software/reliability steps at the top.
- [x] Reproduce a lost readiness report with a failing JavaScript regression. Add at most two retries after 250 ms and 1 s for network/HTTP 5xx failures, with a three-second timeout per request. Preserve operation/client IDs, measured browser duration and start-before-finish ordering; do not retry authentication/input rejection. Lost-response replay does not duplicate server totals. The earlier Admin timeout's cause remains unproven.
- [x] Pass all 158 Python tests and nine JavaScript suites, including transient start/finish failure, exhausted retries, lost responses, hung requests and Admin auth-status recovery. Existing HTTP tests verify completion ownership and duplicate rejection. Compose validates.
- [x] Verify only `service/timing-client.js` differs from the previous running service, retain rollback image `media-wall:before-timing-retry-20261007`, rebuild/deploy and verify served JavaScript matches source. Saved settings SHA-256 is unchanged; MQTT connection test passes, preview is fresh, panel is ready and container RestartCount=0. Inspected actual 480 × 800 capture shows the expected idle message.
- Evidence: `.local/runtime/todo-review-tests-20261007.log`, `todo-review-deploy-20261007.log`, `todo-review-verification-20261007.json`, `todo-review-panel-20261007.png`, `tests/test_timing_delivery.js` and `docs/timing.md`.
- Limits: JavaScript checks use a simulated browser environment; no foreground/background browser restart experiment or physical touch acceptance was performed. Existing open viewers need refresh to load the updated script. Next implementation: ESP32 direct source selection, as specified at the top.

### Direct Apple TV artwork diagnostic — 2026-10-07

- [x] Build isolated `media-wall:apple-tv-diagnostic-20261007` from the production image with `pyatv==0.18.0`. Windows mDNS finds Living Room, Apple TV 4K generation 3, tvOS 26.6, at `192.168.1.174`; Docker unicast works despite empty multicast discovery. AirPlay pairing succeeds; secrets remain restricted under `.local`, and the PIN is deleted.
- [x] Test two settled YouTube videos (IBIZA Golden Hour and Aruba 4K): direct metadata matches current playback, but artwork is unavailable and no content identifier is exposed. HA is back during the second test and agrees on title/channel; image proxy returns 404. An additional 15-second Summer Deep House/idle transition is recorded separately.
- [x] Test Prime Video/The Boys season 5 episode 7: direct requests produce decoded, visually inspected 600 × 450 and 1024 × 768 JPEGs. The smaller JPEG is byte-identical to HA's HTTP 200 artwork. Device-default-size requests return an empty payload; explicit width fixes the diagnostic request. Metadata stays unchanged during accepted fetches.
- [x] Read the user-provided HA Media Wall page configuration, card source and live TMDB sensor. The card prefers TMDB posters/collections, with native artwork and then branding as fallback; The Boys has a matching TMDB TV result, ID 76479. No browser screenshot identifies the exact rotating poster visible at that instant.
- [x] Verify production container/image/settings unchanged and RestartCount=0; every diagnostic container removes itself. Retain scripts, restricted credentials, images and sanitized reports for follow-up. No playback commands or permanent direct integration were added.
- Evidence: `.local/runtime/apple-tv-diagnostic-20261007/RESULTS.md`, `run-manifest.json`, `youtube-current-verified.json`, `youtube-followup.json`, `ha-youtube-followup.json`, `prime-512.json`, `prime-1024.json`, `ha-prime.json`, and decoded Prime PNGs. Direct access is viable but does not solve YouTube artwork for the sampled videos; no physical TV-screen comparison was performed.

### TMDB/Prime matching and failed-artwork retention — 2026-10-07

- [x] Reproduce missing Prime series identity and source removal after image failure with failing regressions. Normalize confirmed Swedish/English Prime episode text before the versioned lookup cache; retain explicit series-title precedence and playback title/state/duration/position. Require a unique TMDB title and any supplied year; ambiguous/unconfirmed series use native artwork. YouTube remains excluded from movie/TV matching.
- [x] Preserve configured TMDB → Plex when available → HA artwork order. Reuse the information card after every missing/download/decode-failed candidate, remove stale public artwork links and keep the existing 30-second provider cooldown. Verify native fallback, all-failure card, title-change isolation and recovery to TMDB. Card wording is now `Artwork unavailable` for accuracy after provider failures.
- [x] Pass 183 Python tests, all nine JavaScript suites and Compose validation. Preserve previous image `media-wall:before-tmdb-prime-20261007`; deploy only `app.py`, `providers.py` and `media.py` service changes. Deployed source matches, RestartCount=0, panel ready, live HA data fresh, and public settings/raw settings SHA-256 unchanged.
- [x] Check recorded Prime metadata against actual TMDB from the deployed code using temporary metadata storage: The Boys → TV ID 76479; original poster decodes at 2000 × 3000 and playback fields stay unchanged. This is recorded-input integration evidence, not live playback acceptance.
- [ ] Verify fresh The Boys/Prime playback selects TMDB and inspect authenticated Web artwork plus actual panel capture. The user was asked to start playback; repeated current snapshots have no eligible source. Run `.local/runtime/verify-tmdb-prime-20261007.py` when playback is available, then close the active checkpoint above. Physical viewing/touch remains separate.
- Evidence: `.local/runtime/tmdb-prime-python-tests-20261007.log`, `tmdb-prime-javascript-tests-20261007.log`, `tmdb-prime-deploy-20261007.log`, `tmdb-prime-deployment-verification-20261007.json`, `tmdb-prime-recorded-metadata-check-20261007.json`, `tmdb-prime-verification-20261007.json`; pre-change source backup under `.local/backups/tmdb-prime-20261007/`.

### Live poster/menu batch fix — 2026-10-07

- [x] Reproduce the user-reported Carrie poster obstruction with an actual 480 × 800 panel capture. The ten-second timer sends its combined 22-entry hide update, but native readback shows metadata and all buttons still visible. Replaying the identical updates in batches of four hides every object successfully.
- [x] Bound native menu updates to four entries per MQTT JSON command. Retain the interaction-only ten-second deadline, per-display state, idle/outage messages and retry after partial delivery failure. Add a regression covering all three pages and partial-hide retry; update existing tests to inspect the full sequence of batches.
- [x] All 184 Python tests and Compose validation pass. Only app.py differs from the prior running service. Deploy and verify matching source, RestartCount=0 and unchanged saved-settings SHA-256. Rollback: media-wall:before-menu-batch-20261007.
- [x] Simulated MQTT touches open Media and Settings; actual readback confirms expiry at 11.309 / 10.680 seconds from event publication, return to page 1 and hidden controls on Media/Plants/Weather. These intervals include event handling, command delivery and query overhead. A further poll confirms metadata refresh does not reopen controls. Inspected final actual capture shows the unobstructed Carrie poster.
- Evidence: .local/runtime/menu-before-20261007.png, menu-diagnostic-20261007.json, menu-batch-tests-20261007.log, menu-batch-deploy-20261007.log, menu-batch-verification-20261007.json and menu-fixed-20261007.png. MQTT event replay and physical panel readback/capture; direct finger-touch acceptance remains open.

### Native menu responsiveness and bounded waits — 2026-10-07

- [x] Reproduce menu reveal and Settings being held behind blocked panel HTTP or rendering in a regression against the previous deployed service. Both blocked stages fail the half-second response check before the change and pass afterward.
- [x] Route menu-only release events (Media/Plants/Weather content, Settings and Back) to a bounded queue handled by the overlay timer, independently of the main display worker. Source changes, module navigation and orientation changes retain their rendering path. Keep Next/Auto state independent per display and preserve the ten-second visibility deadline.
- [x] Reveal only the current page, send buttons before metadata and queue ordered four-entry batches before awaiting acknowledgements. Limit each acknowledgement wait to one second and the whole menu transaction to two seconds. Partial reveals still arm expiry; failed hides retry. Panel orientation GET now has one-second connect/two-second read timeouts. Artwork transfer and cover/settle timings remain unchanged.
- [x] Three ready-state real-panel samples before/after: median first-command receipt 78.5 → 46.4 ms; median visible-button property readback 470.4 → 323.1 ms. This is simulated MQTT event-to-native-readback timing, not finger-to-optical timing. An early startup probe query timed out during layout/idle restoration; it is excluded from these ready-state samples and does not establish responsiveness during firmware drawing/startup.
- [x] All 189 Python tests and Compose validation pass. Only app.py differs from the previous running service; deployed source matches, RestartCount=0, live Carrie metadata is fresh and panel ready. Saved settings SHA-256 is unchanged. Rollback: media-wall:before-menu-speed-20261007.
- [x] Actual native readback confirms Media/Settings expiry at 10.393/10.455 seconds from event publication, return to page 1 and hidden metadata/controls on all three module pages. Further refresh stays hidden; inspected final 480 × 800 capture shows only the Carrie poster. Direct finger-touch feel remains open for user acceptance.
- Evidence: .local/runtime/menu-speed-before-regression-20261007.log, menu-speed-tests-20261007.log, menu-speed-deploy-20261007.log, menu-open-before-20261007.json, menu-open-after-queue-20261007.json, menu-open-after-20261007.json, menu-speed-comparison-20261007.json, menu-speed-verification-20261007.json and menu-speed-poster-20261007.png; source backup under .local/backups/menu-speed-20261007/.

### 2026-10-07 — Full-screen Solna Weather on ESP32 and Web

- [x] Replace the Sara2 weather layout with current conditions, colorful icons, six upcoming hours, five forecast days including today when available, low/high range bars, wind/gusts, humidity, UV, next-hour precipitation and update/credit text. Portrait stacks sections; landscape places current conditions/details beside forecasts. Weather colors remain confined to page 4 / the Web weather view.
- [x] Keep `weather.forecast_home_2` (Home Assistant / Met.no), label the existing panel Solna, and fetch current/hourly/daily immediately and independently every 1,800 seconds. Retry only failed sections after 300 seconds; preserve successes and mark old sections stale after 2,100 seconds. Live cache remained fresh after 742 seconds; the previous three-minute threshold is gone. Cached clock, forecasts and HA sun transitions advance locally.
- [x] Normalize Celsius, mm, m/s, precipitation probability, gusts, bearing, UV, apparent temperature and source timestamps; missing values remain distinct from zero. Feels-like appears when provided. Shared Admin and administrator-client preferences persist as `weather.language` and `weather.clock_format`; defaults are Swedish and 24-hour. Screen CRUD persists `weather_location_name` and weather source configuration for Web and ESP32.
- [x] Add display-authorized `/api/wall/{display_id}/weather`, scoped to the screen's configured entity. It returns cached normalized data and presentation settings, without HA credentials or coordinates. Unauthorized, disabled, replaced-link and Admin-access isolation cases pass.
- [x] Vendor amCharts animated/static SVGs under CC BY 4.0, attribution and derivatives for fog, wind, mixed precipitation, hail, rain/thunder and neutral unknown. Web reduced motion selects static SVGs; actual animated frames differ. ESP32 uses rasterized PNGs and verified fonts. Its asynchronous SD icon cache uses `/poster/weather-*.png` and `/poster/weather-index.json`, separate from media and plant caches, uploading missing assets and rechecking missing files. No firmware changes. Four-entry native creation/update batches remain enforced.
- [x] Weather navigation is available on configured screens, including weather-only native/Web screens. Preserve the 30-second Plants/Weather idle cycle when Plants is enabled, independent viewers, automatic media return, the fast menu path and ten-second menu expiry. Automated controller/Web tests cover automatic return, partial failures, outage retention/recovery, cached midnight/DST advancement and missing SD icons.
- [x] Deploy with rollback image `media-wall:before-solna-weather-20261007` and predeployment service/settings backup `.local/backups/solna-weather-20261007`. All deployed service/asset hashes match the workspace. Raw settings match the backup except requested weather defaults/location; original Portrait preference, source assignments and credentials are preserved. Panel status is ready.
- [x] Validation: 196 Python tests, 11 JavaScript suites and Compose checks pass. Web 375×812, 480×800, 800×480 and 1024×768 fit without page scrolling or horizontal overflow. Swedish/24-hour, English/12-hour, reduced motion and two independent viewers were inspected. All four panel rotations were read back and captured, then restored; final spacing/font fixes were captured in portrait and landscape. Repeated native menu command latency was 0 / 63 ms (broker-command observation, not physical touch), with expiry at 10.08 / 10.09 seconds. Warm-view SD PNG sets remained unchanged. Captures confirm visible controls, expiry without leaving Weather, and a clean media poster after MQTT return navigation.
- Evidence: `.local/runtime/solna-weather-20261007/deployment.json`, `browser-checks.json`, `orientations.json`, `preference-cache-check.json`, `menu-cache.json`, `live-weather-final.json`, verification scripts and panel/Web PNG captures. `.local/weather-python-checks-final.txt` records the full final Python run.
- [ ] Physical finger/touch acceptance, inverted touch mapping, hardware iPad acceptance and power/outage/playback-resume acceptance remain separate. API/MQTT navigation, rendered panel captures and browser emulation do not close these checks.


### 2026-10-07 — Left-side display menu and daily rain totals

- [x] Deployed shared vertical left navigation on Web and native Media, Plants and Weather; native Settings orientation/Back buttons also use the left edge. Media captions sit beside the rail while controls are visible, and return to their full width when hidden. Content fills the viewport with the menu hidden. Existing IDs/routing, the independent fast menu worker, ten-second expiry, four-entry JSON batches, 30-second idle cycling and weather-only colors remain.
- [x] Replaced the next-hour rain card with separate **Regn idag / Regn imorgon** (English: **Rain today / Rain tomorrow**) cards. Both use normalized daily precipitation in mm for the exact Stockholm calendar dates. Cached midnight/date advancement handles DST without a new HA request; missing data remains unavailable and zero remains `0.0 mm`. Native portrait uses three compact condition cards above two rain cards; landscape uses a wide wind card above paired humidity/UV and rain cards.
- [x] All **197 Python tests and 11 JavaScript suites** pass; Python compilation and Compose validation pass. Regression coverage includes exact daily rain dates through the 25-hour autumn DST day, cached midnight advancement, both languages, missing/zero precipitation and rejection of next-hour precipitation as a daily total. Existing menu bounds/overlap tests now check the left rail and adjacent captions.
- [x] Live Web checks/captures at **375×812, 480×800, 800×480 and 1024×768** show no weather viewport overflow. All six Media buttons are at x=12 in one left column; Media captions start alongside the rail. Plants/Weather share the same navigation. Browser viewport overrides were cleared.
- [x] Actual ESP32 captures verify portrait, landscape and both inverted layouts. Six menu checks across Weather (four rotations), Plants and Media measured **32–93 ms** to the broker reveal command and **10.032–10.094 seconds** to the expiry command. Panel property readback and subsequent captures independently verify hidden controls after expiry. Initial captures without applied-state readback were superseded by the `*-verified.png` captures; broker receipt alone is not rendering proof. Settings orientation labels and Back fit on the left, with no firmware change.
- [x] Deployed source files match the workspace; service is running with RestartCount=0. Display-authorized weather endpoint reports Solna, non-stale data and daily totals consistent with the cards (today 0.0 mm, tomorrow 7.3 mm at verification). Admin authentication alone correctly does not authorize the display-only endpoint. Saved settings equal the pre-change backup exactly; portrait preference is restored.
- [x] Evidence: `.local/runtime/left-menu-rain-20261007/` contains `python-tests.log`, `deploy.log`, `deployment.json`, `browser-checks.json`, `panel-checks.json`, `panel-checks-verified.log`, property diagnostics, browser screenshots and applied-state panel captures. Rollback image: `media-wall:before-left-menu-rain-20261007`; settings/source backup: `.local/backups/left-menu-rain-20261007/`.
- [ ] Physical finger-touch acceptance remains separate. No eligible media remained at the final check: Media navigation correctly fell back to Plants/Weather. Automatic media return passes regression coverage, but fresh physical playback-resume acceptance remains open.


### Unified menus, Web icon, documentation and private repository — 2026-10-08

- [x] Shared `service/display_menu.json` supplies ordered Media/Plants/Weather labels and native IDs to native rendering and the startup-loaded Web component. Current pages are disabled and marked with dark/teal styling. Native disabled-state selectors are verified against the pinned openHASP source and live property readback. Media navigation is applied immediately during service deployment without recreating its artwork object. Plants Settings follows visible tabs when pagination is unnecessary.
- [x] Preview and wall state expose shared service timings; Web defaults to ten-second expiry and fifteen-second source rotation, respects nondefault settings and keeps background polling independent. Native fast menu worker and four-entry creation/visibility batches remain. Plants-only native idle and Media-without-playback fallback now match Web; the thirty-second combined idle cycle and automatic media return retain regression coverage.
- [x] Admin preview selects saved-display source assignments and enabled pages, defaults to All sources, remembers the browser-local choice and keeps simulation media-only. Initial menus stay hidden. Optional `display_id` on `/api/preview` and authenticated `/api/weather?display_id=...` are covered for filtering, missing displays, independent selection, no settings mutation and Admin/display authorization. Credentials/coordinates remain server-side.
- [x] Original Web icon generated with built-in imagegen: master and prompt under `service/app_icons`, ICO 16/32/48 and PNG 16/32/180/192/512 exports. Fixed public asset routes, decoding/MIME/cache checks and all page icon references are verified. Apple Home Screen hardware acceptance remains separate.
- [x] README now covers private clone, example-file installation, development checks and platform builds. Menu guide includes curated Web/native screenshots. Weather docs describe Web/ESP32, immediate/30-minute section fetches, five-minute retries, thirty-five-minute staleness, six hours, five days and rain today/tomorrow. Operations/API/Windows guides link the same behavior; Markdown file links and UTF-8 text are checked.
- [x] All 202 Python tests and 11 JavaScript suites pass. A fresh private GitHub clone also passes all 202 Python tests, all 11 JavaScript suites, Markdown file-link checks and Compose validation after copying only example configuration. Live browser checks cover 360×740, 480×800, 800×480, 768×1024 and 1280×800, saved-display preview, hidden startup/expiry, blocked requests, reduced-motion icons and independent viewers; no browser errors. Captures inspected visually.
- [x] Actual panel captures and property readback cover portrait, landscape and both inverted orientations. Six initial expiry traces are 10.000–10.094 seconds; final Media/Plants/Weather reveal broker traces are 15–31 ms and expiry traces 10.062–10.109 seconds. All buttons are confirmed hidden after expiry. Final current-page colors/disabled states and unchanged settings are verified. These are browser, broker, native-property and capture checks, not optical or physical finger acceptance. No eligible real playback was available; automatic return is regression-tested and fresh playback remains open.
- [x] Deployment retains `media-wall:before-menu-parity-20261008`; ignored backup holds original service source, configuration and raw settings. Service assets match local source and settings match the pre-change snapshot. Evidence is under `.local/runtime/menu-parity-20261008`; secrets/raw settings/runtime captures stay ignored. Only curated documentation screenshots are included in Git.
- [x] Source is pushed to private GitHub `DrWize/media-wall` on `main`; repository privacy, remote origin/default branch and matching local/remote commit are verified. Explicit staging includes 314 source/documentation/asset files; index audit has zero credential matches. A fresh GitHub clone verifies build-output/private-file exclusions and passes the complete checks. Real configuration, credentials, `.local`, environments, caches, compiled installers and firmware outputs are excluded. Direct source selection and hands-on acceptance remain open.
