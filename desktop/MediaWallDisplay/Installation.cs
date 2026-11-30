using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media.Imaging;
using Microsoft.Win32;

namespace MediaWallDisplay;

internal static class Installation
{
    internal static string AppVersion => typeof(Installation).Assembly.GetName().Version!.ToString(3);
    internal static BitmapFrame LoadIcon()
    {
        var path = new Uri("/MediaWallDisplay;component/MediaWallIcon.png", UriKind.Relative);
        using var resource = Application.GetResourceStream(path).Stream;
        return BitmapFrame.Create(resource, BitmapCreateOptions.None, BitmapCacheOption.OnLoad);
    }

    private static string InstallDirectory => Path.Combine(WindowPreferences.Root, "app");
    private static string Executable => Path.Combine(InstallDirectory, "MediaWallDisplay.exe");
    private const string Protocol = @"Software\Classes\mediawall";
    private const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\MediaWallDisplay";
    private static string ShortcutPath => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.StartMenu), "Programs", "Media Wall Display.lnk");

    public static Window SetupWindow()
    {
        var window = new Window { Title = "Install Media Wall Display", Icon = LoadIcon(), Width = 470, Height = 250,
            ResizeMode = ResizeMode.NoResize, WindowStartupLocation = WindowStartupLocation.CenterScreen };
        var layout = new StackPanel { Margin = new Thickness(24) };
        var text = new TextBlock { Text = "Install for your Windows account. No administrator password is required.\n\nAfter installation, return to Admin and select Installed — open display.",
            TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 20) };
        var install = new Button { Content = "Install", Padding = new Thickness(16, 8, 16, 8), HorizontalAlignment = HorizontalAlignment.Right };
        install.Click += (_, _) =>
        {
            try { Install(Environment.ProcessPath!); window.Close(); }
            catch (Exception) { MessageBox.Show("Installation could not finish. Close existing Media Wall windows and try again.", "Media Wall Display"); }
        };
        layout.Children.Add(text); layout.Children.Add(install); window.Content = layout; return window;
    }

    private static void Install(string source)
    {
        Directory.CreateDirectory(InstallDirectory);
        if (!string.Equals(Path.GetFullPath(source), Executable, StringComparison.OrdinalIgnoreCase))
            File.Copy(source, Executable, true);
        using (var protocol = Registry.CurrentUser.CreateSubKey(Protocol))
        {
            protocol.SetValue("", "URL:Media Wall Display"); protocol.SetValue("URL Protocol", "");
            using var command = protocol.CreateSubKey(@"shell\open\command");
            command.SetValue("", $"\"{Executable}\" \"%1\"");
        }
        using (var uninstall = Registry.CurrentUser.CreateSubKey(UninstallKey))
        {
            uninstall.SetValue("DisplayName", "Media Wall Display"); uninstall.SetValue("DisplayVersion", AppVersion);
            uninstall.SetValue("Publisher", "Media Wall");
            uninstall.SetValue("DisplayIcon", $"\"{Executable}\",0");
            uninstall.SetValue("InstallLocation", InstallDirectory);
            uninstall.SetValue("UninstallString", $"\"{Executable}\" --uninstall");
            uninstall.SetValue("NoModify", 1); uninstall.SetValue("NoRepair", 1);
        }
        var shellType = Type.GetTypeFromProgID("WScript.Shell")!;
        dynamic shell = Activator.CreateInstance(shellType)!;
        dynamic shortcut = shell.CreateShortcut(ShortcutPath);
        shortcut.TargetPath = Executable; shortcut.WorkingDirectory = InstallDirectory;
        shortcut.IconLocation = Executable + ",0";
        shortcut.Description = "Open the last Media Wall display"; shortcut.Save();
        Marshal.FinalReleaseComObject(shortcut); Marshal.FinalReleaseComObject(shell);
        MessageBox.Show("Media Wall Display is installed. Return to Admin and select Installed — open display.", "Media Wall Display");
    }

    public static int Uninstall()
    {
        if (MessageBox.Show("Remove Media Wall Display? Window preferences and display cookies will be kept for reinstallation.",
            "Media Wall Display", MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes) return 0;
        Registry.CurrentUser.DeleteSubKeyTree(Protocol, false);
        Registry.CurrentUser.DeleteSubKeyTree(UninstallKey, false);
        File.Delete(ShortcutPath);
        // Remove exactly the installed executable once this process releases it.
        // Do not recursively delete the user profile or other local files.
        var quoted = Executable.Replace("'", "''");
        var script = $"Wait-Process -Id {Environment.ProcessId} -ErrorAction SilentlyContinue; Remove-Item -LiteralPath '{quoted}' -ErrorAction SilentlyContinue";
        Process.Start(new ProcessStartInfo("powershell.exe", "-NoProfile -NonInteractive -EncodedCommand "
            + Convert.ToBase64String(Encoding.Unicode.GetBytes(script))) { UseShellExecute = false, CreateNoWindow = true });
        return 0;
    }
}
