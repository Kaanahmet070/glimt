// Glimt: the window, the tray icon and the start/stop of engine/panel.py. The page itself is in ui/.
// Build with:  python tools\build.py      (C# 5, compiled by the compiler that ships with Windows)
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("Glimt")]
[assembly: AssemblyProduct("Glimt")]
[assembly: AssemblyDescription("Glimt")]

static class Program
{
    public static readonly string Root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    public static readonly string Lib = Path.Combine(Root, "app");
    public static readonly string Data = Path.Combine(Root, "data");  // personal, stays when Glimt is updated

    [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(int pid);

    [STAThread]
    static int Main(string[] args)
    {
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object s, ResolveEventArgs e)
        {
            string p = Path.Combine(Lib, new AssemblyName(e.Name).Name + ".dll");
            return File.Exists(p) ? Assembly.LoadFrom(p) : null;
        };
        string a = args.Length > 0 ? args[0] : "";
        if (a == "--icon") { Art.WriteIco(args[1]); return 0; }
        Say.Load();
        if (a == "--install") { Links.Install(); return 0; }

        Directory.CreateDirectory(Data);
        bool first;
        using (Mutex one = new Mutex(true, @"Local\GlimtApp", out first))
        using (EventWaitHandle show = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\GlimtShow"))
        using (EventWaitHandle quit = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\GlimtQuit"))
        {
            if (a == "--quit") { if (!first) quit.Set(); return 0; }
            if (!first) { AllowSetForegroundWindow(-1); show.Set(); return 0; }
            quit.Reset();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Run(a == "--tray", show, quit);
            GC.KeepAlive(one);
        }
        return 0;
    }

    static void Run(bool hidden, WaitHandle show, WaitHandle quit)
    {
        MainWindow w = new MainWindow(hidden);
        IntPtr h = w.Handle;  // create it now, so the events below can reach it while it is still hidden
        ThreadPool.RegisterWaitForSingleObject(show, delegate { w.Post(w.Reveal); }, null, -1, false);
        ThreadPool.RegisterWaitForSingleObject(quit, delegate { w.Post(w.Quit); }, null, -1, true);
        Application.Run(new ApplicationContext());
        w.Cleanup();
    }
}

// ---------------------------------------------------------------- English or Turkish: chosen in the window, else as Windows
static class Say
{
    public static bool Turkish = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "tr";
    public static string In(string en, string tr) { return Turkish ? tr : en; }
    public static void Load()
    {
        try
        {
            object v; string f = File.ReadAllText(Path.Combine(Program.Data, "config.json"));
            if (new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(f).TryGetValue("lang", out v)) Turkish = (v as string) == "tr";
        }
        catch (Exception) { }
    }
}

// ---------------------------------------------------------------- start menu, desktop, start with Windows
static class Links
{
    static string In(Environment.SpecialFolder f) { return Path.Combine(Environment.GetFolderPath(f), "Glimt.lnk"); }
    public static string Startup { get { return In(Environment.SpecialFolder.Startup); } }

    static void Make(string path, string args)
    {
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic l = shell.CreateShortcut(path);
        l.TargetPath = Path.Combine(Program.Root, "Glimt.exe");
        l.Arguments = args;
        l.WorkingDirectory = Program.Root;
        l.Description = Say.In("Your lights, following Claude", "Işıklarını yönet");
        l.Save();
    }
    public static void Install()
    {
        Make(In(Environment.SpecialFolder.DesktopDirectory), "");
        Make(In(Environment.SpecialFolder.Programs), "");
    }
    public static void SetStartup(bool on)
    {
        if (on) Make(Startup, "--tray"); else if (File.Exists(Startup)) File.Delete(Startup);
    }
}

// ---------------------------------------------------------------- the ring of light
static class Art
{
    public static readonly Color Daylight = Color.FromArgb(255, 214, 170);

    static void Ring(Graphics g, float size, float radius, float width, Color c)
    {
        using (Pen p = new Pen(c, width)) g.DrawEllipse(p, size / 2 - radius, size / 2 - radius, radius * 2, radius * 2);
    }
    public static Bitmap Halo(int n, Color c, bool plate)
    {
        Bitmap b = new Bitmap(n, n, PixelFormat.Format32bppArgb);
        using (Graphics g = Graphics.FromImage(b))
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            float s = n;
            if (plate)
            {
                float r = s * 0.23f, d = r * 2;
                using (GraphicsPath p = new GraphicsPath())
                {
                    p.AddArc(0, 0, d, d, 180, 90); p.AddArc(s - d, 0, d, d, 270, 90);
                    p.AddArc(s - d, s - d, d, d, 0, 90); p.AddArc(0, s - d, d, d, 90, 90); p.CloseFigure();
                    using (LinearGradientBrush q = new LinearGradientBrush(new RectangleF(0, 0, s, s),
                        Color.FromArgb(52, 49, 84), Color.FromArgb(22, 23, 38), 90f)) g.FillPath(q, p);
                }
                float R = s * 0.27f;
                if (n >= 32)
                {
                    for (int i = 14; i > 0; i--) Ring(g, s, R, s * (0.07f + i * 0.022f), Color.FromArgb(9, 255, 150, 70));
                    Ring(g, s, s * 0.41f, s * 0.014f, Color.FromArgb(70, c));
                }
                Ring(g, s, R, s * (n < 32 ? 0.13f : 0.085f), c);
                using (SolidBrush q = new SolidBrush(Color.FromArgb(255, 150, 70)))
                { float k = s * (n < 32 ? 0.1f : 0.075f); g.FillEllipse(q, s / 2 - k, s / 2 - k, k * 2, k * 2); }
            }
            else
            {
                Ring(g, s, s * 0.38f, s * 0.15f, c);
                using (SolidBrush q = new SolidBrush(c)) { float k = s * 0.14f; g.FillEllipse(q, s / 2 - k, s / 2 - k, k * 2, k * 2); }
            }
        }
        return b;
    }
    public static void WriteIco(string path)
    {
        int[] sizes = { 16, 20, 24, 32, 40, 48, 64, 128, 256 };
        List<byte[]> png = new List<byte[]>();
        foreach (int n in sizes)
            using (Bitmap b = Halo(n, Daylight, true)) using (MemoryStream m = new MemoryStream()) { b.Save(m, ImageFormat.Png); png.Add(m.ToArray()); }
        using (BinaryWriter w = new BinaryWriter(File.Create(path)))
        {
            w.Write((short)0); w.Write((short)1); w.Write((short)sizes.Length);
            int at = 6 + 16 * sizes.Length;
            for (int i = 0; i < sizes.Length; i++)
            {
                w.Write((byte)(sizes[i] & 255)); w.Write((byte)(sizes[i] & 255)); w.Write((short)0);
                w.Write((short)1); w.Write((short)32); w.Write(png[i].Length); w.Write(at); at += png[i].Length;
            }
            foreach (byte[] p in png) w.Write(p);
        }
    }
}

// ---------------------------------------------------------------- panel.py, hidden, gone when Glimt is gone
class Server
{
    public int Port;
    Process proc;
    readonly JavaScriptSerializer json = new JavaScriptSerializer();

