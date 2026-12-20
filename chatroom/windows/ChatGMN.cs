using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("合议位 ChatGMN")]
[assembly: AssemblyProduct("ChatGMN")]
[assembly: AssemblyDescription("合议位 ChatGMN · Windows 多 Agent 聊天室")]

internal static class Launcher {
    internal const string Name = "合议位 ChatGMN";
    internal static readonly string Home = AppDomain.CurrentDomain.BaseDirectory;
    internal static readonly string Sdk = Path.Combine(Home, "chatroom", "windows", "webview2");

    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("shell32.dll", CharSet=CharSet.Unicode)]
    static extern int SetCurrentProcessExplicitAppUserModelID(string id);

    static Assembly Resolve(object sender, ResolveEventArgs args) {
        string name = new AssemblyName(args.Name).Name;
        if (name != "Microsoft.Web.WebView2.Core" && name != "Microsoft.Web.WebView2.WinForms") return null;
        return Assembly.LoadFrom(Path.Combine(Sdk, name + ".dll"));
    }

    [STAThread]
    static int Main(string[] args) {
        try {
            SetProcessDpiAwarenessContext(new IntPtr(-4)); // Per-monitor V2
            SetCurrentProcessExplicitAppUserModelID("ChatGMN.Desktop");
            // Windows Explorer and pinned shortcuts start the local backend.
            // Only its child receives a loopback URL through an anonymous pipe.
            if (args.Length == 0) {
                if (!File.Exists(Path.Combine(Home, "chatroom", "__main__.py")))
                    throw new FileNotFoundException("请将 ChatGMN.exe 放在 chatroom 文件夹旁。");
                string python = "pythonw.exe";
                Process.Start(new ProcessStartInfo(python, "-B -X utf8 -m chatroom") {
                    WorkingDirectory=Home, UseShellExecute=false, CreateNoWindow=true
                });
                return 0;
            }
            if (args.Length != 1 || args[0] != "--window") return 2;
            Uri baseUri;
            if (!Uri.TryCreate(Console.ReadLine(), UriKind.Absolute, out baseUri) ||
                baseUri.Scheme != "http" || baseUri.Host != "127.0.0.1" ||
                baseUri.AbsolutePath != "/" || baseUri.UserInfo.Length > 0 || baseUri.Fragment.Length < 2)
                throw new InvalidDataException("本机服务地址无效。请直接双击 ChatGMN.exe。");
            AppDomain.CurrentDomain.AssemblyResolve += Resolve;
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            OpenWindow(baseUri);
            return 0;
        } catch (Exception e) {
            Report(e);
            return 1;
        }
    }

    static void OpenWindow(Uri uri) {
        using (var form = new ChatWindow(uri)) Application.Run(form);
    }
    internal static void Report(Exception e) {
        MessageBox.Show("启动失败，请检查 WebView2 运行时和程序目录。\n" + e.Message +
                        "\n也可用 python -m chatroom --edge 打开浏览器版。",
                        Name, MessageBoxButtons.OK, MessageBoxIcon.Error);
    }
}

internal sealed class ChatWindow : Form {
    readonly Uri uri;
    readonly WebView2 web = new WebView2();
    IntPtr smallIcon, largeIcon;
    const int WM_SETICON = 0x80, WM_DPICHANGED = 0x2E0;
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)]
    static extern IntPtr LoadImage(IntPtr instance, string path, uint type, int w, int h, uint flags);
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, int msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr icon);

    public ChatWindow(Uri address) {
        uri = address;
        Text = Launcher.Name;
        BackColor = Color.White;
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.None;
        var area = Screen.FromPoint(Cursor.Position).WorkingArea;
        uint dpi = GetDpiForWindow(Handle);
        double scale = (dpi == 0 ? 96 : dpi) / 96.0;
        MinimumSize = new Size((int)(440*scale), (int)(380*scale));
        Size = new Size(Math.Min((int)(1280*scale), (int)(area.Width*.94)),
                        Math.Min((int)(860*scale), (int)(area.Height*.92)));
        web.Dock = DockStyle.Fill;
        Controls.Add(web);
        Shown += Start;
    }

    void SetIconSize(int kind, int size, ref IntPtr owned) {
        string path = Path.Combine(Launcher.Home, "chatroom", "web", "heyi.ico");
        IntPtr next = LoadImage(IntPtr.Zero, path, 1, size, size, 0x10);
        if (next == IntPtr.Zero) return;
        SendMessage(Handle, WM_SETICON, (IntPtr)kind, next);
        if (owned != IntPtr.Zero) DestroyIcon(owned);
        owned = next;
    }

    void UpdateIcons() {
        uint dpi = GetDpiForWindow(Handle);
        double scale = (dpi == 0 ? 96 : dpi) / 96.0;
        SetIconSize(0, (int)Math.Round(16*scale), ref smallIcon);
        SetIconSize(1, (int)Math.Round(32*scale), ref largeIcon);
    }
    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e);
        UpdateIcons();
    }
    protected override void WndProc(ref Message m) {
        base.WndProc(ref m);
        if (m.Msg == WM_DPICHANGED && IsHandleCreated) UpdateIcons();
    }
    protected override void OnHandleDestroyed(EventArgs e) {
        base.OnHandleDestroyed(e);
        if (smallIcon != IntPtr.Zero) DestroyIcon(smallIcon);
        if (largeIcon != IntPtr.Zero) DestroyIcon(largeIcon);
        smallIcon = largeIcon = IntPtr.Zero;
    }

    async void Start(object sender, EventArgs e) {
        try {
            UpdateIcons();
            CoreWebView2Environment.SetLoaderDllFolderPath(Launcher.Sdk);
            var env = await CoreWebView2Environment.CreateAsync(null,
                Path.Combine(Launcher.Home, "chatroom", "data", "WebView2"));
            if (IsDisposed) return;
            await web.EnsureCoreWebView2Async(env);
            if (IsDisposed) return;
            var core = web.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = false;
            core.NewWindowRequested += (s,a) => { a.Handled=true; };
            core.NavigationStarting += (s,a) => {
                Uri target;
                a.Cancel = !Uri.TryCreate(a.Uri,UriKind.Absolute,out target) ||
                           !uri.IsBaseOf(target) || target.AbsolutePath != "/" ||
                           !String.IsNullOrEmpty(target.Query);
            };
            core.DocumentTitleChanged += (s,a) => {
                if (!String.IsNullOrEmpty(core.DocumentTitle)) Text = core.DocumentTitle;
            };
            core.Navigate(uri.AbsoluteUri);
        } catch (Exception ex) {
            if (!IsDisposed) { Launcher.Report(ex); Close(); }
        }
    }
}
