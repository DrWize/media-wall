# Performance timings

Open **Admin → Performance log** to see the newest 200 records, filter page/movie totals or individual poster/plant/media stages, refresh manually or update automatically every five seconds. Browser stage timings are uploaded in bounded batches; total completion reports upload immediately and appear alongside service timings with their origin shown. Display-cookie access can submit known timing events, but cannot read the Admin log.

The Docker service retains timestamped JSON lines in `/data/logs/timing.jsonl` on the existing `docker_display-cache` named volume. Rotation keeps one file and four backups of up to 5 MiB each (about 25 MiB total); the oldest records expire when the limit is reached. These files survive service restarts, image updates and container recreation. Removing the named volume removes the saved timings along with other service data. Docker also retains bounded container stdout through the `local` logging driver (three 10 MB files); those container logs are separate from the persistent Admin history.

The service also writes `[timing]` JSON records with elapsed `seconds` to Docker stdout:

```powershell
docker compose -f docker/compose.yml logs -f display-service | Select-String '\[timing\]'
```

Poster stages: `media.lookup` (HA/provider metadata), `poster.resolve` (candidate selection including fallback), `poster.download_decode`, `poster.web_cache_encode`, `poster.resize_encode`, `poster.sd_prepare`, `poster.panel_commands`, and `poster.sd_index`.

Older history may contain `poster.detected_to_web_ready` and `poster.detected_to_panel_submitted`. New movie/page totals replace these records and identify each playback transition independently of cached poster identity. Detection begins when the service observes playback, so time before that poll is not measured. Cached downloads do not produce `poster.download_decode` records.

Watercan stages: `plants.discovery_request`, `plants.discovery_to_status_ready`, `plant.thumbnail_download_resize` (including cache/placeholder flags), `plants.sd_prepare` (when SD work is needed), `plants.panel_commands`, and `plants.card_to_panel_submitted` (when the card changes or storage fails). These separate photo preparation from native text/property updates. Only actual photo requests produce `plant.thumbnail_download_resize` rows. Thumbnail fallback/retry is existing behavior; an `ok` thumbnail operation can return a cached image or placeholder.

In the browser developer console, `[timing]` records report `poster.browser_detected_to_load` / `poster.preview_detected_to_load`, `plants.browser_fetch`, `plants.browser_dom_render`, `plants.browser_fetch_to_dom`, `plants.browser_next_frame`, and `plant.browser_thumbnail_load`. Browser poster timings start when the page detects an artwork change and end at the image load/error event. DOM timings exclude thumbnail downloads; the next-frame record measures the animation-frame callback, not proof of completed paint. Browser and service timings use independent monotonic clocks and are not summed.

Individual panel-command stages end after submission; page/movie totals wait for the correlated firmware acknowledgement. Records include stage identifiers, durations and outcomes, never image URLs, tokens or exception text. Cached thumbnail lookups and unchanged poster resolution do not produce individual timing rows. Discovery polls remain visible; unchanged panel cards do not log rendering timings. Cache hits/misses are included in each operation total.

## Page and movie totals

Admin defaults to **Page and movie totals**. `plants.page_total` starts at Watercan navigation; `movie.total` starts when the service first detects a new movie or episode before provider enrichment. The operation ID follows the source and each independent display/browser instance. Changes of playback identity create a new operation even when the artwork is reused. Returning to the same movie does not repeatedly generate new movie totals.

Totals include preparation, waiting for source selection, render/report duration and cache counts. Browser page totals use the browser's monotonic navigation-to-ready interval; movie totals use the server's monotonic detection-to-report interval, including report travel time. Clocks on different machines are never subtracted. Cached browser counts refer to already loaded image elements, while service/panel counts refer to the image and SD caches. Counts cover distinct preparations within the operation, not repeated polls.

Browser readiness waits for the current plant snapshot and all required images, successful `decode()` promises and two animation-frame callbacks. Stale data, placeholders and image errors report `degraded`. Completion reports bypass the five-second batch. Multiple Web widget instances remain independent.

Operation reports retry transient network failures and HTTP 5xx responses at most twice, after 250 ms and 1 s, with a 3 s timeout per HTTP request. Retries preserve operation/client IDs and the original browser duration; completion still follows its start report. Authentication/input rejection is not retried. Existing server deduplication prevents duplicate totals if a response is lost after storage. Retry delivery time remains part of server movie totals, and the 30 s operation deadline still applies. These retries do not establish paint or optical readiness, nor prove the cause of the earlier post-restart Admin timeout.

ESP32 firmware `render_ack: 1` uses correlated `render_begin` / `render_commit` commands. Render/report duration includes decoder validation, the forced refresh and acknowledgement transport. Commit checks the active page and expected SD image decodes, forces a complete LVGL refresh and reports `render_complete` only after the last driver flush. The Waveshare RGB driver copies into its framebuffer and writes back the pixel cache synchronously; this confirms driver/framebuffer completion, not the exact optical scanout instant. MQTT delivery does not complete an operation. Screenshot-only refresh callbacks cannot manufacture a successful acknowledgement.

Operations expire after 30 seconds, and superseded operations or display-worker restarts are cancelled. Late or duplicate acknowledgements are ignored. Pending operations are memory-only and cannot report success after a process restart; previously completed history remains on the Docker volume. Manual Plants browsing remains open while media is already active. During automatic idle browsing, newly eligible media resumes. Source rotation follows the shared service setting.

## Native panel profiling

