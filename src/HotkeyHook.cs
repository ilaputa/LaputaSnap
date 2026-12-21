using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace LaputaSnap
{
    /// <summary>
    /// 低级键盘钩子（WH_KEYBOARD_LL）。
    /// 为什么需要它：浏览器（Edge / Chrome）自己会处理 F1（打开帮助页），
    /// 单靠 RegisterHotKey 在某些场景下抢不到（被前台应用先吃掉、注册返回 1409 等），
    /// 表现就是「按 F1 浏览器开了个新标签，截图没反应」。
    /// 低级钩子在输入进入系统事件队列之前就能拿到按键，匹配到自己的快捷键时直接吞掉，
    /// 前台程序（浏览器）就再也收不到了。
    /// </summary>
    public sealed class KeyboardHook : IDisposable
    {
        private const int WH_KEYBOARD_LL = 13;
        private const int WM_KEYDOWN = 0x0100;
        private const int WM_SYSKEYDOWN = 0x0104;
        private const uint LLKHF_INJECTED = 0x00000010;

        [StructLayout(LayoutKind.Sequential)]
        private struct KBDLLHOOKSTRUCT
        {
            public uint vkCode;
            public uint scanCode;
            public uint flags;
            public uint time;
            public IntPtr dwExtraInfo;
        }

        private delegate IntPtr LowLevelProc(int nCode, IntPtr wParam, IntPtr lParam);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern IntPtr SetWindowsHookEx(int idHook, LowLevelProc lpfn, IntPtr hMod, uint dwThreadId);
        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool UnhookWindowsHookEx(IntPtr hhk);
        [DllImport("user32.dll")]
        private static extern IntPtr CallNextHookEx(IntPtr hhk, int nCode, IntPtr wParam, IntPtr lParam);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr GetModuleHandle(string lpModuleName);
        [DllImport("user32.dll")]
        private static extern short GetAsyncKeyState(int vk);

        private readonly Dictionary<long, string> _byKey = new Dictionary<long, string>();
        private readonly LowLevelProc _proc;          // 必须长期持有，否则被 GC 回收后钩子直接失效
        private readonly Action<string> _dispatch;
        private IntPtr _hook = IntPtr.Zero;
        // 仅测试用：设置 LAPUTASNAP_HOOK_ALLOW_INJECTED=1 后允许注入按键触发（默认忽略注入按键）
        private static readonly bool _allowInjected = (Environment.GetEnvironmentVariable("LAPUTASNAP_HOOK_ALLOW_INJECTED") == "1");
        private bool _disposed;

        public bool Installed { get { return _hook != IntPtr.Zero; } }

        public KeyboardHook(Action<string> dispatch)
        {
            _dispatch = dispatch;
            _proc = HookProc;
            try
            {
                _hook = SetWindowsHookEx(WH_KEYBOARD_LL, _proc, GetModuleHandle(null), 0);
            }
            catch (Exception e) { Log.Write("键盘钩子安装失败: " + e.Message); }
            if (_hook == IntPtr.Zero)
            {
                int err = Marshal.GetLastWin32Error();
                Log.Write("键盘钩子安装失败 (err=" + err + ")，回退到 RegisterHotKey");
            }
        }

        /// <summary>重建映射表（mods &lt;&lt; 16 | vk → action）。</summary>
        public void Reset()
        {
            _byKey.Clear();
        }

        public void Add(uint mods, uint vk, string action)
        {
            _byKey[Pack(mods, vk)] = action;
        }

        private static long Pack(uint mods, uint vk)
        {
            return ((long)(mods & 0x000F) << 16) | (long)(vk & 0xFFFF);
        }

        private static uint CurrentMods()
        {
            uint m = 0;
            if ((GetAsyncKeyState(0x11) & 0x8000) != 0) m |= Native.MOD_CONTROL;
            if ((GetAsyncKeyState(0x10) & 0x8000) != 0) m |= Native.MOD_SHIFT;
            if ((GetAsyncKeyState(0x12) & 0x8000) != 0) m |= Native.MOD_ALT;
            if (((GetAsyncKeyState(0x5B) | GetAsyncKeyState(0x5C)) & 0x8000) != 0) m |= Native.MOD_WIN;
            return m;
        }

        private IntPtr HookProc(int nCode, IntPtr wParam, IntPtr lParam)
        {
            if (nCode >= 0 && !_disposed)
            {
                int msg = wParam.ToInt32();
                if (msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN)
                {
                    try
                    {
                        KBDLLHOOKSTRUCT kb = (KBDLLHOOKSTRUCT)Marshal.PtrToStructure(lParam, typeof(KBDLLHOOKSTRUCT));
                        // 跳过程序自己注入的按键，避免自触发与死循环
                        if ((kb.flags & LLKHF_INJECTED) == 0 || _allowInjected)
                        {
                            string action;
                            if (_byKey.TryGetValue(Pack(CurrentMods(), kb.vkCode), out action))
                            {
                                Action<string> d = _dispatch;
                                if (d != null)
                                {
                                    try { d(action); } catch { }
                                }
                                return (IntPtr)1;   // 吞掉：前台程序（浏览器）收不到 F1 了
                            }
                        }
                    }
                    catch { }
                }
            }
            return CallNextHookEx(_hook, nCode, wParam, lParam);
        }

        public void Dispose()
        {
            if (_disposed) return;
            _disposed = true;
            if (_hook != IntPtr.Zero)
            {
                try { UnhookWindowsHookEx(_hook); } catch { }
                _hook = IntPtr.Zero;
            }
        }
    }
}
