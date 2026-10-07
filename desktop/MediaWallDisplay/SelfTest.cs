using System;
using System.IO;

namespace MediaWallDisplay;

internal static class SelfTest
{
    public static int Run()
    {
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
        // Test mode does not write real widget preferences or access cookies.
        var serialized = System.Text.Json.JsonSerializer.Serialize(prefs);
        if (serialized.Contains(code) || serialized.Contains("launch/")) return 1;
        return 0;
    }
}
