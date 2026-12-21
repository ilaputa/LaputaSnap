using System;
using System.Collections.Generic;
using System.Globalization;
using System.Windows.Forms;

namespace LaputaSnap
{
    /// <summary>
    /// 全局快捷键（对应 input_sys.HotkeyManager）。用隐藏消息窗口接收 WM_HOTKEY，
    /// 返回结构 {action, combo, ok, message} 与 Python 版一致。
    /// </summary>
    public sealed class HotkeyManager : NativeWindow, IDisposable
    {
        private const int WM_HOTKEY = 0x0312;
        private readonly Action<string> _onAction;
        private readonly Dictionary<int, string> _idToAction = new Dictionary<int, string>();
        private readonly List<int> _ids = new List<int>();
        private readonly KeyboardHook _hook;
        private readonly System.Threading.SynchronizationContext _sync;
        private int _nextId = 1;
        private bool _disposed;

        public HotkeyManager(Action<string> onAction)
        {
            _onAction = onAction;
            var cp = new CreateParams();
            cp.Caption = "LaputaSnapHotkeySink";
            CreateHandle(cp);

            // 低级键盘钩子优先：浏览器会自己吃 F1，只有钩子能抢过来
            _sync = System.Threading.SynchronizationContext.Current;
            try
            {
                _hook = new KeyboardHook(delegate(string action)
                {
                    Action<string> act = _onAction;
                    if (act == null) return;
                    // 钩子回调在自己的线程上下文里，必须回到 UI 线程再动窗口
                    if (_sync != null) _sync.Post(delegate(object s) { try { act(action); } catch { } }, null);
                    else { try { act(action); } catch { } }
                });
            }
            catch (Exception e) { Log.Write("键盘钩子创建失败: " + e.Message); }
            if (_hook != null && _hook.Installed) Log.Write("键盘钩子已安装（F1 等快捷键将被本程序独占）");
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == WM_HOTKEY)
            {
                int id = m.WParam.ToInt32();
                string action;
                if (_idToAction.TryGetValue(id, out action))
                {
                    try { _onAction(action); }
                    catch (Exception e) { Log.Write("热键动作失败: " + e.Message); }
                }
                return;
            }
            base.WndProc(ref m);
        }

        public List<Dictionary<string, object>> RegisterAll(Dictionary<string, object> map)
        {
            _map = map;
            _attempts = 0;
            var results = RegisterCore(map, true);
            ScheduleRetry(results);
            return results;
        }

        // ---------- 失败自动重试 ----------
        // 场景：上一次实例（或别的程序临时占用）导致 RegisterHotKey 返回 1409，
        // 用户就会觉得「按 F1 没反应」。这里每 2.5 秒重试一次，最多 20 次，占用一放开就自动生效。

        private Dictionary<string, object> _map;
        private Timer _retry;
        private int _attempts;

        private static bool HasFailure(List<Dictionary<string, object>> list)
        {
            foreach (var d in list) if (!Convert.ToBoolean(d["ok"])) return true;
            return false;
        }

        private void ScheduleRetry(List<Dictionary<string, object>> results)
        {
            if (!HasFailure(results)) { if (_retry != null) _retry.Stop(); return; }
            if (_attempts >= 20)
            {
                Log.Write("快捷键重试已达上限，放弃自动重试");
                return;
            }
            if (_retry == null)
            {
                _retry = new Timer();
                _retry.Interval = 2500;
                _retry.Tick += delegate
                {
                    _retry.Stop();
                    _attempts++;
                    var r = RegisterCore(_map, false);
                    if (!HasFailure(r)) Log.Write("快捷键重试成功（第 " + _attempts + " 次）: " + Describe(r));
                    ScheduleRetry(r);
                };
            }
            _retry.Start();
        }

        private List<Dictionary<string, object>> RegisterCore(Dictionary<string, object> map, bool verbose)
        {
            UnregisterAll();
            if (_hook != null) _hook.Reset();
            var results = new List<Dictionary<string, object>>();
            var seen = new Dictionary<string, string>();
            if (map == null) return results;

            foreach (KeyValuePair<string, object> kv in map)
            {
                string action = kv.Key;
                string combo = Normalize(Convert.ToString(kv.Value));
                if (combo.Length == 0) continue;

                if (action == "cancel")
                {
                    results.Add(Item(action, combo, true, I18n.T("由截图界面自行处理")));
                    continue;
                }
                string exist;
                if (seen.TryGetValue(combo, out exist))
                {
                    results.Add(Item(action, combo, false, I18n.T("与 {combo} 冲突", "combo", exist)));
                    continue;
                }
                uint mods, vk;
                if (!ParseCombo(combo, out mods, out vk))
                {
                    results.Add(Item(action, combo, false, I18n.T("无法识别该按键")));
                    continue;
                }

                // 钩子可用时优先走钩子：它能在前台应用之前拿到按键，
                // 「浏览器按 F1 打开了帮助页」这类问题就是 RegisterHotKey 抢不到导致的。
                if (_hook != null && _hook.Installed)
                {
                    _hook.Add(mods, vk, action);
                    seen[combo] = action;
                    results.Add(Item(action, combo, true, ""));
                    continue;
                }

                int id = _nextId++;
                bool ok = Native.RegisterHotKey(Handle, id, mods | Native.MOD_NOREPEAT, vk);
                if (ok)
                {
                    _ids.Add(id);
                    _idToAction[id] = action;
                    seen[combo] = action;
                    results.Add(Item(action, combo, true, ""));
                }
                else
                {
                    int err = System.Runtime.InteropServices.Marshal.GetLastWin32Error();
                    if (verbose) Log.Write("快捷键注册失败 " + combo + " (err=" + err + ")");
                    results.Add(Item(action, combo, false, I18n.T("快捷键已被系统或其他程序占用")));
                }
            }
            if (verbose) Log.Write("快捷键已注册: " + Describe(results));
            return results;
        }

