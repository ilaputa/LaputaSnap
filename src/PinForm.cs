using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace LaputaSnap
{
    /// <summary>
    /// 贴图窗口（对应 pin_window.py）：置顶小窗显示截图。
    /// 悬停时顶部浮出工具栏：置顶开关 / 最小化 / 关闭；四边与四角可拖动改尺寸（全程锁定截图原始宽高比）；
    /// 拖动窗体移动、滚轮缩放、Ctrl+滚轮调透明度、双击关闭、Ctrl+C 复制、Ctrl+W 关闭。
    /// </summary>
    public sealed class PinForm : Form
    {
        private static readonly List<PinForm> Open = new List<PinForm>();

        private Bitmap _image;
        private double _scale = 1.0;
        private bool _dragging;
        private Point _dragOrigin;
        private Point _formOrigin;

        private PinShadow _shadow;    // 窗外的柔和投影层（跟随本窗移动/缩放）
        private bool _closed;         // 已开始关闭，停止一切阴影同步
        private bool _hover;          // 鼠标是否在窗体内（决定工具栏是否显示）

        private bool _pinned = true;  // 置顶状态
        private int _hotButton = -1;  // 悬停中的工具栏按钮

        private const int BorderWidth = 1;
        private const int GripSize = 6;        // 边缘可拖拽改尺寸的宽度
        private const int BarHeight = 40;      // 顶栏总高（内含悬浮胶囊）
        private const int BtnSize = 26;        // 按钮热区
        private const int BtnGap = 3;          // 按钮间距
        private const int BarPad = 4;          // 胶囊距窗口边缘
        private const int IconSize = 16;       // 图标实际绘制尺寸（与主工具栏 w-4 h-4 一致）
        private const int PillRadius = 11;     // 胶囊圆角（与 index.html .pin-toolbar 一致）
        private const int BtnCount = 6;        // 置顶 / 1:1 / 复制 / 保存 / 最小化 / 关闭

        // 图标位图缓存（主菜单同源 SVG 渲染而来，Paint 里直接 DrawImage）
        private static Bitmap _icoPinOn, _icoPinOff, _icoReset, _icoCopy, _icoSave, _icoMin, _icoCloseRed, _icoCloseHot;

        private static Bitmap Ico(int which)
        {
            switch (which)
            {
                case 0:
                    if (_icoPinOn == null) _icoPinOn = PinIcons.PinOn;
                    return _icoPinOn;
                case 1:
                    if (_icoPinOff == null) _icoPinOff = PinIcons.PinOff;
                    return _icoPinOff;
                case 2:
                    if (_icoReset == null) _icoReset = PinIcons.Reset;
                    return _icoReset;
                case 3:
                    if (_icoCopy == null) _icoCopy = PinIcons.Copy;
                    return _icoCopy;
                case 4:
                    if (_icoSave == null) _icoSave = PinIcons.Save;
                    return _icoSave;
                case 5:
                    if (_icoMin == null) _icoMin = PinIcons.Min;
                    return _icoMin;
                case 7:
                    if (_icoCloseHot == null) _icoCloseHot = PinIcons.CloseHot;
                    return _icoCloseHot;
                default:
                    if (_icoCloseRed == null) _icoCloseRed = PinIcons.CloseRed;
                    return _icoCloseRed;
            }
        }

        public PinForm(string base64Png, int x, int y, int width, int height)
        {
            string b64 = base64Png ?? "";
            if (b64.StartsWith("data:")) b64 = b64.Substring(b64.IndexOf(',') + 1);
            byte[] raw = Convert.FromBase64String(b64);
            using (var ms = new MemoryStream(raw))
            using (var src = Image.FromStream(ms))
            {
                _image = new Bitmap(src);
            }

            FormBorderStyle = FormBorderStyle.None;
            KeyPreview = true;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            TopMost = true;
            DoubleBuffered = true;
            BackColor = Color.White;
            Padding = new Padding(BorderWidth);
            MinimumSize = new Size(80, BarHeight + 20);   // 只做兜底，真正的下限由等比缩放计算保证

            int targetW = width > 0 ? width : _image.Width;
            int targetH = height > 0 ? height : _image.Height;
            _scale = Math.Max(0.05, (double)targetW / Math.Max(1, _image.Width));

            Rectangle wa = Screen.PrimaryScreen.WorkingArea;
            if (targetW > wa.Width || targetH > wa.Height)
            {
                double fit = Math.Min((double)wa.Width / targetW, (double)wa.Height / targetH);
                _scale *= fit;
            }
            Size = new Size(Math.Max(24 + 3 * BtnSize, (int)Math.Round(_image.Width * _scale)),
                            Math.Max(24, (int)Math.Round(_image.Height * _scale)) + BarHeight);

            // 贴图固定在屏幕正中：按「截图所在显示器」的工作区居中（多屏也贴在当前屏中间）
            Rectangle mon = Screen.FromPoint(new Point(Math.Max(-5000, Math.Min(5000, x)),
                                                       Math.Max(-5000, Math.Min(5000, y)))).WorkingArea;
            x = mon.X + Math.Max(0, (mon.Width - Width) / 2);
            y = mon.Y + Math.Max(0, (mon.Height - Height) / 2);
            if (x + Width > mon.Right) x = Math.Max(mon.X, mon.Right - Width - 8);
            if (y + Height > mon.Bottom) y = Math.Max(mon.Y, mon.Bottom - Height - 8);
            Location = new Point(x, y);

            Open.Add(this);
            ApplyWindowRegion();
            Log.Write("贴图已打开 " + Width + "x" + Height);
        }

        /// <summary>主题色（设置 → 主题），边框线条与选区框、OCR 面板保持一致。</summary>
        private static Color AccentColor()
        {
            try
            {
                string hex = Config.GetString("interface.accentColor", "#2563EB").TrimStart('#');
                return ColorTranslator.FromHtml("#" + hex);
            }
            catch { return Color.FromArgb(0x25, 0x63, 0xEB); }
        }

        /// <summary>主题色改变后，已打开的贴图立刻按新颜色重绘（线宽不变）。</summary>
        public static void RefreshAllAccents()
        {
            foreach (PinForm p in Open)
            {
                try { p.Invalidate(); } catch { }
            }
        }

        public static void CloseAll()        {
            var copy = new List<PinForm>(Open);
            foreach (PinForm p in copy) { try { p.Close(); } catch { } }
            Open.Clear();
        }

        // ---------- 工具栏布局 ----------

        private Rectangle BarRect()
        {
            // 顶部整条工具栏：常显，图片在它下面，不再被遮住
            return new Rectangle(0, 0, Width, BarHeight);
        }

        private Rectangle ImageRect()
        {
            return new Rectangle(BorderWidth, BarHeight,
                                 Math.Max(1, Width - BorderWidth * 2),
                                 Math.Max(1, Height - BarHeight - BorderWidth));
        }

        // 顶部悬浮胶囊（与 index.html 的 .pin-toolbar 同一视觉语言）
        private Rectangle PillRect()
        {
            return new Rectangle(BarPad, BarPad, Math.Max(40, Width - BarPad * 2), BarHeight - BarPad * 2);
        }

        private Rectangle ButtonRect(int index)
        {
            Rectangle pill = PillRect();
            int right = pill.Right - 4;
            int x = right - (BtnCount - index) * BtnSize - (BtnCount - index - 1) * BtnGap;
            return new Rectangle(x, pill.Y + (pill.Height - BtnSize) / 2, BtnSize, BtnSize);
        }

        private int HitButton(Point p)
        {
            for (int i = 0; i < BtnCount; i++)
                if (ButtonRect(i).Contains(p)) return i;
            return -1;
        }

        // ---------- 绘制 ----------

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.PixelOffsetMode = PixelOffsetMode.HighQuality;

            if (WindowState == FormWindowState.Minimized) return;

            // 整窗只有一层白底：不再叠「顶栏色块 + 胶囊底 + 图片描边」，靠一条发丝线分区
            using (var bg = new SolidBrush(Color.FromArgb(255, 255, 255)))
                g.FillRectangle(bg, ClientRectangle);

            using (var sp = new Pen(Color.FromArgb(255, 235, 238, 244), 1f))
                g.DrawLine(sp, 0, BarHeight - 0.5f, Width, BarHeight - 0.5f);

            // 图片：直接铺满内容区，只有窗口外轮廓是圆角，内部不再加卡片
            Rectangle img = ImageRect();
            if (_image != null)
            {
                var old = g.Clip;
                g.SetClip(new Rectangle(0, BarHeight, Width, Height - BarHeight));
                g.DrawImage(_image, img);
                g.Clip = old;
            }

            // 置顶：针形图标带一层淡蓝底（亮 = 已置顶，灭 = 未置顶）
            if (_pinned)
            {
                using (var path = RoundRect(ButtonRect(0), 7))
                using (var bg = new SolidBrush(Color.FromArgb(255, 232, 242, 255)))
                    g.FillPath(bg, path);
            }
            // 普通按钮悬停底
            for (int i = 1; i <= 4; i++)
            {
                if (_hotButton != i) continue;
                using (var path = RoundRect(ButtonRect(i), 7))
                using (var bg = new SolidBrush(Color.FromArgb(255, 237, 241, 247)))
                    g.FillPath(bg, path);
            }
            DrawIcon(g, ButtonRect(0), Ico(_pinned ? 0 : 1), _hotButton == 0);
            DrawIcon(g, ButtonRect(1), Ico(2), _hotButton == 1);
            DrawIcon(g, ButtonRect(2), Ico(3), _hotButton == 2);
            DrawIcon(g, ButtonRect(3), Ico(4), _hotButton == 3);
            DrawIcon(g, ButtonRect(4), Ico(5), _hotButton == 4);
            // 关闭：红色图标 + 淡红悬停底
            if (_hotButton == 5)
            {
                using (var path = RoundRect(ButtonRect(5), 7))
                using (var bg = new SolidBrush(Color.FromArgb(255, 255, 236, 235)))
                    g.FillPath(bg, path);
            }
            DrawIcon(g, ButtonRect(5), Ico(_hotButton == 5 ? 7 : 6), false);

            // 外轮廓描边：用设置里的「主题」色（与 F1 选区框、OCR 面板同一条线），
            // 必须最后画，否则被图片盖掉。白底窗口没有这条线就看不出边界。
            using (var path = RoundRect(new Rectangle(1, 1, Math.Max(2, Width - 2), Math.Max(2, Height - 2)), WindowRadius - 1))
            using (var op = new Pen(AccentColor(), 1.2f))
                g.DrawPath(op, path);

            // 操作反馈气泡（复制 / 保存后短暂显示）
            DrawToast(g);
        }

        private static GraphicsPath RoundTop(Rectangle r, int radius)
        {
            int d = radius * 2;
            var p = new GraphicsPath();
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddLine(r.Right, r.Y + radius, r.Right, r.Bottom);
            p.AddLine(r.Right, r.Bottom, r.X, r.Bottom);
            p.AddLine(r.X, r.Bottom, r.X, r.Y + radius);
            p.CloseFigure();
            return p;
        }

        // ---------- 窗口圆角（把方块窗口裁成圆角，角外不再有残留） ----------

        private const int WindowRadius = 14;

        [DllImport("gdi32.dll")]
        private static extern IntPtr CreateRoundRectRgn(int left, int top, int right, int bottom, int w, int h);
        [DllImport("gdi32.dll")]
        private static extern bool DeleteObject(IntPtr obj);
        [DllImport("user32.dll")]
        private static extern int SetWindowRgn(IntPtr hWnd, IntPtr hRgn, bool redraw);

        private void ApplyWindowRegion()
        {
            if (Width <= 0 || Height <= 0) return;
            try
            {
                IntPtr rgn = CreateRoundRectRgn(0, 0, Width + 1, Height + 1, WindowRadius * 2, WindowRadius * 2);
                if (rgn == IntPtr.Zero) return;
                if (SetWindowRgn(Handle, rgn, true) == 0)
                {
                    DeleteObject(rgn);
                }
            }
            catch (Exception e) { Log.Write("贴图圆角设置失败: " + e.Message); }
        }

        private static GraphicsPath RoundRect(Rectangle r, int radius)        {
            int d = radius * 2;
            var p = new GraphicsPath();
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        private static void DrawIcon(Graphics g, Rectangle r, Bitmap bmp, bool hot)
        {
            if (hot)
            {
                using (var path = RoundRect(r, 7))
                using (var bg = new SolidBrush(Color.FromArgb(38, 255, 255, 255)))
                    g.FillPath(bg, path);
            }
            if (bmp == null) return;
            var target = new Rectangle(r.X + (r.Width - IconSize) / 2, r.Y + (r.Height - IconSize) / 2,
                                       IconSize, IconSize);
            g.DrawImage(bmp, target);
        }

        // ---------- 边缘改尺寸（等比：按截图原始比例缩放，禁止自由变形） ----------

        private const int WM_NCHITTEST = 0x0084;
        private const int WM_SIZING = 0x0214;

        [StructLayout(LayoutKind.Sequential)]
        private struct Rect32 { public int Left, Top, Right, Bottom; }

        /// <summary>
        /// 拖边/拖角时把系统给的候选矩形改写成「保持截图宽高比」的尺寸。
        /// 窗口 = 图片内容区(缩放后) + 顶部工具栏，所以宽高不是简单同比例：
        /// 宽 = 图宽*scale + 2*边线，高 = 图高*scale + 工具栏高 + 边线。
        /// </summary>
        private void ApplyAspectSizing(int edge, ref Rect32 r)
        {
            if (_image == null || _image.Width <= 0 || _image.Height <= 0) return;

            const int WMSZ_LEFT = 1, WMSZ_RIGHT = 2, WMSZ_TOP = 3, WMSZ_TOPLEFT = 4,
                        WMSZ_TOPRIGHT = 5, WMSZ_BOTTOM = 6, WMSZ_BOTTOMLEFT = 7, WMSZ_BOTTOMRIGHT = 8;
            int b = BorderWidth;
            int imgW = _image.Width, imgH = _image.Height;

            int wantW = Math.Max(1, r.Right - r.Left);
            int wantH = Math.Max(1, r.Bottom - r.Top);

            double s;
            if (edge == WMSZ_LEFT || edge == WMSZ_RIGHT)
            {
                // 只拖左右：以宽度为准
                s = (double)(wantW - b * 2) / imgW;
            }
            else if (edge == WMSZ_TOP || edge == WMSZ_BOTTOM)
            {
                // 只拖上下：以高度为准
                s = (double)(wantH - BarHeight - b) / imgH;
            }
            else
            {
                // 拖角：取变化更大的那一维做基准，手感两个方向都跟手
                double sW = (double)(wantW - b * 2) / imgW;
                double sH = (double)(wantH - BarHeight - b) / imgH;
                s = Math.Abs(sW - _scale) >= Math.Abs(sH - _scale) ? sW : sH;
            }

            // 尺寸上下限：最小保证工具栏不塌（宽 ≥80、高 ≥工具栏+20），最大 8 倍（与滚轮缩放一致）
            double sMin = Math.Max(0.02, Math.Max((80.0 - b * 2) / imgW, (20.0 - b) / imgH));
            s = Math.Max(sMin, Math.Min(8.0, s));

            int newW = (int)Math.Round(imgW * s) + b * 2;
            int newH = (int)Math.Round(imgH * s) + BarHeight + b;

            // 锚定被拖边的对边不动，窗口不会被“推着跳”
            if (edge == WMSZ_LEFT || edge == WMSZ_TOPLEFT || edge == WMSZ_BOTTOMLEFT)
                r.Left = r.Right - newW;
            else
                r.Right = r.Left + newW;

            if (edge == WMSZ_TOP || edge == WMSZ_TOPLEFT || edge == WMSZ_TOPRIGHT)
                r.Top = r.Bottom - newH;
            else
                r.Bottom = r.Top + newH;
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == WM_SIZING && _image != null && WindowState == FormWindowState.Normal)
            {
                try
                {
                    var rect = (Rect32)Marshal.PtrToStructure(m.LParam, typeof(Rect32));
                    ApplyAspectSizing(m.WParam.ToInt32(), ref rect);
                    Marshal.StructureToPtr(rect, m.LParam, false);
                }
                catch (Exception ex) { Log.Write("贴图等比缩放失败: " + ex.Message); }
            }

            if (m.Msg == WM_NCHITTEST && WindowState == FormWindowState.Normal)
            {
                base.WndProc(ref m);
                if ((int)m.Result == 1) // HTCLIENT
                {
                    int lp = m.LParam.ToInt32();
                    int sx = (short)(lp & 0xFFFF);
                    int sy = (short)((lp >> 16) & 0xFFFF);
                    Point p = PointToClient(new Point(sx, sy));
                    int g = Math.Max(GripSize, Math.Min(GripSize + 2, Math.Min(Width, Height) / 4));
                    bool left = p.X <= g, right = p.X >= ClientSize.Width - g;
                    bool top = p.Y <= g, bottom = p.Y >= ClientSize.Height - g;
                    int hit = 0;
                    if (top && left) hit = 13;        // HTTOPLEFT
                    else if (top && right) hit = 14;  // HTTOPRIGHT
                    else if (bottom && left) hit = 16;    // HTBOTTOMLEFT
                    else if (bottom && right) hit = 17;   // HTBOTTOMRIGHT
                    else if (left) hit = 10;          // HTLEFT
                    else if (right) hit = 11;         // HTRIGHT
                    else if (top) hit = 12;           // HTTOP
                    else if (bottom) hit = 15;        // HTBOTTOM
                    if (hit != 0) m.Result = (IntPtr)hit;
                }
                return;
            }
            base.WndProc(ref m);
        }

        // ---------- 窗外投影 ----------

        private void EnsureShadow()
        {
            try
            {
                if (_shadow == null || _shadow.IsDisposed)
                {
                    _shadow = new PinShadow();
                    _shadow.Show();
                }
                if (_shadow.IsDisposed) return;
                _shadow.Follow(this, WindowRadius);
                // 两层都是置顶窗：重设一次 TopMost 保证贴图压在阴影上面
                TopMost = _pinned;
            }
            catch (Exception ex) { Log.Write("贴图阴影失败: " + ex.Message); }
        }

        private void SyncShadow()
        {
            if (_closed || IsDisposed || Disposing) return;
            if (_shadow == null || _shadow.IsDisposed) return;
            try { _shadow.Follow(this, WindowRadius); } catch { }
        }

        protected override void OnMove(EventArgs e)
        {
            base.OnMove(e);
            SyncShadow();
        }

        protected override void OnVisibleChanged(EventArgs e)
        {
            base.OnVisibleChanged(e);
            SyncShadow();
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            if (_image != null && WindowState == FormWindowState.Normal && Width > 0)
            {
                // 手动拖边改宽高后，滚轮缩放以新的宽度为基准继续等比缩放
                _scale = Math.Max(0.03, (double)(Width - BorderWidth * 2) / Math.Max(1, _image.Width));
            }
            if (WindowState == FormWindowState.Normal && ShowInTaskbar) ShowInTaskbar = false;
            ApplyWindowRegion();
            SyncShadow();
            Invalidate();
        }

        // ---------- 鼠标 ----------

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button == MouseButtons.Right) return;
            if (e.Button != MouseButtons.Left) return;

            int btn = HitButton(e.Location);
            if (btn == 0) { TogglePin(); return; }
            if (btn == 1) { ResetScale(); return; }
            if (btn == 2) { CopyToClipboard(); return; }
            if (btn == 3) { SaveToFile(); return; }
            if (btn == 4) { Minimize(); return; }
            if (btn == 5) { Close(); return; }

            _dragging = true;
            _dragOrigin = Cursor.Position;
            _formOrigin = Location;
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            int hot = HitButton(e.Location);
            bool hover = true;
            if (hot != _hotButton || !_hover)
            {
                _hotButton = hot;
                _hover = hover;
                Cursor = hot >= 0 ? Cursors.Hand : Cursors.SizeAll;
                Invalidate();
            }
            if (_dragging)
            {
                Point now = Cursor.Position;
                Location = new Point(_formOrigin.X + (now.X - _dragOrigin.X), _formOrigin.Y + (now.Y - _dragOrigin.Y));
            }
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            _dragging = false;
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            base.OnMouseLeave(e);
            if (_dragging) return;
            _hover = false;
            _hotButton = -1;
            Invalidate();
        }

        protected override void OnMouseDoubleClick(MouseEventArgs e)
        {
            base.OnMouseDoubleClick(e);
            if (e.Button != MouseButtons.Left) return;
            if (BarRect().Contains(e.Location)) return;
            Close();
        }

        protected override void OnMouseWheel(MouseEventArgs e)
        {
            base.OnMouseWheel(e);
            if ((ModifierKeys & Keys.Control) == Keys.Control)
            {
                double op = Opacity + (e.Delta > 0 ? 0.05 : -0.05);
                Opacity = Math.Max(0.2, Math.Min(1.0, op));
                return;
            }
            Point cursor = Cursor.Position;
            double factor = e.Delta > 0 ? 1.1 : 1 / 1.1;
            double next = Math.Max(0.05, Math.Min(8.0, _scale * factor));
            if (Math.Abs(next - _scale) < 0.0001) return;

            double relX = (double)(cursor.X - Left) / Math.Max(1, Width);
            double relY = (double)(cursor.Y - Top) / Math.Max(1, Height);
            _scale = next;
            int w = Math.Max(24, (int)Math.Round(_image.Width * _scale));
            int h = Math.Max(24, (int)Math.Round(_image.Height * _scale)) + BarHeight;
            Size = new Size(w, h);
            Location = new Point((int)Math.Round(cursor.X - w * relX), (int)Math.Round(cursor.Y - h * relY));
            Invalidate();
        }

        // ---------- 置顶 / 最小化 ----------

        private void TogglePin()
        {
            _pinned = !_pinned;
            TopMost = _pinned;
            Log.Write("贴图置顶: " + _pinned);
            Invalidate();
        }

        private void Minimize()
        {
            // 无边框窗口最小化后没有任务栏按钮就找不回来了，这里临时挂到任务栏
            ShowInTaskbar = true;
            WindowState = FormWindowState.Minimized;
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            EnsureShadow();
            _hover = true;      // 刚创建时先亮一下工具栏，方便发现
            var t = new Timer();
            t.Interval = 1600;
            t.Tick += delegate { t.Stop(); t.Dispose(); _hover = BarRect().Contains(PointToClient(Cursor.Position)); _hotButton = -1; Invalidate(); };
            t.Start();
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            base.OnKeyDown(e);
            // 右键菜单已移除：复制改用 Ctrl+C，关闭用 Ctrl+W
            if (e.Control && e.KeyCode == Keys.C) { CopyToClipboard(); e.Handled = true; return; }
            if (e.Control && e.KeyCode == Keys.W) { Close(); e.Handled = true; }
        }

        private void CopyToClipboard()
        {
            try
            {
                using (var ms = new MemoryStream())
                {
                    _image.Save(ms, ImageFormat.Png);
                    bool ok = OutputService.CopyImage(Convert.ToBase64String(ms.ToArray()));
                    Log.Write("贴图复制: " + (ok ? "成功" : "失败"));
                    ShowToast(ok ? I18n.T("已复制到剪贴板") : I18n.T("复制失败"));
                }
            }
            catch (Exception ex)
            {
                Log.Write("贴图复制失败: " + ex.Message);
                ShowToast(I18n.T("复制失败"));
            }
        }

        // 1:1 原始像素
        private void ResetScale()
        {
            if (_image == null) return;
            _scale = 1.0;
            Size = new Size(Math.Max(24, _image.Width), Math.Max(24, _image.Height) + BarHeight);
            Invalidate();
        }

        private void SaveToFile()
        {
            try
            {
                using (var ms = new MemoryStream())
                {
                    _image.Save(ms, ImageFormat.Png);
                    var a = new Dictionary<string, object>();
                    a["base64Png"] = Convert.ToBase64String(ms.ToArray());
                    a["finalFilename"] = "LaputaSnap - " + DateTime.Now.ToString("yyyyMMdd-HHmmss") + ".png";
                    a["format"] = "png";
                    a["unique"] = true;
                    string path = OutputService.SaveImage(a);
                    Log.Write("贴图已保存: " + path);
                    if (string.IsNullOrEmpty(path))
                        ShowToast(I18n.T("保存失败"));
                    else
                        ShowToast(I18n.T("已保存") + " · " + Path.GetFileName(path));
                }
            }
            catch (Exception ex)
            {
                Log.Write("贴图保存失败: " + ex.Message);
                ShowToast(I18n.T("保存失败"));
            }
        }

        // ---------- 操作反馈（贴图窗内的小提示气泡） ----------

        private string _toast;
        private Timer _toastTimer;

        private void ShowToast(string text)
        {
            if (string.IsNullOrEmpty(text)) return;
            _toast = text;
            if (_toastTimer == null)
            {
                _toastTimer = new Timer();
                _toastTimer.Interval = 1600;
                _toastTimer.Tick += delegate
                {
                    _toastTimer.Stop();
                    _toast = null;
                    Invalidate();
                };
            }
            _toastTimer.Stop();
            _toastTimer.Start();
            Invalidate();
        }

        private void DrawToast(Graphics g)
        {
            if (string.IsNullOrEmpty(_toast)) return;
            using (var font = new Font("Microsoft YaHei UI", 9f, FontStyle.Regular))
            using (var fmt = new StringFormat())
            {
                fmt.Alignment = StringAlignment.Center;
                fmt.LineAlignment = StringAlignment.Center;
                SizeF size = g.MeasureString(_toast, font);
                int w = (int)Math.Ceiling(size.Width) + 26;
                int h = 30;
                Rectangle img = ImageRect();
                int x = img.X + Math.Max(0, (img.Width - w) / 2);
                int y = img.Bottom - h - 12;
                if (y < img.Y + 6) y = img.Y + 6;
                var box = new Rectangle(x, y, Math.Min(w, img.Width - 8), h);
                using (var path = RoundRect(box, 9))
                {
                    using (var bg = new SolidBrush(Color.FromArgb(214, 17, 21, 31)))
                        g.FillPath(bg, path);
                    using (var pen = new Pen(Color.FromArgb(120, 255, 255, 255), 1f))
                        g.DrawPath(pen, path);
                }
                using (var fg = new SolidBrush(Color.FromArgb(246, 248, 252)))
                    g.DrawString(_toast, font, fg, new RectangleF(box.X, box.Y, box.Width, box.Height), fmt);
            }
        }

        protected override void OnFormClosed(FormClosedEventArgs e)
        {
            _closed = true;
            Open.Remove(this);
            if (_shadow != null && !_shadow.IsDisposed)
            {
                try { _shadow.Hide(); _shadow.Dispose(); } catch { }
                _shadow = null;
            }
            base.OnFormClosed(e);
        }

        protected override void Dispose(bool disposing)
        {
            _closed = true;
            if (disposing && _image != null) { _image.Dispose(); _image = null; }
            if (disposing && _shadow != null && !_shadow.IsDisposed)
            {
                try { _shadow.Dispose(); } catch { }
                _shadow = null;
            }
            base.Dispose(disposing);
        }
    }
}
