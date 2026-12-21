using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;

namespace LaputaSnap
{
    /// <summary>
    /// 原生层多语言（托盘菜单、选区提示、系统对话框），与 Python 版同源：
    /// 文案键为中文原文，译文放在 i18n_native.json（{语言: {中文: 译文}}）。
    /// </summary>
    public static class I18n
    {
        public const string Source = "zh-CN";
        public static readonly string[] Supported = new string[]
        {
            "zh-CN", "en-US", "ja-JP", "ko-KR", "de-DE", "fr-FR", "es-ES", "it-IT",
            "pt-PT", "nl-NL", "pl-PL", "ru-RU", "tr-TR", "vi-VN", "id-ID", "zh-TW"
        };

        private static Dictionary<string, object> _strings;
        private static string _runtime;

        private static readonly Dictionary<int, string> LangIdMap = new Dictionary<int, string>
        {
            { 0x09, "en-US" }, { 0x07, "de-DE" }, { 0x0C, "fr-FR" }, { 0x0A, "es-ES" },
            { 0x10, "it-IT" }, { 0x16, "pt-PT" }, { 0x13, "nl-NL" }, { 0x15, "pl-PL" },
            { 0x19, "ru-RU" }, { 0x1F, "tr-TR" }, { 0x2A, "vi-VN" }, { 0x21, "id-ID" },
            { 0x11, "ja-JP" }, { 0x12, "ko-KR" }
        };

        [DllImport("kernel32.dll")]
        private static extern int GetUserDefaultUILanguage();

        private static Dictionary<string, object> Strings()
        {
            if (_strings != null) return _strings;
            string[] candidates = new string[]
            {
                Path.Combine(AppPaths.ExeDir, "i18n_native.json"),
                Path.Combine(AppPaths.ExeDir, "res", "i18n_native.json")
            };
            foreach (string p in candidates)
            {
                try
                {
                    if (File.Exists(p))
                    {
                        _strings = Json.ParseObject(File.ReadAllText(p));
                        if (_strings.Count > 0) return _strings;
                    }
                }
                catch (Exception e) { Log.Write("加载原生语言包失败: " + e.Message); }
            }
            _strings = new Dictionary<string, object>();
            return _strings;
        }

        public static string SystemLang()
        {
            try
            {
                int langid = GetUserDefaultUILanguage();
                int primary = langid & 0x3FF;
                if (primary == 0x04)
                {
                    int sublang = (langid >> 10) & 0x3F;
                    return (sublang == 0x03 || sublang == 0x04) ? "zh-TW" : "zh-CN";
                }
                string hit;
                if (LangIdMap.TryGetValue(primary, out hit)) return hit;
            }
            catch { }
            return "en-US";
        }

        public static string Resolve(string pref)
        {
            if (!string.IsNullOrEmpty(pref))
            {
                foreach (string code in Supported)
                    if (string.Equals(code, pref, StringComparison.OrdinalIgnoreCase)) return code;
                if (pref != "auto" && pref != "system")
                {
                    string tag = pref.Replace("_", "-").ToLowerInvariant();
                    string[] parts = tag.Split('-');
                    string primary = parts[0];
                    if (primary == "zh")
                    {
                        bool hant = false;
                        foreach (string p in parts)
                            if (p == "hant" || p == "tw" || p == "hk" || p == "mo") hant = true;
                        return hant ? "zh-TW" : "zh-CN";
                    }
                    if (primary == "pt") return "pt-PT";
                    foreach (string code in Supported)
                        if (code.ToLowerInvariant() == tag) return code;
                    foreach (string code in Supported)
                        if (code.Split('-')[0].ToLowerInvariant() == primary) return code;
                }
            }
            return SystemLang();
        }

        public static string Current
        {
            get
            {
                if (!string.IsNullOrEmpty(_runtime)) return _runtime;
                return Resolve(Config.GetString("interface.language", "en-US"));
            }
        }

        public static string SetLanguage(string lang)
        {
            _runtime = (string.IsNullOrEmpty(lang) || lang == "auto" || lang == "system")
                ? null : Resolve(lang);
            return Current;
        }

        public static string T(string text)
        {
            string lang = Current;
            if (lang == Source) return text;
            var table = Json.GetPath(Strings(), lang) as Dictionary<string, object>;
            if (table != null)
            {
                object v;
                if (table.TryGetValue(text, out v) && v != null) return Convert.ToString(v);
            }
            var en = Json.GetPath(Strings(), "en-US") as Dictionary<string, object>;
            if (en != null)
            {
                object v2;
                if (en.TryGetValue(text, out v2) && v2 != null) return Convert.ToString(v2);
            }
            return text;
        }

        public static string T(string text, string k1, object v1)
        {
            return Fill(T(text), k1, v1);
        }

        public static string T(string text, string k1, object v1, string k2, object v2)
        {
            return Fill(Fill(T(text), k1, v1), k2, v2);
        }

        private static string Fill(string s, string key, object value)
        {
            if (string.IsNullOrEmpty(s) || string.IsNullOrEmpty(key)) return s;
            return s.Replace("{" + key + "}", Convert.ToString(value, CultureInfo.InvariantCulture));
        }
    }
}
