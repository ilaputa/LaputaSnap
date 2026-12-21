using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;

namespace LaputaSnap
{
    /// <summary>
    /// 离线 OCR（对应 ocr.py）：调用 Windows 10/11 内置 Windows.Media.Ocr，
    /// 通过 PowerShell 脚本执行，不打包任何模型，零体积成本。
    /// </summary>
    public static class OcrService
    {
        private static readonly object Lock = new object();
        private static bool _probed;
        private static bool _available;
        private static List<string> _languages = new List<string>();
        private static string _message = "";

        // ---------- 脚本 ----------

        private static string ScriptPath()
        {
            string dir = AppPaths.OcrDir;
            try { Directory.CreateDirectory(dir); }
            catch { dir = Path.Combine(Path.GetTempPath(), "LaputaSnap_ocr"); Directory.CreateDirectory(dir); }
            string p = Path.Combine(dir, "win_ocr.ps1");
            // 源脚本随程序走，长度不一致就覆盖，避免旧版本脚本残留在 data\ocr 里
            string[] candidates = new string[]
            {
                Path.Combine(AppPaths.ExeDir, "res", "win_ocr.ps1"),
                Path.Combine(AppPaths.ExeDir, "win_ocr.ps1")
            };
            foreach (string c in candidates)
            {
                if (!File.Exists(c)) continue;
                try
                {
                    long srcLen = new FileInfo(c).Length;
                    long dstLen = File.Exists(p) ? new FileInfo(p).Length : -1;
                    if (dstLen != srcLen) File.Copy(c, p, true);
                }
                catch { }
                break;
            }
            return p;
        }

