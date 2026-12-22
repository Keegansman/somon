using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("SOMON")]
[assembly: AssemblyProduct("SOMON")]
[assembly: AssemblyCompany("Setup Pro")]
[assembly: AssemblyVersion("1.7.0.0")]
[assembly: AssemblyFileVersion("1.7.0.0")]
[assembly: AssemblyInformationalVersion("1.7.0")]

static class CoachWindow
{
    [STAThread]
    static void Main(string[] args)
    {
        NativeFrame.EnableMonitorDpi();
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if (args.Length == 0) { LaunchBackend(); return; }
        Uri target;
        string profile;
        if (args.Length != 3 || args[0] != "--window" ||
                !TryTarget(args[1], out target) || !TryProfile(args[2], out profile))
        {
            ShowError("Abra o Setup Coach pelo atalho do aplicativo.");
            return;
        }
        // The installer detects this public mutex while any native window exists.
        using (Mutex installedApp = new Mutex(false, @"Local\SetupCoach.Desktop"))
        {
            string identity, updateIdentity;
            using (SHA256 hash = SHA256.Create())
            {
                identity = BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(
                    profile.ToUpperInvariant() + "\n" + target.AbsoluteUri))).Replace("-", "");
                updateIdentity = BitConverter.ToString(hash.ComputeHash(Encoding.ASCII.GetBytes(
                    target.Fragment.Substring("#token=".Length)))).Replace("-", "");
            }
            bool created;
            using (Mutex mutex = new Mutex(true, @"Local\SetupCoach.Window." + identity, out created))
            {
                string eventName = @"Local\SetupCoach.Show." + identity;
                if (!created)
                {
                    for (int attempt = 0; attempt < 20; attempt++)
                    {
                        try
                        {
                            using (EventWaitHandle signal = EventWaitHandle.OpenExisting(eventName))
                                signal.Set();
                            return;
                        }
                        catch (WaitHandleCannotBeOpenedException) { Thread.Sleep(50); }
                    }
                    return;
                }
                try
                {
                    using (EventWaitHandle signal = new EventWaitHandle(false,
                            EventResetMode.AutoReset, eventName))
                    using (EventWaitHandle update = new EventWaitHandle(false,
                            EventResetMode.ManualReset, @"Local\SetupCoach.Update." + updateIdentity))
                    using (CoachForm window = new CoachForm(target, profile, signal, update))
                        Application.Run(window);
                }
                finally { mutex.ReleaseMutex(); }
            }
        }
    }

    static void LaunchBackend()
    {
        try
        {
            string root = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, ".."));
            string python = Path.Combine(root, "runtime", "pythonw.exe");
            string script = Path.Combine(root, "server.py");
            if (!File.Exists(python) || !File.Exists(script)) throw new IOException();
            string arguments = "-B \"" + script + "\" --desktop";
            string channelMarker = Path.Combine(root, "BUILD_CHANNEL.txt");
            string isolatedProfile = null;
            if (File.Exists(channelMarker))
            {
                string channel = File.ReadAllText(channelMarker);
                if (channel.StartsWith("CANAL: RC1 PESSOAL", StringComparison.Ordinal))
                    isolatedProfile = "SetupCoach-RC1";
                else if (channel.StartsWith("CANAL: ESTAVEL PESSOAL", StringComparison.Ordinal))
                    isolatedProfile = "SetupCoach-0.22.0";
            }
            if (isolatedProfile != null)
            {
                string isolatedData = Path.Combine(Environment.GetFolderPath(
                    Environment.SpecialFolder.LocalApplicationData), isolatedProfile);
                arguments += " --data-dir \"" + isolatedData + "\"";
            }
            using (Process backend = Process.Start(new ProcessStartInfo(python, arguments) {
                UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = root
            }))
            {
                backend.WaitForExit();
                if (backend.ExitCode != 0)
                {
                    LogStartup("Servidor encerrado com código " + backend.ExitCode + ".");
                    ShowError("O servidor local não conseguiu iniciar ou foi interrompido. Consulte " + StartupLogPath() + ".");
                }
            }
        }
        catch (Exception error)
        {
            LogStartup("Falha ao abrir o runtime (" + error.GetType().Name + ").");
            ShowError("Não foi possível abrir o servidor local. Verifique runtime\\pythonw.exe e server.py. Log: " + StartupLogPath() + ".");
        }
    }

    static string StartupLogPath()
    {
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "SetupCoach-Logs", "desktop-startup.log");
    }

    internal static void LogStartup(string message)
    {
        try
        {
            string path = StartupLogPath();
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            File.AppendAllText(path, DateTimeOffset.Now.ToString("o") + " " + message + Environment.NewLine, Encoding.UTF8);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    internal static bool TryTarget(string value, out Uri target)
    {
        target = null;
        return value != null && Regex.IsMatch(value,
            @"\Ahttp://127\.0\.0\.1:[1-9][0-9]{0,4}/#token=[A-Za-z0-9_-]{43}\z") &&
            Uri.TryCreate(value, UriKind.Absolute, out target) &&
            target.Scheme == "http" && target.Host == "127.0.0.1" &&
            target.Port > 0 && target.Port <= 65535 && target.UserInfo.Length == 0 &&
            target.AbsolutePath == "/" && target.Query.Length == 0 &&
            Regex.IsMatch(target.Fragment, @"\A#token=[A-Za-z0-9_-]{43}\z");
    }

    internal static bool TryProfile(string value, out string profile)
    {
        profile = null;
        try
        {
            if (String.IsNullOrWhiteSpace(value) || !Path.IsPathRooted(value) || value.StartsWith(@"\\"))
                return false;
            string drive = Path.GetPathRoot(value);
            if (drive.Length != 3 || drive[1] != ':' || (drive[2] != '\\' && drive[2] != '/'))
                return false;
            profile = Path.GetFullPath(value);
            DirectoryInfo part = new DirectoryInfo(profile);
            while (part != null)
            {
                if (part.Exists && (part.Attributes & FileAttributes.ReparsePoint) != 0) return false;
                part = part.Parent;
            }
            if (File.Exists(profile)) return false;
            Directory.CreateDirectory(profile);
            return true;
        }
        catch { profile = null; return false; }
    }

    internal static void ShowError(string message)
    {
        MessageBox.Show(message, "Setup Coach", MessageBoxButtons.OK, MessageBoxIcon.Information);
    }
}

enum CloseChoice { Cancel, Tray, Exit }

static class CloseChoiceDialog
{
    internal static CloseChoice Show(IWin32Window owner)
    {
        using (Form dialog = new Form())
        using (Panel body = new Panel())
        using (Label title = new Label())
        using (Label description = new Label())
        using (Button tray = new Button())
        using (Button exit = new Button())
        using (Button cancel = new Button())
        {
            dialog.Text = "Fechar Setup Coach";
            dialog.FormBorderStyle = FormBorderStyle.None;
            dialog.StartPosition = FormStartPosition.CenterParent;
            dialog.ClientSize = new Size(560, 270);
            dialog.MinimizeBox = false; dialog.MaximizeBox = false; dialog.ShowInTaskbar = false;
            dialog.BackColor = Color.FromArgb(10, 13, 18); dialog.ForeColor = Color.FromArgb(245, 247, 250);
            dialog.Padding = new Padding(1); body.Dock = DockStyle.Fill; body.Padding = new Padding(28, 76, 28, 22); body.BackColor = dialog.BackColor;
            Panel header = new Panel { Dock = DockStyle.Top, Height = 58, BackColor = Color.FromArgb(37, 42, 49) };
            Label headerTitle = new Label { Text = "SEU COMPANHEIRO DE PARTIDA", AutoSize = true, Font = new Font("Segoe UI", 8, FontStyle.Bold), ForeColor = Color.FromArgb(139, 177, 220), Location = new Point(20, 20) };
            Button close = new Button { Text = "×", DialogResult = DialogResult.Cancel, FlatStyle = FlatStyle.Flat, Font = new Font("Segoe UI", 16), ForeColor = Color.FromArgb(180, 190, 205), BackColor = Color.Transparent, Size = new Size(42, 40), Location = new Point(508, 9) };
            close.FlatAppearance.BorderSize = 0; header.Controls.Add(headerTitle); header.Controls.Add(close); dialog.Controls.Add(header);
            title.Text = "Escolha como continuar"; title.Font = new Font("Segoe UI", 15, FontStyle.Bold);
            title.AutoSize = true; title.Location = new Point(28, 76);
            description.Text = "O Coach pode continuar acompanhando pela bandeja ou ser encerrado completamente.";
            description.Font = new Font("Segoe UI", 9); description.AutoSize = false; description.Size = new Size(500, 38); description.Location = new Point(28, 112);
            tray.Text = "Enviar para a bandeja"; tray.DialogResult = DialogResult.Yes;
            exit.Text = "Fechar completamente"; exit.DialogResult = DialogResult.No;
            cancel.Text = "Cancelar"; cancel.DialogResult = DialogResult.Cancel;
            tray.AutoSize = false; exit.AutoSize = false; cancel.AutoSize = false;
            tray.Size = new Size(188, 40); exit.Size = new Size(188, 40); cancel.Size = new Size(110, 40);
            tray.Font = new Font("Segoe UI", 9, FontStyle.Bold); exit.Font = new Font("Segoe UI", 9, FontStyle.Bold); cancel.Font = new Font("Segoe UI", 9);
            tray.FlatStyle = FlatStyle.Flat; exit.FlatStyle = FlatStyle.Flat; cancel.FlatStyle = FlatStyle.Flat;
            tray.FlatAppearance.BorderSize = 0; exit.FlatAppearance.BorderSize = 0; cancel.FlatAppearance.BorderSize = 1;
            tray.BackColor = Color.FromArgb(24, 61, 101); tray.ForeColor = Color.FromArgb(115, 197, 255); tray.FlatAppearance.BorderColor = Color.FromArgb(47, 128, 237); tray.FlatAppearance.BorderSize = 1;
            exit.BackColor = Color.FromArgb(37, 42, 49); exit.ForeColor = Color.FromArgb(245, 247, 250); exit.FlatAppearance.BorderColor = Color.FromArgb(75, 87, 104); exit.FlatAppearance.BorderSize = 1;
            cancel.BackColor = Color.FromArgb(37, 42, 49); cancel.ForeColor = Color.FromArgb(210, 218, 230); cancel.FlatAppearance.BorderColor = Color.FromArgb(75, 87, 104);
            tray.Location = new Point(28, 184); exit.Location = new Point(228, 184); cancel.Location = new Point(430, 184);
            body.Controls.AddRange(new Control[] { title, description, tray, exit, cancel }); dialog.Controls.Add(body); dialog.AcceptButton = tray; dialog.CancelButton = cancel;
            DialogResult result = dialog.ShowDialog(owner);
            return result == DialogResult.Yes ? CloseChoice.Tray : result == DialogResult.No ? CloseChoice.Exit : CloseChoice.Cancel;
        }
    }
}

static class NativeFrame
{
    internal const int SwMinimize = 6;
    internal const int SwMaximize = 3;
    internal const int SwRestore = 9;
    const uint SwpNoSize = 0x0001;
    const uint SwpNoMove = 0x0002;

    internal static int MaximizeOrRestoreCommand(bool maximized)
    {
        return maximized ? SwRestore : SwMaximize;
    }

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")]
    static extern uint GetDpiForWindow(IntPtr hwnd);

    internal static void EnableMonitorDpi()
    {
        try { if (SetProcessDpiAwarenessContext(new IntPtr(-4))) return; }
        catch (EntryPointNotFoundException) { }
        SetProcessDPIAware();
    }

    internal static int WindowDpi(Control control)
    {
        if (control.IsHandleCreated)
        {
            try {
                uint dpi = GetDpiForWindow(control.Handle);
                if (dpi > 0) return (int)dpi;
            }
            catch (EntryPointNotFoundException) { }
        }
        return control.DeviceDpi;
    }

    [StructLayout(LayoutKind.Sequential)]
    internal struct Rect
    {
        internal int Left, Top, Right, Bottom;

        internal Rectangle Bounds { get { return Rectangle.FromLTRB(Left, Top, Right, Bottom); } }

        internal void RestrictTo(Rectangle workArea)
        {
            Rectangle visible = Rectangle.Intersect(Bounds, workArea);
            if (visible.Width <= 0 || visible.Height <= 0) return;
            Left = visible.Left;
            Top = visible.Top;
            Right = visible.Right;
            Bottom = visible.Bottom;
        }
    }
    [StructLayout(LayoutKind.Sequential)]
    internal struct MinMaxInfo
    {
        internal Point Reserved, MaxSize, MaxPosition, MinTrackSize, MaxTrackSize;

        internal void SetMaximizedArea(Rectangle monitor, Rectangle workArea)
        {
            MaxPosition = new Point(workArea.Left - monitor.Left, workArea.Top - monitor.Top);
            MaxSize = new Point(workArea.Width, workArea.Height);
        }
    }
    [StructLayout(LayoutKind.Sequential)]
    internal struct WindowPosition
    {
        internal IntPtr Window, InsertAfter;
        internal int X, Y, Width, Height;
        internal uint Flags;

        internal bool ChangesBounds { get { return (Flags & (SwpNoMove | SwpNoSize)) != (SwpNoMove | SwpNoSize); } }

        internal Rectangle RequestedBounds(Rectangle current)
        {
            return new Rectangle(
                (Flags & SwpNoMove) == 0 ? X : current.X,
                (Flags & SwpNoMove) == 0 ? Y : current.Y,
                (Flags & SwpNoSize) == 0 ? Width : current.Width,
                (Flags & SwpNoSize) == 0 ? Height : current.Height);
        }

        internal void FitWorkArea(Rectangle requested, Rectangle workArea)
        {
            if (requested.Location != workArea.Location)
            {
                X = workArea.X;
                Y = workArea.Y;
                Flags &= ~SwpNoMove;
            }
            if (requested.Size != workArea.Size)
            {
                Width = workArea.Width;
                Height = workArea.Height;
                Flags &= ~SwpNoSize;
            }
        }
    }
    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    internal static extern bool IsZoomed(IntPtr hwnd);
    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    internal static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    internal static extern bool GetWindowRect(IntPtr hwnd, out Rect rect);
    internal static int HeaderActionsRight(int clientWidth, int edge, int windowButtonWidth, int dpi)
    {
        int gap = (int)Math.Round(4 * dpi / 96.0);
        int rightMargin = (int)Math.Round(8 * dpi / 96.0);
        int actionGap = (int)Math.Round(12 * dpi / 96.0);
        int cluster = Math.Max(0, windowButtonWidth) * 3 + gap * 2 + rightMargin;
        return clientWidth - edge - cluster - actionGap;
    }
    internal static Size InitialWindowSize(Size workArea)
    {
        double scale = Math.Min(1.0, Math.Min(workArea.Width / 1440.0, workArea.Height / 810.0));
        int width = Math.Max(Math.Min(800, workArea.Width), (int)Math.Floor(1440 * scale));
        int height = Math.Max(Math.Min(560, workArea.Height), (int)Math.Floor(810 * scale));
        return new Size(width, height);
    }
    internal static Rectangle WebViewBounds(Size clientSize, int headerHeight)
    {
        return new Rectangle(0, headerHeight, Math.Max(1, clientSize.Width),
            Math.Max(1, clientSize.Height - headerHeight));
    }
    internal static Point ScreenPoint(IntPtr packed)
    {
        long value = packed.ToInt64();
        return new Point(unchecked((short)(value & 0xffff)), unchecked((short)((value >> 16) & 0xffff)));
    }
    internal static int HitTest(Point p, Size size, int edge, int header, bool maximized)
    {
        if (!maximized) {
            bool left = p.X < edge, right = p.X >= size.Width - edge;
            bool top = p.Y < edge, bottom = p.Y >= size.Height - edge;
            if (top) return left ? 13 : right ? 14 : 12;
            if (bottom) return left ? 16 : right ? 17 : 15;
            if (left) return 10;
            if (right) return 11;
        }
        return p.Y < header ? 2 : 1; // HTCAPTION / HTCLIENT
    }
}

static class NativeHeaderPalette
{
    internal static readonly Color Surface = Color.FromArgb(1, 20, 35);
    internal static readonly Color Card = Color.FromArgb(15, 23, 36);
    internal static readonly Color CardBorder = Color.FromArgb(37, 50, 69);
    internal static readonly Color Text = Color.FromArgb(226, 232, 240);
    internal static readonly Color Accent = Color.FromArgb(41, 211, 255);
}

static class NativeHeaderState
{
    static readonly Regex ControlsMessage = new Regex("\\Aheader-controls:([01])([01])([01])\\z", RegexOptions.Compiled);

    internal static bool TryParseControls(string message, out bool testEnabled, out bool pauseEnabled, out bool paused)
    {
        testEnabled = pauseEnabled = paused = false;
        Match state = ControlsMessage.Match(message ?? "");
        if (!state.Success) return false;
        testEnabled = state.Groups[1].Value == "1";
        pauseEnabled = state.Groups[2].Value == "1";
        paused = state.Groups[3].Value == "1";
        return true;
    }

    internal static string PauseLabel(bool paused)
    {
        return paused ? "Retomar coach" : "Pausar coach";
    }
}

static class NativeHeaderIdentity
{
    static readonly Regex VersionPattern = new Regex("\\A[0-9]+\\.[0-9]+\\.[0-9]+(?:[-.][A-Za-z0-9.-]+)?\\z", RegexOptions.Compiled);
    static readonly HashSet<string> Regions = new HashSet<string>(StringComparer.Ordinal) {
        "BR1", "NA1", "EUW1", "EUN1", "LA1", "LA2", "KR", "JP1", "OC1", "TR1", "RU", "PH2", "SG2", "TH2", "TW2", "VN2"
    };

    internal static bool TryParse(string message, out string version, out string riotId, out string region)
    {
        version = riotId = region = "";
        if (message == null || !message.StartsWith("header-identity:", StringComparison.Ordinal)) return false;
        string[] fields = message.Substring("header-identity:".Length).Split('|');
        if (fields.Length != 3) return false;
        try {
            version = Uri.UnescapeDataString(fields[0]);
            riotId = Uri.UnescapeDataString(fields[1]);
            region = Uri.UnescapeDataString(fields[2]);
        } catch { return false; }
        if (version.Length > 32 || riotId.Length > 65 || region.Length > 4 ||
                (version.Length > 0 && !VersionPattern.IsMatch(version))) return false;
        if (riotId.Length == 0) return region.Length == 0;
        return riotId.Count(character => character == '#') == 1 &&
            riotId.IndexOf('#') > 0 && riotId.IndexOf('#') < riotId.Length - 1 &&
            riotId.All(character => !Char.IsControl(character)) && Regions.Contains(region);
    }
}

static class NativeHeaderAvatar
{
    internal static bool TryDecode(string message, string currentId, string currentRegion, out Image image)
    {
        image = null;
        if (message == null || !message.StartsWith("header-avatar:", StringComparison.Ordinal)) return false;
        string[] fields = message.Substring("header-avatar:".Length).Split('|');
        if (fields.Length != 3 || fields[2].Length > 350000) return false;
        string riotId, region;
        try { riotId = Uri.UnescapeDataString(fields[0]); region = Uri.UnescapeDataString(fields[1]); }
        catch { return false; }
        if (riotId != currentId || region != currentRegion) return false;
        if (fields[2].Length == 0) return true;
        try {
            byte[] bytes = Convert.FromBase64String(fields[2]);
            if (bytes.Length > 262144 || bytes.Length < 24 || bytes[0] != 137 || bytes[1] != 80 || bytes[2] != 78 || bytes[3] != 71) return false;
            using (MemoryStream stream = new MemoryStream(bytes))
            using (Image source = Image.FromStream(stream, true, true)) {
                if (source.Width < 1 || source.Height < 1 || source.Width > 512 || source.Height > 512) return false;
                image = new Bitmap(source);
                return true;
            }
        } catch { return false; }
    }
}

static class NativeHeaderPainter
{
    internal static void DrawCard(Graphics graphics, Rectangle bounds, int dpi, Color fill, Color border)
    {
        if (bounds.Width <= 1 || bounds.Height <= 1) return;
        bounds.Width--;
        bounds.Height--;
        float scale = dpi / 96f;
        int diameter = Math.Min((int)Math.Round(20 * scale), Math.Min(bounds.Width, bounds.Height));
        using (GraphicsPath card = new GraphicsPath()) {
            card.AddArc(bounds.Left, bounds.Top, diameter, diameter, 180, 90);
            card.AddArc(bounds.Right - diameter, bounds.Top, diameter, diameter, 270, 90);
            card.AddArc(bounds.Right - diameter, bounds.Bottom - diameter, diameter, diameter, 0, 90);
            card.AddArc(bounds.Left, bounds.Bottom - diameter, diameter, diameter, 90, 90);
            card.CloseFigure();
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            using (SolidBrush brush = new SolidBrush(fill)) graphics.FillPath(brush, card);
            if (border.A != 0)
                using (Pen pen = new Pen(border, Math.Max(1, scale))) graphics.DrawPath(pen, card);
        }
    }

    internal static void PaintSurface(Graphics graphics, Rectangle bounds)
    {
        using (SolidBrush surface = new SolidBrush(NativeHeaderPalette.Surface))
            graphics.FillRectangle(surface, bounds);
        using (GraphicsPath haze = new GraphicsPath()) {
            haze.AddEllipse(bounds.X + 10, bounds.Y - 35, 340, 130);
            using (PathGradientBrush mist = new PathGradientBrush(haze)) {
                mist.CenterColor = Color.FromArgb(18, 0, 42, 79);
                mist.SurroundColors = new[] { Color.FromArgb(0, 0, 42, 79) };
                graphics.FillPath(mist, haze);
            }
        }
    }

    internal static void DrawBrand(Graphics graphics, Rectangle bounds, Image logo)
    {
        if (bounds.Width <= 0 || bounds.Height <= 0) return;
        if (logo != null) graphics.DrawImage(logo, new Rectangle(bounds.X, bounds.Y + (bounds.Height - 32) / 2, 32, 32));
        using (Font wordmark = new Font("Segoe UI", 11.5f, FontStyle.Bold))
            TextRenderer.DrawText(graphics, "SOMON", wordmark,
                new Rectangle(bounds.X + 42, bounds.Y, bounds.Width - 42, bounds.Height),
                Color.FromArgb(245, 247, 250),
                TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix | TextFormatFlags.VerticalCenter |
                TextFormatFlags.SingleLine);
    }

    internal static void DrawIndicator(Graphics graphics, Rectangle bounds, int iconKind,
        string text, Color textColor, Color dotColor, int dpi)
    {
        if (bounds.Width <= 0 || bounds.Height <= 0) return;
        graphics.SmoothingMode = SmoothingMode.AntiAlias;
        float scale = Math.Max(1, dpi) / 96f;
        int ix = bounds.X + (int)Math.Round(2 * scale);
        int iy = bounds.Y + (bounds.Height - (int)Math.Round(14 * scale)) / 2;
        using (Pen icon = new Pen(Color.FromArgb(105, 174, 204), 1.4f * scale))
        using (SolidBrush iconFill = new SolidBrush(Color.FromArgb(105, 174, 204)))
        {
            if (iconKind == 0) {
                graphics.DrawRoundedRectangle(icon, ix + 1, iy + 2, (int)Math.Round(14 * scale), (int)Math.Round(10 * scale), Math.Max(1, (int)Math.Round(2 * scale)));
                graphics.FillEllipse(iconFill, ix + (int)Math.Round(4 * scale), iy + (int)Math.Round(6 * scale), Math.Max(1, (int)Math.Round(2 * scale)), Math.Max(1, (int)Math.Round(2 * scale)));
                graphics.FillEllipse(iconFill, ix + (int)Math.Round(10 * scale), iy + (int)Math.Round(6 * scale), Math.Max(1, (int)Math.Round(2 * scale)), Math.Max(1, (int)Math.Round(2 * scale)));
            } else if (iconKind == 1) {
                Point[] shield = { new Point(ix + 8, iy), new Point(ix + 15, iy + 3), new Point(ix + 14, iy + 10), new Point(ix + 8, iy + 14), new Point(ix + 2, iy + 10), new Point(ix + 1, iy + 3) };
                graphics.DrawPolygon(icon, shield);
                graphics.DrawLine(icon, ix + 5, iy + 7, ix + 7, iy + 9);
                graphics.DrawLine(icon, ix + 7, iy + 9, ix + 11, iy + 5);
            } else {
                graphics.DrawArc(icon, ix + 1, iy + 1, 14, 14, 205, 130);
                graphics.DrawLine(icon, ix + 8, iy + 8, ix + 12, iy + 4);
                graphics.FillEllipse(iconFill, ix + 6, iy + 6, 4, 4);
            }
        }
        int diameter = Math.Max(6, (int)Math.Round(7 * scale));
        int dotX = bounds.X + (int)Math.Round(22 * scale);
        using (SolidBrush dot = new SolidBrush(dotColor))
            graphics.FillEllipse(dot, dotX, bounds.Y + (bounds.Height - diameter) / 2, diameter, diameter);
        int textX = bounds.X + (int)Math.Round(34 * scale);
        using (Font font = new Font("Segoe UI", 8.25f * scale, FontStyle.Regular))
            TextRenderer.DrawText(graphics, text, font,
                new Rectangle(textX, bounds.Y, Math.Max(0, bounds.Right - textX), bounds.Height), textColor,
                TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix);
    }

    internal static void DrawDivider(Graphics graphics, int x, int top, int height, int dpi)
    {
        float scale = Math.Max(1, dpi) / 96f;
        using (Pen divider = new Pen(Color.FromArgb(37, 50, 69), Math.Max(1, scale)))
            graphics.DrawLine(divider, x, top, x, top + height);
    }

    internal static void DrawVersion(Graphics graphics, Rectangle bounds, string version)
    {
        if (bounds.Width <= 0 || bounds.Height <= 0 || String.IsNullOrEmpty(version)) return;
        using (Font font = new Font("Segoe UI", 8.5f, FontStyle.Regular))
            TextRenderer.DrawText(graphics, "v" + version, font, bounds, Color.FromArgb(145, 185, 207),
                TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix);
    }

    internal static void DrawPlayerIdentity(Graphics graphics, Rectangle bounds, string riotId, string region, int dpi)
    {
        DrawPlayerIdentity(graphics, bounds, riotId, region, dpi, null);
    }
    internal static void DrawPlayerIdentity(Graphics graphics, Rectangle bounds, string riotId, string region, int dpi, Image profileImage)
    {
        if (bounds.Width <= 0 || bounds.Height <= 0) return;
        float scale = Math.Max(1, dpi) / 96f;
        if (bounds.Width < (int)Math.Round(90 * scale)) return;
        DrawCard(graphics, bounds, dpi, NativeHeaderPalette.Card, NativeHeaderPalette.CardBorder);
        int diameter = (int)Math.Round(28 * scale);
        int avatarX = bounds.X + (int)Math.Round(6 * scale);
        int avatarY = bounds.Y + (bounds.Height - diameter) / 2;
        using (SolidBrush avatar = new SolidBrush(Color.FromArgb(7, 47, 70)))
        using (Pen rim = new Pen(Color.FromArgb(39, 133, 168), Math.Max(1, scale)))
        using (SolidBrush person = new SolidBrush(Color.FromArgb(126, 202, 228))) {
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            graphics.FillEllipse(avatar, avatarX, avatarY, diameter, diameter);
            if (profileImage != null) {
                GraphicsState saved = graphics.Save();
                using (GraphicsPath clip = new GraphicsPath()) {
                    clip.AddEllipse(avatarX, avatarY, diameter, diameter);
                    graphics.SetClip(clip);
                    graphics.DrawImage(profileImage, new Rectangle(avatarX, avatarY, diameter, diameter));
                }
                graphics.Restore(saved);
            } else {
                graphics.FillEllipse(person, avatarX + diameter * .39f, avatarY + diameter * .20f, diameter * .23f, diameter * .23f);
                graphics.FillEllipse(person, avatarX + diameter * .24f, avatarY + diameter * .52f, diameter * .52f, diameter * .34f);
            }
            graphics.DrawEllipse(rim, avatarX, avatarY, diameter, diameter);
        }
        int textX = avatarX + diameter + (int)Math.Round(9 * scale);
        int textWidth = Math.Max(0, bounds.Right - textX - (int)Math.Round(18 * scale));
        string name, tagline;
        if (String.IsNullOrEmpty(riotId)) {
            name = "Nenhuma conta selecionada";
            tagline = "Perfil Riot local";
        } else {
            int split = riotId.IndexOf('#');
            name = split > 0 ? riotId.Substring(0, split) : riotId;
            tagline = split > 0 ? riotId.Substring(split) : "";
            if (!String.IsNullOrEmpty(region)) tagline += "  ·  " + region;
        }
        using (Font nameFont = new Font("Segoe UI", 8.5f * scale, FontStyle.Regular))
        using (Font detailFont = new Font("Segoe UI", 7.25f * scale, FontStyle.Regular)) {
            TextRenderer.DrawText(graphics, name, nameFont, new Rectangle(textX, bounds.Y + (int)Math.Round(7 * scale), textWidth, (int)Math.Round(15 * scale)),
                String.IsNullOrEmpty(riotId) ? Color.FromArgb(174, 198, 213) : Color.FromArgb(237, 247, 252),
                TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix);
            TextRenderer.DrawText(graphics, tagline, detailFont, new Rectangle(textX, bounds.Y + (int)Math.Round(23 * scale), textWidth, (int)Math.Round(12 * scale)),
                Color.FromArgb(112, 174, 201), TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix);
        }
        int chevronX = bounds.Right - (int)Math.Round(12 * scale);
        int chevronY = bounds.Top + bounds.Height / 2;
        using (Pen chevron = new Pen(Color.FromArgb(142, 194, 215), Math.Max(1, 1.2f * scale))) {
            graphics.DrawLine(chevron, chevronX - 3 * scale, chevronY - 2 * scale, chevronX, chevronY + 1 * scale);
            graphics.DrawLine(chevron, chevronX, chevronY + 1 * scale, chevronX + 3 * scale, chevronY - 2 * scale);
        }
    }
}

enum HeaderWindowButtonKind { Minimize, Maximize, Close }

sealed class HeaderWindowButton : Button
{
    internal static readonly Color HoverGlow = NativeHeaderPalette.Accent;
    readonly HeaderWindowButtonKind kind;
    readonly System.Windows.Forms.Timer hoverTransition;
    bool hovered;
    bool pressed;
    int hoverProgress;
    internal bool IsMaximized { get; set; }

    internal HeaderWindowButton(HeaderWindowButtonKind kind)
    {
        this.kind = kind;
        FlatStyle = FlatStyle.Flat;
        FlatAppearance.BorderSize = 0;
        ForeColor = Color.FromArgb(190, 218, 235);
        UseVisualStyleBackColor = false;
        TabStop = false;
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
            ControlStyles.ResizeRedraw | ControlStyles.SupportsTransparentBackColor, true);
        BackColor = Color.Transparent;
        hoverTransition = new System.Windows.Forms.Timer { Interval = 16 };
        hoverTransition.Tick += (sender, args) => {
            int target = hovered ? 100 : 0;
            hoverProgress = target > hoverProgress ? Math.Min(target, hoverProgress + 20) : Math.Max(target, hoverProgress - 20);
            Invalidate();
            if (hoverProgress == target) hoverTransition.Stop();
        };
    }

    protected override void OnMouseEnter(EventArgs e) { hovered = true; hoverTransition.Start(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { hovered = false; pressed = false; hoverTransition.Start(); base.OnMouseLeave(e); }
    protected override void OnMouseDown(MouseEventArgs e) { pressed = true; Invalidate(); base.OnMouseDown(e); }
    protected override void OnMouseUp(MouseEventArgs e) { pressed = false; Invalidate(); base.OnMouseUp(e); }

    protected override void Dispose(bool disposing)
    {
        if (disposing) hoverTransition.Dispose();
        base.Dispose(disposing);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
        float scale = Math.Max(1, NativeFrame.WindowDpi(this)) / 96f;
        float cx = ClientSize.Width / 2f, cy = ClientSize.Height / 2f;
        float emphasis = Math.Max(hoverProgress / 100f, pressed ? .72f : 0f);
        if (emphasis > 0) {
            Rectangle hoverBounds = Rectangle.Inflate(ClientRectangle, -1, -1);
            Color hoverColor = kind == HeaderWindowButtonKind.Close ? Color.FromArgb(90, 35, 48) : Color.FromArgb(36, 54, 73);
            NativeHeaderPainter.DrawCard(e.Graphics, hoverBounds, NativeFrame.WindowDpi(this),
                Color.FromArgb((int)(180 * emphasis), hoverColor), Color.Transparent);
        }
        Color highlight = kind == HeaderWindowButtonKind.Close ? Color.FromArgb(254, 202, 202) : NativeHeaderPalette.Text;
        Color glyphColor = Blend(ForeColor, highlight, emphasis);
        using (Pen glyph = new Pen(glyphColor, 1.3f * scale))
            DrawGlyph(e.Graphics, glyph, cx, cy, scale);
    }

    void DrawGlyph(Graphics graphics, Pen pen, float cx, float cy, float scale)
    {
        pen.StartCap = LineCap.Round;
        pen.EndCap = LineCap.Round;
        if (kind == HeaderWindowButtonKind.Minimize)
            graphics.DrawLine(pen, cx - 5 * scale, cy + 2.5f * scale, cx + 5 * scale, cy + 2.5f * scale);
        else if (kind == HeaderWindowButtonKind.Maximize) {
            if (!IsMaximized) {
                RectangleF box = new RectangleF(cx - 4.5f * scale, cy - 4.5f * scale, 9 * scale, 9 * scale);
                graphics.DrawRectangle(pen, box.X, box.Y, box.Width, box.Height);
            } else {
                graphics.DrawRectangle(pen, cx - 3 * scale, cy - 4 * scale, 7 * scale, 7 * scale);
                graphics.DrawLine(pen, cx - 5 * scale, cy - 1 * scale, cx - 5 * scale, cy + 4 * scale);
                graphics.DrawLine(pen, cx - 5 * scale, cy + 4 * scale, cx + 2 * scale, cy + 4 * scale);
            }
        } else {
            graphics.DrawLine(pen, cx - 4 * scale, cy - 4 * scale, cx + 4 * scale, cy + 4 * scale);
            graphics.DrawLine(pen, cx + 4 * scale, cy - 4 * scale, cx - 4 * scale, cy + 4 * scale);
        }
    }

    static Color Blend(Color from, Color to, float amount)
    {
        amount = Math.Max(0, Math.Min(1, amount));
        return Color.FromArgb(from.A,
            (int)(from.R + (to.R - from.R) * amount),
            (int)(from.G + (to.G - from.G) * amount),
            (int)(from.B + (to.B - from.B) * amount));
    }
}

sealed class HeaderActionButton : Button
{
    bool hovered;
    bool pressed;

    internal HeaderActionButton()
    {
        FlatStyle = FlatStyle.Flat;
        FlatAppearance.BorderSize = 0;
        BackColor = NativeHeaderPalette.Surface;
        ForeColor = NativeHeaderPalette.Text;
        Font = new Font("Segoe UI", 8.5f, FontStyle.Regular);
        UseVisualStyleBackColor = false;
        TabStop = false;
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
    }

    protected override void OnMouseEnter(EventArgs e) { hovered = true; Invalidate(); base.OnMouseEnter(e); }
    protected override void OnMouseLeave(EventArgs e) { hovered = false; pressed = false; Invalidate(); base.OnMouseLeave(e); }
    protected override void OnMouseDown(MouseEventArgs e) { pressed = true; Invalidate(); base.OnMouseDown(e); }
    protected override void OnMouseUp(MouseEventArgs e) { pressed = false; Invalidate(); base.OnMouseUp(e); }
    protected override void OnEnabledChanged(EventArgs e) { base.OnEnabledChanged(e); Invalidate(); }
    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
    protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); Invalidate(); }

    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.Clear(BackColor);
        bool highlighted = Enabled && (hovered || Focused);
        Color fill = pressed ? Color.FromArgb(24, 39, 58) : hovered ? Color.FromArgb(17, 26, 41) : NativeHeaderPalette.Card;
        NativeHeaderPainter.DrawCard(e.Graphics, ClientRectangle, NativeFrame.WindowDpi(this), fill,
            highlighted ? NativeHeaderPalette.Accent : NativeHeaderPalette.CardBorder);
        Color text = !Enabled ? Color.FromArgb(119, 136, 158) : highlighted ? NativeHeaderPalette.Accent : ForeColor;
        TextRenderer.DrawText(e.Graphics, Text, Font, ClientRectangle, text,
            TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis |
            TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix);
    }
}

