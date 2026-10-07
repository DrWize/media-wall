# Display menu

The poster or selected page fills the screen. Click or tap once to show buttons on the **left**. Controls disappear after ten seconds by default. Every deliberate control interaction starts a fresh timeout; polling, artwork downloads and weather updates do not reopen the menu or extend its deadline.

## Navigation and controls

**Media → Plants → Weather** is the shared page order. Plants appears when Admin enables Watercan for that display; Weather appears when its weather entity is configured. The current page is marked and its navigation button is disabled. Admin's Watercan configuration name refers to the Plants page.

| Control | What it does |
| --- | --- |
| Media | Shows eligible assigned media, or the configured idle page when nothing is playing. |
| Plants | Opens plant status; Web viewers scroll through the list. |
| Weather | Opens full-screen conditions and forecasts. |
| Next source | Advances to the next eligible source assigned to this display. |
| Auto | Toggles automatic source rotation for this viewer, every 15 seconds by default. |
| Previous / Next | ESP32 Plants pagination; shown only for multiple pages. |
| Settings / Back | ESP32 orientation settings and return to the display. |
| Full screen | Web fullscreen where supported. On iPad, use Add to Home Screen. |

ESP32 settings support portrait, landscape and both inverted orientations. Native menu commands use the independent fast control path and batches of at most four objects. Weather colors apply only to Weather.

## Web, Windows and Admin preview

Saved Web/iPad displays and Windows display windows use the same menu. Each viewer keeps its own source selection and Auto state. They do not control playback.

Windows also has separate Move, Pin, reconnect, fullscreen, minimize and close controls, which disappear after two seconds. These window controls are independent of the display menu. See the [Windows guide](../desktop/README.md).

Admin preview uses the same left menu inside its canvas. Choose a saved **Display** in the sidebar to preview its assigned sources and enabled pages. **All sources** is the default for media testing. The choice is remembered in this browser; removed displays return to All sources with a notice. Simulation provides media examples and temporarily disables the display selector. Preview navigation never sends panel commands or changes saved settings. Sizing, export and physical capture remain sidebar tools; Full screen expands only the display canvas.

## Idle behavior and timers

Without eligible media, show Plants when enabled, otherwise Weather, otherwise an idle message. When both Plants and Weather are enabled, alternate every thirty seconds while the menu is closed. Eligible playback resumes automatically. Failed media polling retains the last complete state.

`overlay_seconds` and `source_rotation_seconds` are shared service settings imported from configuration. Defaults are 10 and 15 seconds. Updated timings apply to the next interaction or rotation, without resetting a currently open menu. Weather's thirty-minute fetch schedule is separate; see the [weather guide](idle-weather.md).

Direct source selection remains a separate [TODO](../TODO.md) item. Automated menu/capture checks do not establish physical finger-touch acceptance.

## Examples

Web/Admin preview with simulated media; its sidebar tools are outside this canvas:

![Left menu over simulated media](images/web-menu.png)

ESP32 Weather with the same page order and current-page highlight (captured panel output, not physical touch acceptance):

![ESP32 Weather left menu](images/panel-weather-menu.png)
