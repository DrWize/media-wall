using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shell;
using System.Windows.Threading;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;
using Forms = System.Windows.Forms;

namespace MediaWallDisplay;

internal sealed class DisplayWindow : Window
{
    private readonly LaunchTarget target;
    private readonly WebView2CompositionControl browser = new();
    private readonly Border toolbar;
    private readonly TextBlock message;
    private readonly Button pin;
    private readonly Button resizeMode;
    private bool freeResize;
    private readonly DispatcherTimer hide = new() { Interval = TimeSpan.FromSeconds(2) };
    private readonly DispatcherTimer retry = new() { Interval = TimeSpan.FromSeconds(5) };
    private bool fullscreen;
    private Rect restored;
    private bool pinned;
    private bool initialized;

    public DisplayWindow(LaunchTarget target)
    {
        this.target = target;
        Title = $"Media Wall Display {Installation.AppVersion}"; Width = 400; Height = 600; MinWidth = MinHeight = 240;
        Icon = Installation.LoadIcon();
        WindowStyle = WindowStyle.None; ResizeMode = ResizeMode.CanResize;
        Background = new SolidColorBrush(Color.FromRgb(8, 9, 11));
        WindowChrome.SetWindowChrome(this, new WindowChrome
        {
            CaptionHeight = 0, ResizeBorderThickness = new Thickness(7),
            GlassFrameThickness = new Thickness(0), CornerRadius = new CornerRadius(0), UseAeroCaptionButtons = false
        });
        var grid = new Grid(); Content = grid;
        grid.Children.Add(browser);
        message = new TextBlock
        {
            Text = "Connecting…", Foreground = Brushes.White, Background = Background,
            TextWrapping = TextWrapping.Wrap, Padding = new Thickness(24),
            HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center
        };
        grid.Children.Add(message);
        var controls = new WrapPanel { Orientation = Orientation.Horizontal };
        pin = AddButton(controls, "Pin", "Keep above other windows", () => { pinned = !pinned; Topmost = pinned; UpdatePin(); });
        resizeMode = AddButton(controls, "2:3", "Switch to free resize", ToggleAspectLock);
        AddButton(controls, "↻", "Reconnect", Reconnect);
        AddButton(controls, "□", "Fullscreen / restore (F11)", ToggleFullscreen);
        AddButton(controls, "—", "Minimize", () => WindowState = WindowState.Minimized);
        AddButton(controls, "×", "Close", Close);
        toolbar = new Border
        {
            Background = new SolidColorBrush(Color.FromArgb(235, 20, 22, 26)), CornerRadius = new CornerRadius(5),
            Child = controls, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Top,
            Margin = new Thickness(9), Visibility = Visibility.Collapsed
        };
        controls.Children.Add(new TextBlock
        {
            Text = Installation.AppVersion, ToolTip = "Media Wall Display version", Foreground = Brushes.White,
            VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(5, 0, 5, 0)
        });
        grid.Children.Add(toolbar);
        grid.PreviewMouseLeftButtonDown += (_, _) => RevealToolbar();
        grid.PreviewTouchDown += (_, _) => RevealToolbar();
        toolbar.MouseEnter += (_, _) => hide.Stop();
        toolbar.MouseLeave += (_, _) => hide.Start();
        hide.Tick += (_, _) => { if (!toolbar.IsMouseOver) toolbar.Visibility = Visibility.Collapsed; hide.Stop(); };
        retry.Tick += (_, _) => { if (initialized && browser.CoreWebView2 is not null) browser.CoreWebView2.Navigate(target.DisplayUri.AbsoluteUri); };
        Loaded += async (_, _) =>
        {
            var prefs = WindowPreferences.Load(target);
            var dpi = VisualTreeHelper.GetDpi(this);
            freeResize = prefs.FreeResize;
            UpdateAspectControl();
            ApplyBounds(prefs.VisibleBounds(dpi.DpiScaleX, dpi.DpiScaleY));
            Topmost = pinned = prefs.Topmost; UpdatePin();
            try
            {
                var profile = Path.Combine(WindowPreferences.Root, "WebView2");
                Directory.CreateDirectory(profile);
                var env = await CoreWebView2Environment.CreateAsync(userDataFolder: profile);
                await browser.EnsureCoreWebView2Async(env);
                var core = browser.CoreWebView2;
                core.Settings.AreDevToolsEnabled = false;
                core.Settings.AreDefaultContextMenusEnabled = false;
                core.Settings.IsStatusBarEnabled = false;
                core.Settings.IsPasswordAutosaveEnabled = false;
                core.Settings.IsGeneralAutofillEnabled = false;
                core.NewWindowRequested += (_, e) => e.Handled = true;
                core.DownloadStarting += (_, e) => e.Cancel = true;
                core.NavigationStarting += (_, e) => { if (!target.AllowsNavigation(e.Uri)) e.Cancel = true; };
                core.NavigationCompleted += (_, e) =>
                {
                    if (!e.IsSuccess)
                    {
                        message.Text = "Media Wall is unavailable. Retrying…"; message.Visibility = Visibility.Visible; retry.Start();
                    }
                    else
                    {
                        retry.Stop(); message.Visibility = Visibility.Collapsed;
                        if (e.HttpStatusCode == 403) { message.Text = "Open this display again from its card in Admin."; message.Visibility = Visibility.Visible; }
                    }
                };
                core.DocumentTitleChanged += (_, _) => Title = $"{core.DocumentTitle} · Media Wall Display {Installation.AppVersion}";
                core.ContainsFullScreenElementChanged += (_, _) => SetFullscreen(core.ContainsFullScreenElement);
                core.WebMessageReceived += (_, e) =>
                {
                    if (!target.AllowsNavigation(e.Source)) return;
                    try
                    {
                        switch (e.TryGetWebMessageAsString())
                        {
                            case "interact": RevealToolbar(); break;
                            case "drag": BeginContentDrag(); break;
                            case "fullscreen": ToggleFullscreen(); break;
                            case "escape": if (fullscreen) SetFullscreen(false); break;
                        }
                    }
                    catch (ArgumentException) { }
                };
                await core.AddScriptToExecuteOnDocumentCreatedAsync("""
                    let dragStart=null, suppressClick=false;
                    const interactive=target=>target.closest('button:not(#artwork),a,input,select,textarea,[contenteditable=true]');
                    document.addEventListener('pointerdown',e=>{
                      if(e.button!==0)return;
                      window.chrome.webview.postMessage('interact');
                      suppressClick=false;
                      dragStart=e.pointerType==='mouse'&&!interactive(e.target)?{x:e.screenX,y:e.screenY}:null;
                    },true);
                    document.addEventListener('pointermove',e=>{
                      if(!dragStart)return;
                      if(!(e.buttons&1)){dragStart=null;return;}
                      if(Math.hypot(e.screenX-dragStart.x,e.screenY-dragStart.y)<5)return;
                      dragStart=null;suppressClick=true;e.preventDefault();
                      window.chrome.webview.postMessage('drag');
                    },true);
                    document.addEventListener('pointerup',()=>{dragStart=null;},true);
                    document.addEventListener('pointercancel',()=>{dragStart=null;},true);
                    window.addEventListener('blur',()=>{dragStart=null;});
                    document.addEventListener('click',e=>{
                      if(suppressClick){suppressClick=false;e.preventDefault();e.stopImmediatePropagation();}
                    },true);
                    document.addEventListener('keydown',e=>{
                      if(e.key==='F11'){e.preventDefault();window.chrome.webview.postMessage('fullscreen');}
                      if(e.key==='Escape')window.chrome.webview.postMessage('escape');
                    });
                    """);
                initialized = true;
                core.Navigate(target.InitialUri.AbsoluteUri);
            }
            catch (Exception)
            {
                message.Text = "WebView2 could not start. Install Microsoft Edge WebView2 Runtime, then reopen the display.";
                RevealToolbar();
            }
        };
        PreviewKeyDown += (_, e) =>
        {
            if (browser.IsKeyboardFocusWithin) return; // The page forwards these keys once.
            if (e.Key == Key.F11) { ToggleFullscreen(); e.Handled = true; }
            else if (e.Key == Key.Escape && fullscreen) { SetFullscreen(false); e.Handled = true; }
        };
        Closing += (_, _) => SavePreferences();
        Closed += (_, _) => { retry.Stop(); hide.Stop(); browser.Dispose(); };
    }
    protected override void OnSourceInitialized(EventArgs e)
    {
        base.OnSourceInitialized(e);
        HwndSource.FromHwnd(new WindowInteropHelper(this).Handle).AddHook(HandleSizing);
    }

