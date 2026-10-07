# Full-screen weather

Weather works on saved Web displays, the Windows widget and ESP32 panels. In Admin's screen editor, set **Idle weather entity** to an existing HA weather entity and set **Weather location name** to the forecast location. Leave the entity blank to disable Weather. Plants is optional.

The existing home forecast is `weather.forecast_home_2`, supplied by **Met.no through Home Assistant** and labelled **Solna**. The application reads current conditions and HA hourly/daily forecasts; it does not call a separate public weather API or move coordinates into browser code.

## What appears

The page fills the display with location, Stockholm clock/date, current temperature and condition, today's high/low, feels-like temperature when available, six upcoming hours and five forecast days including today when available. Details show wind/gusts, humidity, UV and **rain today / rain tomorrow** from daily forecasts. Missing values show a dash; zero remains zero. Units are Celsius, mm and m/s.

Portrait stacks the sections; landscape puts current conditions/details beside forecasts. Colors follow weather and cached day/night transitions. Web uses animated amCharts SVGs with static alternatives for reduced motion; ESP32 uses separately cached SD PNGs and native labels. Both retain amCharts CC BY 4.0 attribution. Unknown conditions use a neutral icon.

Admin's shared weather controls offer Swedish/English and 12/24-hour clocks, defaulting to Swedish and 24-hour. These settings affect weather pages; Admin's interface language stays unchanged. Screens store their own location label.

## Independent timers

| Timer | Behavior |
| --- | --- |
| Weather refresh | Fetch immediately at startup, then each current/hourly/daily section every 30 minutes. |
| Failed-section retry | Retry the failed section after 5 minutes; preserve successful sections. |
| Weather stale notice | Mark a section stale after 35 minutes without a successful fetch. Ordinary cached data is not stale after 3 minutes. |
| Clock and forecast advancement | Advance locally from cached data without another HA fetch. |
| Plants/Weather idle cycle | Alternate every 30 seconds when both are enabled; an open menu holds cycling. |
| Menu expiry | Shared service setting, 10 seconds by default. |
| Media Auto rotation | Shared service setting, 15 seconds by default. |

With no eligible assigned media, show Plants first when enabled, otherwise Weather. When only Plants is enabled, show Plants. Newly eligible media resumes on the next completed media update. A failed HA media poll retains the last complete state; it does not count as stopped playback. Confirmed pauses remain eligible for five minutes.

Tap to reveal the [left menu](display-menu.md). Selecting Media when nothing is eligible returns to the configured idle page. Manual Plants/Weather browsing remains available while media is already active.

## Access and outages

Display-authorized `/api/wall/<display_id>/weather` returns cached normalized data and presentation settings. Admin preview uses authenticated `/api/weather?display_id=<id>`. Tokens and coordinates stay server-side. Each entity is shared across displays, and no HA configuration or playback state is changed.

During an outage, retain successful sections with their update/stale status. On recovery, refresh the failed sections independently. Missing SD icons retain native text and retry asset preparation. Validation and panel captures are recorded in [TODO](../TODO.md); physical touch and playback observation remain separate acceptance checks.
