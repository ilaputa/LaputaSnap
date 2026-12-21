using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace LaputaSnap
{
    /// <summary>
    /// 贴图窗的投影层：一个不接收鼠标、不抢焦点的分层窗口，贴在贴图背后画一圈柔和的暗色光晕。
    /// 无边框窗口自己画不出窗外的阴影，所以单开一层；它始终跟随贴图的位置和大小。
    /// </summary>
    internal sealed class PinShadow : Form
    {
        public const int Margin = 10;      // 四周各留的阴影外扩距离
        private const int OffsetY = 2;     // 阴影整体略向下，形成光从上方来的观感

        [StructLayout(LayoutKind.Sequential)]
        private struct POINT { public int X; public int Y; public POINT(int x, int y) { X = x; Y = y; } }
        [StructLayout(LayoutKind.Sequential)]
        private struct SIZE { public int CX; public int CY; public SIZE(int x, int y) { CX = x; CY = y; } }
        [StructLayout(LayoutKind.Sequential, Pack = 1)]
        private struct BLENDFUNCTION { public byte BlendOp; public byte BlendFlags; public byte SourceConstantAlpha; public byte AlphaFormat; }

        [DllImport("user32.dll")] private static extern bool UpdateLayeredWindow(IntPtr hwnd, IntPtr hdcDst, ref POINT pptDst, ref SIZE psize, IntPtr hdcSrc, ref POINT pptSrc, int crKey, ref BLENDFUNCTION pblend, int dwFlags);
        [DllImport("user32.dll")] private static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int x, int y, int cx, int cy, uint flags);
        [DllImport("user32.dll")] private static extern IntPtr GetDC(IntPtr hWnd);
        [DllImport("user32.dll")] private static extern int ReleaseDC(IntPtr hWnd, IntPtr hDC);
        [DllImport("gdi32.dll")] private static extern IntPtr CreateCompatibleDC(IntPtr hDC);
        [DllImport("gdi32.dll")] private static extern bool DeleteDC(IntPtr hdc);
        [DllImport("gdi32.dll")] private static extern IntPtr SelectObject(IntPtr hdc, IntPtr h);
        [DllImport("gdi32.dll")] private static extern bool DeleteObject(IntPtr hObject);

        private const int ULW_ALPHA = 0x00000002;
        private const byte AC_SRC_OVER = 0x00;
        private const byte AC_SRC_ALPHA = 0x01;

        private Bitmap _buffer;
        private int _radius = 14;

        public PinShadow()
        {
            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            // 注意：本层自己绝不置顶，它的层级完全跟着贴图窗走（见 PlaceBelow）。
            // 之前这里写死 TopMost = true，贴图取消置顶或被别的窗口盖住后，阴影仍留在最上层，
            // 屏幕上就只剩一圈"空窗阴影"，看起来像贴图变成了一团影。
            TopMost = false;
            ShowIcon = false;
        }

        /// <summary>把阴影层插到贴图窗的正下方（同一个层级带），贴图在上、影子在下。</summary>
        public void PlaceBelow(Form target)
        {
            if (target == null || target.IsDisposed || !IsHandleCreated) return;
            const uint SWP_NOSIZE = 0x0001, SWP_NOMOVE = 0x0002, SWP_NOACTIVATE = 0x0010, SWP_NOOWNERZORDER = 0x0200;
            try
            {
                SetWindowPos(Handle, target.Handle, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER);
            }
            catch { }
        }

        protected override bool ShowWithoutActivation { get { return true; } }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams cp = base.CreateParams;
                cp.ExStyle |= 0x00080000; // WS_EX_LAYERED
                cp.ExStyle |= 0x00000020; // WS_EX_TRANSPARENT：点击穿透
                cp.ExStyle |= 0x08000000; // WS_EX_NOACTIVATE
                return cp;
            }
        }

        /// <summary>贴图窗移动 / 缩放 / 最小化 / 关闭后，重新定位并重绘阴影层。</summary>
        public void Follow(Form target, int radius)
        {
            _radius = Math.Max(2, radius);
            if (target == null || target.IsDisposed || !target.Visible || target.WindowState == FormWindowState.Minimized)
            {
                if (Visible) Hide();
                return;
            }
            Bounds = new Rectangle(target.Left - Margin, target.Top - Margin,
                                   target.Width + Margin * 2, target.Height + Margin * 2);
            if (!Visible) Show();
            Render();
            PlaceBelow(target);   // 每次都重新压到贴图下面：贴图切换置顶/前后层时阴影不会浮上来
        }

        /// <summary>把柔和光晕画进 32bpp 位图，再整块推给系统（分层窗口 = 像素级透明）。</summary>
        private void Render()
        {
            int w = Math.Max(1, Width), h = Math.Max(1, Height);
            if (_buffer == null || _buffer.Width != w || _buffer.Height != h)
            {
                if (_buffer != null) _buffer.Dispose();
                // 必须是「预乘 alpha」(PArgb)：UpdateLayeredWindow 要求预乘，用普通 Argb 会
                // 把半透明的光晕按全强度叠加，看起来像一层糊在贴图上的暗影。
                _buffer = new Bitmap(w, h, PixelFormat.Format32bppPArgb);
            }
            using (Graphics g = Graphics.FromImage(_buffer))
            {
                g.Clear(Color.Transparent);
                g.SmoothingMode = SmoothingMode.AntiAlias;

                Rectangle body = new Rectangle(Margin, Margin, Math.Max(2, w - Margin * 2), Math.Max(2, h - Margin * 2));
                // 由内到外叠几层同色低透明度描边，越外越淡 → 柔和投影（很轻，只是让贴图不飘）
                int[] widths = new int[] { 16, 13, 10, 7, 5 };
                int[] alphas = new int[] { 4, 6, 8, 11, 15 };
                for (int i = 0; i < widths.Length; i++)
                {
                    float pw = widths[i];
                    var rr = RectangleF.Inflate(
                        new RectangleF(body.X, body.Y + OffsetY, body.Width, body.Height),
                        pw / 2f - 3f, pw / 2f - 3f);
                    using (var pen = new Pen(Color.FromArgb(alphas[i], 15, 20, 32), pw))
                    {
                        pen.LineJoin = LineJoin.Round;
                        DrawRound(g, pen, rr, Math.Max(2f, _radius + pw / 2f - 3f));
                    }
                }
            }
            Push();
        }

        private void Push()
        {
            IntPtr screen = GetDC(IntPtr.Zero);
            IntPtr mem = CreateCompatibleDC(screen);
            IntPtr hbmp = _buffer.GetHbitmap(Color.FromArgb(0));
            IntPtr old = SelectObject(mem, hbmp);
            POINT ptDst = new POINT(Left, Top);
            SIZE size = new SIZE(_buffer.Width, _buffer.Height);
            POINT ptSrc = new POINT(0, 0);
            BLENDFUNCTION bf = new BLENDFUNCTION();
            bf.BlendOp = AC_SRC_OVER;
            bf.BlendFlags = 0;
            bf.SourceConstantAlpha = 255;
            bf.AlphaFormat = AC_SRC_ALPHA;
            UpdateLayeredWindow(Handle, screen, ref ptDst, ref size, mem, ref ptSrc, 0, ref bf, ULW_ALPHA);
            SelectObject(mem, old);
            DeleteObject(hbmp);
            DeleteDC(mem);
            ReleaseDC(IntPtr.Zero, screen);
        }

        private static void DrawRound(Graphics g, Pen pen, RectangleF r, float radius)
        {
            float d = radius * 2f;
            using (var p = new GraphicsPath())
            {
                p.AddArc(r.X, r.Y, d, d, 180, 90);
                p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
                p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
                p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
                p.CloseFigure();
                g.DrawPath(pen, p);
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing && _buffer != null) { _buffer.Dispose(); _buffer = null; }
            base.Dispose(disposing);
        }
    }
}
