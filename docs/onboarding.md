# Media Wall setup and onboarding

Implemented web installation wizard and four permanent system tabs, English only. The engine runs on its own VM; the Home Assistant companion is a separate integration with its first media milestone implemented and clean-HA API acceptance recorded.

## Account and login

The first visit to /login asks for a username (at least three characters), password (at least ten characters), and password confirmation. The first successful account creation signs in the administrator and opens /setup. Account creation is atomic and unavailable once an administrator exists. Cross-site setup submissions are rejected.

Later logins open the four-tab system and resume the saved tab, including unfinished display edits. Existing accounts/settings are preserved. The local --reset-admin command removes the account and sessions, retaining connections, devices, displays and progress.

## 1. Base setup

Account creation comes first. This tab shows the administrator and service address, sets the first home's name/timezone and chooses a 12/24-hour clock. Explicit timezone choices survive HA discovery. Password changes require the current password and confirmation of the new password, then revoke all sessions. Advanced settings, backups and service diagnostics remain available after media setup.

## 2. Connections

Connect/test one HA server and discover individual media players, including Sonos and Apple TV. Read-only HA template requests supply room/manufacturer suggestions; a missing suggestion leaves manual organization available. Unavailable or missing known players remain selectable.

Optionally connect/test TMDB, sign in with Plex, and configure MQTT for ESP32. Skip is available. Optional provider failure does not block media. Credentials stay server-side; responses show configured/missing status. Next requires a successful HA connection test and at least one selected player.

## 3. Homes & rooms

Suggest rooms from HA and present them as room cards grouped by home. Each card shows the room's recognizable Apple TV, Sonos and other player names plus any media walls physically placed there. Manufacturer/model hints help distinguish similar devices; duplicate visible names prompt a clearer room-qualified name, while entity IDs remain under Device details. Add/rename organizational homes and rooms, edit device names/types and move devices. New, unmatched and legacy devices remain in a visible Unassigned section. Changes do not modify HA areas. Each home has a timezone, initially suggested from HA.

Explicitly confirm a TV/speaker association to suppress duplicate TV-input audio. This does not change audio routing. Inherited paired sources remain usable; when activated through the wizard they become individually selectable players, retaining artwork preferences and expanding old display assignments to their corresponding player identities.

## 4. Displays

The approved [add-screen design](add-screen-mockup.txt) is implemented as four screen setup steps: Name → Room → Media → Preview and create. Name and room are required; rooms can be created inline, and Add media wall on a room card starts with that physical room selected. Back, autosave and reload retain the draft and its screen setup step. Cancel abandons screen creation/editing without creating or applying a display.

Players on this screen is one explicit, deduplicated list. The Media step asks: “Play something the way you normally would. Start your favourite show or some music using your usual app and device. Leave it playing, then check Home Assistant.” Check what is playing scans the configured HA connection once, then asks “Is this the player you want to add?” Each reported stream has its own Yes, add this player action, with title, artist, app, player, room, state and native artwork when available. Nothing is added automatically. Confirming returns to the saved player list with Add another player; the selection follows the player across shows and apps and survives stopped playback.

The guided results include playing, paused and buffering media across all discovered rooms. Show other players or Choose a player manually opens the full list, including idle and unavailable players. Manual selection works without a successful scan and labels unchecked playback honestly. Check again refreshes the state; a failed scan clears old checked results, offers retry and retains selected players and manual selection. Checked manual results are grouped Players with media, Other available players and Offline or unavailable players. Old titles/artwork alone never indicate an active stream. Search matches player, room, app, title, artist and entity; expandable device details distinguish duplicate names. Excluded players require explicit inclusion in Connections. Native thumbnails use the existing authenticated proxy without exposing private URLs or credentials.

At least one player is required. Each display retains its independent explicit selection; adding/removing a selection does not change player types, room membership, other displays or TV/speaker associations. Follow-room remains opt-in under Screen settings. Existing Video/Music category metadata stays compatible internally, with new players categorized from their existing playback kind. Removing a player removes it from both legacy categories. Eligible media still rotates every 15 seconds; viewers retain manual player selection.

Browser/tablet is immediately usable. Windows requires a separately built installer and can use the web display meanwhile. The HA target pairs a display through the separately installed companion; its first media card uses the same renderer and browser acceptance remains pending. ESP32 requires a configured openHASP panel, MQTT and a successful panel connection test; physical acceptance remains separate.

