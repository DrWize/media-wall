# Optional Windows viewer

Media Wall Display is a Windows x64 desktop viewer for an existing Media Wall screen. It uses WebView2 and opens the screen with display-only access.

## Install and open a display

1. Sign in to Media Wall on the Windows computer you want to use. Select **Manage → Displays** and set up a screen if needed.
2. Go to **Maintenance → Advanced settings**. On the screen’s card, click **Open display window**. The first launch opens installation help. You can also open it from **Edit and options → Installation help**.
3. If the server offers the Windows installer, download and run it. Once installed, click **Installed — open display** in the same browser.

Starting with viewer 0.2.2, setup checks for the **.NET 10 Desktop Runtime for Windows x64**. If it is missing, setup opens Microsoft's download page. Install the Desktop Runtime once, then run setup again. Future viewer updates reuse it.

If the installer is unavailable or Windows does not open the viewer, select **Open in browser** on the display card. On a different computer, use the server’s network address. A link created at localhost or 127.0.0.1 points back to the computer that opens it.

## Resize and update the viewer

The window defaults to 2:3 portrait. Click **2:3** in the toolbar to switch to free resize or **Free** to lock the ratio again. The viewer remembers this choice per display. It shows its own version in the toolbar.

Open **Backups & updates → Windows viewer** to check the available installer version. Close the viewer, download and run the new installer, then open the same display again.

## Build the installer

On a Windows x64 development machine with the .NET 10 SDK, MSVC x64 build tools, and a Windows SDK, run this from the repository root:

~~~powershell
.\scripts\Build-Desktop.ps1
~~~

The helper builds the viewer with a shared .NET runtime dependency and bundles it into a native setup executable. It runs both self-tests and writes the installer and its SHA-256 checksum under `service/downloads/`.

Build the Docker image after generating the installer to make it available from the server. Docker includes only that specific generated executable. Native source release bundles exclude the installer. Advanced settings reports whether the running server can provide the download.

The build self-test covers security and window preferences. Windows installation, WebView2 rendering, DPI, protocol launch, and uninstall require separate acceptance on Windows.

See [onboarding](../docs/onboarding.md) for display setup and the [documentation index](../docs/README.md) for engine operation.
