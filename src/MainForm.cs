using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace LaputaSnap
{
    /// <summary>
    /// 主窗口：WebView2 承载原版 index.html。原生侧只做窗口、桥接、截图、贴图、托盘。
    /// 截图时本窗口临时变成「全屏无边框编辑层」，与微信/QQ 一样就地标注。
    /// </summary>
    public sealed class MainForm : Form
    {
        private WebView2 _web;
        private readonly Api _api;
        public readonly HotkeyManager Hotkeys;
        private NotifyIcon _tray;
        private bool _allowClose;
        private bool _inEditor;
        private bool _openedForSettings;   // 主窗口这次显示是为「打开设置」开的
        private bool _mainWasVisible = true;
        private Rectangle _normalBounds;
        private bool _normalSaved;

        // 启动即后台：桌面和任务栏都不出现任何窗口，只有托盘图标
        private readonly bool _startHidden = true;
        private Rectangle _restoreBounds;
        private bool _restoreBoundsValid;

        // 截图互斥：选区层打开期间不允许再触发一次
        private readonly object _captureLock = new object();
        private bool _capturing;

        public MainForm()
        {
            Text = "LaputaSnap";
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = !_startHidden;
            // 任务栏/窗口/托盘统一用打包进 exe 的正式图标（不做这一步 WinForms 会退回默认窗体图标）
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch { }
            BackColor = Color.FromArgb(15, 23, 42);
            ClientSize = new Size(1120, 740);
            MinimumSize = new Size(900, 600);
            DoubleBuffered = true;
            KeyPreview = true;

            Rectangle wa = Screen.PrimaryScreen.WorkingArea;
            Location = new Point(wa.X + (wa.Width - Width) / 2, wa.Y + (wa.Height - Height) / 2);
            _normalBounds = Bounds;
            _restoreBounds = Bounds;
            _restoreBoundsValid = true;

            _api = new Api(this);
            Hotkeys = new HotkeyManager(delegate(string action) { TriggerAction(action); });
            BuildWebView();
            BuildTray();
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            if (!_startHidden) return;
            // 先让 WebView2 在屏幕外完成首帧渲染，再彻底藏起来，避免「前台一闪」
            Location = new Point(Screen.PrimaryScreen.Bounds.Right + 4000, 0);
            Opacity = 0;
            var t = new Timer();
            t.Interval = 900;
            t.Tick += delegate
            {
                t.Stop();
                t.Dispose();
                Hide();
                Opacity = 1;
                Location = _restoreBounds.Location;
                ShowInTaskbar = false;
                Log.Write("主窗口已隐藏到托盘（启动即后台）");
            };
            t.Start();
        }

        private async void BuildWebView()
        {
            _web = new WebView2();
            _web.Dock = DockStyle.Fill;
            _web.DefaultBackgroundColor = Color.FromArgb(15, 23, 42);
            Controls.Add(_web);
            try
            {
                string udf = Path.Combine(AppPaths.DataRoot, "webview2");
                Directory.CreateDirectory(udf);
                CoreWebView2Environment env = await CoreWebView2Environment.CreateAsync(null, udf, null);
                await _web.EnsureCoreWebView2Async(env);
            }
            catch (Exception e)
            {
                Program.ReportFatal("WebView2 初始化失败", e);
                return;
            }

            CoreWebView2 core = _web.CoreWebView2;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.IsZoomControlEnabled = false;
            core.Settings.AreDevToolsEnabled = true;
            core.SetVirtualHostNameToFolderMapping(
                "laputa.local", AppPaths.FrontendDir(), CoreWebView2HostResourceAccessKind.Allow);
            core.AddScriptToExecuteOnDocumentCreatedAsync(Bridge.ShimJs);
            core.NavigationCompleted += delegate
            {
                try { core.ExecuteScriptAsync("document.documentElement.classList.add('ls-native');"); }
                catch { }
                // 调试入口：--capture=region|fullscreen|window 启动后自动截一张
                foreach (string arg in Environment.GetCommandLineArgs())
                {
                    if (arg.StartsWith("--capture="))
                    {
                        string mode = arg.Substring(10);
                        var timer = new Timer();
                        timer.Interval = 1600;
                        timer.Tick += delegate { timer.Stop(); timer.Dispose(); BeginCapture(mode); };
                        timer.Start();
                    }
                }
            };
            core.WebMessageReceived += OnWebMessage;
            core.Navigate("https://laputa.local/index.html");
            Log.Write("前端已加载: " + AppPaths.FrontendDir());
            // 调试入口：--pin-test 直接开一张测试贴图，方便核对工具栏 / 拖边改尺寸
            foreach (string arg in Environment.GetCommandLineArgs())
            {
                if (arg == "--pin-test")
                {
                    var tp = new Timer();
                    tp.Interval = 900;
                    tp.Tick += delegate { tp.Stop(); tp.Dispose(); OpenPinTest(); };
                    tp.Start();
                }
                // 调试入口：--settings-test 启动后直接打开设置页（便于核对版本号 / 更新检查）
                if (arg == "--settings-test")
                {
                    var st = new Timer();
                    st.Interval = 900;
                    st.Tick += delegate { st.Stop(); st.Dispose(); OpenSettingsPage(); };
                    st.Start();
                }
            }
        }

        private void OpenPinTest()
        {
            try
            {
                using (var bmp = new Bitmap(520, 300))
                {
                    using (var g = Graphics.FromImage(bmp))
                    {
                        using (var brush = new System.Drawing.Drawing2D.LinearGradientBrush(
                            new Rectangle(0, 0, 520, 300), Color.FromArgb(46, 108, 255), Color.FromArgb(94, 92, 230), 45f))
                            g.FillRectangle(brush, 0, 0, 520, 300);
                        using (var f = new Font("Microsoft YaHei UI", 18, FontStyle.Bold))
                        using (var tb = new SolidBrush(Color.White))
                            g.DrawString("贴图测试 · Pin Test", f, tb, 28, 120);
                    }
                    using (var ms = new MemoryStream())
                    {
                        bmp.Save(ms, System.Drawing.Imaging.ImageFormat.Png);
                        new PinForm(Convert.ToBase64String(ms.ToArray()), 420, 220, 520, 300).Show();
                    }
                }
                Log.Write("测试贴图已打开");
            }
            catch (Exception e) { Log.Write("测试贴图失败: " + e); }
        }

        private bool Execute(string js)
        {
            if (_web == null || _web.CoreWebView2 == null) return false;
            try { _web.CoreWebView2.ExecuteScriptAsync(js); return true; }
            catch (Exception e) { Log.Write("执行 JS 失败: " + e.Message); return false; }
        }

        // ---------- JS 桥 ----------

        private void OnWebMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            string raw = null;
            try { raw = e.TryGetWebMessageAsString(); }
            catch (Exception ex) { Log.Write("读取 JS 消息失败: " + ex.Message); }
            if (string.IsNullOrEmpty(raw)) return;

            Dictionary<string, object> msg = Json.ParseObject(raw);
            int id = Json.GetInt(msg, "id", 0);
            string cmd = Json.GetString(msg, "cmd", "");
            Dictionary<string, object> args = Json.AsObject(Json.GetPath(msg, "args"));

            try
            {
                object result = _api.Handle(cmd, args);
                Task<object> task = result as Task<object>;
                if (task != null)
                {
                    int idCopy = id;
                    task.ContinueWith(delegate(Task<object> t)
                    {
                        if (t.IsFaulted) Resolve(idCopy, false, ExceptionText(t.Exception));
                        else Resolve(idCopy, true, Json.Stringify(t.Result));
                    }, TaskScheduler.FromCurrentSynchronizationContext());
                    return;
                }
                Resolve(id, true, Json.Stringify(result));
            }
            catch (Exception ex)
            {
                Log.Write("命令 " + cmd + " 失败: " + ex.Message);
                Resolve(id, false, ex.Message);
            }
        }

        private static string ExceptionText(Exception e)
        {
            var agg = e as AggregateException;
            if (agg != null && agg.InnerExceptions.Count > 0) e = agg.InnerExceptions[0];
            return e == null ? "未知错误" : e.Message;
        }

        private void Resolve(int id, bool ok, string jsonPayload)
        {
            string js = "try{window.__lsResolve(" + id + "," + (ok ? "true" : "false") + "," + jsonPayload + ");}catch(e){}";
            Execute(js);
        }

        public void Emit(string eventName, object payload)
        {
            Execute("try{window.__lsEmit(" + Json.Stringify(eventName) + "," + Json.Stringify(payload) + ");}catch(e){}");
        }

        // ---------- 托盘 ----------

        private void BuildTray()
        {
            _tray = new NotifyIcon();
            try { _tray.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch { _tray.Icon = SystemIcons.Application; }
            _tray.Text = "LaputaSnap";
            _tray.Visible = true;

            var menu = new ContextMenuStrip();
            menu.ShowImageMargin = false;

            var miRegion = new ToolStripMenuItem(I18n.T("区域截图 (F1)"));
            miRegion.Click += delegate { BeginCapture("region"); };
            var miFull = new ToolStripMenuItem(I18n.T("全屏截图"));
            miFull.Click += delegate { BeginCapture("fullscreen"); };
            var miWindow = new ToolStripMenuItem(I18n.T("窗口截图"));
            miWindow.Click += delegate { BeginCapture("window"); };

            var miMain = new ToolStripMenuItem(I18n.T("打开主界面"));
            miMain.Click += delegate { ShowMain(); };
            var miPinRecent = new ToolStripMenuItem(I18n.T("固定最近截图"));
            miPinRecent.Click += delegate { PinRecentShot(); };
            var miSettings = new ToolStripMenuItem(I18n.T("打开设置"));
            miSettings.Click += delegate { OpenSettingsPage(); };
            var miStartup = new ToolStripMenuItem(I18n.T("开机自动启动"));
            miStartup.CheckOnClick = false;
            try { miStartup.Checked = Api.StartupEnabled(); } catch { }
            miStartup.Click += delegate
            {
                bool want = !miStartup.Checked;
                if (Api.SetStartup(want)) miStartup.Checked = want;
            };
            var miFolder = new ToolStripMenuItem(I18n.T("打开保存目录"));
            miFolder.Click += delegate { Api.OpenPath(""); };

            var miExit = new ToolStripMenuItem(I18n.T("退出"));
            miExit.Click += delegate { ExitApp(); };

            menu.Items.Add(miRegion);
            menu.Items.Add(miFull);
            menu.Items.Add(miWindow);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(miMain);
            menu.Items.Add(miPinRecent);
            menu.Items.Add(miSettings);
            menu.Items.Add(miStartup);
            menu.Items.Add(miFolder);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(miExit);

            _tray.ContextMenuStrip = menu;
            _tray.DoubleClick += delegate { ShowMain(); };
        }

        /// <summary>语言切换后重建托盘，让右键菜单文案立刻跟设置里选的语言一致。</summary>
        public void RebuildTray()
        {
            try
            {
                if (_tray != null)
                {
                    _tray.Visible = false;
                    _tray.Dispose();
                    _tray = null;
                }
            }
            catch (Exception e) { Log.Write("重建托盘失败: " + e.Message); }
            BuildTray();
        }

        // ---------- 窗口行为 ----------

        public void ShowMain()
        {
            if (_inEditor) return;
            // 从「启动即后台 / 屏幕外渲染」状态回来时，先把位置和透明度复位
            if (_restoreBoundsValid)
            {
                var screen = Screen.PrimaryScreen.Bounds;
                if (!screen.IntersectsWith(Bounds) || Opacity < 1)
                {
                    Bounds = _restoreBounds;
                    Opacity = 1;
                }
            }
            if (!Visible) Show();
            ShowInTaskbar = true;
            _openedForSettings = false;
            ApplyMainRegion(true);
            if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
            Native.SetForegroundWindow(Handle);
        }

        /// <summary>托盘：把最近一张截图重新贴到屏幕上。</summary>
        private void PinRecentShot()
        {
            try
            {
                var list = OutputService.ListHistory();
                if (list == null || list.Count == 0) { Log.Write("固定最近截图：历史为空"); return; }
                string path = Json.GetString(list[0], "path", "");
                if (string.IsNullOrEmpty(path) || !File.Exists(path))
                {
                    Log.Write("固定最近截图：文件不存在 " + path);
                    return;
                }
                byte[] raw = File.ReadAllBytes(path);
                int w = 0, h = 0;
                using (var ms = new MemoryStream(raw))
                using (var img = Image.FromStream(ms)) { w = img.Width; h = img.Height; }
                Rectangle wa = Screen.FromPoint(Cursor.Position).WorkingArea;
                int px = wa.X + Math.Max(0, (wa.Width - w) / 2);
                int py = wa.Y + Math.Max(0, (wa.Height - h) / 2);
                var pin = new PinForm(Convert.ToBase64String(raw), px, py, w, h);
                pin.Show();
                Log.Write("固定最近截图: " + path);
            }
            catch (Exception e) { Log.Write("固定最近截图失败: " + e.Message); }
        }

        /// <summary>托盘：打开主界面并切到设置页。</summary>
        private void OpenSettingsPage()
        {
            ShowMain();
            _openedForSettings = true;   // ShowMain 里会清掉，这里补回来
            var timer = new Timer();
            timer.Interval = 260;
            timer.Tick += delegate
            {
                timer.Stop();
                timer.Dispose();
                Emit("open-settings", "");
                // 兜底：260ms 时如果页面还没就绪，700ms 再补一次，避免只剩一个空白窗口
                var retry = new Timer();
                retry.Interval = 700;
                retry.Tick += delegate
                {
                    retry.Stop();
                    retry.Dispose();
                    Execute("try{if(window.openSettings&&!document.querySelector('#settingsPanel.is-open'))window.openSettings();}catch(e){}");
                };
                retry.Start();
            };
            timer.Start();
        }

        /// <summary>关闭设置页：窗口收回托盘，不留在桌面。</summary>
        public void CloseSettingsPanel()
        {
            if (_inEditor) return;
            _openedForSettings = false;
            if (!Visible) return;
            Hide();
            ShowInTaskbar = false;
            Log.Write("设置已关闭：主窗口收回托盘");
        }

        public void BeginDrag()
        {
            try
            {
                Native.ReleaseCapture();
                Native.SendMessage(Handle, 0xA1, (IntPtr)2, IntPtr.Zero);
            }
            catch (Exception e) { Log.Write("拖动窗口失败: " + e.Message); }
        }

        public void ExitApp()
        {
            _allowClose = true;
            try { if (_tray != null) { _tray.Visible = false; _tray.Dispose(); } } catch { }
            Close();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (!_allowClose && Config.GetBool("general.closeToTray", true))
            {
                e.Cancel = true;
                Hide();
                ShowInTaskbar = false;
                Log.Write("关闭按钮：隐藏到托盘");
                return;
            }
            try { Hotkeys.UnregisterAll(); } catch { }
            try { if (_tray != null) { _tray.Visible = false; _tray.Dispose(); } } catch { }
            base.OnFormClosing(e);
        }

        // ---------- 截图 ----------

        public void HideForCapture() { Hide(); }

        public void RestoreAfterCapture() { }

        public bool BeginCapture(string mode)
        {
            if (_inEditor) return false;
            // 选区层/编辑层打开期间，连按 F1 不再叠加新的一次截图
            lock (_captureLock)
            {
                if (_capturing) { Log.Write("截图进行中，忽略重复触发"); return false; }
                _capturing = true;
            }
            _mainWasVisible = Visible;
            try
            {
                Hide();
                Application.DoEvents();
                System.Threading.Thread.Sleep(140); // 等桌面重绘完成，避免截到自己的窗口

                Rectangle vs = SystemInformation.VirtualScreen;
                Bitmap full = ScreenCapture.Grab(vs.X, vs.Y, vs.Width, vs.Height);
                if (full == null) { Log.Write("截图失败：Grab 返回空"); return false; }

                Rectangle crop;
                if (mode == "fullscreen")
                {
                    Rectangle mon = Screen.FromPoint(Cursor.Position).Bounds;
                    crop = mon;
                }
                else if (mode == "window")
                {
                    IntPtr hwnd = Native.GetForegroundWindow();
                    crop = WindowBounds(hwnd);
                    if (crop.Width < 8 || crop.Height < 8) crop = Screen.FromPoint(Cursor.Position).Bounds;
                }
                else
                {
                    using (var overlay = new RegionSelect(full, vs, AccentColor()))
                    {
                        DialogResult dr = overlay.ShowDialog();
                        crop = dr == DialogResult.OK ? overlay.SelectedRect : Rectangle.Empty;
                    }
                    if (crop.Width < 4 || crop.Height < 4)
                    {
                        Log.Write("选区取消");
                        full.Dispose();
                        if (_mainWasVisible) ShowMain();
                        return false;
                    }
                    Config.SetField("screenshot.lastRegion",
                        crop.X + "," + crop.Y + "," + crop.Width + "," + crop.Height);
                }

                crop.Intersect(new Rectangle(vs.X, vs.Y, vs.Width, vs.Height));
                if (crop.Width < 1 || crop.Height < 1) { full.Dispose(); return false; }

                Log.Write("截图: 虚拟屏=" + vs + " 帧=" + full.Width + "x" + full.Height + " 选区=" + crop);
                Bitmap part = new Bitmap(crop.Width, crop.Height, System.Drawing.Imaging.PixelFormat.Format32bppArgb);
                using (Graphics pg = Graphics.FromImage(part))
                {
                    var srcRect = new Rectangle(crop.X - vs.X, crop.Y - vs.Y, crop.Width, crop.Height);
                    pg.DrawImage(full, new Rectangle(0, 0, crop.Width, crop.Height), srcRect, GraphicsUnit.Pixel);
                }
                OpenEditor(part, full, crop, vs);
                return true;
            }
            catch (Exception e)
            {
                Log.Write("截图异常: " + e);
                return false;
            }
            finally
            {
                lock (_captureLock) { _capturing = false; }
            }
        }

        private static Color AccentColor()
        {
            try
            {
                string hex = Config.GetString("interface.accentColor", "#2563EB").TrimStart('#');
                return ColorTranslator.FromHtml("#" + hex);
            }
            catch { return Color.FromArgb(0x25, 0x63, 0xEB); }
        }

        // ---------- 取窗口可见边界（含 DWM 阴影裁切） ----------

        [StructLayout(LayoutKind.Sequential)]
        private struct RECT { public int Left, Top, Right, Bottom; }

        [DllImport("user32.dll")]
        private static extern bool GetWindowRect(IntPtr hwnd, out RECT rect);

        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out RECT rect, int size);

        private static Rectangle WindowBounds(IntPtr hwnd)
        {
            RECT r;
            if (DwmGetWindowAttribute(hwnd, 9 /* DWMWA_EXTENDED_FRAME_BOUNDS */, out r, Marshal.SizeOf(typeof(RECT))) != 0)
            {
                if (!GetWindowRect(hwnd, out r)) return Rectangle.Empty;
            }
            return new Rectangle(r.Left, r.Top, r.Right - r.Left, r.Bottom - r.Top);
        }

        /// <summary>把主窗口切换成全屏编辑层，并把截好的帧灌进前端。</summary>
        private void OpenEditor(Bitmap crop, Bitmap full, Rectangle cropRect, Rectangle virtualScreen)
        {
            try
            {
                _inEditor = true;
                if (!_normalSaved) { _normalBounds = Bounds; _normalSaved = true; }

                Opacity = 0;
                ShowInTaskbar = false;
                TopMost = true;
                Bounds = virtualScreen;
                ApplyMainRegion(false);   // 编辑层必须满屏方形
                if (!Visible) Show();

                var payload = new Dictionary<string, object>();
                payload["pngBase64"] = ScreenCapture.ToBase64Png(crop);
                payload["width"] = crop.Width;
                payload["height"] = crop.Height;
                payload["left"] = cropRect.X;
                payload["top"] = cropRect.Y;
                payload["screenLeft"] = virtualScreen.X;
                payload["screenTop"] = virtualScreen.Y;
                payload["fullPngBase64"] = ScreenCapture.ToBase64Png(full);
                payload["fullWidth"] = full.Width;
                payload["fullHeight"] = full.Height;
                payload["monitors"] = ScreenCapture.ListMonitors();

                Execute("document.documentElement.classList.add('ls-native');");
                Execute("window.LaputaSnapShowEditor(" + Json.Stringify(payload) + ");");
                Log.Write("编辑层已打开: " + crop.Width + "x" + crop.Height + " @" + cropRect);
                // 调试入口：--ocr 打开编辑层后自动跑一次 OCR，便于端到端验证
                foreach (string arg in Environment.GetCommandLineArgs())
                {
                    if (arg == "--ocr")
                    {
                        var t = new Timer();
                        t.Interval = 2200;
                        t.Tick += delegate
                        {
                            t.Stop(); t.Dispose();
                            Execute("try{if(window.triggerOCR) window.triggerOCR();}catch(e){}");
                            var p = new Timer();
                            p.Interval = 8000;
                            p.Tick += delegate
                            {
                                p.Stop(); p.Dispose();
                                Log.Write("OCR 诊断: 触发后 8s，开始探测面板状态");
                                if (_web != null && _web.CoreWebView2 != null)
                                {
                                    string js = @"(function(){
  var q = function(s){ return document.querySelectorAll(s).length; };
  var o = { open: (window.isOcrPanelOpen?window.isOcrPanelOpen():null),
            nbox: q('#lsOcrBoxes .ls-ocr-wbox'), nchar: q('#lsOcrSel .ls-ocr-c'),
            nspan: q('#lsOcrText .ls-w'), onBox0: q('#lsOcrBoxes .ls-ocr-wbox.on') };
  try { o.dbg = window.__lsOcrDebug ? window.__lsOcrDebug() : null; } catch(e) { o.dbgErr = ''+e; }
  var cs = document.querySelectorAll('#lsOcrSel .ls-ocr-c');
  if (cs.length > 9) {
    var r = document.createRange();
    r.setStart(cs[5].firstChild, 0);
    r.setEnd(cs[8].firstChild, cs[8].firstChild.length);
    var sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(r);
  }
  o.onBox = q('#lsOcrBoxes .ls-ocr-wbox.on');
  o.onSpan = q('#lsOcrText .ls-w.on');
  o.stat = (document.getElementById('lsOcrStat')||{}).textContent;
  o.fontOf3 = cs.length>3 ? cs[3].style.fontSize : '';
  return JSON.stringify(o);
})()";
                                    _web.CoreWebView2.ExecuteScriptAsync(js).ContinueWith(delegate (Task<string> task)
                                    {
                                        if (task.IsFaulted) Log.Write("OCR 诊断失败: " + task.Exception);
                                        else Log.Write("OCR 诊断: " + task.Result);
                                    });
                                }
                            };
                            p.Start();
                        };
                        t.Start();
                    }
                }
            }
            catch (Exception e)
            {
                Log.Write("打开编辑层失败: " + e);
                _inEditor = false;
                Opacity = 1;
                TopMost = false;
            }
            finally
            {
                crop.Dispose();
                full.Dispose();
            }
        }

        /// <summary>前端确认首帧已上屏后才把窗口显示出来（消灭第一次截图闪白）。</summary>
        public void OnEditorShown()
        {
            if (!_inEditor) return;
            Opacity = 1;
            Activate();
            Native.SetForegroundWindow(Handle);
        }

        public bool TriggerAction(string action)
        {
            Log.Write("快捷键动作: " + action);
            if (action == "main") { ShowMain(); return true; }
            if (action == "region" || action == "fullscreen" || action == "window")
                return BeginCapture(action);
            if (action == "pinRecent") { PinRecentShot(); return true; }
            return false;
        }

        // ---------- 贴图 ----------

        public bool PinImage(Dictionary<string, object> a)
        {
            try
            {
                string b64 = Json.GetString(a, "base64Png", "");
                if (b64 == null) return false;
                int x = Json.GetInt(a, "x", 100);
                int y = Json.GetInt(a, "y", 100);
                int w = Json.GetInt(a, "width", 0);
                int h = Json.GetInt(a, "height", 0);
                var pin = new PinForm(b64, x, y, w, h);
                pin.Show();
                return true;
            }
            catch (Exception e)
            {
                Log.Write("贴图失败: " + e.Message);
                return false;
            }
        }

        public bool CloseAllPins()
        {
            PinForm.CloseAll();
            return true;
        }

        // ---------- 前端回调 ----------

        public void CloseEditor(Dictionary<string, object> a)
        {
            bool fromSettings = a != null && a.ContainsKey("closeSettings");
            if (!_inEditor)
            {
                // 只是打开设置页（没进编辑层）时关设置：直接把窗口收回托盘，
                // 否则会留一个被 CSS 全隐身的空窗框，关不掉
                if (fromSettings) CloseSettingsPanel();
                return;
            }
            _inEditor = false;
            Opacity = 1;
            TopMost = false;
            Hide();
            ShowInTaskbar = true;
            Bounds = _normalBounds;
            ApplyMainRegion(true);    // 回主界面时恢复圆角
            Log.Write("编辑层已关闭");
            if (_mainWasVisible) ShowMain();
        }

        // ---------- 主窗口圆角 ----------

        private const int MainRadius = 14;

        [DllImport("gdi32.dll")]
        private static extern IntPtr CreateRoundRectRgn(int left, int top, int right, int bottom, int w, int h);
        [DllImport("gdi32.dll")]
        private static extern bool DeleteObject(IntPtr obj);
        [DllImport("user32.dll")]
        private static extern int SetWindowRgn(IntPtr hWnd, IntPtr hRgn, bool redraw);

        private void ApplyMainRegion(bool rounded)
        {
            try
            {
                if (!rounded)
                {
                    SetWindowRgn(Handle, IntPtr.Zero, true);
                    return;
                }
                if (Width <= 0 || Height <= 0) return;
                IntPtr rgn = CreateRoundRectRgn(0, 0, Width + 1, Height + 1, MainRadius * 2, MainRadius * 2);
                if (rgn == IntPtr.Zero) return;
                if (SetWindowRgn(Handle, rgn, true) == 0) DeleteObject(rgn);
            }
            catch (Exception e) { Log.Write("主窗口圆角失败: " + e.Message); }
        }

        public void OnUiState(Dictionary<string, object> a) { }
    }
}
