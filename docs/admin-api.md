# Admin API and command-line client

The browser Admin page is a client of the authenticated JSON API. Configuration,
discovery, tests, and saves can all run without opening or clicking Admin. Use
these APIs for automation; use the browser when a visual check is wanted.

## Run commands

From the project directory:

```powershell
.\.venv\Scripts\python.exe -m service.admin_client settings
.\.venv\Scripts\python.exe -m service.admin_client players
.\.venv\Scripts\python.exe -m service.admin_client test home_assistant
.\.venv\Scripts\python.exe -m service.admin_client test mqtt
.\.venv\Scripts\python.exe -m service.admin_client source-set .local\source.json
.\.venv\Scripts\python.exe -m service.admin_client source-remove office
.\.venv\Scripts\python.exe -m service.admin_client display-set .local\display.json
.\.venv\Scripts\python.exe -m service.admin_client apply .local\settings-patch.json
.\.venv\Scripts\python.exe -m service.admin_client preview
.\.venv\Scripts\python.exe -m service.admin_client panels
.\.venv\Scripts\python.exe -m service.admin_client capture --panel 0 --output .local\panel.png
```

Commands print JSON to stdout and errors to stderr; success exits 0, failure exits
1. Output can be redirected to a file. Each authenticated invocation creates a
temporary session, supplies its CSRF token automatically, and logs out on exit.
Stored provider secrets and session tokens are not printed. `capture` writes PNG
bytes to the requested file. Reads, discovery, and tests do not save settings or
send display commands; successful saves apply settings and restart the worker.

The client uses the existing ignored `.local/admin-credentials.txt` if available.
It also accepts `--credentials-file path`, with either that URL/Username/Password
format or JSON containing `url`, `username`, and `password`. Alternatively use
`NOWPLAYING_URL`, `NOWPLAYING_USERNAME`, and `NOWPLAYING_PASSWORD`; the password
has no command-line argument. Interactive terminals can enter missing login
details; unattended commands fail if credentials are missing. Keep credential
and provider-token files under `.local`, which is ignored.

Global options precede the command:

```powershell
.\.venv\Scripts\python.exe -m service.admin_client --url http://localhost:8080 --timeout 60 settings
```

The same module ships in the Docker image. With credentials supplied through its
environment, it can also run as `python -m service.admin_client` inside the
display-service container. It talks to the running HTTP service, not directly to
the settings file.

## JSON inputs

`source-set source.json` creates a group or patches the existing group with the
same ID. Existing slots and artwork preferences are preserved when omitted.
Use `null` to clear a slot; at least one populated slot must remain. Other groups
retain their order. Creation appends the group.

Run configuration writes sequentially. Source creation/removal reads the current
list before saving the updated list, so overlapping writes should be avoided.

```json
{
  "id": "living-room",
  "label": "Living room",
  "music": {"entity": "media_player.livingroom_arc"},
  "video": {"entity": "media_player.living_room", "artwork_priority": "plex_first"}
}
```

`display-set display.json` accepts any subset of `name`, `url`, and `node`:

```json
{"name": "Living room display"}
```

`apply settings-patch.json` accepts `connections`, `display`, a complete `sources`
list, or the legacy `source` plus `source_id` edit. Use a patch rather than the
entire read-only `settings` response. A `sources` list replaces all groups; an
omitted list leaves them unchanged. Connection and display updates merge with
saved settings. Missing/blank replacement secrets preserve existing secrets.

```json
{
  "connections": {"plex": {"server_url": "http://192.168.1.15:32400"}},
  "display": {"name": "Living room display"}
}
```

To replace provider credentials, include `connections.home_assistant.token`,
`connections.mqtt.password`, `connections.plex.token`, or `connections.tmdb.token`
in a local patch file. Responses report configured/missing flags only. A Plex
token can be supplied directly, avoiding a new Plex browser authorization.
Otherwise `plex-start` prints a Plex authorization URL and PIN ID; after account
authorization on Plex, `plex-check <id>` checks completion. The Admin page is
not needed, but Plex account authorization still belongs to Plex.

`test home_assistant --file settings-patch.json` tests an unsaved connection
override. The file must contain a `connections` object. The saved settings and
worker remain unchanged. Tests return `{"ok": true, "message": "Connection successful"}`
or an HTTP error with a redacted message.

## HTTP contract

Use `http://localhost:8080` or the Docker host's published address as the API
origin. This is distinct from the physical ESP32 panel URL in display settings.

