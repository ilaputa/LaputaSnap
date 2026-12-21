using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

namespace LaputaSnap
{
    /// <summary>
    /// 系统截图引擎（对应 capture.py）。用 GDI+ 的 CopyFromScreen 取物理像素，
    /// DPI 感知已在进程启动时设好，多显示器负坐标天然支持。
    /// </summary>
    public static class ScreenCapture
    {
        public static List<Dictionary<string, object>> ListMonitors()
        {
            var outList = new List<Dictionary<string, object>>();
            var monitors = Native.Monitors();
            for (int i = 0; i < monitors.Count; i++)
            {
                var m = monitors[i];
                var d = new Dictionary<string, object>();
                d["handle"] = i + 1;          // 与 mss 一致：1 开始（0 是虚拟屏）
                d["index"] = i + 1;
                d["x"] = m.Bounds.Left;
                d["y"] = m.Bounds.Top;
                d["width"] = m.Bounds.Right - m.Bounds.Left;
                d["height"] = m.Bounds.Bottom - m.Bounds.Top;
                d["name"] = I18n.T("显示器 {i}", "i", i + 1);
                d["primary"] = m.Primary || i == 0;
                outList.Add(d);
            }
            return outList;
        }

        public static Bitmap Grab(int left, int top, int width, int height)
        {
            width = Math.Max(1, width);
            height = Math.Max(1, height);
            var bmp = new Bitmap(width, height, PixelFormat.Format32bppArgb);
            using (var g = Graphics.FromImage(bmp))
            {
                g.CopyFromScreen(left, top, 0, 0, new Size(width, height), CopyPixelOperation.SourceCopy);
            }
            return bmp;
        }

        /// <summary>在图片上叠加光标（形状与 Python 版一致的简易白色箭头）。</summary>
        public static void DrawCursor(Bitmap bmp, int originLeft, int originTop)
        {
            try
            {
                var ci = new Native.CURSORINFO();
                ci.cbSize = System.Runtime.InteropServices.Marshal.SizeOf(typeof(Native.CURSORINFO));
                if (!Native.GetCursorInfo(ref ci)) return;
                if ((ci.flags & 0x00000001) == 0) return; // CURSOR_SHOWING
                int x = ci.ptScreenPos.X - originLeft;
                int y = ci.ptScreenPos.Y - originTop;
                if (x < 0 || y < 0 || x >= bmp.Width || y >= bmp.Height) return;
                PointF[] pts = new PointF[]
                {
                    new PointF(x, y), new PointF(x, y + 16), new PointF(x + 4, y + 12),
                    new PointF(x + 7, y + 18), new PointF(x + 10, y + 16),
                    new PointF(x + 7, y + 10), new PointF(x + 13, y + 9)
                };
                using (var g = Graphics.FromImage(bmp))
                {
                    g.SmoothingMode = SmoothingMode.None;
                    using (var fill = new SolidBrush(Color.White))
                    using (var pen = new Pen(Color.Black, 1f))
                    {
                        g.FillPolygon(fill, pts);
                        g.DrawPolygon(pen, pts);
                    }
                }
            }
            catch (Exception e) { Log.Write("绘制光标失败: " + e.Message); }
        }

        public static string ToBase64Png(Bitmap bmp)
        {
            using (var ms = new MemoryStream())
            {
                bmp.Save(ms, ImageFormat.Png);
                return Convert.ToBase64String(ms.ToArray());
            }
        }

        /// <summary>截图结果契约：{png_base64, pngBase64, width, height, offset_x, offset_y}</summary>
        public static Dictionary<string, object> CaptureRegion(int left, int top, int width, int height, bool includeCursor)
        {
            using (var bmp = Grab(left, top, width, height))
            {
                if (includeCursor) DrawCursor(bmp, left, top);
                string b64 = ToBase64Png(bmp);
                var d = new Dictionary<string, object>();
                d["png_base64"] = b64;
                d["pngBase64"] = b64;
                d["width"] = bmp.Width;
                d["height"] = bmp.Height;
                d["offset_x"] = left;
                d["offset_y"] = top;
                return d;
            }
        }

        public static Dictionary<string, object> CaptureScreen(int monitorHandle, bool includeCursor)
        {
            var monitors = Native.Monitors();
            int left, top, w, h;
            if (monitorHandle <= 0 || monitorHandle > monitors.Count)
            {
                var v = Native.VirtualScreen();
                left = v.Left; top = v.Top; w = v.Right - v.Left; h = v.Bottom - v.Top;
            }
            else
            {
                var m = monitors[monitorHandle - 1];
                left = m.Bounds.Left; top = m.Bounds.Top;
                w = m.Bounds.Right - m.Bounds.Left; h = m.Bounds.Bottom - m.Bounds.Top;
            }
            return CaptureRegion(left, top, w, h, includeCursor);
        }

        /// <summary>截取前台窗口（DWM 扩展边框更准，与 Python 版一致）。</summary>
        public static Dictionary<string, object> CaptureActiveWindow(bool includeCursor)
        {
            IntPtr hwnd = Native.GetForegroundWindow();
            if (hwnd == IntPtr.Zero) return CaptureScreen(0, includeCursor);
            var r = new Native.RECT();
            if (!GetWindowRect(hwnd, out r)) return CaptureScreen(0, includeCursor);
            try
            {
                var b = new Native.RECT();
                int hr = DwmGetWindowAttribute(hwnd, 9, out b, Marshal.SizeOf(typeof(Native.RECT)));
                if (hr == 0 && b.Right > b.Left && b.Bottom > b.Top) r = b;
            }
            catch { }
            return CaptureRegion(r.Left, r.Top, r.Right - r.Left, r.Bottom - r.Top, includeCursor);
        }

        [DllImport("user32.dll")]
        private static extern bool GetWindowRect(IntPtr hWnd, out Native.RECT rect);

        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out Native.RECT value, int size);
    }
}