static class HeaderGraphicsExtensions
{
    internal static void DrawRoundedRectangle(this Graphics graphics, Pen pen, int x, int y, int width, int height, int radius)
    {
        using (GraphicsPath path = new GraphicsPath()) {
            int d = radius * 2;
            path.AddArc(x, y, d, d, 180, 90);
            path.AddArc(x + width - d, y, d, d, 270, 90);
            path.AddArc(x + width - d, y + height - d, d, d, 0, 90);
            path.AddArc(x, y + height - d, d, d, 90, 90);
            path.CloseFigure();
            graphics.DrawPath(pen, path);
        }
    }
}

// Pure decision logic: stale/disconnected readings do not start a new queue.
sealed class AutoQueueWindow
{
    bool inQueue;
    bool positioned;
    internal bool Enter(string phase, bool hasSecondary, out bool move)
    {
        move = false;
        if (phase == "unknown") return false;
        if (phase != "Matchmaking") { inQueue = false; return false; }
        if (inQueue) return false;
        inQueue = true;
        if (!hasSecondary) return false;
        move = !positioned;
        positioned = true;
        return true;
    }
}

sealed class CoachForm : Form
{
    internal const int DwmwaUseImmersiveDarkMode = 20;
    internal const int DwmwaUseImmersiveDarkModeLegacy = 19;
    internal const int DwmwaBorderColor = 34;
    internal const int DwmwaCaptionColor = 35;
    internal const int DwmwaTextColor = 36;
    const uint RefreshFrameFlags = 0x0020 | 0x0002 | 0x0001 | 0x0004 | 0x0010;
    const uint SwpNoSendChanging = 0x0400;