The last step defaults to Browser/tablet and places timezone/follow-room controls under Screen settings. Live preview reads selected players/artwork through the shared media engine without starting panel/MQTT workers or saving a display; both live and labelled sample previews mount the shared viewer renderer. Create screen persists the display and supplies a private display link or target-specific instructions. Add another display creates a new identity/access link and preserves existing selections. After setup, all media walls appear as cards grouped by physical home and room; multiple walls in one room remain separate, and every card distinguishes Specific players from Follows room. Save screen preserves its identity, access link and optional Weather/Plants settings. Legacy displays without category metadata derive it internally from their existing playback kinds when edited; unassigned legacy displays remain visible and must choose a room to save through this flow.

## Progress and bonuses

All four tabs remain visible and clickable after setup. First-time navigation beyond Connections requires HA and at least one selected player. Back, Next and Save and exit guide installation; refresh, logout and server restart resume the saved tab. Existing three-stage progress maps to its corresponding tab without resetting it.

Autosave retains drafts. After setup, Save changes in Base setup, Connections or Homes & rooms applies player/organization changes and restarts the engine without creating a display. Room-following expands only displays that opted in; independent selections stay explicit. Disabling a display's last assigned player is rejected. Stage mismatches from another window return an actionable reload message. Apply/activation failures restore prior configuration.

After media success, offer Weather/Plants or Open dashboard. Weather chooses an existing HA weather entity and place label, with independent forecast and display-clock timezones. City search/Open-Meteo remains future work. Plants enables the existing shared plant overview; per-display plant subsets remain future work. No fake plants/weather are shown when HA entities are missing.

## Interfaces

Optional channel/app logos live in Connections. TV4 / TV4 Play is available immediately; the user chooses one JPG and saves it without renaming or editing URLs. Other observed app/channel identities are offered, with a custom exact name fallback. Uploads are server-validated JPGs (2 MB / 16 megapixel limits), stripped of metadata and stored privately outside source. They apply across displays. The engine attempts configured programme/provider/native artwork first, then a matching logo, then playback information. Exact app/channel identity controls the match; programme titles, player labels and substrings do not. TV4 and TV4 Play app-name aliases and an explicit TV4 channel share one slot. A service-only TV4 title is not a TMDB programme query.

Logo management has its own authenticated/CSRF-protected save/remove operations; it does not apply unrelated settings drafts. Native backups include logo files/index; the settings-only JSON export does not include uploaded image files.

- GET /api/auth/status includes onboarding_required; POST /api/auth/setup accepts username/password.
- GET/POST /api/onboarding reads/saves progress and the active tab; navigate, apply and edit_display actions reuse authenticated sessions and CSRF protection.
- POST /api/onboarding/discover reads HA suggestions; POST /api/onboarding/preview reads draft playback; GET /api/onboarding/artwork serves preview images.
- POST /api/onboarding/playback is an Admin/CSRF-protected read-only HA scan returning checked_at and discovered player entity/state/title/artist/app/has_artwork fields. GET /api/onboarding/playback/artwork?entity=... serves bounded native HA thumbnails to Admin sessions. External artwork and redirects do not receive HA credentials.
- GET /api/onboarding/viewer-template returns the shared viewer markup for the setup preview. Screen drafts add setup_step (1–4) and media_selections (video/music source ID lists); saved displays retain media_selections for compatibility while the UI and engine use the unique source_ids union. No new endpoint or wire format is needed for the guided picker. cancel_display abandons the draft. Legacy drafts/APIs remain compatible.
- GET /api/onboarding/extras lists available HA weather/plants after media completion.
- Display creation, links and extras reuse existing display APIs and display-only access boundaries.

HA references: [REST API](https://developers.home-assistant.io/docs/api/rest/) and [template functions](https://www.home-assistant.io/template-functions/).


### Managing screen extras

After creating a media screen, use Screen extras on its saved Displays page or in Edit screen. Advanced settings uses the same controls. Plants adds the whole Home Assistant plant overview. Weather lets you select an HA weather entity, place label and independent forecast timezone. Each feature shows Not added, Enabled or Disabled. Disable retains its setup; Enable restores it. Remove removes the feature from that screen (Weather also clears its entity/place label), without removing anything from Home Assistant. Saved-screen actions apply immediately; editor changes apply with Save screen.

Disabled extras are absent from viewer navigation and idle rotation. Legacy configured extras remain enabled unless explicitly disabled. Media assignments, display link and clock timezone are preserved.
