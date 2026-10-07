using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;

namespace MediaWallDisplay;

internal sealed record LaunchTarget(Uri Server, string Display, string? Code = null)
{
    public Uri DisplayUri => new(Server, "wall/" + Uri.EscapeDataString(Display));
    public Uri InitialUri => Code is null ? DisplayUri : new(Server, "wall/launch/" + Uri.EscapeDataString(Code));

    public static LaunchTarget Parse(string value)
    {
        if (!Uri.TryCreate(value, UriKind.Absolute, out var uri) || uri.Scheme != "mediawall"
            || uri.Host != "launch" || uri.AbsolutePath is not ("" or "/") || uri.Fragment.Length != 0
            || uri.UserInfo.Length != 0 || !uri.IsDefaultPort)
            throw new ArgumentException("Open a display from its card in Media Wall Admin.");
        var query = new Dictionary<string, string>(StringComparer.Ordinal);
        foreach (var pair in uri.Query.TrimStart('?').Split('&', StringSplitOptions.RemoveEmptyEntries))
        {
            var parts = pair.Split('=', 2);
            if (parts.Length != 2 || !query.TryAdd(Uri.UnescapeDataString(parts[0]), Uri.UnescapeDataString(parts[1])))
                throw new ArgumentException("Invalid display launch link.");
        }
        if (query.Count != 3 || !query.TryGetValue("server", out var server)
            || !query.TryGetValue("display", out var display) || !query.TryGetValue("code", out var code)
            || !Regex.IsMatch(code, @"^[A-Za-z0-9_-]{32,128}$"))
            throw new ArgumentException("Invalid display launch link.");
        return Create(server, display, code);
    }

    public static LaunchTarget Create(string server, string display, string? code = null)
    {
        if (!Uri.TryCreate(server, UriKind.Absolute, out var origin) || origin.Scheme is not ("http" or "https")
            || origin.UserInfo.Length != 0 || origin.AbsolutePath != "/" || origin.Query.Length != 0
            || origin.Fragment.Length != 0 || !Regex.IsMatch(display, @"^[A-Za-z0-9_-]{1,80}$"))
            throw new ArgumentException("Invalid Media Wall server or display.");
        return new LaunchTarget(origin, display, code);
    }

    public bool AllowsNavigation(string value)
    {
        if (!Uri.TryCreate(value, UriKind.Absolute, out var uri) || uri.UserInfo.Length != 0
            || uri.GetLeftPart(UriPartial.Authority) != Server.GetLeftPart(UriPartial.Authority)) return false;
        return uri.AbsolutePath == DisplayUri.AbsolutePath
            || (Code is not null && uri.AbsolutePath == InitialUri.AbsolutePath);
    }
}
