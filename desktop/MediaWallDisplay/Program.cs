using System;
using System.IO;
using System.Windows;

namespace MediaWallDisplay;

internal static class Program
{
    [STAThread]
    public static int Main(string[] args)
    {
        try
        {
            if (args.Length == 1 && args[0] == "--self-test") return SelfTest.Run();
            if ((args.Length == 4 && args[0] == "--smoke-test")
                || (args.Length == 5 && args[0] == "--smoke-resume"))
            {
                var resume = args[0] == "--smoke-resume";
                var testTarget = resume ? LaunchTarget.Create(args[1], args[2]) : LaunchTarget.Parse(args[1]);
                WindowPreferences.TestRoot = Path.GetFullPath(args[resume ? 3 : 2]);
                var smokeApp = new Application();
                var smokeWindow = new DisplayWindow(testTarget);
                smokeWindow.Loaded += async (_, _) =>
                {
                    try { await smokeWindow.SmokeTestAsync(Path.GetFullPath(args[resume ? 4 : 3])); smokeApp.Shutdown(0); }
                    catch (Exception) { smokeApp.Shutdown(1); }
                };
                return smokeApp.Run(smokeWindow);
            }
            if (args.Length == 1 && args[0] == "--uninstall") return Installation.Uninstall();
            if ((args.Length == 1 && args[0] == "--install")
                || (args.Length == 0 && Path.GetFileNameWithoutExtension(Environment.ProcessPath)
                    ?.EndsWith("-Setup", StringComparison.OrdinalIgnoreCase) == true))
                return new Application().Run(Installation.SetupWindow());
            var target = args.Length == 1 ? LaunchTarget.Parse(args[0])
                : args.Length == 0 ? WindowPreferences.LastTarget() : null;
            if (target is null)
            {
                MessageBox.Show("Open Media Wall Admin, choose a display card and select Open on this computer.", "Media Wall Display");
                return 0;
            }
            var app = new Application();
            return app.Run(new DisplayWindow(target));
        }
        catch (Exception)
        {
            // Never expose URI launch codes or WebView2 profile details.
            MessageBox.Show("The display could not open. Check WebView2 Runtime and open the display again from Admin.",
                "Media Wall Display", MessageBoxButton.OK, MessageBoxImage.Warning);
            return 1;
        }
    }
}
