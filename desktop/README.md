# Optional Windows viewer

Inherited WPF/WebView2 source is retained for later use. The primary target is the VM engine plus HA companion. No compiled installer or user profile was copied.

Build with scripts/Build-Desktop.ps1 and the .NET 10 SDK. The viewer uses WebView2 and display-only VM access. Native input, protocol launch, installation, DPI and uninstall acceptance remain separate from API/browser checks.