The profiling firmware adds `decode_us`, `refresh_us`, image count and free internal
RAM/PSRAM snapshots to the existing `render_complete` response. Decode timing
covers image validation. Older firmware independently opened and decoded each
image. Firmware reporting `image_check: cached_full_decode` reads the SD header
afresh and acquires LVGL's decoded image cache; only cache misses decompress and
convert the PNG. The decoded buffer must exist without a decoder error and match
the current header dimensions. SD PNG paths are immutable through the verified
upload API. Image validation remains separate from the forced LVGL refresh. Refresh timing includes any rendering decodes/cache work and
ends at the synchronous driver flush, not physical LCD scanout.

Memory is sampled before decoding, while each decoded image is open, and after
refresh. The smallest sampled free value during open describes the retained
decoded buffer; it does not measure the transient allocation peak inside PNG
decompression. Values are bytes, timings are microseconds. Diagnostic fields do
not change page/movie completion rules.

`scripts/profile-panel.py` uses the private settings file and writes a redacted
JSON report plus Media/Settings/Watercan captures. Stop the regular display worker
for the measurement so its render IDs cannot overlap the probe; restart it in a
`finally` block. Run the probe in a temporary container on the same Docker network
with the settings volume mounted read-only. It changes only the active native
page and restores that page on exit. Command readback measures an MQTT request
and response, not finger-to-display latency. Existing SD artwork and photos are
required for meaningful image measurements.

### Baseline on 2026-10-06

Waveshare ESP32-S3-Touch-LCD-7, pinned openHASP `e896407`, 480 × 800
portrait. Three samples per workload, with the regular worker stopped. These
are medians from the actual displayed poster and loaded ten-row plant page:

| Workload | Distinct images | Preflight decode | Forced refresh | MQTT readback |
| --- | ---: | ---: | ---: | ---: |
| Media poster | 1 | 1603 ms | 155 ms | 49 ms |
| Settings | 0 | 0 ms | 105 ms | 56 ms |
| Watercan | 5 | 271 ms | 125 ms | 59 ms |

The loaded panel reported 72.42 KiB free internal heap and 5.67 MiB free
PSRAM before and after this short run. The smallest observed free PSRAM
while the poster decoder was open was 4,414,295 bytes (about 4.21 MiB).
This is a baseline for future interface work, not a long-duration leak test
or proof of physical touch latency. Report and captures:
`.local/runtime/foundation-profile-20261006.json` and matching PNGs.


### Panel HTTP address reuse — 2026-10-06

The worker now caches HTTP panel DNS results for five minutes, shared across
worker sessions. It connects to the resolved address with the original Host
header. A connection failure invalidates the entry for the next existing retry;
requests that write SD data or change orientation are never automatically
replayed. Saved URLs remain unchanged; HTTPS keeps normal certificate handling.

The initial `.local` lookup still took 4.0197 seconds. Subsequent SD-status
requests took 11–15 ms, compared with approximately four seconds per request
before deployment. A verified copy of actual 521,697-byte artwork uploaded in
1.6397 seconds and committed in 0.7142 seconds; byte readback passed and the
probe files were removed. Live `poster.sd_prepare` recorded 2.563 seconds after
deployment. SD timing excludes later decode/refresh and optical panel acceptance.
Evidence: `.local/runtime/esp32-menu-dns-verification-20261006.json` and
`esp32-menu-dns-final-status-20261006.json`.


### Reuse decoded artwork during confirmation — 2026-10-06

The deployed app-only firmware now validates through LVGL's image cache rather
than independently decoding an image that drawing already decoded. A fresh
header read rejects a removed/unreadable file even when its pixels remain cached.
A cache miss still fully decodes the PNG; truncated image payloads are rejected.
The active-page, operation-ID, degraded-state and final-driver-flush checks remain.

Controlled measurements on the same Mad Men poster, normal worker stopped:

| Stage | Before | After, warm cache |
| --- | ---: | ---: |
| Confirmation image check | 763.885 ms (3 samples) | 29.803 ms (5 samples) |
| Forced refresh | 152.799 ms | 154.057 ms |
| Confirmation MQTT round trip | 998.299 ms | 261.530 ms |

Cold acquisition still takes about 792–793 ms for this poster. This is an
optimization of confirmation, not a CPU-speed increase or a fresh playback-to-
display total. The retained PSRAM remained about 5.71 MiB free during the short
check; this is not a memory soak test. The normal post-restart Mad Men panel total
was 10.4124 s, including 5.1135 s preparation and the initial cold DNS lookup;
confirmation wait was 0.6914 s. It is not directly comparable with the earlier
fresh-title sample. The living-room browser was ready, while an already-open
Admin preview failed to submit readiness after the restart and timed out.

Live checks pass for missing images, deleted-but-cached images, valid-header
truncated PNGs, wrong pages, mismatched IDs, duplicate commits and subsequent
valid recovery. Actual panel captures show the poster. The intentional 100 ms
cover plus 850 ms settle delays remain; reducing them needs redraw acceptance.
Index writes take about 0.16–0.20 s while idle, versus longer samples while image
rendering competes for the panel. Verified index persistence is retained.

Evidence: `.local/runtime/remaining-baseline-20261006/`,
`.local/runtime/render-cache-after-20261006/`,
`render-cache-firmware-20261006.json` and `render-cache-service-check-20261006.json`.
Rollback app/backup: `.local/backups/render-cache-20261006/`.
