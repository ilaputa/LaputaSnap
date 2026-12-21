using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

namespace LaputaSnap
{
    /// <summary>
    /// 区域选区层（对应 region_overlay.py）：冻结整屏画面 + 拖拽框选 + 尺寸提示
    /// + 跟随光标的放大镜（取色 / 复制色值 / 切换色值格式）+ 光标下窗口自动识别。
    /// </summary>
    public sealed class RegionSelect : Form
    {
        private readonly Bitmap _frame;
        private readonly Rectangle _virtual;
        private readonly Color _accent;

        private Point _start;
        private Point _current;
        private bool _dragging;
        private bool _hasSelection;
        private Rectangle _lastRect = Rectangle.Empty;

        // 光标 / 自动识别
        private Rectangle _hoverRect = Rectangle.Empty;
        private Point _cursorPt = Point.Empty;
        private bool _hasCursor;

        // 取色
        private int _colorMode;            // 0=HEX 1=RGB 2=HSL
        private string _toastText;
        private Timer _toastTimer;

        /// <summary>物理像素的屏幕选区；取消时为 Rectangle.Empty。</summary>
        public Rectangle SelectedRect { get { return _hasSelection ? Normalize(_start, _current) : Rectangle.Empty; } }

        public RegionSelect(Bitmap frame, Rectangle virtualScreen, Color accent)
        {
            _frame = frame;
            _virtual = virtualScreen;
            _accent = accent;

            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            Bounds = virtualScreen;
            ShowInTaskbar = false;
            TopMost = true;
            DoubleBuffered = true;
            Cursor = Cursors.Cross;
            KeyPreview = true;
            Text = "LaputaSnap 选区";
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer |
                     ControlStyles.UserPaint, true);
        }

        private static Rectangle Normalize(Point a, Point b)
        {
            int x = Math.Min(a.X, b.X), y = Math.Min(a.Y, b.Y);
            int w = Math.Abs(a.X - b.X), h = Math.Abs(a.Y - b.Y);
            return new Rectangle(x, y, Math.Max(0, w), Math.Max(0, h));
        }

        // ---------- 窗口自动识别 ----------

