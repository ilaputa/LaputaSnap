using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace LaputaSnap
{
    /// <summary>
    /// 配置持久化：与 Python 版完全一致的语义——JSON 透传、原子写、损坏回退、schema 迁移。
    /// 字段模型由前端唯一持有，原生端不重复定义，避免双端漂移。
    /// </summary>
    public static class Config
    {
        public const int SchemaVersion = 2;
        private static Dictionary<string, object> _cache;

        public static Dictionary<string, object> Current
        {
            get
            {
                if (_cache == null) _cache = Json.ParseObject(LoadRaw());
                return _cache;
            }
        }

        public static void Invalidate() { _cache = null; }

        /// <summary>读取原始 JSON 字符串；不存在/损坏返回 "{}"。</summary>
        public static string LoadRaw()
        {
            string p = AppPaths.ConfigFile;
            try
            {
                if (!File.Exists(p)) return null;
                string raw = File.ReadAllText(p, Encoding.UTF8);
                if (raw.Trim().Length == 0) return null;
                var value = Json.ParseObject(raw);
                if (value == null || value.Count == 0 && raw.Trim() != "{}") return null;
                int current = Json.GetInt(value, "schemaVersion", 0);
                if (current < SchemaVersion)
                {
                    Migrate(value, current);
                    value["schemaVersion"] = SchemaVersion;
                    string migrated = Json.Stringify(value);
                    WriteRaw(migrated);
                    Log.Write("配置已从 v" + current + " 迁移到 v" + SchemaVersion);
                    return migrated;
                }
                return raw;
            }
            catch (Exception e)
            {
                Log.Write("读取配置失败: " + e.Message);
                return null;
            }
        }

        public static bool WriteRaw(string raw)
        {
            if (string.IsNullOrEmpty(raw)) return false;
            object parsed = Json.Parse(raw);
            if (parsed == null) return false;
            string p = AppPaths.ConfigFile;
            string tmp = p + ".tmp";
            try
            {
                File.WriteAllText(tmp, raw, new UTF8Encoding(false));
                if (File.Exists(p)) File.Delete(p);
                File.Move(tmp, p);
                _cache = null;
                return true;
            }
            catch (Exception e)
            {
                Log.Write("写配置失败: " + e.Message);
                return false;
            }
        }

        /// <summary>v1 → v2：默认截图快捷键 Ctrl+Shift+A 升级为 F1（仅当仍是旧默认值）。</summary>
        private static void Migrate(Dictionary<string, object> value, int from)
        {
            if (from < 1 && !value.ContainsKey("schemaVersion")) value["schemaVersion"] = 1;
            if (from < 2)
            {
                var control = Json.GetPath(value, "control") as Dictionary<string, object>;
                if (control == null) { control = new Dictionary<string, object>(); value["control"] = control; }
                var hk = Json.GetPath(control, "hotkeys") as Dictionary<string, object>;
                if (hk == null) { hk = new Dictionary<string, object>(); control["hotkeys"] = hk; }
                string region = Json.GetString(hk, "region", "Ctrl+Shift+A");
                if (region == "Ctrl+Shift+A") hk["region"] = "F1";
            }
        }

        public static string GetString(string path, string fallback)
        {
            return Json.GetString(Current, path, fallback);
        }

        public static bool GetBool(string path, bool fallback)
        {
            return Json.GetBool(Current, path, fallback);
        }

        public static int GetInt(string path, int fallback)
        {
            return Json.GetInt(Current, path, fallback);
        }

        public static void SetField(string path, object value)
        {
            var data = Json.ParseObject(LoadRaw());
            Json.SetPath(data, path, value);
            WriteRaw(Json.Stringify(data));
        }

        /// <summary>语言：interface.language，默认跟系统。</summary>
        public static string Language()
        {
            string lang = GetString("interface.language", "");
            if (!string.IsNullOrEmpty(lang)) return lang;
            try
            {
                string two = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName;
                if (two == "zh") return "zh-CN";
                return "en-US";
            }
            catch { return "en-US"; }
        }
    }
}
