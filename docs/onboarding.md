# English-only media-first onboarding

## Primary journey

1. Welcome: choose new-server guide or existing VM. Installing the HA companion is separate from installing the engine.
2. Connect: test VM/version and one HA connection. Discover players/areas/weather/plants; show credential guidance and actionable errors.
3. Organize: start with Home; suggest rooms from HA. Allow organizational homes/rooms, keep unmatched devices under Unassigned and do not change HA areas.
4. Players: independently enable several Sonos/Apple TVs per room. Show friendly names/type/state; unavailable players remain selectable.
5. TV audio: suggest TV/speaker associations, require confirmation and avoid duplicate TV-input audio without changing audio routing.
6. Artwork: offer skippable TMDB setup/test and Plex sign-in/server selection. Native art, recognized brand fallback, then playback information remain useful.
7. Display: name/home/room/type (HA dashboard, browser/tablet, Windows or ESP32). Ask for MQTT only for ESP32.
8. Content: Media by default; explicitly preselect enabled room players, allow others and opt-in follow-room. Multiple eligible players rotate every 15 seconds unless manual selection is chosen.
9. Preview/start: live or clearly labelled sample when idle. Show selected-player summary and target-specific open/add/pair steps. First success is a working media display.
10. Bonus offer: Weather/Plants after media success; Finish is equally available. Explicit weather-only/plant-only choices remain available when adding/editing another display.

## Bonuses

Weather selects a saved place, inline city search with region/country disambiguation, or an existing HA weather entity. Places are independent of homes. The display clock defaults to its home timezone (initially HA timezone); forecast hours use the destination timezone with a clear place label. Honolulu weather must not change a Home display's clock. Initial built-in provider: Open-Meteo with attribution, shared caching and applicable limits/terms.

Plants discovers HA plant entities, suggests room plants and allows a subset per display. Missing integrations get guidance, not fake data. Selected Weather/Plants alternate every 30 seconds while idle; a single idle page stays visible. Eligible media returns automatically. Information/controls expire after ten seconds by default.

## Usability

Setup labels/help/validation/errors are English only; no setup-language selector. Existing viewer localization is separate.

Persist progress; Back preserves non-secret choices. Credentials stay server-side and display only configured/missing status. Offer a specific next step on failures; optional feature failure never blocks media. Put technical/entity details under Customize.

Everyday navigation begins with Displays, Players and Artwork connections. Display editing begins with players; Weather/Plants are extras. Duplication copies content preferences but creates new identity/access. New players do not alter explicit selections; follow-room is opt-in.

## Acceptance

After VM/HA connection, a fresh user gets a useful preview without YAML/entity-ID editing. Cover several same-type players, independent displays, resumed setup, provider failure, idle/sample views, fresh duplicate identity, remote-weather/local-clock, migration and offline/recovery. Keep hardware acceptance separate from browser/API checks.

This is the agreed UX specification, not implemented new screens.
