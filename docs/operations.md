# Docker and panel operations

## Versions and dependencies

The local Docker image is tagged `media-wall:0.1.0`; its OCI version label
and `/api/auth/status` report `0.1.0`. This is a locally built image, not a published
registry release. Set `DISPLAY_IMAGE` to override the Compose image tag.
The Compose project is `media-wall`, shown as the group in Docker Desktop;
its container is `media-wall-display-service-1`. Storage deliberately retains
the existing volume name `docker_display-cache` so project renaming preserves
settings and credentials. Compose can warn that this volume was created by the
old `docker` project; it still reuses the same volume.
When releasing a new version, update `service/version.py`, the Dockerfile version
label and Compose's default tag together. `docker/Dockerfile` uses Python 3.12 and
`requirements-service.txt` pins its Python libraries. The deployed panel uses
the SD extension revision `sd-v1`; `config/build-lock.json` pins openHASP at
`e896407c5ecc81299b90ab0e0e9ba0d41dddc1ba` and its dependencies. The
local `.local/runtime/sd-build-manifest.json` records the verified flashed
binary hash. Keep that manifest with any rollback backup.

Media state, metadata and image downloads run in a separate background worker
with its own HTTP session. A bounded queue retains only the newest complete
snapshot; failed polls keep the last complete state. Display controls are checked
every 200 ms, independently of media polling, and the menu has its own timer.
Panel HTTP/SD work runs separately from the fast menu worker. Menu visibility updates use batches of at most four objects. Stale status follows the existing configured
threshold. An Admin worker restart waits for bounded in-flight provider work
to finish before starting a new worker against the same metadata cache.

## First installation

In a new installation, copy `config/display-service.example.yaml` to
`config/display-service.yaml` and `docker/.env.example` to `docker/.env`.
Fill in your own Home Assistant and MQTT connection values, media entities,
panel URL and distinct MQTT node. Then use the Compose build/start command below
and complete the administrator setup at port 8080 using the one-time startup
code. Subsequent configuration lives in the persistent Docker volume.
Do not copy example files over an existing installation's settings.

The image includes service code and dependencies only: personal YAML, environment
files and `.local` are excluded from the build context. The 2026-10-05 clean-start
check used only example files, empty temporary storage and a container with no
external network; setup/login and a simulated 480 × 800 PNG passed. Actual HA,
MQTT and physical-panel acceptance require your own connection settings.

Current Media Wall dependencies are the Home Assistant media players selected
in Admin's named music/video source pairs. The 2026-10-01 saved-settings
snapshot records:

| Named source | Music entity | Video entity |
| --- | --- | --- |
| Living room | `media_player.livingroom_arc` | `media_player.living_room` |
| HTPC | — | `media_player.plex_plex_htpc_for_windows_wize_4080` |

Check the current entity IDs with the authenticated `settings` command in
`docs/admin-api.md` before replacing a player; the persisted settings store
is authoritative after first import. Read-only Watercan is implemented as an opt-in panel/Web module; Weather is available on Web and ESP32 from the configured HA weather entity. See the [weather guide](idle-weather.md). See `docs/dashboard-inventory.md`.

## Upgrade and backup

1. Back up the ignored `docker/.env`, `config/display-service.yaml`, and the
   Compose volume `docker_display-cache`. The volume contains credentials,
   administrator data and settings backups; store the copy with restricted
   access. Back up the panel's configuration and retain the matching firmware
   binary/manifest before a firmware upgrade.
2. Run the service tests and Compose validation before deployment:

   ```powershell
   .\.venv\Scripts\python.exe -m unittest discover -s tests
   docker compose -f docker/compose.yml --env-file docker/.env config --quiet
   ```

3. Build and replace only the display service:

   ```powershell
   docker compose -f docker/compose.yml --env-file docker/.env up -d --build display-service
   ```

4. Check the container, authenticated preview and physical panel. A successful
   configuration import or migration keeps a timestamped backup under
   `/data/backups`. A settings write validates and backs up before its atomic
   replacement. Retain the pre-upgrade volume copy until the panel is checked.

