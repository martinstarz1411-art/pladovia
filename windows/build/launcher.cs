// Start program of the portable edition: checks the Microsoft runtime, then starts the application itself.
// Without this check Windows would only show "Failed to load Python DLL".
// Compiled by build.py with the C# compiler that is part of Windows; the class Values is generated there.
using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;

static class Launcher
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int MessageBoxW(IntPtr owner, string text, string title, uint type);

    const uint YesNo = 4, Warning = 0x30, Error = 0x10, Foreground = 0x10000;
    const int Yes = 6;

    // 0 = good, 1 = too old, 2 = missing
    static int Runtime()
    {
        int state = 0;
        foreach (string name in new[] { "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll" })
        {
            string path = Path.Combine(Environment.SystemDirectory, name);
            if (!File.Exists(path))
                return 2;
            FileVersionInfo v = FileVersionInfo.GetVersionInfo(path);
            if (new Version(v.FileMajorPart, v.FileMinorPart, v.FileBuildPart, v.FilePrivatePart) < new Version(Values.Minimum))
                state = 1;
        }
        return state;
    }

    // everything after the program name, unchanged
    static string Arguments()
    {
        string line = Environment.CommandLine;
        int end = line.StartsWith("\"") ? line.IndexOf('"', 1) + 1 : line.IndexOf(' ');
        return end > 0 ? line.Substring(end).Trim() : "";
    }

    [STAThread]
    static int Main()
    {
        bool german = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "de";
        int state = Runtime();
        if (state > 0)
        {
            string text = german
                ? Values.Name + " braucht das kostenlose „Microsoft Visual C++ Redistributable (x64)“. "
                  + (state == 2 ? "Es fehlt auf diesem PC. Ohne diese Laufzeit startet das Programm nicht."
                                : "Auf diesem PC ist es zu alt.")
                  + "\n\nJetzt den offiziellen Download von Microsoft öffnen? Danach installieren und " + Values.Name + " neu starten.\n\n" + Values.Url
                : Values.Name + " needs the free \"Microsoft Visual C++ Redistributable (x64)\". "
                  + (state == 2 ? "It is missing on this PC. Without it the program does not start."
                                : "The version on this PC is too old.")
                  + "\n\nOpen the official Microsoft download now? Install it, then start " + Values.Name + " again.\n\n" + Values.Url;
            if (MessageBoxW(IntPtr.Zero, text, Values.Name, YesNo | Warning | Foreground) == Yes)
            {
                try { Process.Start(new ProcessStartInfo(Values.Url) { UseShellExecute = true }); }
                catch (Exception e) { MessageBoxW(IntPtr.Zero, Values.Url + "\n\n" + e.Message, Values.Name, Error | Foreground); }
                return 1;
            }
            if (state == 2)
                return 1;
        }
        string program = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, Values.Program);
        try
        {
            Process.Start(new ProcessStartInfo(program, Arguments()) { UseShellExecute = false });
            return 0;
        }
        catch (Exception e)
        {
            MessageBoxW(IntPtr.Zero, program + "\n\n" + e.Message, Values.Name, Error | Foreground);
            return 1;
        }
    }
}
