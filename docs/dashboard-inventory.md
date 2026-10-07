# Watercan and additional dashboard inventory

Watercan is the first additional module, selected on 2026-10-05 and implemented
on 2026-10-06. It reads Home Assistant without changing dashboards, integrations,
thresholds, watering or lighting. Sara2 feature selection remains future work.

## Agreed row

**Plant image → Number → HA species name → Coloured status**

There is no moisture percentage or status dot. Status text is green for OK,
amber for all reported warnings and grey for Unavailable. Names/numbers are white.
Species falls back to the friendly name and then entity ID when absent.

## Automatic discovery and status

A background worker reads HA `/api/states` every ten seconds and discovers every
`plant.*` entity. All plants appear automatically; there is no fixed count or
manual moisture-sensor mapping. `plant.plant_N` keeps its existing number when
available. Other entities get the next unused number. Assignments persist in
private `/data/plant-numbers.json`, including temporarily missing plants.

Successful complete reads add/remove plants and update names/warnings. Failed or
malformed reads retain the last complete snapshot. Before the first success the
screen says Connecting to Home Assistant; thirty seconds without a success shows
Showing last known status and its timestamp. Old HA `last_updated` alone is not
used as a freshness signal.

Warnings come from HA's structured `problems` list, with individual status
attributes as fallback when the list is absent. No thresholds are recomputed.
A plant problem without readable details shows Warning. Unknown/unavailable
entities show Unavailable; null optional measurements do not create warnings.
All warnings are available: short messages combine; longer lists cycle every
five seconds. Single long panel warnings use native scrolling text.

## Displays

- ESP32 portrait: ten native rows per page, with 48 × 48 thumbnails, number,
  species name and coloured status. Landscape uses two columns of five.
- More than ten plants adds Previous/Next and a page indicator. Page selection
  is independent per panel and clamps when plants disappear.
- Page 3 holds Watercan; existing Media/Settings remain pages 1/2. Watercan is
  accessible from the media controls, with Media always available to return.
- Native property updates change only text/colour/visibility that changed;
  status changes do not upload new images. Names wrap/truncate within the row,
  while APIs retain complete names.
- Web/iPad uses HTML/CSS and the same normalized data, one column below 768 CSS
  pixels and two above. Lists scroll for additional plants; small phones wrap
  status below the name. Clients poll Docker every three seconds, not HA.
- Media fetching continues independently. Switching views preserves the selected
  media source and Auto setting. Disabling the module returns the viewer to Media.

## Photos and access

Docker fetches HA `entity_picture` photos, resizes them to 48 × 48 and caches by
URL/content version. Identical photos share their content/version. Unchanged URLs
are revalidated daily; changed URLs refresh automatically. Failed/missing photos
use a neutral placeholder with a retry cooldown. Photo fetching has a separate
session/thread and one latest pending batch, so it cannot block discovery.

Only requests to the configured HA origin receive its authorization header.
Redirects are handled explicitly and external destinations receive no HA token.
Browsers receive local thumbnail URLs, never source URLs or raw HA attributes.

Panel uploads are lazy for the viewed page. sd-v1 restricts allowed directories,
so the separate plant namespace is `/poster/plant-<digest>.png`, with
`/poster/plants-index.json`. It is excluded from the media cache's managed files.
Visible/pending photos are protected; the plant store caps its managed cache at
128 items and honours SD free-space reserves without deleting media/user files.
Internal flash is never a photo destination. No firmware update is needed.

## Admin and rollout

Edit a display and enable Show Watercan on this screen. The discovered-plant
preview uses the existing Admin login. Module selection persists as
`modules: [media, watercan]`; media-only remains the default. Watercan is an
additional read-only page, not a plant-only screen type. Hide/reorder, custom
photos, history and HA actions are deferred.

Display APIs require their existing display cookie and Watercan enabled on that
display. Admin APIs require an Admin session. Thumbnail entity IDs must belong
to the discovered snapshot. See `admin-api.md` for routes.

Physical acceptance of the Docker service remains the production-enable gate.
The code is packaged with existing module selections retained. Browser visual
checks, real iPad testing and physical panel font/touch/paging/recovery checks
remain separate from automated validation.

## Inventory and evidence

Authenticated HA discovery confirmed ten plants and actual photos (five shared
thumbnail versions) on 2026-10-06. Species include Pilea peperomioides, Hedera
helix, Sansevieria trifasciata, Stephanotis floribunda and Clusia rosea. At that
snapshot Plant 5 reported Low moisture; Plants 7, 8 and 9 reported High moisture.
These are dated observations, not current advice or recalculated warnings.

Sara2 currently has Home and Washer history views, with weather, sun/moon,
electricity price, washer information and light controls. Future selection should
remain incremental; existing cards are design inputs rather than selected ports.

Evidence: `.local/runtime/watercan-live-discovery-20261006.json`; the original
API-only inventory is `additional-dashboard-review-20261005.json`. Tests cover
0/1/10/11/25 plants, status/freshness, cache/security, both panel layouts,
independent pagination, Web-only operation and display access. The isolated
browser fixture is `watercan-browser-fixture-20261006.py`.