    static string Python()
    {
        List<string> dirs = new List<string>();
        dirs.Add(Path.Combine(Program.Root, "python"));  // the release brings its own
        dirs.AddRange((Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'));
        foreach (string home in new string[] { Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Python") })
            if (Directory.Exists(home)) dirs.AddRange(Directory.GetDirectories(home, "Python3*"));
        foreach (string d in dirs)
        {
            if (d.Trim().Length == 0 || d.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) >= 0) continue;
            try { string p = Path.Combine(d.Trim().Trim('"'), "pythonw.exe"); if (File.Exists(p)) return p; } catch (ArgumentException) { }
        }
        return null;
    }
    public string Start()
    {
        string py = Python();
        if (py == null) return Say.In("Python was not found. Glimt uses Python 3.10 or newer to drive the lights. Install it from python.org and try again.", "Python bulunamadı. Glimt, ışıkları sürmek için Python 3.10 veya yenisini kullanır. python.org adresinden kurup tekrar dene.");
        TcpListener l = new TcpListener(IPAddress.Loopback, 0); l.Start();
        Port = ((IPEndPoint)l.LocalEndpoint).Port; l.Stop();
        ProcessStartInfo i = new ProcessStartInfo(py, string.Format("\"{0}\" --no-browser --port {1} --parent {2}",
            Path.Combine(Program.Root, "engine", "panel.py"), Port, Process.GetCurrentProcess().Id));
        i.UseShellExecute = false; i.CreateNoWindow = true; i.WorkingDirectory = Program.Root;
        proc = Process.Start(i);
        for (int n = 0; n < 150; n++)
        {
            if (proc.HasExited) return Say.In("The light engine did not start (code ", "Işık motoru başlamadı (kod ") + proc.ExitCode + ").";
            try { using (TcpClient c = new TcpClient()) { c.Connect(IPAddress.Loopback, Port); return null; } }
            catch (SocketException) { Thread.Sleep(100); }
        }
        return Say.In("The light engine did not answer within 15 seconds.", "Işık motoru 15 saniyede yanıt vermedi.");
    }
    public bool Alive { get { return proc != null && !proc.HasExited; } }
    public void Stop() { try { if (Alive) proc.Kill(); } catch (Exception) { } }

    public Dictionary<string, object> Call(string path, object body)
    {
        HttpWebRequest r = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + Port + path);
        r.Proxy = null; r.Timeout = 6000; r.Headers["X-Panel"] = "1";
        if (body != null)
        {
            byte[] b = Encoding.UTF8.GetBytes(json.Serialize(body));
            r.Method = "POST"; r.ContentType = "application/json"; r.ContentLength = b.Length;
            using (Stream s = r.GetRequestStream()) s.Write(b, 0, b.Length);
        }
        using (WebResponse a = r.GetResponse()) using (StreamReader s = new StreamReader(a.GetResponseStream(), Encoding.UTF8))
            return json.Deserialize<Dictionary<string, object>>(s.ReadToEnd());
    }
}

// ---------------------------------------------------------------- dark tray menu
class NightColors : ProfessionalColorTable
{
    static readonly Color Bg = Color.FromArgb(31, 33, 51), Hi = Color.FromArgb(51, 54, 80), Li = Color.FromArgb(58, 61, 88);
    public override Color ToolStripDropDownBackground { get { return Bg; } }
    public override Color ImageMarginGradientBegin { get { return Bg; } }
    public override Color ImageMarginGradientMiddle { get { return Bg; } }
    public override Color ImageMarginGradientEnd { get { return Bg; } }
    public override Color MenuItemSelected { get { return Hi; } }
    public override Color MenuItemBorder { get { return Hi; } }
    public override Color MenuBorder { get { return Li; } }
    public override Color SeparatorDark { get { return Li; } }
    public override Color SeparatorLight { get { return Li; } }
    public override Color CheckBackground { get { return Hi; } }
    public override Color CheckSelectedBackground { get { return Hi; } }
    public override Color CheckPressedBackground { get { return Hi; } }
}
class NightRenderer : ToolStripProfessionalRenderer
{
    public NightRenderer() : base(new NightColors()) { RoundedEdges = false; }
    protected override void OnRenderItemText(ToolStripItemTextRenderEventArgs e)
    { e.TextColor = e.Item.Enabled ? Color.FromArgb(240, 237, 245) : Color.FromArgb(160, 160, 185); base.OnRenderItemText(e); }
    protected override void OnRenderArrow(ToolStripArrowRenderEventArgs e) { e.ArrowColor = Color.FromArgb(200, 198, 215); base.OnRenderArrow(e); }
    protected override void OnRenderItemCheck(ToolStripItemImageRenderEventArgs e)
    {
        Rectangle r = e.ImageRectangle; e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
        int d = Math.Max(6, r.Height / 2);
        using (SolidBrush b = new SolidBrush(Art.Daylight)) e.Graphics.FillEllipse(b, r.X + (r.Width - d) / 2, r.Y + (r.Height - d) / 2, d, d);
    }
}

class MainWindow : Form
{
    static readonly Color Night = Color.FromArgb(24, 25, 40);
    const string Repo = "https://github.com/Kaanahmet070/glimt";
    readonly Server server = new Server();
    readonly NotifyIcon tray = new NotifyIcon();
    ToolStripMenuItem state = new ToolStripMenuItem(Say.In("All quiet", "Her şey sakin")), keyboard = new ToolStripMenuItem(Say.In("Laptop keyboard", "Laptop klavyesi"));
    readonly Dictionary<string, Icon> halos = new Dictionary<string, Icon>();
    readonly string prefsPath = Path.Combine(Program.Data, "window.json");
    Dictionary<string, object> prefs = new Dictionary<string, object>();
    readonly System.Windows.Forms.Timer clock = new System.Windows.Forms.Timer();
    WebView2 web;
    Label note;
    bool hiddenStart, leaving, dirty, opened, starting, polling;
    string signal = "";
    int restarts;

    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int a, ref int v, int size);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);

