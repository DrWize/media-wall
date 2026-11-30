using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Windows;
using Forms = System.Windows.Forms;

namespace MediaWallDisplay;

internal sealed record WindowPreferences(string Server, string Display, double Left = 100, double Top = 100,
    double Width = 400, double Height = 600, bool Topmost = false, bool FreeResize = false)
{
    internal static string? TestRoot;
    public static string Root => TestRoot ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MediaWallDisplay");
    private static string Key(LaunchTarget target) => Convert.ToHexString(SHA256.HashData(
        Encoding.UTF8.GetBytes(target.Server.AbsoluteUri + "|" + target.Display)))[..24];
    public static string FileFor(LaunchTarget target) => Path.Combine(Root, "windows", Key(target) + ".json");
    public static WindowPreferences Load(LaunchTarget target)
    {
        try
        {
            var result = JsonSerializer.Deserialize<WindowPreferences>(File.ReadAllText(FileFor(target)));
            if (result is not null && result.Server == target.Server.AbsoluteUri && result.Display == target.Display)
                return result;
        }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException) { }
        return new(target.Server.AbsoluteUri, target.Display);
    }
    public static LaunchTarget? LastTarget()
    {
        try
        {
            var saved = JsonSerializer.Deserialize<WindowPreferences>(File.ReadAllText(Path.Combine(Root, "last-display.json")));
            return saved is null ? null : LaunchTarget.Create(saved.Server, saved.Display);
        }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException or ArgumentException) { return null; }
    }
    public void Save(LaunchTarget target)
    {
        Directory.CreateDirectory(Path.Combine(Root, "windows"));
        var text = JsonSerializer.Serialize(this);
        // Launch codes and access cookies never belong in window preferences.
        foreach (var path in new[] { FileFor(target), Path.Combine(Root, "last-display.json") })
        {
            File.WriteAllText(path + "." + Environment.ProcessId + ".tmp", text);
            File.Move(path + "." + Environment.ProcessId + ".tmp", path, true);
        }
    }
    public Rect VisibleBounds(double scaleX, double scaleY)
    {
        var width = double.IsFinite(Width) ? Math.Clamp(Width, 240, 4096) : 600;
        var height = double.IsFinite(Height) ? Math.Clamp(Height, 240, 4096) : 600;
        var left = double.IsFinite(Left) ? Left : 100;
        var top = double.IsFinite(Top) ? Top : 100;
        // Screen work areas are physical pixels; WPF window bounds use DIPs.
        var pixel = new System.Drawing.Rectangle((int)(left * scaleX), (int)(top * scaleY),
            (int)(width * scaleX), (int)(height * scaleY));
        var area = Forms.Screen.FromRectangle(pixel).WorkingArea;
        var work = new Rect(area.Left / scaleX, area.Top / scaleY, area.Width / scaleX, area.Height / scaleY);
        width = Math.Min(width, work.Width); height = Math.Min(height, work.Height);
        if (!FreeResize)
        {
            width = Math.Min(width, height * 2 / 3);
            height = width * 3 / 2;
        }
        return new Rect(Math.Clamp(left, work.Left, work.Right - width),
            Math.Clamp(top, work.Top, work.Bottom - height), width, height);
    }
}
