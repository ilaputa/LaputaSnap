using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

namespace LaputaSnap
{
    /// <summary>
    /// JS 桥命令分发（对应 api.py 的 Api 类）。命令名与前端 invoke 一一对应。
    /// 返回 object 时同步回包；返回 Task&lt;object&gt; 时由主窗口异步回包（避免卡住 UI 线程）。
    /// </summary>
    public sealed class Api
    {
        private const string UpdateApi = "https://api.github.com/repos/ilaputa/LaputaSnap/releases/latest";
        private const string UpdatePage = "https://github.com/ilaputa/LaputaSnap/releases/latest";

        private readonly MainForm _form;

        public Api(MainForm form) { _form = form; }

        public object Handle(string cmd, Dictionary<string, object> a)
        {
            if (a == null) a = new Dictionary<string, object>();
            switch (cmd)
            {
                // ---------- 设置中心 ----------
                case "get_config": return Config.LoadRaw() ?? "{}";
                case "set_config":
                    {
                        object r = Config.WriteRaw(Json.GetString(a, "raw", ""));
                        // 主题色改了：已经贴在屏幕上的图立刻换线色（粗细不变）
                        try { PinForm.RefreshAllAccents(); } catch { }
                        return r;
                    }
                case "clear_recent": return OutputService.ClearHistory();
                case "open_external": return OpenExternal(Json.GetString(a, "url", ""));
                case "open_path": return OpenPath(Json.GetString(a, "path", ""));
                case "browse_dir": return BrowseDir();
                case "get_paths": return GetPaths();
                case "get_version": return Program.Version;
                case "check_update": return CheckUpdate(Json.GetString(a, "channel", "stable"));
                case "set_startup": return SetStartup(Json.GetBool(a, "enabled", false));
                case "get_startup": return GetStartupState();
                case "set_language": return SetLanguage(Json.GetString(a, "lang", ""));

                // ---------- 截图 ----------
                case "list_monitors": return ScreenCapture.ListMonitors();
                case "begin_capture":
                    return _form.BeginCapture(Json.GetString(a, "mode", "region"));
                case "capture_screen": return CaptureScreen(a);

                // ---------- 输出 ----------
                case "save_image": return OutputService.SaveImage(a);
                case "copy_image": return OutputService.CopyImage(Json.GetString(a, "base64Png", ""));
                case "list_history": return OutputService.ListHistory();
                case "delete_history":
                    OutputService.DeleteHistory(Json.GetString(a, "path", ""),
                                                Json.GetBool(a, "deleteFile", false));
                    return true;

                // ---------- 贴图 ----------
                case "pin_image": return _form.PinImage(a);
                case "close_all_pins": return _form.CloseAllPins();

                // ---------- OCR ----------
                case "ocr_status": return OcrService.Status();
                case "run_ocr": return OcrService.Recognize(Json.GetString(a, "base64Png", ""),
                                                            Json.GetString(a, "language", "mixed"));

                // ---------- 快捷键 / 托盘 ----------
                case "register_hotkeys":
                    {
                        var m = Json.GetPath(a, "map") as Dictionary<string, object>;
                        if (m == null) m = a;
                        return _form.Hotkeys.RegisterAll(m);
                    }
                case "trigger_action": return _form.TriggerAction(Json.GetString(a, "action", ""));
                case "show_main": _form.ShowMain(); return true;
                case "open_settings": _form.ShowMain(); return true;
                case "close_editor": _form.CloseEditor(a); return true;
                case "close_settings": _form.CloseSettingsPanel(); return true;
                case "ui_state": _form.OnUiState(a); return true;
                case "editor_shown": _form.OnEditorShown(); return true;
                case "drag_window": _form.BeginDrag(); return true;
                case "exit_app": _form.ExitApp(); return true;
            }
            Log.Write("未知命令: " + cmd);
            return null;
        }

        // ---------- 具体实现 ----------

        private static Dictionary<string, object> GetPaths()
        {
            var d = new Dictionary<string, object>();
            d["pictures"] = AppPaths.PicturesDir();
            d["data"] = AppPaths.DataRoot;
            d["config"] = AppPaths.ConfigFile;
            d["logs"] = AppPaths.LogFile;
            d["portable"] = AppPaths.IsPortable ? "1" : "0";
            return d;
        }