| Method and path | Input or purpose |
| --- | --- |
| GET `/api/auth/status` | Setup-required and authenticated state; authenticated sessions also receive CSRF. |
| POST `/api/auth/setup` | First run only: `{code, username, password}` using the one-time server setup code. |
| POST `/api/auth/login` | `{username, password}`; returns `csrf` and sets the session cookie. |
| POST `/api/auth/logout` | `{}`; invalidates the current session. |
| POST `/api/auth/password` | `{current_password, new_password}`; invalidates all sessions. |
| GET `/api/settings` | Redacted connections, `sources`, first-source compatibility alias, `displays`, and first-display compatibility alias `display`. |
| POST `/api/settings` | Settings patch; validates, backs up, saves, and applies. Returns `{ok, settings}`. |
| POST `/api/settings/media-players` | `{}` for saved HA credentials, or `{connection: {url, token}}` for unsaved discovery. |
| POST `/api/settings/test` | `{target, settings?}`; target is `home_assistant`, `mqtt`, `plex`, or `tmdb`. |
| POST `/api/plex/signin/start` | `{}`; returns `{id, auth_url}`. |
| POST `/api/plex/signin/status` | `{id}`; returns `{connected}` and saves an authorized token on completion. |
| GET `/api/panels` | Display IDs and names. |
| POST `/api/displays/<id>/launch` | `{}`; authenticated and CSRF-protected; returns `{code, expires_in: 60}` for a single-use display-only desktop handoff. |
| GET `/wall/launch/<code>` | Consumes the handoff, sets a display-only HttpOnly cookie and redirects to `/wall/<id>`. Expired/replayed/revoked codes return 403. |
| GET `/downloads/MediaWallDisplay-Setup.exe` | Authenticated installer download, streamed from the built package; 404 if no desktop package was built. |
| POST `/api/displays/<id>/reboot` | `{}` queues a reboot for that saved ESP32 panel. Returns HTTP 202; reconnect/redraw is retried after a 30-second startup window. Web displays are rejected. |
| POST `/api/service/restart` | `{}` requests a restart of the display worker with saved settings. Returns HTTP 202; reconnects HA/MQTT and redraws ESP32 panels. The web server stays available. |
| GET `/api/preview?kind=live&display_id=<id>` | Read-only saved-display preview; omit `display_id` for all sources. Returns configured modules, weather availability and shared menu/rotation timings. `kind=simulation` provides media fixtures. |
| GET `/api/weather?display_id=<id>` | Admin-authorized cached weather `{data, settings, location}` for a configured display. |
| GET `/api/wall/<id>/weather` | Display-cookie-authorized cached weather with the same shape; does not grant Admin access. |
| GET `/api/panel-capture?panel=0` | Read-only PNG capture from the physical panel. |
| GET `/api/artwork/original?kind=live&source=<id>` | Authenticated original artwork bytes. |

Admin APIs except login, setup, and auth status require the administrator session cookie. Display `/api/wall/` routes use their own display cookie. Fixed `/app-icons/` exports and shared menu assets are public and contain no private state.
Authenticated POSTs additionally require `X-CSRF-Token` from login or auth
status. Keep API-client cookies and CSRF in memory; do not copy them into logs.

Browser login cookies are host-only, `HttpOnly`, `SameSite=Strict` and expire
30 days after sign-in (`Max-Age=2592000`). Hashed session tokens persist in
`/data/sessions.json` across service/container restarts; requests do not extend
the absolute expiry. Logout revokes the current token. Password changes and
account reset invalidate saved sessions. `MEDIA_WALL_SECURE_COOKIE=1` enables
the HTTPS-only `Secure` flag for an HTTPS reverse proxy; do not enable it when
accessing the current LAN HTTP endpoint. Never trust client-supplied forwarded
headers to decide cookie security.

The Admin webpage exposes **Reboot ESP32** under the selected ESP32 display and
**Restart display worker** under Service. These actions use saved settings and
leave unsaved form edits intact. HTTP 202 confirms the request was accepted;
`GET /api/displays/status` tracks applying/retrying/ready. A panel reboot can
briefly interrupt display output. A worker restart restarts the media controller
inside the service, rather than the Docker container. Preview-only instances
return HTTP 503 because no worker is running.

Errors use 401 for missing/invalid authentication, 403 for invalid CSRF, 400 for
invalid settings/input, and 502 for connection/provider failure. Failed settings
validation or connection checks preserve the previous saved configuration.
Server APIs remain compatible with the browser UI; no alternate credential
store or permanent automation token is introduced.

Validation on 2026-10-01: 65 Python tests passed, including authenticated client
CRUD, secret redaction, logout, unsaved tests, preview, PNG capture and Plex
polling. The five client tests also passed after the Windows JSON-output fix.
Live headless reads, unchanged Save/apply, 80-player discovery and Home
Assistant/MQTT tests passed. The current display URL/node, source pairs and
provider preferences were retained. No Admin clicks were used.


## Additional screens and rooms

`GET /api/settings` returns the complete `displays` list. Submit
`{"displays": [...]}` to replace that list atomically, or use the CLI to merge
one screen by its MQTT node:

```powershell
.\.venv\Scripts\python.exe -m service.admin_client display-set bedroom.json
.\.venv\Scripts\python.exe -m service.admin_client display-remove bedroom
```

Example `bedroom.json` (replace the address and node with your actual panel):

```json
{
  "name": "Bedroom display",
  "node": "bedroom",
  "url": "http://192.168.1.51",
  "source_ids": ["living-room"]
}
```