For recovery, restore the backed-up volume and matching image/firmware, then
restart the display service. Panel firmware can also be reflashed over USB;
the verified SD firmware used COM4, an app-only write at `0x10000`, and flash
hash verification. Do not restore an old settings file over a newer schema
without the matching service image. The current schema is 2, with named source
pairs and per-display settings. First-run import reads the ignored YAML and
environment file; subsequent starts use `/data/settings.json`.

## Add another display

Give the panel a distinct openHASP MQTT node and reachable HTTP URL, then use
Admin Display settings or `display-set` from `docs/admin-api.md`. Assign all
named sources or a selected nonempty list. The worker fetches each source once
and keeps Next, Auto, menu timeout, artwork sizing and retry state per display.
Validate the new panel's physical orientation, touch and artwork before calling
the addition accepted. A failed panel has a 30-second retry delay while other
displays continue.

## Everyday use

The panel displays media and does not control playback. Tap artwork to show
metadata and controls; the menu hides after the shared timeout (ten seconds by default). **Next source** changes the
displayed eligible source, **Auto** toggles source rotation (15 seconds by default), and **Settings**
offers all four portrait/landscape orientations. Media/Plants/Weather share this timed left menu (ten seconds by default). In Plants, tap content to reveal the tabs and Settings;
Previous/Next appear when there are multiple plant views. Settings Back returns
to the current module. Admin and the authenticated browser preview are on
the Docker host's port 8080. Panel HTTP access and Admin are separate. Use
`capture` from the Admin API to inspect the actual panel image.

Native menu reveal, Settings and Back use a bounded queue serviced alongside
menu expiry, independently of panel HTTP and SD rendering. Reveal sends only
the visible page's controls, with buttons before metadata; expiry clears every
page's controls. JSON batches contain at most four entries and are queued in
order before waiting for acknowledgements. MQTT waits are at
most one second each, with a two-second deadline for the whole menu update.
A partially delivered reveal still expires; failed hides are retried. Panel
orientation reads use one-second connect and two-second read timeouts. Module
navigation and artwork changes still require their normal rendering work.


Native media metadata wraps inside fixed bounds and uses ellipses for overflow.
Confirmed playback without usable artwork remains visible as a title/channel
information card on both Web and ESP32 displays, including when every provider's
image download or decoding fails. The card states that artwork is unavailable;
it never reuses a previous title's poster. Failed providers retain the normal
30-second cooldown and can replace the card when they recover. YouTube on Apple TV uses its
reported app/title/channel and skips movie/TV metadata matching. When Home
Assistant supplies artwork again, the normal artwork path resumes. Existing
failed-download retries, pause expiry and idle behavior still apply.
For Prime Video series lacking a separate series-title field, explicit Swedish
`Säsong N, avsnitt N` or English `Season N, Episode N` artist text confirms that
the reported media title identifies the series. Existing series titles take
precedence, and TMDB matching still requires a unique title and any reported year.
TMDB-first uses TMDB, Plex when available, then player artwork through Home
Assistant. It does not create a direct Apple TV connection.
Swedish composed/decomposed characters are normalized before sending to the panel;
missing optional fields remain hidden. The idle message stays visible after the
menu hides. Playback resume clears it without opening controls. These text and
idle changes were deployed on 2026-10-06; brightness/sleep preferences and physical
pause/outage/touch acceptance remain open in section 4 of `TODO.md`.


If Home Assistant polling becomes stale, the native warning remains visible even
after the menu expires. Connectivity recovery restores current content without
reopening controls. Two service-to-HA connection-loss cycles while idle passed on
2026-10-06, recovering in 3.11 and 3.16 seconds without a service restart or saved
settings change. Retaining playing artwork/progress through an outage and direct
physical touch acceptance remain open; see the section 4 evidence in `TODO.md`.

Use the [display menu guide](display-menu.md) for shared controls and timers. Source and rebuild instructions are in [README](../README.md); compiled installers, secrets and runtime data are excluded from the private repository.
