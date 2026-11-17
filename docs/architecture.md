# Architecture

## Targets

The engine owns provider credentials, persistent settings, caches, artwork selection/fallbacks and display state. Docker is the primary development, testing and distribution option; native Proxmox LXC with systemd is the eventual production target, pending acceptance. Both use the same application. Application installation/update/rollback is in scope; Debian and Proxmox OS maintenance is not. A companion integration inside Home Assistant connects to the engine. The integration does not install/run the engine or duplicate TMDB/Plex logic.

```text
HA media players ---> Media Wall engine <--- TMDB / Plex
                              |
                state + artwork + shared renderer
                       /      |       \
               HA companion  Web/Windows  optional ESP32
                    |
               HA dashboard card

Optional HA Plants / HA Weather / built-in place weather ---> same engine
```

## Reuse

Keep service import paths and deployment layout so the baseline stays testable. Reuse providers/media/state, auth/display grants, caches, timing, viewer assets, systemd tools and optional native modules. `service/renderer.js` now mounts within an injected document/shadow root, accepts state/artwork transport and exposes cleanup. `wall.js` is the standalone bootstrap. The companion packages the same renderer; it bridges media state/artwork through HA WebSockets rather than root-relative engine URLs/display cookies. HA bonus modules remain deferred.

## HA companion

Runtime source is under custom_components/media_wall; workstream documentation is under integrations/home_assistant. The implemented UI config flow accepts a private display link and validates protocol version 1 and an installation/display identity. Store display grants on the HA backend; never put Admin/provider credentials in card configuration.

Expose a fixed allowlist of HA-authenticated state/artwork/interaction operations. Enforce assigned-source boundaries and revocation; reject arbitrary upstream URLs and cross-display access. Browser artwork must work through HA authentication, not a public proxy. Support multiple card instances with independent selection.

The first bridge allows media `state` and `artwork` only. `/api/companion/<display>/info|state|artwork` requires an explicit display bearer grant on every request; neither Admin cookies nor display cookies substitute for it. The HA browser uses authenticated WebSocket commands and blob artwork, never the grant. State selection/Next does not mutate settings. The stable installation identity is generated on migration/fresh setup and survives service/address changes.

Do not globally relax X-Frame-Options DENY, frame-ancestors none or SameSite Strict to embed the inherited page. Existing service routes alone are not a HA integration.

## New product model

- One HA connection initially.
- Homes/rooms organize devices, with suggested HA areas but no automatic HA area edits.
- Independently selectable players and confirmed TV-audio associations; migrate old source pairs.
- Displays reference home/room, explicit player selections, opt-in follow-room, content choices and clock preferences.
- Weather place records reference an HA entity or searched geographic place/provider/timezone. They are independent of homes and reused across displays.
- Persist setup progress with empty/disconnected first-run states; validate activation separately.

## Compatibility

Add explicit schema/version negotiation and migration. Preserve existing grants and unrelated settings on upgrades. New installations use empty private data and fresh identities. This repository is not a replacement deployment until fresh-install/bridge acceptance passes; do not assign existing production panel nodes to the new VM by default.

## Dependencies

Required: VM Python/runtime dependencies, HA/media players and a browser. Optional: TMDB/Plex, HA Plants/Weather, internet for built-in weather, MQTT/openHASP for ESP32, WebView2 for Windows. Node is a development-check dependency. HACS distributes the companion; an HA app/add-on is future packaging.