    private const int WmSizing = 0x0214;
    private const int WmSysCommand = 0x0112;
    private const int ScMaximize = 0xF030;

    [StructLayout(LayoutKind.Sequential)]
    internal struct SizingRect
    {
        public int Left, Top, Right, Bottom;
    }

    internal enum SizingEdge { Left = 1, Right, Top, TopLeft, TopRight, Bottom, BottomLeft, BottomRight }

    private IntPtr HandleSizing(IntPtr window, int message, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (freeResize || fullscreen) return IntPtr.Zero;
        if (message == WmSysCommand && (wParam.ToInt64() & 0xFFF0) == ScMaximize)
        {
            handled = true;
            return IntPtr.Zero;
        }

        if (message != WmSizing || WindowState != WindowState.Normal) return IntPtr.Zero;
        var edge = (SizingEdge)wParam.ToInt32();
        var dpi = VisualTreeHelper.GetDpi(this);
        var bounds = Marshal.PtrToStructure<SizingRect>(lParam);
        ConstrainSizing(ref bounds, edge, (int)Math.Ceiling(MinWidth * dpi.DpiScaleX));
        Marshal.StructureToPtr(bounds, lParam, false);
        handled = true;
        return new IntPtr(1);
    }

    internal static void ConstrainSizing(ref SizingRect bounds, SizingEdge edge, int minimumWidth)
    {
        var width = bounds.Right - bounds.Left;
        var height = bounds.Bottom - bounds.Top;
        // Project corner drags onto the 2:3 sizing line so either axis can drive the drag.
        var proposedWidth = edge switch
        {
            SizingEdge.Left or SizingEdge.Right => width,
            SizingEdge.Top or SizingEdge.Bottom => height * 2.0 / 3,
            _ => (4.0 * width + 6.0 * height) / 13
        };
        width = Math.Max(minimumWidth, (int)Math.Round(proposedWidth));
        height = (int)Math.Round(width * 1.5);
        if (edge is SizingEdge.Left or SizingEdge.TopLeft or SizingEdge.BottomLeft)
            bounds.Left = bounds.Right - width;
        else
            bounds.Right = bounds.Left + width;
        if (edge is SizingEdge.Top or SizingEdge.TopLeft or SizingEdge.TopRight)
            bounds.Top = bounds.Bottom - height;
        else
            bounds.Bottom = bounds.Top + height;
    }