    public MainWindow(bool hidden)
    {
        hiddenStart = hidden;
        LoadPrefs();
        Text = "Glimt";
        BackColor = Night;
        AutoScaleMode = AutoScaleMode.Dpi;
        using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("glimt.ico")) if (s != null) Icon = new Icon(s);
        MinimumSize = new Size(820, 600);
        StartPosition = FormStartPosition.Manual;
        PlaceWindow();
        note = new Label();
        note.Dock = DockStyle.Fill; note.TextAlign = ContentAlignment.MiddleCenter; note.Text = Say.In("Connecting to your lights…", "Işıklara bağlanıyor…");
        note.ForeColor = Color.FromArgb(170, 168, 192); note.Font = new Font("Segoe UI", 11f);
        Controls.Add(note);
        BuildTray();
        clock.Interval = 1000; clock.Tick += delegate { Poll(); };
        Boot();
    }

    public void Post(Action a) { try { BeginInvoke(a); } catch (InvalidOperationException) { } }

    // ------------------------------------------------ preferences
    void LoadPrefs()
    {
        try { prefs = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(prefsPath)) ?? prefs; }
        catch (Exception) { }
    }
    void SavePrefs() { try { File.WriteAllText(prefsPath, new JavaScriptSerializer().Serialize(prefs)); } catch (IOException) { } }
    bool Pref(string k, bool d) { object v; return prefs.TryGetValue(k, out v) && v is bool ? (bool)v : d; }
    int Num(string k, int d) { object v; return prefs.TryGetValue(k, out v) && v is int ? (int)v : d; }

    void PlaceWindow()
    {
        Rectangle r = new Rectangle(Num("x", -99999), Num("y", -99999), Num("w", 0), Num("h", 0));
        bool ok = false;
        foreach (Screen s in Screen.AllScreens) if (s.WorkingArea.Contains(new Point(r.X + r.Width / 2, r.Y + 20))) ok = true;
        if (!ok || r.Width < 400)
        {
            Rectangle a = Screen.PrimaryScreen.WorkingArea;
            using (Graphics g = Graphics.FromHwnd(IntPtr.Zero))
            {
                float k = g.DpiX / 96f;
                r.Width = Math.Min((int)(1240 * k), a.Width * 92 / 100); r.Height = Math.Min((int)(860 * k), a.Height * 92 / 100);
            }
            r.X = a.X + (a.Width - r.Width) / 2; r.Y = a.Y + (a.Height - r.Height) / 2;
        }
        Bounds = r;
        if (Pref("max", false)) WindowState = FormWindowState.Maximized;
    }
    void RememberPlace()
    {
        if (!opened) return;
        Rectangle r = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
        prefs["x"] = r.X; prefs["y"] = r.Y; prefs["w"] = r.Width; prefs["h"] = r.Height;
        prefs["max"] = WindowState == FormWindowState.Maximized;
        SavePrefs();
    }

    // ------------------------------------------------ window
    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        int on = 1, bg = ColorTranslator.ToWin32(Night), fg = ColorTranslator.ToWin32(Color.FromArgb(240, 237, 245));
        DwmSetWindowAttribute(Handle, 20, ref on, 4);   // dark buttons
        DwmSetWindowAttribute(Handle, 35, ref bg, 4);   // title bar in the colour of the page
        DwmSetWindowAttribute(Handle, 36, ref fg, 4);
        DwmSetWindowAttribute(Handle, 34, ref bg, 4);
    }
    public void Reveal()
    {
        opened = true;
        if (!Visible) Show();
        if (WindowState == FormWindowState.Minimized) WindowState = Pref("max", false) ? FormWindowState.Maximized : FormWindowState.Normal;
        Activate(); SetForegroundWindow(Handle);
        if (web != null) web.Focus();
        Tell("shown");
    }
    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        RememberPlace();
        if (!leaving && e.CloseReason == CloseReason.UserClosing)
        {
            e.Cancel = true;
            if (!Pref("tray", true)) { Quit(); return; }
            Hide();
            if (!Pref("hinted", false))
            {
                prefs["hinted"] = true; SavePrefs();
                tray.ShowBalloonTip(6000, Say.In("Glimt is still running", "Glimt arka planda"), Say.In("Open it from the ring next to the clock. To close it completely, right-click the ring and choose Exit.", "Saatin yanındaki halkadan açabilirsin. Tamamen kapatmak için halkaya sağ tıkla, Çıkış'ı seç."), ToolTipIcon.None);
            }
            return;
        }
        base.OnFormClosing(e);
        if (!e.Cancel && !leaving) { leaving = true; Application.ExitThread(); }  // Windows is shutting down
    }
    public void Quit()
    {
        if (leaving) return;
        if (dirty && Visible && MessageBox.Show(this, Say.In("You have unsaved changes. Exit without saving?", "Kaydedilmemiş değişikliğin var. Kaydetmeden çıkılsın mı?"), "Glimt",
            MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
        leaving = true; RememberPlace(); Application.ExitThread();
    }
    public void Cleanup()
    {
        clock.Stop(); tray.Visible = false; tray.Dispose();
        if (web != null) web.Dispose();
        server.Stop();
    }

    // ------------------------------------------------ page
    async void Boot()
    {
        if (starting) return;
        starting = true;
        tray.Visible = true;
        string bad = await Task.Run(delegate { try { return server.Start(); } catch (Exception x) { return x.Message; } });
        if (bad == null)
        {
            clock.Start(); FillKeyboardMenu();
            try { await OpenPage(); } catch (Exception x) { bad = Say.In("The window could not be opened: ", "Pencere açılamadı: ") + x.Message; }
        }
        starting = false;
        if (bad != null) { note.Text = bad + "\n\n" + Say.In("Click to try again.", "Yeniden denemek için tıkla."); note.Visible = true; note.Cursor = Cursors.Hand; note.Click -= Retry; note.Click += Retry; }
        if (!hiddenStart) Reveal();
        hiddenStart = false;
    }
    void Retry(object s, EventArgs e) { server.Stop(); note.Text = Say.In("Connecting to your lights…", "Işıklara bağlanıyor…"); Boot(); }

    async Task OpenPage()
    {
        if (web == null)
        {
            CoreWebView2Environment.SetLoaderDllFolderPath(Program.Lib);
            CoreWebView2Environment env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Program.Data, "webview"), null);
            web = new WebView2(); web.Dock = DockStyle.Fill; web.DefaultBackgroundColor = Night; web.Visible = true;
            Controls.Add(web);
            await web.EnsureCoreWebView2Async(env);
            CoreWebView2Settings s = web.CoreWebView2.Settings;
            s.AreDefaultContextMenusEnabled = false; s.AreDevToolsEnabled = false; s.IsStatusBarEnabled = false;
            s.AreBrowserAcceleratorKeysEnabled = false; s.IsZoomControlEnabled = false; s.IsGeneralAutofillEnabled = false;
            web.CoreWebView2.NavigationStarting += delegate(object o, CoreWebView2NavigationStartingEventArgs e)
            { if (!e.Uri.StartsWith("http://127.0.0.1:" + server.Port + "/")) e.Cancel = true; };
            web.CoreWebView2.NewWindowRequested += delegate(object o, CoreWebView2NewWindowRequestedEventArgs e) { e.Handled = true; };
            web.CoreWebView2.WebMessageReceived += OnPage;
            web.CoreWebView2.NavigationCompleted += delegate(object o, CoreWebView2NavigationCompletedEventArgs e)
            { if (e.IsSuccess) { note.Visible = false; web.BringToFront(); } };
            web.CoreWebView2.ProcessFailed += delegate { Post(delegate { if (!leaving) web.Reload(); }); };
        }
        dirty = false;
        web.CoreWebView2.Navigate("http://127.0.0.1:" + server.Port + "/");
    }
    void Tell(string what)
    {
        if (web == null || web.CoreWebView2 == null) return;
        Dictionary<string, object> m = new Dictionary<string, object>();
        m["type"] = what; m["tray"] = Pref("tray", true); m["startup"] = File.Exists(Links.Startup);
        web.CoreWebView2.PostWebMessageAsJson(new JavaScriptSerializer().Serialize(m));
    }
    void OnPage(object o, CoreWebView2WebMessageReceivedEventArgs e)
    {
        Dictionary<string, object> m;
        try { m = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(e.WebMessageAsJson); } catch (Exception) { return; }
        object type, v; if (m == null || !m.TryGetValue("type", out type)) return;
        bool on = m.TryGetValue("value", out v) && v is bool && (bool)v;
        string word = m.TryGetValue("text", out v) ? v as string : "";
        switch (type as string)
        {
            case "dirty": dirty = on; break;
            case "tray": prefs["tray"] = on; SavePrefs(); break;
            case "startup": try { Links.SetStartup(on); } catch (Exception) { } break;
            case "keyboard": FillKeyboardMenu(); break;
            case "shortcuts": try { Links.Install(); } catch (Exception) { } break;
            case "lang": Say.Turkish = word == "tr"; BuildTray(); FillKeyboardMenu(); break;
            case "open":  // only these two pages, whatever the message says
                if (word == "releases") Process.Start(Repo + "/releases/latest");
                if (word == "guide") Process.Start(Repo + "/blob/main/docs/ADD-A-LIGHT.md");
                break;
        }
        if ((type as string) != "dirty") Tell("prefs");
    }

    // ------------------------------------------------ tray
    static ToolStripMenuItem Item(string text, Action a)
    { ToolStripMenuItem i = new ToolStripMenuItem(text); i.Click += delegate { a(); }; return i; }

    void BuildTray()
    {
        ContextMenuStrip m = new ContextMenuStrip(), old = tray.ContextMenuStrip;
        state = Item(Say.In("All quiet", "Her şey sakin"), Reveal);
        keyboard = new ToolStripMenuItem(Say.In("Laptop keyboard", "Laptop klavyesi")); keyboard.Available = false;
        m.Renderer = new NightRenderer(); m.Font = new Font("Segoe UI", 9.5f);
        keyboard.DropDown.Renderer = m.Renderer;
        ToolStripMenuItem open = Item(Say.In("Open Glimt", "Glimt'yi aç"), Reveal); open.Font = new Font(m.Font, FontStyle.Bold);
        m.Items.Add(state); m.Items.Add(new ToolStripSeparator());
        m.Items.Add(open); m.Items.Add(keyboard);
        m.Items.Add(Item(Say.In("Stop the lights", "Işıkları durdur"), delegate { Send("/api/send", "action", "stop"); }));
        m.Items.Add(Item(Say.In("Release the desk LED to your phone", "Masa altını telefona bırak"), delegate { Send("/api/desk_release", null, null); }));
        m.Items.Add(new ToolStripSeparator()); m.Items.Add(Item(Say.In("Exit", "Çıkış"), Quit));
        foreach (ToolStripItem i in m.Items) i.Padding = new Padding(2, 4, 2, 4);
        tray.ContextMenuStrip = m;
        if (old != null) { old.Dispose(); return; }  // only the language changed
        tray.Icon = Halo("", Art.Daylight); tray.Text = "Glimt";
        tray.MouseClick += delegate(object s, MouseEventArgs e) { if (e.Button == MouseButtons.Left) Reveal(); };
    }
    Icon Halo(string key, Color c)
    {
        Icon i; string k = key + c.ToArgb();
        if (!halos.TryGetValue(k, out i))
            using (Bitmap b = Art.Halo(SystemInformation.SmallIconSize.Width, c, false)) halos[k] = i = Icon.FromHandle(b.GetHicon());
        return i;
    }
    void Send(string path, string key, object value)
    {
        Dictionary<string, object> b = new Dictionary<string, object>(); if (key != null) b[key] = value;
        Task.Run(delegate { try { server.Call(path, b); } catch (Exception) { } });
    }
    async void FillKeyboardMenu()
    {
        Dictionary<string, object> k = null, c = null;
        await Task.Run(delegate { try { k = server.Call("/api/laptop", null); c = server.Call("/api/config", null); } catch (Exception) { } });
        if (leaving) return;
        bool found = false;
        try { found = k.ContainsKey("effects") && (bool)((Dictionary<string, object>)c["laptop"])["enabled"]; } catch (Exception) { }
        keyboard.Available = found;  // .Visible reads false whenever the menu is closed
        if (!found) return;
        string now = "";
        try
        {
            Dictionary<string, object> a = (Dictionary<string, object>)((Dictionary<string, object>)c["laptop"])["ambient"];
            if ((bool)a["on"]) now = (string)a["effect"];
        }
        catch (Exception) { }
        keyboard.DropDownItems.Clear();
        AddEffect(Say.In("Steady colour", "Sabit renk"), "", now == "");
        foreach (object o in (System.Collections.IEnumerable)k["effects"])
        { Dictionary<string, object> f = (Dictionary<string, object>)o; AddEffect((string)f["name"], (string)f["key"], now == (string)f["key"]); }
    }
    void AddEffect(string name, string key, bool on)
    {
        ToolStripMenuItem i = Item(name, async delegate
        {
            await Task.Run(delegate
            {
                try
                {
                    Dictionary<string, object> a = new Dictionary<string, object>(), b = new Dictionary<string, object>();
                    if (key == "")
                    {
                        a = (Dictionary<string, object>)((Dictionary<string, object>)server.Call("/api/config", null)["laptop"])["ambient"];
                        a["on"] = false;
                    }
                    else { a["on"] = true; a["effect"] = key; }
                    b["ambient"] = a; server.Call("/api/laptop", b);
                }
                catch (Exception) { }
            });
            Post(delegate { FillKeyboardMenu(); Tell("reload"); });
        });
        i.Checked = on; keyboard.DropDownItems.Add(i);
    }
    async void Poll()
    {
        if (polling || starting || leaving) return;
        if (!server.Alive)
        {
            if (restarts++ < 3) { clock.Stop(); Boot(); }
            return;
        }
        polling = true;
        Dictionary<string, object> r = null;
        await Task.Run(delegate { try { r = server.Call("/api/signal", null); } catch (Exception) { } });
        polling = false;
        if (r == null || leaving) return;
        string name = r["signal"] as string ?? "", text = r["text"] as string;
        Color c = Art.Daylight;
        object[] q = ((System.Collections.ArrayList)(r["color"] ?? new System.Collections.ArrayList())).ToArray();
        if (q.Length == 3) c = Color.FromArgb(Convert.ToInt32(q[0]), Convert.ToInt32(q[1]), Convert.ToInt32(q[2]));
        if (name != signal) { signal = name; tray.Icon = Halo(name, c); }
        state.Text = text; tray.Text = "Glimt: " + text;
    }
}
