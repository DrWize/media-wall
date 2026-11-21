# Home Assistant companion

Status: first companion milestone implemented and tested against an isolated Home Assistant 2026.10.1 container. Dashboard/browser visual acceptance is still pending; no household Home Assistant was accessed.

The runtime source is under `custom_components/media_wall` at the repository root. It includes UI pairing, version negotiation, reconfigure/reauth flows, redacted diagnostics, unload and a media card using the engine's extracted renderer. Provider matching/artwork fallback remains in the engine.

The first milestone pairs one display per config entry. The private display link is stored only on the HA backend; the browser receives an entry ID, media state and PNG artwork over HA's authenticated WebSocket connection. Fixed operations are `state` and `artwork`; arbitrary upstream URLs and Admin access are unavailable. Next/Auto selection remains local to each card. Engine display-link replacement revokes companion access. No iframe or relaxed frame/cookie headers are used.

## Build a local runtime package

```powershell
.\.venv\Scripts\python.exe scripts/build-companion.py --release-id preview-local
```

Generated runtime and ZIP stay ignored under `.local/companion/`. The builder copies canonical `service/renderer.js`, menu specification/implementation/CSS, viewer CSS, markup and gear into the one runtime directory. These assets are not a separately maintained viewer. Install the built directory on a separately authorized clean HA target; the source directory alone lacks generated shared assets. The current tested minimum is HA 2026.10.1 (probatio config/WebSocket schemas).

In the clean HA target:

1. Add **Media Wall** through Settings â†’ Devices & services.
2. Paste the engine's private display link from **Displays â†’ Open display**. The engine address must be reachable from HA; replace a local-only hostname/address when necessary without changing the display ID/grant.
3. Add `/media-wall/media-wall-card.js` as a dashboard JavaScript module resource.
4. Add a **Media Wall** card and choose a paired display in its graphical editor. Add another integration entry for another display.

This package contains only the companion. It never installs the engine. HACS publication, metadata/license review, supported-version policy and real dashboard acceptance remain pending. Weather/Plants in the HA card are deferred; the standalone viewer retains its existing modules.

## Evidence

Engine HTTP tests cover display isolation, assigned-source artwork, revocation, bearer-only authentication and unchanged frame protections. A real isolated HA container accepted config flow/duplicate detection, state/PNG artwork, restart persistence, outage/reconnect, revoked links, reconfiguration and unload. Shared renderer tests cover independent roots, Auto/Next, retry, stale-image prevention and cleanup. Reauth UI, graphical card selection and actual browser rendering still need acceptance. See `docs/verification.md` and the helper `scripts/verify-ha-companion.py`.

See [architecture](../../docs/architecture.md), [onboarding](../../docs/onboarding.md) and [TODO](../../TODO.md). The source is hosted in the private DrWize/media-wall repository; HACS publication has not been performed.

Official references:
- https://hacs.dev/docs/publish/integration/
- https://hacs.xyz/docs/publish/start/
- https://developers.home-assistant.io/docs/config_entries_index/
- https://developers.home-assistant.io/docs/frontend/extending/websocket-api/
- https://developers.home-assistant.io/docs/frontend/custom-ui/custom-card/
