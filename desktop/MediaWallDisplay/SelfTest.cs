using System;
using System.IO;

namespace MediaWallDisplay;

internal static class SelfTest
{
    public static int Run()
    {
        var icon = Installation.LoadIcon();
        if (icon.PixelWidth != 32 || icon.PixelHeight != 32) return 1;
        var code = new string('a', 43);
        var good = LaunchTarget.Parse("mediawall://launch?server=http%3A%2F%2Flocalhost%3A8080&display=fixture&code=" + code);
        if (good.InitialUri.AbsoluteUri != "http://localhost:8080/wall/launch/" + code
            || !good.AllowsNavigation("http://localhost:8080/wall/fixture")
            || good.AllowsNavigation("http://localhost:8080/admin")
            || good.AllowsNavigation("https://other.test/wall/fixture")) return 1;
        foreach (var invalid in new[] {
            "file:///C:/secret", "mediawall://launch?server=file%3A%2F%2F%2FC%3A%2F&display=x&code="+code,
            "mediawall://launch?server=http%3A%2F%2Fuser%3Apassword%40localhost&display=x&code="+code,
            "mediawall://launch?server=http%3A%2F%2Flocalhost%2Fadmin&display=x&code="+code,
            "mediawall://launch?server=http%3A%2F%2Flocalhost&display=..%2Fadmin&code="+code,
            "mediawall://launch?server=http%3A%2F%2Flocalhost&server=http%3A%2F%2Fother.test&display=x&code="+code })
        {
            try { LaunchTarget.Parse(invalid); return 1; } catch (ArgumentException) { }
        }
        var prefs = new WindowPreferences(good.Server.AbsoluteUri, good.Display, 99999, -99999, 600, 600);
        var bounds = prefs.VisibleBounds(1, 1);
        if (bounds.Width < 240 || bounds.Height < 240 || bounds.Left == 99999 || bounds.Top == -99999) return 1;
        var legacy = System.Text.Json.JsonSerializer.Deserialize<WindowPreferences>(
            """{"Server":"http://localhost:8080/","Display":"fixture","Width":600,"Height":600}""");
        if (legacy is null || legacy.FreeResize
            || new WindowPreferences(good.Server.AbsoluteUri, good.Display).FreeResize) return 1;
        foreach (var scale in new[] { 1.0, 1.5 })
        {
            var portrait = legacy.VisibleBounds(scale, scale);
            if (Math.Abs(portrait.Height - portrait.Width * 1.5) > 0.001) return 1;
        }
        var free = legacy with { FreeResize = true };
        var freeBounds = free.VisibleBounds(1, 1);
        if (freeBounds.Width != freeBounds.Height
            || System.Text.Json.JsonSerializer.Deserialize<WindowPreferences>(
                System.Text.Json.JsonSerializer.Serialize(free))?.FreeResize != true) return 1;
        foreach (var edge in Enum.GetValues<DisplayWindow.SizingEdge>())
        {
            var sizing = new DisplayWindow.SizingRect { Left = 10, Top = 20, Right = 530, Bottom = 620 };
            DisplayWindow.ConstrainSizing(ref sizing, edge, 240);
            var width = sizing.Right - sizing.Left;
            var height = sizing.Bottom - sizing.Top;
            if (width < 240 || Math.Abs(height - width * 1.5) > 0.5) return 1;
            var fromLeft = edge is DisplayWindow.SizingEdge.Left or DisplayWindow.SizingEdge.TopLeft
                or DisplayWindow.SizingEdge.BottomLeft;
            var fromTop = edge is DisplayWindow.SizingEdge.Top or DisplayWindow.SizingEdge.TopLeft
                or DisplayWindow.SizingEdge.TopRight;
            if ((fromLeft ? sizing.Right != 530 : sizing.Left != 10)
                || (fromTop ? sizing.Bottom != 620 : sizing.Top != 20)) return 1;
        }
        // Test mode does not write real widget preferences or access cookies.
        var serialized = System.Text.Json.JsonSerializer.Serialize(prefs);
        if (serialized.Contains(code) || serialized.Contains("launch/")) return 1;
        return 0;
    }
}