Use another named source such as `bedroom` for that room's own players, or
reuse `living-room` on several screens. `source_ids: null` follows all named
sources, including sources added later; a nonempty list limits a screen to
those source IDs. Existing screens migrate to all sources without changing
panel addresses, MQTT nodes, or artwork preferences. Named sources are fetched
once per poll and reused across screens. Next, Auto, rotation and menu timers
are independent for each screen; sharing data does not synchronize controls.

Names, nodes and URLs must be unique per screen. Each physical panel needs its
own matching openHASP node. New/changed URLs are checked before saving, so the
panel must be reachable when adding it. An unavailable configured panel gets
a 30-second retry delay while other screens continue. At least one screen
must remain. A source referenced by a screen cannot be removed unless its
assignment is updated in the same settings patch. To change a node, use a full
`displays` patch; `display-set` identifies screens by their existing node.
`display` remains a compatibility patch for the first screen.


### Web-driven display setup

Each display has a stable `id` and `type` (`esp32` or `web`). Omitted type defaults to ESP32 for migration. Existing display IDs cannot change type; add a new screen instead. `source_ids: null` follows all current and future sources; an explicit list must contain at least one existing source. ESP32 records retain `url`, `node` and orientation profiles, and optionally accept `preferred_orientation: "portrait"`, `"landscape"`, `"portrait_inverted"`, `"landscape_inverted"` or `null` (keep current). Web records need no URL/node. MQTT is required and connection-tested only when ESP32 screens exist.

Authenticated `GET /api/displays/status` returns current display IDs mapped to `{state, updated_at}`. ESP32 states are `applying`, `ready` (panel requests/commands succeeded), or `retrying`; absence means no confirmation yet. This is separate from settings persistence and does not prove physical visual/touch acceptance.

Authenticated, CSRF-protected `POST /api/displays/<id>/link` returns `{path}` for a saved Web display. `POST /api/displays/<id>/replace-link` invalidates old display links/cookies. Opening the pairing path establishes a display-specific cookie and redirects to `/wall/<id>`. Display sessions can read only assigned media through `/api/wall/<id>/state` and `/api/wall/<id>/artwork`; they cannot read or write Admin settings. Artwork/provider credentials stay server-side. Use the server’s LAN origin for links opened on other devices.
# Watercan APIs — 2026-10-06

`GET /api/watercan` requires an administrator session and returns `plants`,
`last_success` (Unix seconds or null), `stale` and `connecting`.
Each plant contains `entity_id`, stable `number`, `name`, `available`,
`severity` (`ok`, `warning`, `unavailable`), `messages` and `thumbnail_version`.
No measurements, raw HA attributes, source image URLs or secrets are returned.

`GET /api/watercan/thumbnail?entity=plant.plant_1&v=<version>` returns a 48 × 48
PNG for a discovered plant, or 404. Missing source photos use a placeholder.

The display equivalents are `GET /api/wall/<display_id>/watercan` and
`GET /api/wall/<display_id>/plant-thumbnail?entity=<entity>&v=<version>`.
They require that display's cookie and `watercan` in its saved modules; disabled
modules and invalid/replaced cookies return 403. A display cookie grants no
administrator access. Thumbnail URLs cannot request arbitrary HA entities/URLs.

Display create/update and `/api/settings` accept `modules: ["media"]` or
`["media", "watercan"]`. Omitted modules retain existing/default media-only
behaviour. Changes use the existing Admin session/CSRF protection. No new
Home Assistant write or MQTT playback-control endpoints are added.


## Correlated performance totals

`GET /api/timings?category=totals&limit=200` reads persistent page/movie totals (Admin only). Additional categories are `movie`, `poster`, `plant`, `media`, and `all`; limits are bounded at 500. Total records include `operation_id`, `seconds`, `outcome`, display/origin, preparation/selection/render-report intervals and cache counters. Browser records also identify their instance. Outcomes are `ready`, `degraded`, `cancelled`, or `timed_out`.

`POST /api/operations` requires the Admin cookie and CSRF header. `POST /api/wall/<display-id>/operations` requires that display's cookie and rejects cross-site submissions. Both accept `operation_id` and `client_id` as 32 lowercase hexadecimal characters, with actions `page_start`, `observed`, `selected`, or `finish`. `page_start` is scoped to the requesting instance and requires Watercan enabled for display-cookie callers. `observed` attaches a movie target without marking it selected; `selected` marks actual presentation selection. Display assignments constrain accessible movie operations. `finish` accepts an outcome and finite nonnegative browser `seconds`, optional integer cache counters, and a preparation duration no greater than the browser duration. Responses contain `accepted`; unknown, late, duplicate or superseded reports return false. Display cookies cannot read log history or complete another instance's operation.

Public source snapshots carry an opaque `timing_operation` for detected movie/episode transitions. Watercan rows carry `thumbnail_status` (`pending`, `ready`, `placeholder`, `failed`) and an opaque `thumbnail_request` hash so readiness follows changed photo requests without exposing image addresses. Browser completion uploads bypass the regular telemetry batch. See `docs/timing.md` for the measurement boundaries.

See the [display menu guide](display-menu.md) and [weather guide](idle-weather.md) for interaction and independent timers.
