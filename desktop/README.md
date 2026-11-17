# Optional Windows viewer

Inherited WPF/WebView2 source is retained for later use. The primary target is the VM engine plus HA companion. No compiled installer or user profile was copied.

Build with scripts/Build-Desktop.ps1 and the .NET 10 SDK. The viewer uses WebView2 and display-only VM access. Native input, protocol launch, installation, DPI and uninstall acceptance remain separate from API/browser checks.


The local build helper publishes a self-contained win-x64 executable, runs its non-GUI self-test and copies it to ignored service/downloads/MediaWallDisplay-Setup.exe. The renamed executable opens its built-in per-user installer. No standalone Inno Setup compiler is needed. Building does not install the application. Docker permits only this exact generated executable in its runtime image; source bundles still exclude binaries. Admin shows download availability from authenticated status. Installation, WebView2 rendering and native/protocol acceptance remain user checks.