        private static string PowerShellExe()
        {
            string root = Environment.GetEnvironmentVariable("SystemRoot");
            if (string.IsNullOrEmpty(root)) root = @"C:\Windows";
            string p = Path.Combine(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe");
            return File.Exists(p) ? p : "powershell";
        }

        private static Dictionary<string, object> RunPs(string mode, string imagePath, string outPath,
                                                          string lang, int timeoutSec)
        {
            string ps = PowerShellExe();
            string script = ScriptPath();
            var psi = new ProcessStartInfo(ps);
            psi.Arguments = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"" + script + "\"" +
                            " -Mode " + mode +
                            " -ImagePath \"" + (imagePath ?? "") + "\"" +
                            " -OutPath \"" + outPath + "\"" +
                            " -Lang \"" + (lang ?? "") + "\"";
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.WindowStyle = ProcessWindowStyle.Hidden;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.RedirectStandardInput = true;

            try
            {
                using (var proc = Process.Start(psi))
                {
                    proc.StandardInput.Close();
                    if (!proc.WaitForExit(timeoutSec * 1000))
                    {
                        try { proc.Kill(); } catch { }
                        return Fail("timeout");
                    }
                }
            }
            catch (Exception e) { return Fail(e.Message); }

            try
            {
                if (!File.Exists(outPath)) return Fail("bad_result");
                string text = File.ReadAllText(outPath, Encoding.UTF8);
                var data = Json.ParseObject(text);
                if (data.Count == 0) return Fail("bad_result");
                return data;
            }
            catch (Exception e) { return Fail("bad_json: " + e.Message); }
        }

        private static Dictionary<string, object> Fail(string err)
        {
            var d = new Dictionary<string, object>();
            d["ok"] = false;
            d["error"] = err;
            return d;
        }

        private static string TempFile(string suffix)
        {
            return Path.Combine(AppPaths.OcrDir, "job_" + Guid.NewGuid().ToString("N").Substring(0, 10) + suffix);
        }

        // ---------- 探测 ----------

        public static Dictionary<string, object> Status()
        {
            lock (Lock)
            {
                if (!_probed)
                {
                    bool ok = false;
                    _languages = new List<string>();
                    string outPath = TempFile(".json");
                    try
                    {
                        var data = RunPs("probe", "", outPath, "", 25);
                        if (Json.GetBool(data, "ok", false))
                        {
                            ok = true;
                            var lv = Json.AsList(Json.GetPath(data, "languages"));
                            foreach (object o in lv)
                            {
                                string s = Convert.ToString(o);
                                if (!string.IsNullOrEmpty(s)) _languages.Add(s);
                            }
                            _message = _languages.Count > 0
                                ? "Windows 内置 OCR 可用（" + string.Join(", ", _languages.ToArray()) + "）"
                                : "Windows 内置 OCR 可用";
                        }
                        else
                        {
                            _message = "未检测到可用的 Windows OCR 语言包，请在 系统设置 → 时间和语言 → 语言 中安装中文/英文语言包";
                        }
                    }
                    finally
                    {
                        try { if (File.Exists(outPath)) File.Delete(outPath); } catch { }
                    }
                    _available = ok;
                    _probed = true;
                    Log.Write("OCR 探测: available=" + ok + " langs=" + string.Join(",", _languages.ToArray()));
                }
            }
            var result = new Dictionary<string, object>();
            result["available"] = _available;
            result["message"] = LocalizedMessage();
            result["languages"] = ToObjList(_languages);
            result["engine"] = "Windows.Media.Ocr";
            return result;
        }

        private static List<object> ToObjList(List<string> src)
        {
            var list = new List<object>();
            foreach (string s in src) list.Add(s);
            return list;
        }

        private static string LocalizedMessage()
        {
            if (_message == "Windows 内置 OCR 可用") return I18n.T("Windows 内置 OCR 可用");
            if (_message.StartsWith("Windows 内置 OCR 可用") && _languages.Count > 0)
                return I18n.T("Windows 内置 OCR 可用（{langs}）", "langs", string.Join(", ", _languages.ToArray()));
            return string.IsNullOrEmpty(_message) ? "" : I18n.T(_message);
        }

        // ---------- 识别 ----------

        /// <summary>识别 PNG 的 base64 文本。放后台线程执行，避免 PowerShell 启动卡住界面。</summary>
        public static object Recognize(string base64Png, string language)
        {
            return Task.Factory.StartNew<object>(delegate { return RecognizeCore(base64Png, language); });
        }

        private static object RecognizeCore(string base64Png, string language)
        {
            var info = Status();
            if (!Json.GetBool(info, "available", false))
                throw new Exception(LocalizedMessage() == "" ? I18n.T("OCR 引擎不可用") : LocalizedMessage());
            if (string.IsNullOrEmpty(base64Png)) throw new Exception(I18n.T("没有可识别的图片"));

            string b64 = base64Png;
            if (b64.StartsWith("data:")) b64 = b64.Substring(b64.IndexOf(',') + 1);
            byte[] raw = Convert.FromBase64String(b64);
            byte[] prepared = PrepareImage(raw);

            string imgPath = TempFile(".png");
            string outPath = TempFile(".json");
            try
            {
                File.WriteAllBytes(imgPath, prepared);
                string langTag = MapLanguage(language, _languages);
                var data = RunPs("recognize", imgPath, outPath, langTag, 40);
                if (!Json.GetBool(data, "ok", false))
                {
                    string err = Json.GetString(data, "error", "识别失败");
                    if (err == "no_engine") throw new Exception(I18n.T("未检测到可用的 Windows OCR 语言包"));
                    if (err == "timeout") throw new Exception(I18n.T("OCR 识别超时"));
                    throw new Exception(I18n.T("OCR 识别失败: {err}", "err", err));
                }
                string text = TidyText(Json.GetString(data, "text", ""));
                var items = new List<object>();
                foreach (object o in Json.AsList(Json.GetPath(data, "lines")))
                {
                    var d = o as Dictionary<string, object>;
                    if (d == null) continue;
                    string lineText = TidyText(Json.GetString(d, "text", ""));
                    var words = new List<object>();
                    foreach (object wo in Json.AsList(Json.GetPath(d, "words")))
                    {
                        var wd = wo as Dictionary<string, object>;
                        if (wd == null) continue;
                        string wt = Json.GetString(wd, "text", "");
                        if (wt.Length == 0) continue;
                        var witem = new Dictionary<string, object>();
                        witem["text"] = wt;
                        witem["nx"] = wd.ContainsKey("nx") ? wd["nx"] : (object)0;
                        witem["ny"] = wd.ContainsKey("ny") ? wd["ny"] : (object)0;
                        witem["nw"] = wd.ContainsKey("nw") ? wd["nw"] : (object)0;
                        witem["nh"] = wd.ContainsKey("nh") ? wd["nh"] : (object)0;
                        words.Add(witem);
                    }
                    if (lineText.Length == 0 && words.Count == 0) continue;
                    var item = new Dictionary<string, object>();
                    item["text"] = lineText;
                    item["nx"] = d.ContainsKey("nx") ? d["nx"] : (object)0;
                    item["ny"] = d.ContainsKey("ny") ? d["ny"] : (object)0;
                    item["nw"] = d.ContainsKey("nw") ? d["nw"] : (object)0;
                    item["nh"] = d.ContainsKey("nh") ? d["nh"] : (object)0;
                    item["words"] = words;
                    items.Add(item);
                }
                Log.Write("OCR 完成: lang=" + Json.GetString(data, "lang", "") + " chars=" + text.Length + " lines=" + items.Count);
                var result = new Dictionary<string, object>();
                result["text"] = text;
                result["lines"] = items;
                return result;
            }
            finally
            {
                try { if (File.Exists(imgPath)) File.Delete(imgPath); } catch { }
                try { if (File.Exists(outPath)) File.Delete(outPath); } catch { }
            }
        }

        private static string MapLanguage(string language, List<string> available)
        {
            string lang = (language ?? "mixed").ToLowerInvariant();
            if (lang == "en" || lang == "en-us" || lang == "english") return Pick(available, new string[] { "en-US", "en-GB", "en" });
            if (lang == "zh" || lang == "zh-cn" || lang == "zh-hans" || lang == "chinese")
                return Pick(available, new string[] { "zh-Hans-CN", "zh-Hans", "zh-CN" });
            if (lang == "zh-hant" || lang == "zh-tw") return Pick(available, new string[] { "zh-Hant-TW", "zh-Hant" });
            return "";
        }

        private static string Pick(List<string> available, string[] preferred)
        {
            foreach (string p in preferred)
                foreach (string a in available)
                    if (string.Equals(a, p, StringComparison.OrdinalIgnoreCase)) return a;
            foreach (string p in preferred)
                foreach (string a in available)
                    if (a.ToLowerInvariant().StartsWith(p.ToLowerInvariant())) return a;
            return "";
        }

        /// <summary>按 OCR 引擎友好尺寸预处理：过大缩到 2000px 内，过小放大。</summary>
        private static byte[] PrepareImage(byte[] png)
        {
            using (var ms = new MemoryStream(png))
            using (var src = Image.FromStream(ms))
            {
                int w = src.Width, h = src.Height;
                int maxSide = 2000, minSide = 320;
                double scale = 1.0;
                int longest = Math.Max(w, h);
                if (longest > maxSide) scale = maxSide / (double)longest;
                else if (longest < minSide) scale = Math.Min(2.5, minSide / (double)longest);

                if (Math.Abs(scale - 1.0) > 0.01)
                {
                    int nw = Math.Max(1, (int)Math.Round(w * scale));
                    int nh = Math.Max(1, (int)Math.Round(h * scale));
                    using (var bmp = new Bitmap(nw, nh))
                    {
                        using (var g = Graphics.FromImage(bmp))
                        {
                            g.InterpolationMode = scale > 1 ? InterpolationMode.HighQualityBicubic
                                                            : InterpolationMode.HighQualityBicubic;
                            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                            g.DrawImage(src, 0, 0, nw, nh);
                        }
                        using (var outMs = new MemoryStream())
                        {
                            bmp.Save(outMs, ImageFormat.Png);
                            return outMs.ToArray();
                        }
                    }
                }
                return png;
            }
        }

        // Windows OCR 会在汉字之间插空格，这里合并回正常中文排版（与 Python 版同规则）
        private const string Cjk = @"\u3400-\u4dbf\u4e00-\u9fff\u3000-\u303f\uff01-\uff60";
        private static readonly Regex CjkGap = new Regex("(?<=[" + Cjk + @"])\s+(?=[" + Cjk + "])");
        private static readonly Regex CjkAsciiGap = new Regex("(?<=[" + Cjk + @"])\s+(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])\s+(?=[" + Cjk + "])");

        public static string TidyText(string text)
        {
            if (string.IsNullOrEmpty(text)) return "";
            var lines = new List<string>();
            foreach (string raw in text.Replace("\r\n", "\n").Split('\n'))
            {
                string line = Regex.Replace(raw, "[ \t]+", " ").Trim();
                if (line.Length == 0) continue;
                string prev = null;
                while (prev != line)
                {
                    prev = line;
                    line = CjkGap.Replace(line, "");
                }
                line = CjkAsciiGap.Replace(line, " ");
                lines.Add(line);
            }
            return string.Join("\n", lines.ToArray()).Trim();
        }
    }
}