    [DllImport("dwmapi.dll", PreserveSig = true)]
    static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int valueSize);

    readonly Uri target;
    readonly string origin;
    readonly string token;
    readonly string profile;
    readonly EventWaitHandle activation;
    readonly EventWaitHandle updateExit;
    readonly WebView2 view;
    readonly NotifyIcon tray;
    readonly System.Windows.Forms.Timer timer;
    readonly System.Windows.Forms.Timer windowStateTimer;
    readonly string windowStatePath;
    Rectangle lastNormalBounds;
    bool lastMaximized;
    string savedWindowState;
    const string WindowStateField = @"""(?<key>x|y|width|height|maximized)""\s*:\s*(?<value>-?(?:0|[1-9][0-9]*)|true|false)\s*";
    static readonly Regex WindowStateJson = new Regex(
        @"\A\s*\{\s*(?:" + WindowStateField + @",\s*){4}" + WindowStateField + @"\}\s*\z");
    readonly HeaderActionButton testNotificationButton;
    readonly HeaderActionButton pauseCoachButton;
    readonly HeaderActionButton helpButton;
    readonly HeaderWindowButton minimizeWindowButton;
    readonly HeaderWindowButton maximizeWindowButton;
    readonly HeaderWindowButton closeWindowButton;
    readonly Image brandImage;
    Image profileAvatar;
    Rectangle brandBounds, versionBounds, accountBounds, riotStateBounds;
    string gameStateText = "Conectando ao Coach", riotStateText = "Riot API: verificando", performanceModeText = "Modo Normal";
    string appVersion = "", selectedRiotId = "", selectedRiotRegion = "";
    Color gameStateColor = Color.FromArgb(190, 215, 232), gameStateDot = Color.FromArgb(153, 181, 198);
    Color riotStateColor = Color.FromArgb(232, 180, 94), riotStateDot = Color.FromArgb(245, 179, 1);
    Color performanceModeColor = Color.FromArgb(190, 215, 232), performanceModeDot = Color.FromArgb(69, 214, 164);
    bool exitRequested;
    bool fittingMaximizedBounds;
    readonly AutoQueueWindow autoQueueWindow = new AutoQueueWindow();
    bool showWithoutActivation;
    protected override bool ShowWithoutActivation { get { return showWithoutActivation || base.ShowWithoutActivation; } }

    [DllImport("user32.dll")]
    static extern bool ShowWindow(IntPtr handle, int command);
    [DllImport("user32.dll", SetLastError = true)]
    static extern bool SetWindowPos(IntPtr handle, IntPtr insertAfter, int x, int y, int width, int height, uint flags);
    internal const uint QueuePositionFlags = 0x0010 | 0x0004; // SWP_NOACTIVATE | SWP_NOZORDER

    void ApplyQueuePhase(string phase)
    {
        Screen secondary = Screen.AllScreens.FirstOrDefault(screen => !screen.Primary);
        bool move;
        if (!autoQueueWindow.Enter(phase, secondary != null, out move)) return;
        showWithoutActivation = true;
        try {
            if (WindowState == FormWindowState.Minimized) ShowWindow(Handle, 4); // SW_SHOWNOACTIVATE
            if (move) {
                Rectangle area = secondary.WorkingArea;
                Rectangle bounds = Bounds;
                if (WindowState == FormWindowState.Maximized) {
                    SetWindowPos(Handle, IntPtr.Zero, area.Left, area.Top, area.Width, area.Height, QueuePositionFlags);
                } else {
                    int width = Math.Min(bounds.Width, area.Width), height = Math.Min(bounds.Height, area.Height);
                    SetWindowPos(Handle, IntPtr.Zero, area.Left + (area.Width - width) / 2,
                        area.Top + (area.Height - height) / 2, width, height, QueuePositionFlags);
                }
            }
            if (!Visible) Show();
        } finally { showWithoutActivation = false; }
    }
    bool pollBusy;
    bool ready;
    bool webHeaderActive;
    bool? webWindowMaximized;
    bool shuttingDown;
    int ticks;

    internal CoachForm(Uri target, string profile, EventWaitHandle activation, EventWaitHandle updateExit)
    {
        this.target = target;
        this.origin = target.GetLeftPart(UriPartial.Authority);
        this.token = target.Fragment.Substring("#token=".Length);
        this.profile = profile;
        this.activation = activation;
        this.updateExit = updateExit;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        Text = "SOMON";
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
        catch { Icon = SystemIcons.Application; }
        BackColor = Color.FromArgb(10, 13, 18);
        // Keep the Win32 frame styles for the shell and compositor. WM_NCCALCSIZE hides the caption.
        FormBorderStyle = FormBorderStyle.Sizable;
        ShowInTaskbar = true;
        ControlBox = true;
        MinimizeBox = true;
        MaximizeBox = true;
        StartPosition = FormStartPosition.Manual;
        // The launcher puts the WebView profile directly under the backend's data directory.
        windowStatePath = Path.Combine(Path.GetDirectoryName(profile), "window_state.json");
        bool startMaximized = RestoreWindowBounds();
        view = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = BackColor };
        Controls.Add(view);
        testNotificationButton = CreateHeaderButton("Testar notificação");
        pauseCoachButton = CreateHeaderButton("Pausar coach");
        helpButton = new HeaderActionButton {
            Text = "? Ajuda", AccessibleName = "Ajuda", Cursor = Cursors.Hand, TabStop = true
        };
        testNotificationButton.Visible = false;
        pauseCoachButton.Visible = false;
        try { brandImage = Icon.ToBitmap(); } catch { brandImage = null; }
        minimizeWindowButton = new HeaderWindowButton(HeaderWindowButtonKind.Minimize);
        maximizeWindowButton = new HeaderWindowButton(HeaderWindowButtonKind.Maximize);
        closeWindowButton = new HeaderWindowButton(HeaderWindowButtonKind.Close);
        Controls.Add(testNotificationButton);
        Controls.Add(pauseCoachButton);
        Controls.Add(helpButton);
        Controls.Add(minimizeWindowButton);
        Controls.Add(maximizeWindowButton);
        Controls.Add(closeWindowButton);
        view.SendToBack();
        testNotificationButton.Click += async (s, e) => await InvokeHeaderAction("test-notification");
        pauseCoachButton.Click += async (s, e) => await InvokeHeaderAction("pause-coach");
        helpButton.Click += (s, e) => ToggleHeaderHelp();
        minimizeWindowButton.Click += (s, e) => RunWindowButtonCommand(NativeFrame.SwMinimize);
        maximizeWindowButton.Click += (s, e) => RunWindowButtonCommand(
            NativeFrame.MaximizeOrRestoreCommand(NativeFrame.IsZoomed(Handle)));
        closeWindowButton.Click += (s, e) => Close();
        view.Dock = DockStyle.None;
        LayoutNativeHeader();
        ContextMenuStrip menu = new ContextMenuStrip();
        menu.ShowItemToolTips = true;
        menu.Items.Add("Abrir painel", null, (s, e) => RestoreWindow());
        menu.Items.Add("Encerrar aplicativo", null, async (s, e) => await StopBackend());
        ToolStripItem closeWindow = menu.Items.Add("Fechar somente a janela", null, (s, e) => ExitWindow());
        closeWindow.ToolTipText = "O acompanhamento continuará até ser encerrado pelo painel.";
        tray = new NotifyIcon {
            Icon = Icon, Text = "SOMON - acompanhamento local", Visible = true,
            ContextMenuStrip = menu
        };
        tray.DoubleClick += (s, e) => RestoreWindow();
        timer = new System.Windows.Forms.Timer { Interval = 250 };
        windowStateTimer = new System.Windows.Forms.Timer { Interval = 300 };
        windowStateTimer.Tick += (s, e) => SaveWindowState();
        LocationChanged += (s, e) => QueueWindowStateSave();
        SizeChanged += (s, e) => QueueWindowStateSave();
        ResizeEnd += (s, e) => SaveWindowState();
        timer.Tick += async (s, e) => {
            if (updateExit.WaitOne(0)) { ExitWindow(); return; }
            if (activation.WaitOne(0)) RestoreWindow();
            if (!ready || pollBusy || ++ticks < 8) return;
            ticks = 0;
            pollBusy = true;
            try
            {
                // Read only the UI's explicit successful-shutdown marker.
                // Connection errors do not close a running companion window.
                string stopped = await view.CoreWebView2.ExecuteScriptAsync(
                    "(function(){var a=document.getElementById('connection-error-title');" +
                    "var b=document.getElementById('connection-label');" +
                    "return !!a&&!!b&&a.textContent==='Setup Coach encerrado'&&" +
                    "b.textContent==='Aplicativo encerrado';})()");
                if (stopped == "true" && !IsDisposed && !shuttingDown) ExitWindow();
            }
            catch { }
            finally { pollBusy = false; }
        };
        Shown += async (s, e) => {
            QueueWindowStateSave();
            await InitializeView();
        };
        FormClosing += async (s, e) => {
            SaveWindowState();
            await HandleFormClosing(e);
        };
        FormClosed += (s, e) => {
            exitRequested = true;
            timer.Stop();
            timer.Dispose();
            windowStateTimer.Dispose();
            tray.Visible = false;
            tray.Dispose();
            menu.Dispose();
            if (brandImage != null) brandImage.Dispose();
            if (profileAvatar != null) profileAvatar.Dispose();
            view.Dispose();
        };
        timer.Start();
        if (startMaximized) WindowState = FormWindowState.Maximized;
    }

    bool TryReadWindowState(out Rectangle bounds, out bool maximized)
    {
        bounds = Rectangle.Empty;
        maximized = false;
        try
        {
            using (FileStream stream = new FileStream(windowStatePath, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete))
            using (StreamReader reader = new StreamReader(stream, Encoding.UTF8))
            {
                if (stream.Length > 1024) return false;
                Match match = WindowStateJson.Match(reader.ReadToEnd());
                if (!match.Success) return false;
                var fields = new Dictionary<string, string>(StringComparer.Ordinal);
                for (int i = 0; i < match.Groups["key"].Captures.Count; i++)
                {
                    string key = match.Groups["key"].Captures[i].Value;
                    if (fields.ContainsKey(key)) return false;
                    fields.Add(key, match.Groups["value"].Captures[i].Value);
                }
                int x, y, width, height;
                if (!Int32.TryParse(fields["x"], NumberStyles.Integer, CultureInfo.InvariantCulture, out x) ||
                    !Int32.TryParse(fields["y"], NumberStyles.Integer, CultureInfo.InvariantCulture, out y) ||
                    !Int32.TryParse(fields["width"], NumberStyles.Integer, CultureInfo.InvariantCulture, out width) ||
                    !Int32.TryParse(fields["height"], NumberStyles.Integer, CultureInfo.InvariantCulture, out height) ||
                    !Boolean.TryParse(fields["maximized"], out maximized)) return false;
                bounds = new Rectangle(x, y, width, height);
                return ValidWindowBounds(bounds);
            }
        }
        catch (IOException) { return false; }
        catch (UnauthorizedAccessException) { return false; }
    }

    static bool ValidWindowBounds(Rectangle bounds)
    {
        return bounds.Width > 0 && bounds.Height > 0 &&
            (bounds.X != -32000 || bounds.Y != -32000) &&
            (long)bounds.X + bounds.Width <= Int32.MaxValue &&
            (long)bounds.Y + bounds.Height <= Int32.MaxValue;
    }

    static bool WindowFitsOnScreen(Rectangle bounds, Rectangle work)
    {
        Rectangle visible = Rectangle.Intersect(bounds, work);
        Rectangle header = new Rectangle(bounds.X, bounds.Y, bounds.Width, Math.Min(60, bounds.Height));
        return visible.Width >= 120 && visible.Height >= 60 &&
            Rectangle.Intersect(header, work).Height >= 30;
    }

    static Rectangle ClampWindowBounds(Rectangle bounds, Rectangle work)
    {
        int width = Math.Min(bounds.Width, work.Width), height = Math.Min(bounds.Height, work.Height);
        return new Rectangle(Math.Max(work.Left, Math.Min(bounds.X, work.Right - width)),
            Math.Max(work.Top, Math.Min(bounds.Y, work.Bottom - height)), width, height);
    }

    bool RestoreWindowBounds()
    {
        Rectangle bounds;
        bool maximized;
        bool restored = TryReadWindowState(out bounds, out maximized);
        Screen screen = Screen.FromPoint(Cursor.Position);
        bool recenter = false;
        if (restored)
        {
            screen = Screen.FromRectangle(bounds);
            if (!WindowFitsOnScreen(bounds, screen.WorkingArea))
            {
                screen = Screen.AllScreens.FirstOrDefault(candidate => WindowFitsOnScreen(bounds, candidate.WorkingArea));
                recenter = screen == null;
                if (recenter) screen = Screen.PrimaryScreen;
            }
        }
        Rectangle work = screen.WorkingArea;
        MinimumSize = new Size(Math.Min(800, work.Width), Math.Min(560, work.Height));
        if (restored)
        {
            bounds.Size = new Size(Math.Max(MinimumSize.Width, bounds.Width), Math.Max(MinimumSize.Height, bounds.Height));
            if (recenter) bounds = ClampWindowBounds(bounds, work);
        }
        else
        {
            Size size = NativeFrame.InitialWindowSize(work.Size);
            bounds = new Rectangle(work.Left + (work.Width - size.Width) / 2,
                work.Top + (work.Height - size.Height) / 2, size.Width, size.Height);
        }
        Bounds = bounds;
        lastNormalBounds = Bounds;
        lastMaximized = !restored || maximized;
        return lastMaximized;
    }

    bool CaptureWindowState()
    {
        if (!Visible || !IsHandleCreated || WindowState == FormWindowState.Minimized || NativeFrame.IsIconic(Handle))
            return false;
        bool maximized = WindowState == FormWindowState.Maximized;
        Rectangle bounds = maximized ? RestoreBounds : Bounds;
        if (!ValidWindowBounds(bounds)) return false;
        if (maximized)
        {
            Screen current = Screen.FromHandle(Handle), restore = Screen.FromRectangle(bounds);
            if (current.DeviceName != restore.DeviceName)
            {
                Rectangle from = restore.WorkingArea, to = current.WorkingArea;
                bounds.Offset(to.Left - from.Left, to.Top - from.Top);
                bounds = ClampWindowBounds(bounds, to);
            }
        }
        lastNormalBounds = bounds;
        lastMaximized = maximized;
        return true;
    }

    void QueueWindowStateSave()
    {
        if (!CaptureWindowState()) return;
        windowStateTimer.Stop();
        windowStateTimer.Start();
    }

    void SaveWindowState()
    {
        windowStateTimer.Stop();
        CaptureWindowState();
        if (!ValidWindowBounds(lastNormalBounds)) return;
        string json = String.Format(CultureInfo.InvariantCulture,
            "{{\"x\":{0},\"y\":{1},\"width\":{2},\"height\":{3},\"maximized\":{4}}}\n",
            lastNormalBounds.X, lastNormalBounds.Y, lastNormalBounds.Width, lastNormalBounds.Height,
            lastMaximized ? "true" : "false");
        if (json == savedWindowState) return;
        string temporary = Path.Combine(Path.GetDirectoryName(windowStatePath),
            ".window-state-" + Guid.NewGuid().ToString("N") + ".tmp");
        try
        {
            using (var stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                byte[] data = Encoding.UTF8.GetBytes(json);
                stream.Write(data, 0, data.Length);
                stream.Flush(true);
            }
            if (File.Exists(windowStatePath)) File.Replace(temporary, windowStatePath, null);
            else File.Move(temporary, windowStatePath);
            savedWindowState = json;
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        finally
        {
            try { File.Delete(temporary); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }

    void RunWindowButtonCommand(int command)
    {
        IntPtr hwnd = Handle;
        ShowWindow(hwnd, command);
    }

    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        ApplyWindowChrome();
        // SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
        SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0, RefreshFrameFlags);
    }

    int FrameDpi { get { return NativeFrame.WindowDpi(this); } }
    int FrameHeaderHeight { get { return (int)Math.Round(50 * FrameDpi / 96.0); } }
    int FrameEdge { get { return Math.Max(6, (int)Math.Round(8 * FrameDpi / 96.0)); } }

    HeaderActionButton CreateHeaderButton(string text)
    {
        return new HeaderActionButton { Text = text, Enabled = false, Size = new Size(144, 29) };
    }

    void ApplyHeaderIndicators(string payload)
    {
        if (payload == null || !payload.StartsWith("header-indicators:", StringComparison.Ordinal)) return;
        string[] fields = payload.Substring("header-indicators:".Length).Split('|');
        if (fields.Length != 6) return;
        string game, gameStatus, riot, riotStatus, mode, modeStatus;
        try {
            game = Uri.UnescapeDataString(fields[0]);
            gameStatus = Uri.UnescapeDataString(fields[1]);
            riot = Uri.UnescapeDataString(fields[2]);
            riotStatus = Uri.UnescapeDataString(fields[3]);
            mode = Uri.UnescapeDataString(fields[4]);
            modeStatus = Uri.UnescapeDataString(fields[5]);
        } catch { return; }
        if (game.Length > 120 || riot.Length > 120 || mode.Length > 120 ||
                !(gameStatus == "connected" || gameStatus == "waiting" || gameStatus == "error" || gameStatus == "disconnected" || gameStatus == "demo") ||
                !(riotStatus == "success" || riotStatus == "warning" || riotStatus == "error") ||
                !(modeStatus == "normal" || modeStatus == "game")) return;
        gameStateText = gameStatus == "connected" ? "LoL conectado" :
            gameStatus == "demo" ? "Demonstração" : gameStatus == "waiting" ? "Aguardando partida" :
            gameStatus == "error" ? "LoL precisa atenção" : gameStatus == "disconnected" ? "LoL desconectado" : game;
        riotStateText = riotStatus == "success" ? "Riot API ativa" : riotStatus == "error" ? "Riot API indisponível" :
            riot.IndexOf("pausa", StringComparison.OrdinalIgnoreCase) >= 0 ? "Riot API pausada" :
            riot.IndexOf("sem chave", StringComparison.OrdinalIgnoreCase) >= 0 ? "Riot API sem chave" : "Riot API aguardando";
        performanceModeText = modeStatus == "game" ? "Modo Jogo" : "Modo Normal";
        gameStateColor = gameStatus == "connected" ? Color.FromArgb(82, 220, 175) :
            gameStatus == "error" || gameStatus == "disconnected" ? Color.FromArgb(255, 137, 153) : Color.FromArgb(190, 215, 232);
        gameStateDot = gameStatus == "connected" ? Color.FromArgb(82, 220, 175) :
            gameStatus == "error" || gameStatus == "disconnected" ? Color.FromArgb(255, 91, 121) : Color.FromArgb(153, 181, 198);
        riotStateColor = riotStatus == "success" ? Color.FromArgb(82, 220, 175) :
            riotStatus == "error" ? Color.FromArgb(255, 137, 153) : Color.FromArgb(232, 180, 94);
        riotStateDot = riotStatus == "success" ? Color.FromArgb(82, 220, 175) :
            riotStatus == "error" ? Color.FromArgb(255, 91, 121) : Color.FromArgb(245, 179, 1);
        performanceModeColor = modeStatus == "game" ? Color.FromArgb(41, 211, 255) : Color.FromArgb(190, 215, 232);
        performanceModeDot = modeStatus == "game" ? Color.FromArgb(231, 131, 69) : Color.FromArgb(69, 214, 164);
        Invalidate(new Rectangle(0, 0, ClientSize.Width, FrameHeaderHeight));
    }

    void ApplyHeaderIdentity(string payload)
    {
        string version, riotId, region;
        if (!NativeHeaderIdentity.TryParse(payload, out version, out riotId, out region)) return;
        if (selectedRiotId != riotId || selectedRiotRegion != region) {
            if (profileAvatar != null) profileAvatar.Dispose();
            profileAvatar = null;
        }
        appVersion = version;
        selectedRiotId = riotId;
        selectedRiotRegion = region;
        Invalidate(new Rectangle(0, 0, ClientSize.Width, FrameHeaderHeight));
    }

    void ApplyHeaderAvatar(string message)
    {
        Image next;
        if (!NativeHeaderAvatar.TryDecode(message, selectedRiotId, selectedRiotRegion, out next)) return;
        if (profileAvatar != null) profileAvatar.Dispose();
        profileAvatar = next;
        Invalidate(new Rectangle(0, 0, ClientSize.Width, FrameHeaderHeight));
    }

    bool ApplyNativeHeaderControls(string message)
    {
        bool testEnabled, pauseEnabled, paused;
        if (!NativeHeaderState.TryParseControls(message, out testEnabled, out pauseEnabled, out paused)) return false;
        Action update = () => {
            if (IsDisposed || pauseCoachButton.IsDisposed || testNotificationButton.IsDisposed) return;
            testNotificationButton.Enabled = testEnabled;
            pauseCoachButton.Enabled = pauseEnabled;
            string label = NativeHeaderState.PauseLabel(paused);
            if (!String.Equals(pauseCoachButton.Text, label, StringComparison.Ordinal)) {
                pauseCoachButton.Text = label;
                pauseCoachButton.Invalidate();
                pauseCoachButton.Refresh();
            }
        };
        if (InvokeRequired) BeginInvoke(update);
        else update();
        return true;
    }

    async Task InvokeHeaderAction(string action)
    {
        if (!ready || closePromptOpen || IsDisposed || view.CoreWebView2 == null) return;
        string id = action == "test-notification" ? "test-notification" :
            action == "pause-coach" ? "pause-coach" : null;
        if (id == null) return;
        try
        {
            string script = "window.setupCoachHeaderAction&&window.setupCoachHeaderAction('" + id + "')";
            await view.CoreWebView2.ExecuteScriptAsync(script);
        }
        catch { }
    }

    void ToggleHeaderHelp()
    {
        if (!ready || closePromptOpen || IsDisposed || view.CoreWebView2 == null || view.ClientSize.Width <= 0) return;
        double anchor = (double)(helpButton.Left - view.Left) / view.ClientSize.Width;
        try {
            view.Focus();
            view.CoreWebView2.PostWebMessageAsString("header-help:" + anchor.ToString("R", CultureInfo.InvariantCulture));
        } catch (InvalidOperationException) { }
    }

    void PublishWebWindowState()
    {
        if (!webHeaderActive || IsDisposed || !IsHandleCreated || view.CoreWebView2 == null) return;
        bool maximized = NativeFrame.IsZoomed(Handle);
        if (webWindowMaximized == maximized) return;
        try {
            view.CoreWebView2.PostWebMessageAsString(maximized ? "window-state:maximized" : "window-state:normal");
            webWindowMaximized = maximized;
        } catch (InvalidOperationException) { }
    }

    void LayoutNativeHeader()
    {
        // Controls.Add(view) can synchronously raise OnLayout before the native
        // header buttons have been constructed in CoachForm's constructor.
        if (view == null || testNotificationButton == null || pauseCoachButton == null || helpButton == null ||
                minimizeWindowButton == null || maximizeWindowButton == null || closeWindowButton == null) return;
        int edge = WindowState == FormWindowState.Maximized ? 0 : FrameEdge;
        int contentTop = webHeaderActive ? edge : FrameHeaderHeight;
        view.Bounds = NativeFrame.WebViewBounds(ClientSize, contentTop);
        double scale = FrameDpi / 96.0;
        int gap = (int)Math.Round(8 * scale);
        int blockHeight = (int)Math.Round(38 * scale);
        int top = (FrameHeaderHeight - blockHeight) / 2 + (webHeaderActive ? edge : 0);
        int left = edge + (int)Math.Round(18 * scale);
        brandBounds = new Rectangle(left, (FrameHeaderHeight - 34) / 2, 177, 34);
        int windowButtonWidth = (int)Math.Round(38 * scale);
        maximizeWindowButton.IsMaximized = WindowState == FormWindowState.Maximized;
        maximizeWindowButton.Invalidate();
        int windowButtonGap = (int)Math.Round(3 * scale);
        int windowRight = ClientSize.Width - edge - gap;
        closeWindowButton.Bounds = new Rectangle(windowRight - windowButtonWidth, top, windowButtonWidth, blockHeight);
        maximizeWindowButton.Bounds = new Rectangle(closeWindowButton.Left - windowButtonGap - windowButtonWidth, top, windowButtonWidth, blockHeight);
        minimizeWindowButton.Bounds = new Rectangle(maximizeWindowButton.Left - windowButtonGap - windowButtonWidth, top, windowButtonWidth, blockHeight);
        int contentLeft = brandBounds.Right + (int)Math.Round(18 * scale);
        int windowControlsLeft = minimizeWindowButton.Left - gap * 2;
        int contentWidth = Math.Max(0, windowControlsLeft - contentLeft);
        int helpWidth = Math.Min((int)Math.Round(78 * scale), contentWidth);
        int versionWidth = Math.Min((int)Math.Round(72 * scale), Math.Max(0, contentWidth - helpWidth - gap * 3));
        versionBounds = new Rectangle(contentLeft, top, versionWidth, blockHeight);
        int identityStart = Math.Min(windowControlsLeft, versionBounds.Right + helpWidth + gap * 3);
        int identityArea = Math.Max(0, windowControlsLeft - identityStart);
        int riotWidth = Math.Min((int)Math.Round(132 * scale), Math.Max(0, (identityArea - gap) * 2 / 5));
        int accountWidth = Math.Min((int)Math.Round(228 * scale), Math.Max(0, identityArea - riotWidth - gap));
        int accountLeft = Math.Max(identityStart, windowControlsLeft - riotWidth - gap - accountWidth);
        accountBounds = new Rectangle(accountLeft, top, accountWidth, blockHeight);
        helpButton.Bounds = new Rectangle(accountBounds.Left - gap - helpWidth, top, helpWidth, blockHeight);
        riotStateBounds = new Rectangle(accountBounds.Right + gap, top, riotWidth, blockHeight);
        Invalidate(new Rectangle(0, 0, ClientSize.Width, FrameHeaderHeight));
    }

    protected override void OnPaintBackground(PaintEventArgs e)
    {
        base.OnPaintBackground(e);
        NativeHeaderPainter.PaintSurface(e.Graphics, new Rectangle(0, 0, ClientSize.Width, FrameHeaderHeight));
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        if (webHeaderActive) return;
        NativeHeaderPainter.DrawBrand(e.Graphics, brandBounds, brandImage);
        NativeHeaderPainter.DrawVersion(e.Graphics, versionBounds, appVersion);
        NativeHeaderPainter.DrawPlayerIdentity(e.Graphics, accountBounds, selectedRiotId, selectedRiotRegion, FrameDpi, profileAvatar);
        NativeHeaderPainter.DrawIndicator(e.Graphics, riotStateBounds, 1, riotStateText, riotStateColor, riotStateDot, FrameDpi);
        int dividerHeight = (int)Math.Round(18 * FrameDpi / 96.0);
        int dividerTop = (FrameHeaderHeight - dividerHeight) / 2;
        if (versionBounds.Width > 0 && helpButton.Left > versionBounds.Right)
            NativeHeaderPainter.DrawDivider(e.Graphics, versionBounds.Right + (int)Math.Round(8 * FrameDpi / 96.0),
                dividerTop, dividerHeight, FrameDpi);
        if (riotStateBounds.Width > 0)
            NativeHeaderPainter.DrawDivider(e.Graphics, (riotStateBounds.Right + minimizeWindowButton.Left) / 2,
                dividerTop, dividerHeight, FrameDpi);
    }

    protected override void OnLayout(LayoutEventArgs e)
    {
        base.OnLayout(e);
        LayoutNativeHeader();
    }


    protected override void WndProc(ref Message m)
    {
        if (m.Msg == 0x0024 && m.LParam != IntPtr.Zero) { // WM_GETMINMAXINFO
            base.WndProc(ref m);
            Screen monitor = IsHandleCreated ? Screen.FromHandle(m.HWnd) : Screen.FromRectangle(Bounds);
            NativeFrame.MinMaxInfo limits = (NativeFrame.MinMaxInfo)Marshal.PtrToStructure(
                m.LParam, typeof(NativeFrame.MinMaxInfo));
            limits.SetMaximizedArea(monitor.Bounds, monitor.WorkingArea);
            Marshal.StructureToPtr(limits, m.LParam, false);
            m.Result = IntPtr.Zero;
            return;
        }
        if (m.Msg == 0x0046 && m.LParam != IntPtr.Zero) { // WM_WINDOWPOSCHANGING
            base.WndProc(ref m);
            if (NativeFrame.IsZoomed(m.HWnd) && !NativeFrame.IsIconic(m.HWnd))
            {
                NativeFrame.WindowPosition position = (NativeFrame.WindowPosition)Marshal.PtrToStructure(
                    m.LParam, typeof(NativeFrame.WindowPosition));
                if (position.ChangesBounds)
                {
                    // WINDOWPOS has absolute coordinates after the system's monitor adjustments.
                    Rectangle requested = position.RequestedBounds(Bounds);
                    Rectangle workArea = Screen.FromRectangle(requested).WorkingArea;
                    position.FitWorkArea(requested, workArea);
                    Marshal.StructureToPtr(position, m.LParam, false);
                }
            }
            return;
        }
        if (m.Msg == 0x0047) { // WM_WINDOWPOSCHANGED
            base.WndProc(ref m);
            FitActualMaximizedBounds(m.HWnd);
            PublishWebWindowState();
            return;
        }
        if (m.Msg == 0x83 && m.LParam != IntPtr.Zero) { // WM_NCCALCSIZE
            // The first RECT is the proposed window in both forms of WM_NCCALCSIZE.
            NativeFrame.Rect original = (NativeFrame.Rect)Marshal.PtrToStructure(m.LParam, typeof(NativeFrame.Rect));
            if (NativeFrame.IsZoomed(m.HWnd))
            {
                // The system can propose an outer frame that extends past the work area.
                original.RestrictTo(Screen.FromRectangle(original.Bounds).WorkingArea);
                Marshal.StructureToPtr(original, m.LParam, false);
                m.Result = IntPtr.Zero;
                return;
            }
            base.WndProc(ref m);
            NativeFrame.Rect client = (NativeFrame.Rect)Marshal.PtrToStructure(m.LParam, typeof(NativeFrame.Rect));
            client.Top = original.Top;
            Marshal.StructureToPtr(client, m.LParam, false);
            m.Result = IntPtr.Zero;
            return;
        }
        if (m.Msg == 0x84) { // WM_NCHITTEST: the client owns the custom caption buttons.
            Point local = PointToClient(NativeFrame.ScreenPoint(m.LParam));
            if (IsWindowButtonAt(minimizeWindowButton, local) || IsWindowButtonAt(maximizeWindowButton, local) ||
                IsWindowButtonAt(closeWindowButton, local))
            {
                m.Result = (IntPtr)1; // HTCLIENT
                return;
            }
            int hit = NativeFrame.HitTest(local, ClientSize, FrameEdge, FrameHeaderHeight,
                NativeFrame.IsZoomed(m.HWnd));
            if (hit == 2 && ((webHeaderActive && view.Bounds.Contains(local)) ||
                    GetChildAtPoint(local, GetChildAtPointSkip.Invisible) is Button)) hit = 1;
            m.Result = (IntPtr)hit;
            return;
        }
        base.WndProc(ref m);
        if (m.Msg == 0x02e0 && m.LParam != IntPtr.Zero && WindowState == FormWindowState.Normal) { // WM_DPICHANGED
            NativeFrame.Rect suggested = (NativeFrame.Rect)Marshal.PtrToStructure(m.LParam, typeof(NativeFrame.Rect));
            if (Bounds != Rectangle.FromLTRB(suggested.Left, suggested.Top, suggested.Right, suggested.Bottom))
                SetWindowPos(Handle, IntPtr.Zero, suggested.Left, suggested.Top, suggested.Right - suggested.Left,
                    suggested.Bottom - suggested.Top, QueuePositionFlags);
        }
        if (m.Msg == 0x02e0) LayoutNativeHeader();
    }

    static bool IsWindowButtonAt(HeaderWindowButton button, Point point)
    {
        return button != null && button.Visible && button.Bounds.Contains(point);
    }

    void FitActualMaximizedBounds(IntPtr hwnd)
    {
        if (fittingMaximizedBounds || !Visible || !NativeFrame.IsZoomed(hwnd) || NativeFrame.IsIconic(hwnd)) return;
        NativeFrame.Rect actual;
        if (!NativeFrame.GetWindowRect(hwnd, out actual)) return;
        Rectangle workArea = Screen.FromHandle(hwnd).WorkingArea;
        if (actual.Bounds == workArea) return;

        fittingMaximizedBounds = true;
        try {
            SetWindowPos(hwnd, IntPtr.Zero, workArea.Left, workArea.Top, workArea.Width, workArea.Height,
                QueuePositionFlags | SwpNoSendChanging);
        }
        finally { fittingMaximizedBounds = false; }
    }

    void ApplyWindowChrome()
    {
        try
        {
            int enabled = 1;
            int result = DwmSetWindowAttribute(Handle, DwmwaUseImmersiveDarkMode, ref enabled, sizeof(int));
            if (result != 0)
                DwmSetWindowAttribute(Handle, DwmwaUseImmersiveDarkModeLegacy, ref enabled, sizeof(int));

            int caption = ColorTranslator.ToWin32(NativeHeaderPalette.Surface);
            int text = ColorTranslator.ToWin32(Color.FromArgb(229, 243, 255));
            int border = ColorTranslator.ToWin32(Color.FromArgb(3, 27, 45));
            DwmSetWindowAttribute(Handle, DwmwaCaptionColor, ref caption, sizeof(int));
            DwmSetWindowAttribute(Handle, DwmwaTextColor, ref text, sizeof(int));
            DwmSetWindowAttribute(Handle, DwmwaBorderColor, ref border, sizeof(int));
        }
        catch (DllNotFoundException) { }
        catch (EntryPointNotFoundException) { }
    }

    async Task InitializeView()
    {
        try
        {
            CoreWebView2Environment environment = await CoreWebView2Environment.CreateAsync(null, profile);
            if (IsDisposed) return;
            await view.EnsureCoreWebView2Async(environment);
            if (IsDisposed) return;
            CoreWebView2 core = view.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = true;
            core.WebMessageReceived += async (sender, message) => {
                if (message.Source != origin + "/" + target.Fragment) return;
                string choice;
                try { choice = message.TryGetWebMessageAsString(); } catch { return; }
                if (choice == "header-web-ready") {
                    if (!webHeaderActive) {
                        webHeaderActive = true;
                        helpButton.Visible = false;
                        minimizeWindowButton.Visible = false;
                        maximizeWindowButton.Visible = false;
                        closeWindowButton.Visible = false;
                        LayoutNativeHeader();
                    }
                    webWindowMaximized = null;
                    PublishWebWindowState();
                    return;
                }
                if (webHeaderActive && !closePromptOpen && !shuttingDown) {
                    if (choice == "window-minimize") {
                        RunWindowButtonCommand(NativeFrame.SwMinimize);
                        return;
                    }
                    if (choice == "window-toggle-maximize") {
                        RunWindowButtonCommand(NativeFrame.MaximizeOrRestoreCommand(NativeFrame.IsZoomed(Handle)));
                        return;
                    }
                    if (choice == "window-close") {
                        Close();
                        return;
                    }
                }
                if (choice == "header-help-focus") {
                    if (!closePromptOpen && helpButton.CanFocus) helpButton.Focus();
                    return;
                }
                if (choice == "queue-phase:Matchmaking" || choice == "queue-phase:other" || choice == "queue-phase:unknown") {
                    ApplyQueuePhase(choice.Substring("queue-phase:".Length));
                    return;
                }
                if (ApplyNativeHeaderControls(choice)) return;
                if (choice != null && choice.StartsWith("header-indicators:", StringComparison.Ordinal)) {
                    ApplyHeaderIndicators(choice);
                    return;
                }
                if (choice != null && choice.StartsWith("header-identity:", StringComparison.Ordinal)) {
                    ApplyHeaderIdentity(choice);
                    return;
                }
                if (choice != null && choice.StartsWith("header-avatar:", StringComparison.Ordinal)) {
                    ApplyHeaderAvatar(choice);
                    return;
                }
                if (!closePromptOpen) return;
                if (choice != "close:tray" && choice != "close:exit" && choice != "close:restart" && choice != "close:cancel") return;
                closePromptOpen = false;
                if (choice == "close:tray") Hide();
                if (choice == "close:exit") await StopBackend();
                if (choice == "close:restart") await RestartApplication();
            };
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.NavigationStarting += (s, e) => {
                if (IsLocal(e.Uri) || IsExportBlob(e.Uri)) return;
                e.Cancel = true;
                if (e.IsUserInitiated) OpenExternal(e.Uri);
            };
            core.FrameNavigationStarting += (s, e) => { e.Cancel = !IsLocal(e.Uri); };
            core.NewWindowRequested += (s, e) => {
                e.Handled = true;
                if (e.IsUserInitiated) OpenExternal(e.Uri);
            };
            core.PermissionRequested += (s, e) => { e.State = CoreWebView2PermissionState.Deny; };
            core.DownloadStarting += SaveExport;
            core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            core.WebResourceRequested += (s, e) => {
                if (IsLocal(e.Request.Uri) || IsExportBlob(e.Request.Uri) ||
                        e.Request.Uri.StartsWith("data:", StringComparison.Ordinal)) return;
                e.Response = environment.CreateWebResourceResponse(
                    new MemoryStream(new byte[0]), 403, "Forbidden", "Content-Type: text/plain");
            };
            try {
                core.Settings.IsNonClientRegionSupportEnabled = true;
                await core.AddScriptToExecuteOnDocumentCreatedAsync("window.somonNativeWebHeader = true;");
            } catch (NotImplementedException) { }
            if (IsDisposed) return;
            core.Navigate(target.AbsoluteUri);
            ready = true;
            return;
        }
        catch (Exception error)
        {
            if (IsDisposed) return;
            CoachWindow.LogStartup("Falha de inicialização do WebView2 (" + error.GetType().Name + ").");
        }
        if (Environment.GetEnvironmentVariable("SETUP_COACH_STARTUP_WINDOW") == "1" &&
                !await Task.Run(() => StopBackendRequest()))
            CoachWindow.LogStartup("O servidor não confirmou o encerramento após falha do WebView2.");
        if (IsDisposed) return;
        CoachWindow.ShowError("Não foi possível abrir a janela. Verifique o Microsoft WebView2 Runtime Evergreen x64 e tente novamente pelo atalho do Setup Coach.");
        ExitWindow();
    }

    bool IsLocal(string value)
    {
        Uri uri;
        return Uri.TryCreate(value, UriKind.Absolute, out uri) && uri.UserInfo.Length == 0 &&
            uri.Scheme == "http" && uri.Host == "127.0.0.1" &&
            uri.GetLeftPart(UriPartial.Authority) == origin;
    }

    bool IsExportBlob(string value)
    {
        if (value == null || !value.StartsWith("blob:", StringComparison.Ordinal)) return false;
        Uri inner;
        return Uri.TryCreate(value.Substring(5), UriKind.Absolute, out inner) &&
            IsLocal(inner.AbsoluteUri) && inner.Query.Length == 0 && inner.Fragment.Length == 0;
    }

    void OpenExternal(string value)
    {
        Uri uri;
        if (!TryExternal(value, token, out uri)) return;
        try { Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute = true }); }
        catch { CoachWindow.ShowError("Não foi possível abrir a fonte no navegador padrão."); }
    }

    internal static bool TryExternal(string value, string token, out Uri uri)
    {
        uri = null;
        if (!Uri.TryCreate(value, UriKind.Absolute, out uri) || uri.Scheme != "https" ||
                uri.UserInfo.Length != 0 || !uri.IsDefaultPort ||
                value.IndexOf(token, StringComparison.Ordinal) >= 0 ||
                Uri.UnescapeDataString(value).IndexOf(token, StringComparison.Ordinal) >= 0 ||
                Uri.UnescapeDataString(value).IndexOf("token=", StringComparison.OrdinalIgnoreCase) >= 0)
            return false;
        if (uri.Host == "www.youtube.com" || uri.Host == "www.leagueoflegends.com")
            return true;
        string[] sources = { "op.gg", "mobalytics.gg", "porofessor.gg", "developer.riotgames.com",
            "static.developer.riotgames.com", "ollama.com", "docs.ollama.com", "github.com" };
        foreach (string source in sources)
        {
            if (uri.Host != source && !uri.Host.EndsWith("." + source, StringComparison.OrdinalIgnoreCase))
                continue;
            return true;
        }
        return false;
    }

    void SaveExport(object sender, CoreWebView2DownloadStartingEventArgs args)
    {
        args.Cancel = true;
        args.Handled = true;
        string mime = args.DownloadOperation.MimeType.Split(';')[0].Trim();
        if (!IsExportBlob(args.DownloadOperation.Uri) ||
                !String.Equals(mime, "application/json", StringComparison.OrdinalIgnoreCase)) return;
        CoreWebView2Deferral deferral = args.GetDeferral();
        try
        {
            // A modal dialog must start after DownloadStarting returns. A nested
            // message loop inside a WebView2 callback prevents other callbacks.
            BeginInvoke(new Action(() => {
                using (deferral)
                {
                    if (!IsDisposed && !exitRequested) ShowExportDialog(args);
                }
            }));
        }
        catch
        {
            args.Cancel = true;
            deferral.Dispose();
        }
    }

    void ShowExportDialog(CoreWebView2DownloadStartingEventArgs args)
    {
        try
        {
            using (SaveFileDialog dialog = new SaveFileDialog())
            {
                dialog.Title = "Exportar histórico do Setup Coach";
                dialog.Filter = "Arquivo JSON (*.json)|*.json";
                dialog.DefaultExt = "json";
                dialog.AddExtension = true;
                dialog.OverwritePrompt = true;
                dialog.CheckPathExists = true;
                dialog.RestoreDirectory = true;
                dialog.InitialDirectory = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
                dialog.FileName = "setup-coach-historico-" + DateTime.Now.ToString("yyyy-MM-dd") + ".json";
                if (dialog.ShowDialog(this) != DialogResult.OK) return;
                if (!String.Equals(Path.GetExtension(dialog.FileName), ".json", StringComparison.OrdinalIgnoreCase))
                {
                    CoachWindow.ShowError("Escolha um arquivo com a extensão .json para exportar o histórico.");
                    return;
                }
                args.ResultFilePath = Path.GetFullPath(dialog.FileName);
                args.Cancel = false;
            }
        }
        catch
        {
            args.Cancel = true;
            CoachWindow.ShowError("Não foi possível preparar a exportação. Escolha outra pasta e tente novamente.");
        }
    }

    bool StopBackendRequest()
    {
        try
        {
            HttpWebRequest request = (HttpWebRequest)WebRequest.Create(origin + "/api/action");
            request.Proxy = null;
            request.AllowAutoRedirect = false;
            request.Timeout = 2000;
            request.ReadWriteTimeout = 2000;
            request.Headers["Origin"] = origin;
            request.Headers["X-Setup-Token"] = token;
            request.Method = "POST";
            byte[] data = Encoding.UTF8.GetBytes("{\"action\":\"shutdown\"}");
            request.ContentType = "application/json";
            request.ContentLength = data.Length;
            using (Stream output = request.GetRequestStream()) output.Write(data, 0, data.Length);
            using (HttpWebResponse response = (HttpWebResponse)request.GetResponse())
            {
                if (response.StatusCode != HttpStatusCode.OK || response.ContentLength > 4096 ||
                        !response.ContentType.StartsWith("application/json", StringComparison.OrdinalIgnoreCase)) return false;
                using (Stream input = response.GetResponseStream())
                {
                    byte[] buffer = new byte[4097];
                    int count = 0, read;
                    while (count < buffer.Length && (read = input.Read(buffer, count, buffer.Length - count)) > 0)
                        count += read;
                    return count <= 4096 && Regex.IsMatch(Encoding.UTF8.GetString(buffer, 0, count),
                        "\"ok\"\\s*:\\s*true");
                }
            }
        }
        catch { return false; }
    }

    async Task StopBackend()
    {
        if (shuttingDown || exitRequested) return;
        shuttingDown = true;
        bool stopped = await Task.Run(() => StopBackendRequest());
        if (stopped) stopped = await WaitForBackendState(false);
        else stopped = !await Task.Run(() => BackendResponds());
        shuttingDown = false;
        if (IsDisposed) return;
        if (stopped) ExitWindow();
        else CoachWindow.ShowError("Não foi possível encerrar o acompanhamento. Abra o painel para conferir a conexão e tente novamente.");
    }

    async Task RestartApplication()
    {
        if (shuttingDown || exitRequested) return;
        shuttingDown = true;
        bool stopped = await Task.Run(() => StopBackendRequest());
        if (IsDisposed) return;
        if (!stopped)
        {
            shuttingDown = false;
            CoachWindow.ShowError("Não foi possível reiniciar porque o acompanhamento não confirmou o encerramento. Tente novamente.");
            return;
        }

        if (!await WaitForBackendState(false))
        {
            shuttingDown = false;
            CoachWindow.ShowError("O acompanhamento recebeu o pedido para encerrar, mas ainda está finalizando. Tente reiniciar novamente em alguns segundos.");
            return;
        }

        ExitWindow();
        try
        {
            Process.Start(new ProcessStartInfo(Application.ExecutablePath)
            {
                UseShellExecute = false,
                CreateNoWindow = true,
                WorkingDirectory = Path.GetDirectoryName(Application.ExecutablePath)
            });
            if (!await WaitForBackendState(true))
                CoachWindow.ShowError("O iniciador foi aberto, mas o Companion ainda não respondeu. Tente abrir pelo atalho Setup Coach.");
        }
        catch
        {
            CoachWindow.ShowError("O aplicativo foi encerrado, mas não foi possível reabri-lo. Use o atalho Setup Coach para iniciar novamente.");
        }
    }

    async Task<bool> WaitForBackendState(bool expectedRunning)
    {
        for (int attempt = 0; attempt < 60; attempt++)
        {
            bool running = await Task.Run(() => BackendResponds());
            if (running == expectedRunning) return true;
            await Task.Delay(200);
        }
        return false;
    }

    bool BackendResponds()
    {
        try
        {
            HttpWebRequest request = (HttpWebRequest)WebRequest.Create(origin + "/api/session");
            request.Proxy = null;
            request.AllowAutoRedirect = false;
            request.Timeout = 500;
            request.ReadWriteTimeout = 500;
            request.Headers["Origin"] = origin;
            using (HttpWebResponse response = (HttpWebResponse)request.GetResponse())
                return true;
        }
        catch (WebException error)
        {
            if (error.Response == null) return false;
            using (error.Response) return true;
        }
        catch { return false; }
    }

    bool closePromptOpen;
    async Task HandleFormClosing(FormClosingEventArgs e)
    {
        if (exitRequested || e.CloseReason == CloseReason.WindowsShutDown ||
                e.CloseReason == CloseReason.TaskManagerClosing) return;
        e.Cancel = true;
        if (shuttingDown || closePromptOpen) return;
        closePromptOpen = true;
        if (ready)
        {
            try {
                string shown = await view.CoreWebView2.ExecuteScriptAsync(
                    "typeof window.setupCoachShowCloseDialog === 'function' && (window.setupCoachShowCloseDialog(), true)");
                if (shown == "true") return;
            } catch { }
        }
        if (IsDisposed) return;
        CloseChoice choice = CloseChoiceDialog.Show(this);
        closePromptOpen = false;
        if (choice == CloseChoice.Tray) Hide();
        else if (choice == CloseChoice.Exit) await StopBackend();
    }

    void RestoreWindow()
    {
        if (exitRequested || IsDisposed) return;
        if (!Visible) Show();
        if (NativeFrame.IsIconic(Handle)) ShowWindow(Handle, NativeFrame.SwRestore);
        Activate();
    }

    void ExitWindow()
    {
        exitRequested = true;
        Close();
    }
}