        private static string Describe(List<Dictionary<string, object>> list)
        {
            var sb = new System.Text.StringBuilder();
            foreach (var d in list)
            {
                if (sb.Length > 0) sb.Append(", ");
                sb.Append(Convert.ToString(d["action"])).Append("=").Append(Convert.ToString(d["combo"]));
                if (!Convert.ToBoolean(d["ok"])) sb.Append("(失败)");
            }
            return sb.ToString();
        }

        private static Dictionary<string, object> Item(string action, string combo, bool ok, string message)
        {
            var d = new Dictionary<string, object>();
            d["action"] = action;
            d["combo"] = combo;
            d["ok"] = ok;
            d["message"] = message;
            return d;
        }

        public void UnregisterAll()
        {
            foreach (int id in _ids)
            {
                try { Native.UnregisterHotKey(Handle, id); } catch { }
            }
            _ids.Clear();
            _idToAction.Clear();
        }

        /// <summary>把 "ctrl+shift+f" 规范成 "Ctrl+Shift+F"。</summary>
        public static string Normalize(string combo)
        {
            if (string.IsNullOrEmpty(combo)) return "";
            string[] parts = combo.Replace(" ", "").Split('+');
            var outParts = new List<string>();
            foreach (string raw in parts)
            {
                if (raw.Length == 0) continue;
                string p = raw;
                string low = p.ToLowerInvariant();
                if (low == "ctrl" || low == "control") outParts.Add("Ctrl");
                else if (low == "shift") outParts.Add("Shift");
                else if (low == "alt") outParts.Add("Alt");
                else if (low == "win" || low == "super" || low == "meta") outParts.Add("Win");
                else if (p.Length == 1) outParts.Add(p.ToUpperInvariant());
                else outParts.Add(char.ToUpperInvariant(p[0]) + p.Substring(1).ToLowerInvariant());
            }
            return string.Join("+", outParts.ToArray());
        }

        public static bool ParseCombo(string combo, out uint mods, out uint vk)
        {
            mods = 0;
            vk = 0;
            if (string.IsNullOrEmpty(combo)) return false;
            string[] parts = combo.Split('+');
            string keyName = null;
            foreach (string p in parts)
            {
                if (p.Length == 0) continue;
                switch (p.ToLowerInvariant())
                {
                    case "ctrl": mods |= Native.MOD_CONTROL; break;
                    case "shift": mods |= Native.MOD_SHIFT; break;
                    case "alt": mods |= Native.MOD_ALT; break;
                    case "win": mods |= Native.MOD_WIN; break;
                    default: keyName = p; break;
                }
            }
            if (keyName == null) return false;
            return TryKeyToVk(keyName, out vk);
        }

        private static bool TryKeyToVk(string name, out uint vk)
        {
            vk = 0;
            string n = name.ToUpperInvariant();
            if (n.Length == 1)
            {
                char c = n[0];
                if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9')) { vk = (uint)c; return true; }
            }
            if (n.StartsWith("F") && n.Length <= 3)
            {
                int num;
                if (int.TryParse(n.Substring(1), out num) && num >= 1 && num <= 24)
                {
                    vk = (uint)(0x70 + num - 1);
                    return true;
                }
            }
            var alias = new Dictionary<string, uint>
            {
                { "ESC", 0x1B }, { "ESCAPE", 0x1B }, { "TAB", 0x09 }, { "SPACE", 0x20 },
                { "ENTER", 0x0D }, { "RETURN", 0x0D }, { "BACKSPACE", 0x08 }, { "BACK", 0x08 },
                { "DELETE", 0x2E }, { "DEL", 0x2E }, { "INSERT", 0x2D }, { "INS", 0x2D },
                { "HOME", 0x24 }, { "END", 0x23 }, { "PAGEUP", 0x21 }, { "PAGEDOWN", 0x22 },
                { "PAGE UP", 0x21 }, { "PAGE DOWN", 0x22 },
                { "UP", 0x26 }, { "DOWN", 0x28 }, { "LEFT", 0x25 }, { "RIGHT", 0x27 },
                { "PRINTSCREEN", 0x2C }, { "PRTSC", 0x2C }, { "PAUSE", 0x13 },
                { "CAPSLOCK", 0x14 }, { "NUMLOCK", 0x90 }, { "SCROLLLOCK", 0x91 },
                { "`", 0xC0 }, { "-", 0xBD }, { "=", 0xBB }, { "[", 0xDB }, { "]", 0xDD },
                { "\\", 0xDC }, { ";", 0xBA }, { "'", 0xDE }, { ",", 0xBC }, { ".", 0xBE }, { "/", 0xBF }
            };
            uint hit;
            if (alias.TryGetValue(n, out hit)) { vk = hit; return true; }
            try
            {
                Keys k = (Keys)Enum.Parse(typeof(Keys), name, true);
                vk = (uint)k;
                return vk != 0;
            }
            catch { return false; }
        }

        public void Dispose()
        {
            if (_disposed) return;
            _disposed = true;
            try { if (_retry != null) { _retry.Stop(); _retry.Dispose(); } } catch { }
            try { if (_hook != null) _hook.Dispose(); } catch { }
            try { UnregisterAll(); } catch { }
            try { DestroyHandle(); } catch { }
        }
    }
}
