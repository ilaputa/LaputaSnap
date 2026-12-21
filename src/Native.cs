using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

namespace LaputaSnap
{
    /// <summary>Win32 P/Invoke 集中层（对应 Python 版各处 ctypes 调用）。</summary>
    public static class Native
    {
        // ---------- 窗口消息 ----------
        public const int WM_HOTKEY = 0x0312;
        public const int WM_APP = 0x8000;

        // ---------- 热键修饰符 ----------
        public const uint MOD_ALT = 0x0001;
        public const uint MOD_CONTROL = 0x0002;
        public const uint MOD_SHIFT = 0x0004;
        public const uint MOD_WIN = 0x0008;
        public const uint MOD_NOREPEAT = 0x4000;

        // ---------- 窗口样式 ----------
        public const int GWL_EXSTYLE = -20;
        public const int WS_EX_TOOLWINDOW = 0x00000080;
        public const int WS_EX_NOACTIVATE = 0x08000000;
        public const int WS_EX_LAYERED = 0x00080000;
        public const int WS_EX_TRANSPARENT = 0x00000020;
        public const int WS_EX_APPWINDOW = 0x00040000;

        public const int SW_HIDE = 0;
        public const int SW_SHOWNA = 8;
        public const int SW_SHOW = 5;
        public const int SW_RESTORE = 9;

        public const uint SWP_NOSIZE = 0x0001;
        public const uint SWP_NOMOVE = 0x0002;
        public const uint SWP_NOZORDER = 0x0004;
        public const uint SWP_NOACTIVATE = 0x0010;
        public const uint SWP_SHOWWINDOW = 0x0040;

        [StructLayout(LayoutKind.Sequential)]
        public struct POINT { public int X; public int Y; }

        [StructLayout(LayoutKind.Sequential)]
        public struct RECT { public int Left, Top, Right, Bottom; }

        [StructLayout(LayoutKind.Sequential)]
        public struct MONITORINFO
        {
            public int cbSize;
            public RECT rcMonitor;
            public RECT rcWork;
            public uint dwFlags;
        }

        [StructLayout(LayoutKind.Sequential)]
        public struct CURSORINFO
        {
            public int cbSize;
            public int flags;
            public IntPtr hCursor;
            public POINT ptScreenPos;
        }

        public delegate bool MonitorEnumProc(IntPtr hMonitor, IntPtr hdc, ref RECT rect, IntPtr data);

        [DllImport("user32.dll")] public static extern bool EnumDisplayMonitors(IntPtr hdc, IntPtr clip, MonitorEnumProc proc, IntPtr data);
        [DllImport("user32.dll")] public static extern bool GetMonitorInfo(IntPtr hMonitor, ref MONITORINFO info);
        [DllImport("user32.dll")] public static extern IntPtr MonitorFromPoint(POINT pt, uint flags);
        [DllImport("user32.dll")] public static extern IntPtr MonitorFromWindow(IntPtr hwnd, uint flags);

        [DllImport("user32.dll", SetLastError = true)]
        public static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);
        [DllImport("user32.dll", SetLastError = true)]
        public static extern bool UnregisterHotKey(IntPtr hWnd, int id);

        [DllImport("user32.dll")] public static extern bool GetCursorPos(out POINT pt);
        [DllImport("user32.dll")] public static extern bool GetCursorInfo(ref CURSORINFO pci);
        [DllImport("user32.dll")] public static extern int GetSystemMetrics(int index);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern int MessageBoxW(IntPtr hWnd, string text, string caption, uint type);

        [DllImport("user32.dll", SetLastError = true)]
        public static extern int GetWindowLong(IntPtr hWnd, int index);
        [DllImport("user32.dll", SetLastError = true)]
        public static extern int SetWindowLong(IntPtr hWnd, int index, int value);
        [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int x, int y, int cx, int cy, uint flags);
        [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int cmd);
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] public static extern bool ReleaseCapture();
        [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);
        [DllImport("user32.dll")] public static extern bool DestroyIcon(IntPtr hIcon);
        [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();

        [DllImport("shcore.dll")] public static extern int SetProcessDpiAwareness(int value);

        [DllImport("dwmapi.dll")]
        public static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);

        // ---------- 便捷包装 ----------

        /// <summary>Per-Monitor V2 DPI 感知；失败逐级回退（与 Python 版一致）。</summary>
        public static void EnableDpiAwareness()
        {
            try
            {
                // Windows 10 1703+：PerMonitorV2 = -4
                if (SetProcessDpiAwarenessContext(new IntPtr(-4))) return;
            }
            catch { }
            try
            {
                if (SetProcessDpiAwareness(2) == 0) return; // PROCESS_PER_MONITOR_DPI_AWARE
            }
            catch { }
            try { SetProcessDPIAware(); } catch { }
        }

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        public static void MsgBox(string text, string caption, bool error)
        {
            uint type = error ? 0x00000010u : 0x00000040u; // MB_ICONERROR / MB_ICONINFORMATION
            try { MessageBoxW(IntPtr.Zero, text, caption, type | 0x00040000u); } catch { }
        }

        public static POINT CursorPos()
        {
            POINT p;
            GetCursorPos(out p);
            return p;
        }

        public sealed class MonitorInfo
        {
            public IntPtr Handle;
            public RECT Bounds;
            public RECT Work;
            public bool Primary;
            public int Index;
        }

        public static List<MonitorInfo> Monitors()
        {
            var list = new List<MonitorInfo>();
            try
            {
                MonitorEnumProc proc = delegate(IntPtr hMon, IntPtr hdc, ref RECT r, IntPtr data)
                {
                    var mi = new MONITORINFO();
                    mi.cbSize = Marshal.SizeOf(typeof(MONITORINFO));
                    if (GetMonitorInfo(hMon, ref mi))
                    {
                        var info = new MonitorInfo();
                        info.Handle = hMon;
                        info.Bounds = mi.rcMonitor;
                        info.Work = mi.rcWork;
                        info.Primary = (mi.dwFlags & 1) != 0;
                        info.Index = list.Count;
                        list.Add(info);
                    }
                    return true;
                };
                EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, proc, IntPtr.Zero);
            }
            catch (Exception e) { Log.Write("枚举显示器失败: " + e.Message); }
            if (list.Count == 0)
            {
                var info = new MonitorInfo();
                info.Bounds = new RECT { Left = 0, Top = 0, Right = GetSystemMetrics(0), Bottom = GetSystemMetrics(1) };
                info.Work = info.Bounds;
                info.Primary = true;
                list.Add(info);
            }
            return list;
        }

        /// <summary>整块虚拟桌面（所有显示器并集），截全屏与遮罩都基于它。</summary>
        public static RECT VirtualScreen()
        {
            int x = GetSystemMetrics(76); // SM_XVIRTUALSCREEN
            int y = GetSystemMetrics(77);
            int w = GetSystemMetrics(78);
            int h = GetSystemMetrics(79);
            if (w <= 0 || h <= 0) { w = GetSystemMetrics(0); h = GetSystemMetrics(1); x = 0; y = 0; }
            return new RECT { Left = x, Top = y, Right = x + w, Bottom = y + h };
        }
    }
}
