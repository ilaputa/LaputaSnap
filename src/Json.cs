using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Web.Script.Serialization;

namespace LaputaSnap
{
    /// <summary>JSON 读写（.NET Framework 自带 JavaScriptSerializer，零依赖、零体积）。</summary>
    public static class Json
    {
        private static readonly JavaScriptSerializer Ser = new JavaScriptSerializer();

        static Json()
        {
            Ser.MaxJsonLength = 200 * 1024 * 1024;
            Ser.RecursionLimit = 200;
        }

        public static string Stringify(object value)
        {
            if (value == null) return "null";
            if (value is string) return Ser.Serialize((string)value);
            try { return Ser.Serialize(value); }
            catch (Exception e) { Log.Write("JSON 序列化失败: " + e.Message); return "null"; }
        }

        public static object Parse(string text)
        {
            if (string.IsNullOrEmpty(text)) return null;
            try { return Ser.DeserializeObject(text); }
            catch (Exception e) { Log.Write("JSON 解析失败: " + e.Message); return null; }
        }

        public static Dictionary<string, object> ParseObject(string text)
        {
            var o = Parse(text) as Dictionary<string, object>;
            return o ?? new Dictionary<string, object>();
        }

        public static Dictionary<string, object> AsObject(object o)
        {
            return o as Dictionary<string, object> ?? new Dictionary<string, object>();
        }

        public static List<object> AsList(object o)
        {
            if (o is object[]) return new List<object>((object[])o);
            if (o is ArrayList) return new List<object>(((ArrayList)o).ToArray());
            return new List<object>();
        }

        /// <summary>按点分路径取值，如 "output.saveDir"。</summary>
        public static object GetPath(Dictionary<string, object> root, string path)
        {
            if (root == null || string.IsNullOrEmpty(path)) return null;
            string[] keys = path.Split('.');
            object cur = root;
            foreach (string k in keys)
            {
                var d = cur as Dictionary<string, object>;
                if (d == null) return null;
                if (!d.ContainsKey(k)) return null;
                cur = d[k];
            }
            return cur;
        }

        public static string GetString(Dictionary<string, object> root, string path, string fallback)
        {
            object v = GetPath(root, path);
            if (v == null) return fallback;
            string s = v as string;
            return s ?? Convert.ToString(v, CultureInfo.InvariantCulture);
        }

        public static bool GetBool(Dictionary<string, object> root, string path, bool fallback)
        {
            object v = GetPath(root, path);
            if (v == null) return fallback;
            if (v is bool) return (bool)v;
            bool b;
            if (bool.TryParse(Convert.ToString(v), out b)) return b;
            return fallback;
        }

        public static int GetInt(Dictionary<string, object> root, string path, int fallback)
        {
            object v = GetPath(root, path);
            if (v == null) return fallback;
            try { return Convert.ToInt32(v, CultureInfo.InvariantCulture); }
            catch { return fallback; }
        }

        /// <summary>设置点分路径上的值（不存在则逐层创建）。</summary>
        public static void SetPath(Dictionary<string, object> root, string path, object value)
        {
            if (root == null || string.IsNullOrEmpty(path)) return;
            string[] keys = path.Split('.');
            object cur = root;
            for (int i = 0; i < keys.Length; i++)
            {
                var d = cur as Dictionary<string, object>;
                if (d == null) return;
                if (i == keys.Length - 1) { d[keys[i]] = value; return; }
                if (!d.ContainsKey(keys[i]) || !(d[keys[i]] is Dictionary<string, object>))
                    d[keys[i]] = new Dictionary<string, object>();
                cur = d[keys[i]];
            }
        }
    }
}