        private delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);

        [StructLayout(LayoutKind.Sequential)]
        private struct RECT { public int Left, Top, Right, Bottom; }

        [DllImport("user32.dll")] private static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
        [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr hWnd);
        [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr hWnd);
        [DllImport("user32.dll")] private static extern bool GetWindowRect(IntPtr hWnd, out RECT r);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
        [DllImport("user32.dll")] private static extern int GetWindowLong(IntPtr hWnd, int index);
        [DllImport("dwmapi.dll")] private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out RECT value, int size);
        [DllImport("dwmapi.dll")] private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out int value, int size);
        [DllImport("user32.dll")] private static extern int GetWindowThreadProcessId(IntPtr hWnd, out int pid);
        [DllImport("kernel32.dll")] private static extern int GetCurrentProcessId();
        [DllImport("user32.dll")] private static extern IntPtr WindowFromPoint(POINT p);
        [DllImport("user32.dll")] private static extern IntPtr GetAncestor(IntPtr hWnd, uint flags);

        private struct POINT { public int X, Y; }
        private const uint GA_ROOT = 2;

        private const int DWMWA_CLOAKED = 14;

        private const int DWMWA_EXTENDED_FRAME_BOUNDS = 9;
        private const int GWL_EXSTYLE = -20;
        private const int WS_EX_TRANSPARENT = 0x00000020;
        private const int WS_EX_LAYERED = 0x00080000;
        private const int WS_EX_TOOLWINDOW = 0x00000080;

        private IntPtr _found;

        private static bool IsShellClass(string name)
        {
            switch (name)
            {
                case "Progman":
                case "WorkerW":
                case "DV2ControlHost":
                case "Windows.UI.Core.CoreWindow":
                case "ApplicationFrameWindow_Shell":
                case "TaskListThumbnailWnd":
                case "ForegroundStaging":
                case "MultitaskingViewFrame":
                case "XamlExplorerHostIslandWindow":
                    return true;
            }
            return false;
        }

        /// <summary>光标下最上层的可见普通窗口的屏幕矩形（按 Z 序枚举，跳过自身与桌面外壳）。</summary>
        private Rectangle WindowRectAt(Point screenPt)
        {
            _found = IntPtr.Zero;
            int self = GetCurrentProcessId();
            EnumWindows(delegate(IntPtr h, IntPtr l)
            {
                if (h == Handle) return true;

                int owner;
                GetWindowThreadProcessId(h, out owner);
                if (owner == self) return true;                              // 自己的贴图窗 / 主窗不要被识别
                if (!IsWindowVisible(h) || IsIconic(h)) return true;

                int cloaked;
                if (DwmGetWindowAttribute(h, DWMWA_CLOAKED, out cloaked, 4) == 0 && cloaked != 0)
                    return true;                                             // UWP 隐藏的「幽灵窗」，实际看不见

                RECT r;
                if (!GetWindowRect(h, out r)) return true;
                if (r.Right - r.Left < 24 || r.Bottom - r.Top < 24) return true;
                if (screenPt.X < r.Left || screenPt.X >= r.Right || screenPt.Y < r.Top || screenPt.Y >= r.Bottom) return true;

                int ex = GetWindowLong(h, GWL_EXSTYLE);
                if ((ex & WS_EX_TRANSPARENT) != 0) return true;              // 鼠标穿透的覆盖层
                if ((ex & WS_EX_TOOLWINDOW) != 0 && (ex & WS_EX_LAYERED) != 0) return true; // 悬浮工具窗

                var cls = new StringBuilder(256);
                GetClassName(h, cls, 256);
                if (IsShellClass(cls.ToString())) return true;

                _found = h;
                return false;
            }, IntPtr.Zero);

            // 兜底：枚举没命中时用「光标点命中窗口 + 取根窗口」，能拿到浏览器子窗口、任务栏按钮这类
            // 由子窗口承载的界面，避免某些外壳窗口直接识别不到
            if (_found == IntPtr.Zero)
            {
                IntPtr hit = WindowFromPoint(new POINT { X = screenPt.X, Y = screenPt.Y });
                if (hit != IntPtr.Zero)
                {
                    IntPtr root = GetAncestor(hit, GA_ROOT);
                    if (root != IntPtr.Zero && root != Handle)
                    {
                        int owner2;
                        GetWindowThreadProcessId(root, out owner2);
                        var cls2 = new StringBuilder(256);
                        GetClassName(root, cls2, 256);
                        if (owner2 != self && !IsShellClass(cls2.ToString()) && IsWindowVisible(root))
                            _found = root;
                    }
                }
            }

            if (_found == IntPtr.Zero) return Rectangle.Empty;

            RECT frame;
            if (DwmGetWindowAttribute(_found, DWMWA_EXTENDED_FRAME_BOUNDS, out frame,
                                       Marshal.SizeOf(typeof(RECT))) != 0)
            {
                if (!GetWindowRect(_found, out frame)) return Rectangle.Empty;
            }
            var rect = Rectangle.FromLTRB(frame.Left, frame.Top, frame.Right, frame.Bottom);
            if (rect.Width < 24 || rect.Height < 24) return Rectangle.Empty;
            return rect;
        }

        /// <summary>屏幕矩形 → 本窗口客户区坐标。</summary>
        private Rectangle ToClient(Rectangle screenRect)
        {
            var r = new Rectangle(screenRect.X - _virtual.X, screenRect.Y - _virtual.Y,
                                  screenRect.Width, screenRect.Height);
            r.Intersect(ClientRectangle);
            return r;
        }

        private void RefreshHover()
        {
            Point screen = Cursor.Position;
            _cursorPt = PointToClient(screen);
            _hasCursor = ClientRectangle.Contains(_cursorPt);

            Rectangle hr = Rectangle.Empty;
            if (_hasCursor && !_dragging && !_hasSelection)
            {
                hr = ToClient(WindowRectAt(screen));
                // 最大化窗口 / 全屏应用（浏览器、视频、游戏）以前会被当成「整屏」丢弃，
                // 现在保留：只要窗口真的占满屏幕也照样高亮，最大化浏览器、任务栏都能识别
            }
            _hoverRect = hr;
        }

        // ---------- 取色 ----------

        private Color PixelAt(Point clientPt)
        {
            if (_frame == null) return Color.Black;
            float sx = (float)_frame.Width / Math.Max(1, ClientSize.Width);
            float sy = (float)_frame.Height / Math.Max(1, ClientSize.Height);
            int x = (int)Math.Round(clientPt.X * sx);
            int y = (int)Math.Round(clientPt.Y * sy);
            if (x < 0) x = 0; if (y < 0) y = 0;
            if (x >= _frame.Width) x = _frame.Width - 1;
            if (y >= _frame.Height) y = _frame.Height - 1;
            return _frame.GetPixel(x, y);
        }

        private void CopyColor()
        {
            try
            {
                string text = ColorText(PixelAt(_cursorPt));
                Clipboard.SetText(text);
                ShowToast(I18n.T("已复制色值") + "  " + text);
            }
            catch (Exception e)
            {
                Log.Write("复制色值失败: " + e.Message);
                ShowToast(I18n.T("复制色值失败"));
            }
        }

        private void ShowToast(string text)
        {
            _toastText = text;
            if (_toastTimer == null)
            {
                _toastTimer = new Timer();
                _toastTimer.Interval = 1400;
                _toastTimer.Tick += delegate
                {
                    _toastTimer.Stop();
                    _toastText = null;
                    Invalidate();
                };
            }
            _toastTimer.Stop();
            _toastTimer.Start();
            Invalidate();
        }

        private string ColorText(Color c)
        {
            if (_colorMode == 1) return "RGB(" + c.R + ", " + c.G + ", " + c.B + ")";
            if (_colorMode == 2)
            {
                double r = c.R / 255.0, g = c.G / 255.0, b = c.B / 255.0;
                double max = Math.Max(r, Math.Max(g, b)), min = Math.Min(r, Math.Min(g, b));
                double h = 0, s = 0, l = (max + min) / 2.0;
                if (max != min)
                {
                    double d = max - min;
                    s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
                    if (max == r) h = (g - b) / d + (g < b ? 6 : 0);
                    else if (max == g) h = (b - r) / d + 2;
                    else h = (r - g) / d + 4;
                    h /= 6;
                }
                return "HSL(" + Math.Round(h * 360) + "°, " + Math.Round(s * 100) + "%, " + Math.Round(l * 100) + "%)";
            }
            return "#" + c.R.ToString("X2") + c.G.ToString("X2") + c.B.ToString("X2");
        }

        // ---------- 绘制 ----------
        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.InterpolationMode = InterpolationMode.NearestNeighbor;
            g.PixelOffsetMode = PixelOffsetMode.Half;

            if (_frame != null) g.DrawImageUnscaled(_frame, 0, 0);

            Rectangle sel = _dragging || _hasSelection ? Normalize(_start, _current) : Rectangle.Empty;
            // 自动识别优先于「上次选区」的虚影，否则记着上次区域时就再也看不到窗口高亮了
            bool hoverMode = !_dragging && !_hasSelection && sel.Width == 0 && _hoverRect.Width > 0;
            if (!hoverMode && _lastRect.Width > 0 && !_dragging && !_hasSelection) sel = _lastRect;

            // 自动识别和手动框选共用同一套「高亮区域」→ 亮度、边框、粗细完全一致
            Rectangle active = hoverMode ? _hoverRect : sel;
            bool hasActive = active.Width > 0 && active.Height > 0;

            // 选区外压暗（识别区外保持现在的轻微压暗）
            using (var shade = new SolidBrush(Color.FromArgb(155, 0, 0, 0)))
            {
                if (!hasActive) g.FillRectangle(shade, ClientRectangle);
                else
                {
                    g.FillRectangle(shade, 0, 0, ClientSize.Width, active.Top);
                    g.FillRectangle(shade, 0, active.Bottom, ClientSize.Width, ClientSize.Height - active.Bottom);
                    g.FillRectangle(shade, 0, active.Top, active.Left, active.Height);
                    g.FillRectangle(shade, active.Right, active.Top, ClientSize.Width - active.Right, active.Height);
                }
            }

            if (hoverMode)
            {
                // 自动识别：识别区恢复原始亮度（和拖拽框选一样亮，不加任何着色）
                Region old = g.Clip;
                g.SetClip(active);
                if (_frame != null) g.DrawImageUnscaled(_frame, 0, 0);
                g.Clip = old;
            }

            if (hasActive)
            {
                // 边框：主题色发光描边（自动识别与拖拽框选完全一致）
                DrawActiveBorder(g, active);

                float scale = _frame == null ? 1f : (float)_frame.Width / Math.Max(1, ClientSize.Width);
                string size = Math.Round(active.Width * scale) + " × " + Math.Round(active.Height * scale) + " px";
                string label = hoverMode ? size + "　" + I18n.T("单击选中该窗口 · 拖动可自由框选") : size;
                int by = active.Top - 32;
                if (by < 4) by = Math.Min(ClientSize.Height - 30, active.Bottom + 8);
                DrawBadge(g, label, new Point(active.Left, by), false);
            }
            else
            {
                DrawBadge(g, I18n.T("拖动框选区域 · 右键或 Esc 取消"), new Point(24, 24), false);
            }

            if (_hasCursor) DrawLoupe(g, _cursorPt);
            if (_toastText != null) DrawToast(g);
        }

        /// <summary>选区/识别框：主题色粗线 + 外层发光（描边加粗、向外渐隐）。</summary>
        private void DrawActiveBorder(Graphics g, Rectangle r)
        {
            var rf = new RectangleF(r.X, r.Y, Math.Max(1f, r.Width - 1f), Math.Max(1f, r.Height - 1f));

            // 外发光：由宽到窄叠几层低透明度描边，形成柔和光晕
            int[] widths = new int[] { 10, 8, 6, 4 };
            int[] alphas = new int[] { 16, 26, 44, 72 };
            for (int i = 0; i < widths.Length; i++)
            {
                float w = widths[i];
                var rr = RectangleF.Inflate(rf, w / 2f - 2f, w / 2f - 2f);
                /* 内缩 2px 再外扩，让光晕贴着线往外散，而不是整块发糊 */
                using (var glow = new Pen(Color.FromArgb(alphas[i], _accent), w))
                {
                    glow.LineJoin = LineJoin.Round;
                    g.DrawRectangle(glow, rr.X, rr.Y, rr.Width, rr.Height);
                }
            }

            // 主线条：主题色实线（1.8px：看得清但不粗笨）
            using (var pen = new Pen(_accent, 1.8f))
            {
                pen.LineJoin = LineJoin.Round;
                g.DrawRectangle(pen, rf.X, rf.Y, rf.Width, rf.Height);
            }
            // 内侧高光：细一档的亮边，让线条在深色/浅色桌面上都立得住
            using (var inner = new Pen(Color.FromArgb(105, 255, 255, 255), 1f))
                g.DrawRectangle(inner, rf.X + 1.1f, rf.Y + 1.1f, Math.Max(1f, rf.Width - 2.2f), Math.Max(1f, rf.Height - 2.2f));
        }

        /// <summary>放大倍数：1 设备像素 = Zoom 个屏幕像素（整数倍，采样不插值，边缘锐利）。</summary>
        private const int Zoom = 5;
        /// <summary>放大镜视窗高度：160 / 5 = 32 设备像素高，宽度按整体卡片宽度换算，横向能看更多字。</summary>
        private const int LoupeH = 160;
        /// <summary>信息区留白：上下内边距、行间距（高度按实测文本行高算，不再写死像素）。</summary>
        private const int InfoPadTop = 14;
        private const int InfoPadBottom = 18;
        private const int InfoRowGap = 9;
        private const int ColorRowH = 18;
        private const int LoupeRadius = 12;
        private const int CardMinWidth = 250;

        /// <summary>放大镜 + 信息区拼成一张浅灰卡片：只有一圈外边框，中间一条发丝线分隔。</summary>
        private void DrawLoupe(Graphics g, Point at)
        {
            TextRenderingHint oldHint = g.TextRenderingHint;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;   // 文字抗锯齿，边缘更干净

            float sx = (float)(_frame == null ? ClientSize.Width : _frame.Width) / Math.Max(1, ClientSize.Width);
            float sy = (float)(_frame == null ? ClientSize.Height : _frame.Height) / Math.Max(1, ClientSize.Height);
            int cxSrc = (int)Math.Round(at.X * sx);
            int cySrc = (int)Math.Round(at.Y * sy);
            int screenX = _virtual.X + cxSrc;
            int screenY = _virtual.Y + cySrc;

            Color c = PixelAt(at);
            string text = ColorText(c);
            string fmt = _colorMode == 0 ? "HEX" : (_colorMode == 1 ? "RGB" : "HSL");
            string coords = "X " + screenX + "   Y " + screenY + " px";
            string hintCopy = I18n.T("按 {key} 键复制色值");
            string hintSwitch = I18n.T("按 {key} 键切换色值格式");

            string lang = I18n.Current;
            bool cjk = lang == null || lang.StartsWith("zh") || lang.StartsWith("ja") || lang.StartsWith("ko");
            string uiFamily = cjk ? "Microsoft YaHei UI" : "Segoe UI";

            using (var font = new Font("Consolas", 13f, FontStyle.Regular))
            using (var small = new Font(uiFamily, 9.75f))
            using (var keyFont = new Font("Consolas", 9f, FontStyle.Bold))
            {
                SizeF ts = g.MeasureString(text, font);
                SizeF fs = g.MeasureString(fmt, small);
                SizeF cs = g.MeasureString(coords, small);
                int w1 = HintWidth(g, hintCopy, "C", small, keyFont);
                int w2 = HintWidth(g, hintSwitch, "Tab", small, keyFont);
                int valueW = 18 + 8 + (int)Math.Ceiling(ts.Width) + 14 + (int)Math.Ceiling(fs.Width);

                int innerW = Math.Max(valueW, Math.Max((int)Math.Ceiling(cs.Width), Math.Max(w1, w2)));
                int cardW = Math.Max(CardMinWidth, innerW + 48);
                cardW = (cardW + Zoom - 1) / Zoom * Zoom;          // 对齐到整数倍，保证像素不糊

                // 信息区高度 = 四行内容 + 内边距 + 行间距，全部按实测行高推导，末行绝不会被裁
                int lineH = (int)Math.Ceiling(g.MeasureString("Ag", small).Height);
                int infoH = InfoPadTop + ColorRowH + InfoRowGap
                          + lineH + InfoRowGap
                          + lineH + InfoRowGap
                          + lineH + InfoPadBottom;
                int cardH = LoupeH + 1 + infoH;

                int left = at.X + 26, top = at.Y + 26;
                if (left + cardW + 12 > ClientSize.Width) left = at.X - cardW - 26;
                if (top + cardH + 12 > ClientSize.Height) top = at.Y - cardH - 26;
                if (left < 8) left = 8;
                if (top < 8) top = 8;
                if (left + cardW > ClientSize.Width - 6) left = Math.Max(6, ClientSize.Width - cardW - 6);
                if (top + cardH > ClientSize.Height - 6) top = Math.Max(6, ClientSize.Height - cardH - 6);
                var card = new Rectangle(left, top, cardW, cardH);
                var loupe = new Rectangle(card.X, card.Y, cardW, LoupeH);

                // 投影
                using (var shPath = RoundRect(new Rectangle(card.X, card.Y + 5, card.Width, card.Height), LoupeRadius))
                using (var sh = new SolidBrush(Color.FromArgb(64, 15, 23, 42)))
                    g.FillPath(sh, shPath);

                using (var path = RoundRect(card, LoupeRadius))
                {
                    // 卡片底色（浅灰），放大区与信息区共用，中间只隔一条线
                    using (var bg = new SolidBrush(Color.FromArgb(255, 242, 243, 246)))
                        g.FillPath(bg, path);

                    Region oldClip = g.Clip;
                    g.SetClip(path);

                    var cellsW = cardW / Zoom;
                    var cellsH = LoupeH / Zoom;
                    int halfW = cellsW / 2, halfH = cellsH / 2;
                    var src = new Rectangle(cxSrc - halfW, cySrc - halfH, cellsW, cellsH);

                    // 放大区底（无图时露出的底色）
                    using (var lb = new SolidBrush(Color.FromArgb(255, 231, 233, 238)))
                        g.FillRectangle(lb, loupe);

                    g.InterpolationMode = InterpolationMode.NearestNeighbor;
                    g.PixelOffsetMode = PixelOffsetMode.Half;
                    g.SmoothingMode = SmoothingMode.None;
                    if (_frame != null)
                    {
                        Rectangle vis = Rectangle.Intersect(src, new Rectangle(0, 0, _frame.Width, _frame.Height));
                        if (vis.Width > 0 && vis.Height > 0)
                        {
                            var dest = new Rectangle(loupe.X + (vis.X - src.X) * Zoom,
                                                     loupe.Y + (vis.Y - src.Y) * Zoom,
                                                     vis.Width * Zoom, vis.Height * Zoom);
                            g.DrawImage(_frame, dest, vis, GraphicsUnit.Pixel);
                        }
                    }
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    g.Clip = oldClip;
                }

                // 十字线 + 中心像素格（当前取到的那个像素）
                int cellsW2 = cardW / Zoom, cellsH2 = LoupeH / Zoom;
                int cellX = loupe.X + (cellsW2 / 2) * Zoom;
                int cellY = loupe.Y + (cellsH2 / 2) * Zoom;
                using (var pen = new Pen(Color.FromArgb(200, 239, 68, 68), 1f))
                {
                    g.DrawLine(pen, loupe.Left + 4, cellY + Zoom / 2, cellX - 1, cellY + Zoom / 2);
                    g.DrawLine(pen, cellX + Zoom + 1, cellY + Zoom / 2, loupe.Right - 4, cellY + Zoom / 2);
                    g.DrawLine(pen, cellX + Zoom / 2, loupe.Top + 4, cellX + Zoom / 2, cellY - 1);
                    g.DrawLine(pen, cellX + Zoom / 2, cellY + Zoom + 1, cellX + Zoom / 2, loupe.Bottom - 4);
                }
                using (var pen = new Pen(Color.FromArgb(255, 255, 255, 255), 1.6f))
                    g.DrawRectangle(pen, cellX - 1, cellY - 1, Zoom + 2, Zoom + 2);
                using (var pen = new Pen(Color.FromArgb(120, 0, 0, 0), 1f))
                    g.DrawRectangle(pen, cellX - 2, cellY - 2, Zoom + 4, Zoom + 4);

                // 放大区与信息区之间的那条线
                using (var sep = new Pen(Color.FromArgb(255, 214, 218, 226), 1f))
                    g.DrawLine(sep, card.X, loupe.Bottom, card.Right, loupe.Bottom);

                int infoTop = loupe.Bottom + 1;

                // 第一行：色块 + 色值 + 格式（整组居中，色块与文字垂直居中对齐）
                int rowY = infoTop + InfoPadTop;
                int vx = card.X + (card.Width - valueW) / 2;
                var chip = new Rectangle(vx, rowY, ColorRowH, ColorRowH);
                using (var cb = new SolidBrush(c))
                    g.FillRectangle(cb, chip);
                using (var cp = new Pen(Color.FromArgb(255, 176, 182, 192), 1f))
                    g.DrawRectangle(cp, chip);

                float midY = rowY + ColorRowH / 2f;
                using (var fg = new SolidBrush(Color.FromArgb(255, 24, 27, 33)))
                    g.DrawString(text, font, fg, vx + 26, midY - ts.Height / 2f);
                using (var fg2 = new SolidBrush(Color.FromArgb(255, 110, 118, 130)))
                    g.DrawString(fmt, small, fg2, vx + 26 + (int)Math.Ceiling(ts.Width) + 14, midY - fs.Height / 2f);

                // 第二行：坐标（标题与色值之间不画分隔线）
                int coordY = rowY + ColorRowH + InfoRowGap;
                using (var fgc = new SolidBrush(Color.FromArgb(255, 112, 120, 132)))
                    g.DrawString(coords, small, fgc, card.X + (card.Width - (int)Math.Ceiling(cs.Width)) / 2f, coordY);

                // 第三、四行：按键提示（键帽 + 说明，各自居中）
                int hint1Y = coordY + lineH + InfoRowGap;
                int hint2Y = hint1Y + lineH + InfoRowGap;
                using (var fgh = new SolidBrush(Color.FromArgb(255, 44, 50, 61)))
                using (var keyBrush = new SolidBrush(_accent))
                {
                    DrawHintLine(g, hintCopy, "C", small, keyFont, fgh, keyBrush, card.X + (card.Width - w1) / 2, hint1Y);
                    DrawHintLine(g, hintSwitch, "Tab", small, keyFont, fgh, keyBrush, card.X + (card.Width - w2) / 2, hint2Y);
                }

                // 唯一的一圈外边框
                using (var pen = new Pen(Color.FromArgb(255, 176, 182, 193), 1.2f))
                using (var path = RoundRect(card, LoupeRadius))
                    g.DrawPath(pen, path);
            }

            g.TextRenderingHint = oldHint;
        }
        // ---------- 键帽 + 说明（{key} 处画键帽，前后文案随语言变化） ----------

        private const int KeycapPadX = 2;
        private const int HintGap = 6;

        private static string[] SplitHint(string template)
        {
            int i = template.IndexOf("{key}");
            if (i < 0) return new string[] { template.Trim(), "" };
            // 模板里的空格交给固定间距处理，避免「按 [C]   键」这种松散的排版
            return new string[] { template.Substring(0, i).Trim(), template.Substring(i + 5).Trim() };
        }

        private static int KeycapWidth(Graphics g, string key, Font kf)
        {
            return (int)Math.Ceiling(g.MeasureString(key, kf).Width) + KeycapPadX * 2;
        }

        private static int HintWidth(Graphics g, string template, string key, Font f, Font kf)
        {
            string[] parts = SplitHint(template);
            int w = KeycapWidth(g, key, kf);
            if (parts[0].Length > 0) w += (int)Math.Ceiling(g.MeasureString(parts[0], f).Width) + HintGap;
            if (parts[1].Length > 0) w += (int)Math.Ceiling(g.MeasureString(parts[1], f).Width) + HintGap;
            return w;
        }

        private static void DrawHintLine(Graphics g, string template, string key, Font f, Font kf, Brush fg, Brush keyBrush, int x, int y)
        {
            string[] parts = SplitHint(template);
            int cx = x;
            if (parts[0].Length > 0)
            {
                g.DrawString(parts[0], f, fg, cx, y);
                cx += (int)Math.Ceiling(g.MeasureString(parts[0], f).Width) + HintGap;
            }
            // 键位只用强调色粗体字，不加白底、不加边框
            g.DrawString(key, kf, keyBrush, cx, y + 1);
            cx += KeycapWidth(g, key, kf) + HintGap;
            if (parts[1].Length > 0)
                g.DrawString(parts[1], f, fg, cx, y);
        }

        private void DrawToast(Graphics g)
        {
            if (_toastText == null) return;
            using (var font = new Font("Microsoft YaHei UI", 9.5f))
            using (var fmt = new StringFormat())
            {
                fmt.Alignment = StringAlignment.Center;
                fmt.LineAlignment = StringAlignment.Center;
                SizeF s = g.MeasureString(_toastText, font);
                int w = (int)Math.Ceiling(s.Width) + 34;
                int h = 34;
                var box = new Rectangle((ClientSize.Width - w) / 2, ClientSize.Height - h - 48, w, h);
                using (var path = RoundRect(box, 9))
                {
                    using (var bg = new SolidBrush(Color.FromArgb(232, 16, 20, 28)))
                        g.FillPath(bg, path);
                    using (var pen = new Pen(Color.FromArgb(80, _accent), 1.2f))
                        g.DrawPath(pen, path);
                }
                using (var fg = new SolidBrush(Color.FromArgb(240, 244, 250)))
                    g.DrawString(_toastText, font, fg, box, fmt);
            }
        }

        private void DrawBadge(Graphics g, string text, Point at, bool strong)
        {
            using (var font = new Font("Microsoft YaHei UI", 9f))
            using (var fmt = new StringFormat())
            {
                fmt.Alignment = StringAlignment.Near;
                fmt.LineAlignment = StringAlignment.Center;
                SizeF size = g.MeasureString(text, font);
                var box = new Rectangle(at.X, at.Y, (int)Math.Ceiling(size.Width) + 22, 26);
                if (box.Right > ClientSize.Width - 6) box.X = ClientSize.Width - box.Width - 6;
                if (box.X < 6) box.X = 6;
                using (var path = RoundRect(box, 7))
                {
                    using (var bg = new SolidBrush(Color.FromArgb(strong ? 235 : 214, 14, 18, 26)))
                        g.FillPath(bg, path);
                    using (var pen = new Pen(Color.FromArgb(60, 255, 255, 255), 1f))
                        g.DrawPath(pen, path);
                }
                using (var fg = new SolidBrush(Color.FromArgb(232, 238, 246)))
                    g.DrawString(text, font, fg, new RectangleF(box.X + 11, box.Y, box.Width, box.Height), fmt);
            }
        }

        private static GraphicsPath RoundRect(Rectangle r, int radius)
        {
            int d = radius * 2;
            var p = new GraphicsPath();
            if (d > r.Width) d = r.Width;
            if (d > r.Height) d = r.Height;
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        // ---------- 交互 ----------

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            string last = Config.GetString("screenshot.lastRegion", "");
            if (!string.IsNullOrEmpty(last))
            {
                try
                {
                    string[] parts = last.Split(',');
                    if (parts.Length == 4)
                    {
                        int x = int.Parse(parts[0]), y = int.Parse(parts[1]);
                        int w = int.Parse(parts[2]), h = int.Parse(parts[3]);
                        var r = new Rectangle(x, y, w, h);
                        if (w > 8 && h > 8 && _virtual.Contains(r))
                        {
                            _start = new Point(r.X - _virtual.X, r.Y - _virtual.Y);
                            _current = new Point(_start.X + r.Width, _start.Y + r.Height);
                            _lastRect = Normalize(_start, _current);
                        }
                    }
                }
                catch { }
            }
            Activate();
            Native.SetForegroundWindow(Handle);
            RefreshHover();
            Invalidate();
        }

        private int _moveTick;

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            _current = e.Location;
            _cursorPt = e.Location;
            _hasCursor = true;

            // 窗口枚举较贵：每 2 次移动刷新一次（够跟手）；放大镜每次移动都重画
            if (++_moveTick % 2 == 0 || _hoverRect.Width == 0) RefreshHover();
            Invalidate();
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button == MouseButtons.Right) { DialogResult = DialogResult.Cancel; Close(); return; }
            if (e.Button != MouseButtons.Left) return;
            _dragging = true;
            _hasSelection = false;
            _start = e.Location;
            _current = e.Location;
            Invalidate();
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (!_dragging) return;
            _dragging = false;
            Rectangle r = Normalize(_start, e.Location);
            if (r.Width < 4 || r.Height < 4)
            {
                RefreshHover();
                if (_hoverRect.Width > 0)
                {
                    _start = _hoverRect.Location;
                    _current = new Point(_hoverRect.Right, _hoverRect.Bottom);
                    _hasSelection = true;
                    DialogResult = DialogResult.OK;
                    Close();
                    return;
                }
                _hasSelection = false;
                Invalidate();
                return;
            }
            _hasSelection = true;
            _current = e.Location;
            Invalidate();
            DialogResult = DialogResult.OK;
            Close();
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            base.OnKeyDown(e);
            if (e.KeyCode == Keys.Escape)
            {
                DialogResult = DialogResult.Cancel;
                Close();
            }
            else if (e.KeyCode == Keys.Enter && _hasSelection)
            {
                DialogResult = DialogResult.OK;
                Close();
            }
            else if (e.KeyCode == Keys.C && e.Control)
            {
                // Ctrl+C / C 复制当前像素色值
                CopyColor();
                e.Handled = true;
            }
            else if (e.KeyCode == Keys.C)
            {
                CopyColor();
                e.Handled = true;
            }
            else if (e.KeyCode == Keys.X || e.KeyCode == Keys.Tab)
            {
                _colorMode = (_colorMode + 1) % 3;
                Invalidate();
                e.Handled = true;
            }
        }

        protected override void Dispose(bool disposing)
        {
            // _frame 由调用方（MainForm）持有并释放，这里不能 Dispose
            base.Dispose(disposing);
        }
    }
}
