# Media Wall Display for Windows

A frameless Windows x64 widget showing the existing display-only Web wall.
The application starts at 600 × 600, fits artwork without cropping, and saves
normal size, position and pin state separately for each server/display.

## Install and open

Build the installer with `scripts/Build-Desktop.ps1` or download it from your running Admin installation, then select **Install**. Compiled installers are not stored in Git.
The installer copies the application under your own Windows account and
registers the `mediawall://` launch link. It does not need an administrator
password. The bundled .NET runtime avoids a separate .NET installation;
Microsoft Edge WebView2 Evergreen Runtime is still required.

In Docker Admin, use **Open display window** on a display card. The first time,
select **Download Windows installer**, install it, then **Installed — open
display**. Allow the browser to open Media Wall Display. Each launch creates
a separate window. The Start menu shortcut reopens the last display.

Artwork uses the whole window; controls overlay it only after a click or touch.
Window controls disappear after two seconds of inactivity. Hold the left mouse
button and drag anywhere on the artwork or non-button content to move the widget;
a short click reveals display controls. Resize from an edge or corner. **Pin**
toggles always-on-top. Press **F11** or use the window button for fullscreen;
**Escape** restores the window. Fullscreen stays fixed while touch scrolling and
buttons keep their usual behavior. The arrow reconnects,
the dash minimizes, and the cross closes. The Web wall's Next/Auto controls remain
local to each window. If a saved monitor is unavailable, the widget is brought
back inside an available monitor's work area. Auto-start is not enabled.

## Access and updates

Admin sends a random one-use launch code that expires after 60 seconds. The
widget exchanges it for a display-only HttpOnly cookie. It cannot read or edit
Admin settings, control playback or issue MQTT commands. Navigation is limited
to the selected server/display; downloads and new browser windows are blocked.

WebView2 cookies live in `%LOCALAPPDATA%\MediaWallDisplay\WebView2`. Window
preferences contain server/display IDs and bounds, not access tokens or launch
codes. Restarting the widget preserves its display cookie. **Replace display
link** revokes access; reopen from Admin after replacement. HTTP remains
trusted-LAN traffic; use HTTPS for transport encryption.

Close widget windows before reinstalling. Remove the application through
Windows Installed apps; preferences and cookies are retained for reinstallation.
The initial installer is unsigned, so Windows may show its normal publisher or
SmartScreen prompt. No signing certificate is included.

## Build and verification

Use a .NET 10 SDK on Windows:

```powershell
.\scripts\Build-Desktop.ps1
```

The build publishes a self-contained, compressed x64 executable under
`desktop/artifacts/win-x64` and copies the installer to the Docker download
directory. The installer and application use the same binary; the installer
filename opens installation mode. Rebuild Docker after publishing to serve the
new package. The build runs `--self-test` to check URI restrictions and recovery
of off-screen window bounds without changing personal settings.

Automated native WebView2 checks cover actual rendered artwork, display-only
HTTP access, programmatic resize/fullscreen restore, pinning, saved preferences,
cookie reuse across process restarts and two simultaneous native processes.
They do not establish manual mouse dragging, edge-resize feel, keyboard handling
or multi-monitor DPI behavior. Those remain hands-on acceptance checks.

The display content uses the shared [left menu](../docs/display-menu.md), with Media/Plants/Weather navigation and service-configured expiry. The separate two-second window controls do not change that timer. See the [weather guide](../docs/idle-weather.md) for setup and refresh behavior.