        private static bool OpenExternal(string url)
        {
            if (string.IsNullOrEmpty(url)) return false;
            try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); return true; }
            catch (Exception e) { Log.Write("打开链接失败: " + e.Message); return false; }
        }

        internal static bool OpenPath(string path)
        {
            try
            {
                string target = path;
                if (string.IsNullOrEmpty(target)) target = AppPaths.PicturesDir();
                if (File.Exists(target)) target = Path.GetDirectoryName(target);
                Directory.CreateDirectory(target);
                Process.Start("explorer.exe", "\"" + target + "\"");
                return true;
            }
            catch (Exception e) { Log.Write("打开目录失败: " + e.Message); return false; }
        }

        private static string BrowseDir()
        {
            using (var dlg = new FolderBrowserDialog())
            {
                dlg.Description = I18n.T("选择保存目录");
                dlg.ShowNewFolderButton = true;
                string cur = AppPaths.PicturesDir();
                if (Directory.Exists(cur)) dlg.SelectedPath = cur;
                return dlg.ShowDialog() == DialogResult.OK ? dlg.SelectedPath : null;
            }
        }

        private string SetLanguage(string lang)
        {
            string applied = I18n.SetLanguage(lang);
            if (!string.IsNullOrEmpty(lang))
            {
                try { Config.SetField("interface.language", lang); } catch { }
            }
            // 原生层（托盘右键菜单）跟着一起切，避免和设置页里的语言不同步
            try { _form.RebuildTray(); } catch { }
            return applied;
        }

        // ---------- 开机自启 ----------

        private const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
        private const string RunName = "LaputaSnap";

        internal static bool SetStartup(bool enabled)
        {
            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RunKey, true))
                {
                    if (k == null) return false;
                    if (enabled)
                        k.SetValue(RunName, "\"" + Application.ExecutablePath + "\" --autostart");
                    else if (k.GetValue(RunName) != null)
                        k.DeleteValue(RunName, false);
                }
                return true;
            }
            catch (Exception e) { Log.Write("设置开机自启失败: " + e.Message); return false; }
        }

        internal static bool StartupEnabled()
        {
            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RunKey, false))
                {
                    return k != null && k.GetValue(RunName) != null;
                }
            }
            catch { return false; }
        }

        private static Dictionary<string, object> GetStartupState()
        {
            bool enabled = false;
            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RunKey, false))
                {
                    if (k != null) enabled = k.GetValue(RunName) != null;
                }
            }
            catch { }
            var d = new Dictionary<string, object>();
            d["enabled"] = enabled;
            d["supported"] = true;
            return d;
        }

        // ---------- 截图 ----------

        private object CaptureScreen(Dictionary<string, object> a)
        {
            int handle = Json.GetInt(a, "monitorHandle", 0);
            bool includeCursor = Json.GetBool(a, "includeCursor", true);
            _form.HideForCapture();
            try
            {
                System.Threading.Thread.Sleep(220);
                return ScreenCapture.CaptureScreen(handle, includeCursor);
            }
            finally
            {
                _form.RestoreAfterCapture();
            }
        }

        // ---------- 更新检查 ----------

        private static object CheckUpdate(string channel)
        {
            return Task.Factory.StartNew<object>(delegate
            {
                string tag = null, name = "", url = UpdatePage, published = "";
                try
                {
                    ServicePointManager.SecurityProtocol =
                        SecurityProtocolType.Tls12 | SecurityProtocolType.Tls11;

                    // 来源 1：GitHub 官方 API（数据最全：tag / 名称 / 发布时间 / 下载地址）
                    try
                    {
                        string json = HttpGet(UpdateApi, "application/vnd.github+json");
                        if (!string.IsNullOrEmpty(json) && json.StartsWith("REDIRECT:") == false)
                        {
                            var data = Json.ParseObject(json);
                            tag = Json.GetString(data, "tag_name", "");
                            name = Json.GetString(data, "name", "");
                            url = Json.GetString(data, "html_url", UpdatePage);
                            published = Json.GetString(data, "published_at", "");
                        }
                    }
                    catch (Exception e1) { Log.Write("GitHub API 检查更新失败: " + e1.Message); }

                    // 来源 2：releases/latest 的 302 跳转里取 tag（API 被限流 / 403 时仍可用）
                    if (string.IsNullOrEmpty(tag))
                    {
                        try
                        {
                            string head = HttpGet(UpdatePage, null);
                            if (!string.IsNullOrEmpty(head) && head.StartsWith("REDIRECT:"))
                            {
                                string loc = head.Substring(9).Trim();
                                int idx = loc.LastIndexOf("/tag/", StringComparison.OrdinalIgnoreCase);
                                if (idx >= 0)
                                {
                                    string t = loc.Substring(idx + 5).Trim('/');
                                    if (t.Length > 0)
                                    {
                                        tag = t;
                                        url = "https://github.com/ilaputa/LaputaSnap/releases/tag/" + t;
                                        Log.Write("检查更新：API 不可用，改用 releases/latest 跳转 → " + t);
                                    }
                                }
                            }
                        }
                        catch (Exception e2) { Log.Write("releases/latest 检查更新失败: " + e2.Message); }
                    }

                    if (string.IsNullOrEmpty(tag)) throw new Exception("empty tag");
                    bool available = CompareVersion(tag, Program.Version) > 0;
                    var d = new Dictionary<string, object>();
                    d["available"] = available;
                    d["configured"] = true;
                    d["current"] = Program.Version;
                    d["latest"] = tag;
                    d["name"] = name;
                    d["url"] = string.IsNullOrEmpty(url) ? UpdatePage : url;
                    d["publishedAt"] = published;
                    d["message"] = available
                        ? I18n.T("发现新版本 {tag}，当前 {ver}。可前往 GitHub 下载更新。", "tag", tag)
                        : I18n.T("已是最新版本 {ver}。", "ver", Program.Version);
                    return d;
                }
                catch (Exception e)
                {
                    Log.Write("检查更新失败: " + e.Message);
                    var d = new Dictionary<string, object>();
                    d["available"] = false;
                    d["configured"] = true;
                    d["error"] = true;
                    d["current"] = Program.Version;
                    d["message"] = I18n.T("检查更新失败：无法连接网络，请检查网络后重试。");
                    return d;
                }
            });
        }

        /// <summary>
        /// 极简 HTTP GET：不跟随跳转，跳转时返回 "REDIRECT:Location"，否则返回正文。
        /// </summary>
        private static string HttpGet(string url, string accept)
        {
            var req = (HttpWebRequest)WebRequest.Create(url);
            req.UserAgent = "LaputaSnap-UpdateChecker";
            req.Timeout = 8000;
            req.ReadWriteTimeout = 8000;
            req.AllowAutoRedirect = false;
            req.Method = "GET";
            if (!string.IsNullOrEmpty(accept)) req.Accept = accept;
            using (var resp = (HttpWebResponse)req.GetResponse())
            {
                int code = (int)resp.StatusCode;
                if (code >= 300 && code < 400)
                {
                    string loc = resp.Headers["Location"];
                    return "REDIRECT:" + (loc == null ? "" : loc);
                }
                using (var sr = new StreamReader(resp.GetResponseStream()))
                    return sr.ReadToEnd();
            }
        }

        private static int CompareVersion(string a, string b)
        {
            int[] va = ParseVer(a), vb = ParseVer(b);
            for (int i = 0; i < 3; i++)
            {
                int x = i < va.Length ? va[i] : 0;
                int y = i < vb.Length ? vb[i] : 0;
                if (x != y) return x > y ? 1 : -1;
            }
            return 0;
        }

        private static int[] ParseVer(string tag)
        {
            var list = new List<int>();
            if (!string.IsNullOrEmpty(tag))
            {
                foreach (Match m in Regex.Matches(tag, "\\d+"))
                {
                    if (list.Count >= 3) break;
                    list.Add(int.Parse(m.Value));
                }
            }
            if (list.Count == 0) list.Add(0);
            return list.ToArray();
        }
    }
}