    private void ToggleAspectLock()
    {
        freeResize = !freeResize;
        if (!freeResize)
        {
            if (WindowState != WindowState.Normal) WindowState = WindowState.Normal;
            var prefs = CapturePreferences();
            UpdateAspectControl();
            var dpi = VisualTreeHelper.GetDpi(this);
            ApplyBounds(prefs.VisibleBounds(dpi.DpiScaleX, dpi.DpiScaleY));
        }
        else
        {
            UpdateAspectControl();
        }
    }

    private void UpdateAspectControl()
    {
        MinWidth = freeResize ? 240 : 160;
        resizeMode.IsEnabled = !fullscreen;
        resizeMode.Content = freeResize ? "Free" : "2:3";
        resizeMode.ToolTip = freeResize ? "Lock to 2:3 portrait" : "Switch to free resize";
        System.Windows.Automation.AutomationProperties.SetName(resizeMode,
            freeResize ? "Free resize. Lock to 2:3 portrait" : "Locked to 2:3 portrait. Switch to free resize");
    }

    private static Button AddButton(Panel panel, string label, string tooltip, Action action)
    {
        var button = new Button { Content = label, ToolTip = tooltip, Padding = new Thickness(10, 6, 10, 6),
            Background = Brushes.Transparent, Foreground = Brushes.White, BorderThickness = new Thickness(0), Cursor = Cursors.Hand };
        button.Click += (_, _) => action(); panel.Children.Add(button); return button;
    }
    private void RevealToolbar()
    {
        toolbar.Visibility = Visibility.Visible; hide.Stop(); hide.Start();
    }
    [DllImport("user32.dll")] private static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] private static extern bool ReleaseCapture();
    [DllImport("user32.dll")] private static extern IntPtr SendMessage(IntPtr window, int message, IntPtr wParam, IntPtr lParam);
    private void BeginContentDrag()
    {
        // Use the Windows move loop after the page crosses its mouse threshold.
        // Touch remains available for scrolling; fullscreen stays fixed.
        if (fullscreen || WindowState != WindowState.Normal || (GetAsyncKeyState(1) & 0x8000) == 0) return;
        toolbar.Visibility = Visibility.Collapsed; hide.Stop();
        ReleaseCapture();
        SendMessage(new System.Windows.Interop.WindowInteropHelper(this).Handle, 0x0112,
            new IntPtr(0xF012), IntPtr.Zero); // WM_SYSCOMMAND, SC_MOVE | HTCAPTION
    }
    private void UpdatePin() { pin.Content = pinned ? "Pinned" : "Pin"; }
    private void ApplyBounds(Rect bounds) { Left = bounds.Left; Top = bounds.Top; Width = bounds.Width; Height = bounds.Height; }
    internal void ToggleFullscreen() => SetFullscreen(!fullscreen);
    internal void SetFullscreen(bool enabled)
    {
        if (fullscreen == enabled) return;
        if (enabled)
        {
            if (WindowState != WindowState.Normal) WindowState = WindowState.Normal;
            restored = new Rect(Left, Top, Width, Height);
            var dpi = VisualTreeHelper.GetDpi(this);
            var screen = Forms.Screen.FromHandle(new System.Windows.Interop.WindowInteropHelper(this).Handle).Bounds;
            fullscreen = true; ResizeMode = ResizeMode.NoResize;
            ApplyBounds(new Rect(screen.X / dpi.DpiScaleX, screen.Y / dpi.DpiScaleY,
                screen.Width / dpi.DpiScaleX, screen.Height / dpi.DpiScaleY));
        }
        else
        {
            fullscreen = false; ResizeMode = ResizeMode.CanResize; ApplyBounds(restored);
            if (browser.CoreWebView2?.ContainsFullScreenElement == true)
                _ = browser.CoreWebView2.ExecuteScriptAsync("document.exitFullscreen().catch(()=>{});");
        }
        UpdateAspectControl();
        RevealToolbar();
    }
    private void Reconnect()
    {
        if (!initialized) return;
        message.Text = "Connecting…"; message.Visibility = Visibility.Visible;
        browser.CoreWebView2.Navigate(target.DisplayUri.AbsoluteUri);
    }
    private WindowPreferences CapturePreferences()
    {
        var rect = fullscreen ? restored : WindowState == WindowState.Normal
            ? new Rect(Left, Top, Width, Height) : RestoreBounds;
        return new WindowPreferences(target.Server.AbsoluteUri, target.Display, rect.Left, rect.Top,
            rect.Width, rect.Height, pinned, freeResize);
    }

    private void SavePreferences()
    {
        try { CapturePreferences().Save(target); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    internal async Task SmokeTestAsync(string reportPath)
    {
        for (var i = 0; i < 100; i++)
        {
            if (initialized && browser.CoreWebView2.Source == target.DisplayUri.AbsoluteUri
                && await browser.CoreWebView2.ExecuteScriptAsync("Boolean(document.getElementById('image')?.naturalWidth)") == "true") break;
            if (i == 99) throw new InvalidOperationException("Display failed to render");
            await Task.Delay(200);
        }
        var isolation = "null";
        // ExecuteScriptAsync doesn't await arbitrary promise results. Use the
        // document to record fetch completion, then read the resulting object.
        await browser.CoreWebView2.ExecuteScriptAsync("""
            (async()=>{window.smokeResult={wall:(await fetch('/api/wall/'+location.pathname.split('/')[2]+'/state')).status,
              admin:(await fetch('/api/settings')).status};})()
            """);
        for (var i = 0; i < 50; i++)
        {
            isolation = await browser.CoreWebView2.ExecuteScriptAsync("window.smokeResult || null");
            if (isolation != "null") break;
            await Task.Delay(100);
        }
        using (var result = JsonDocument.Parse(isolation))
            if (result.RootElement.GetProperty("wall").GetInt32() != 200
                || result.RootElement.GetProperty("admin").GetInt32() != 401) throw new InvalidOperationException("Access isolation failed");
        if (freeResize) ToggleAspectLock();
        var portrait = CapturePreferences();
        SetFullscreen(true);
        SetFullscreen(false);
        if (freeResize || Math.Abs(Height - Width * 1.5) > 1
            || Math.Abs(Width - portrait.Width) > 1 || Math.Abs(Height - portrait.Height) > 1)
            throw new InvalidOperationException("Portrait restore failed");

        ToggleAspectLock();
        Width = 780; Height = 420; await Task.Delay(250);
        SetFullscreen(true);
        if (!fullscreen || ResizeMode != ResizeMode.NoResize) throw new InvalidOperationException("Fullscreen failed");
        SetFullscreen(false);
        if (fullscreen || Math.Abs(Width - 780) > 1 || Math.Abs(Height - 420) > 1)
            throw new InvalidOperationException("Restore failed");
        pinned = Topmost = true; UpdatePin();
        SavePreferences();
        var saved = WindowPreferences.Load(target);
        if (!saved.Topmost || !saved.FreeResize || Math.Abs(saved.Width - 780) > 1 || saved.Server.Contains("launch"))
            throw new InvalidOperationException("Preferences failed");
        Directory.CreateDirectory(Path.GetDirectoryName(reportPath)!);
        using (var output = File.Create(Path.ChangeExtension(reportPath, ".png")))
            await browser.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, output);
        RevealToolbar(); await Task.Delay(200);
        var bitmap = new RenderTargetBitmap((int)ActualWidth, (int)ActualHeight, 96, 96, PixelFormats.Pbgra32);
        bitmap.Render(this);
        var encoder = new PngBitmapEncoder(); encoder.Frames.Add(BitmapFrame.Create(bitmap));
        using (var output = File.Create(Path.ChangeExtension(reportPath, ".window.png"))) encoder.Save(output);
        File.WriteAllText(reportPath, JsonSerializer.Serialize(new { native_webview_rendered = true,
            display_only_access = true, resize = true, fullscreen_restore = true,
            always_on_top = saved.Topmost, preferences_saved = true, persistent_cookie_resume = target.Code is null,
            dimensions = new[] { Width, Height } }));
    }
}
