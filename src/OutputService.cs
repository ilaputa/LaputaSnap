using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace LaputaSnap
{
    /// <summary>
    /// 输出与剪贴板（对应 output.py）：保存 PNG/JPG、文件名冲突序号、剪贴板写图、历史记录。
    /// </summary>
    public static class OutputService
    {
        private static readonly Regex Illegal = new Regex("[<>:\"/\\\\|?*\\x00-\\x1f]");

        public static string HistoryFile { get { return Path.Combine(AppPaths.DataRoot, "history.json"); } }

        public static string Sanitize(string name)
        {
            if (string.IsNullOrEmpty(name)) return "LaputaSnap";
            return Illegal.Replace(name, "_").Trim(' ', '.');
        }

        private static string UniquePath(string dir, string filename)
        {
            string stem = Path.GetFileNameWithoutExtension(filename);
            string ext = Path.GetExtension(filename);
            string candidate = Path.Combine(dir, filename);
            int i = 1;
            while (File.Exists(candidate))
            {
                candidate = Path.Combine(dir, stem + " (" + i + ")" + ext);
                i++;
            }
            return candidate;
        }

        /// <summary>参数：base64Png / dir / finalFilename / format / quality / unique</summary>
        public static string SaveImage(Dictionary<string, object> a)
        {
            string b64 = Json.GetString(a, "base64Png", "");
            if (string.IsNullOrEmpty(b64)) throw new Exception("没有可保存的图片");
            if (b64.StartsWith("data:")) b64 = b64.Substring(b64.IndexOf(',') + 1);

            string dir = Json.GetString(a, "dir", "");
            if (string.IsNullOrEmpty(dir)) dir = AppPaths.PicturesDir();
            Directory.CreateDirectory(dir);

            string filename = Sanitize(Json.GetString(a, "finalFilename", "LaputaSnap.png"));
            string fmt = Json.GetString(a, "format", "png").ToLowerInvariant();
            int quality = Json.GetInt(a, "quality", 90);
            bool unique = Json.GetBool(a, "unique", true);

            byte[] raw = Convert.FromBase64String(b64);
            using (var ms = new MemoryStream(raw))
            using (var img = Image.FromStream(ms))
            {
                string target = unique ? UniquePath(dir, filename) : Path.Combine(dir, filename);
                string outPath;
                if (fmt == "jpg" || fmt == "jpeg")
                {
                    outPath = Path.ChangeExtension(target, ".jpg");
                    SaveJpeg(img, outPath, quality);
                }
                else if (fmt == "webp")
                {
                    outPath = Path.ChangeExtension(target, ".webp");
                    if (!TrySaveWebp(img, outPath, quality))
                    {
                        outPath = Path.ChangeExtension(target, ".png");
                        img.Save(outPath, ImageFormat.Png);
                        Log.Write("当前系统无 WebP 编码器，已改存 PNG: " + outPath);
                    }
                }
                else
                {
                    outPath = Path.ChangeExtension(target, ".png");
                    img.Save(outPath, ImageFormat.Png);
                }
                AddHistory(outPath, img.Width, img.Height);
                Log.Write("已保存: " + outPath);
                return outPath;
            }
        }

        private static void SaveJpeg(Image src, string path, int quality)
        {
            using (var canvas = new Bitmap(src.Width, src.Height, PixelFormat.Format24bppRgb))
            {
                using (var g = Graphics.FromImage(canvas))
                {
                    g.Clear(Color.White);
                    g.DrawImage(src, 0, 0, src.Width, src.Height);
                }
                ImageCodecInfo codec = GetEncoder("image/jpeg");
                if (codec == null) { canvas.Save(path, ImageFormat.Jpeg); return; }
                using (var ps = new EncoderParameters(1))
                {
                    ps.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, (long)quality);
                    canvas.Save(path, codec, ps);
                }
            }
        }

        private static bool TrySaveWebp(Image src, string path, int quality)
        {
            ImageCodecInfo codec = GetEncoder("image/webp");
            if (codec == null) return false;
            try
            {
                using (var ps = new EncoderParameters(1))
                {
                    ps.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, (long)quality);
                    src.Save(path, codec, ps);
                }
                return true;
            }
            catch (Exception e)
            {
                Log.Write("WebP 保存失败: " + e.Message);
                return false;
            }
        }

        private static ImageCodecInfo GetEncoder(string mime)
        {
            foreach (ImageCodecInfo c in ImageCodecInfo.GetImageEncoders())
                if (string.Equals(c.MimeType, mime, StringComparison.OrdinalIgnoreCase)) return c;
            return null;
        }

        /// <summary>
        /// 写图到剪贴板：同时提供 PNG（保留透明）与 CF_DIB（兼容微信/QQ/Office）。
        /// 与 Python 版行为一致：DIB 用不透明白底，PNG 保留原图。
        /// </summary>
        public static bool CopyImage(string base64Png)
        {
            string b64 = base64Png ?? "";
            if (b64.StartsWith("data:")) b64 = b64.Substring(b64.IndexOf(',') + 1);
            byte[] raw = Convert.FromBase64String(b64);
            using (var ms = new MemoryStream(raw))
            using (var img = Image.FromStream(ms))
            {
                var flat = new Bitmap(img.Width, img.Height, PixelFormat.Format24bppRgb);
                using (var g = Graphics.FromImage(flat))
                {
                    g.Clear(Color.White);
                    g.DrawImage(img, 0, 0, img.Width, img.Height);
                }
                var data = new DataObject();
                data.SetData("PNG", false, new MemoryStream(raw, false));
                data.SetImage(flat);
                for (int i = 0; i < 8; i++)
                {
                    try { Clipboard.SetDataObject(data, true, 10, 80); return true; }
                    catch (Exception e)
                    {
                        if (i == 7) { Log.Write("写剪贴板失败: " + e.Message); throw; }
                        System.Threading.Thread.Sleep(40);
                    }
                }
            }
            return false;
        }

        // ---------- 历史记录 ----------

        public static List<Dictionary<string, object>> LoadHistory()
        {
            var list = new List<Dictionary<string, object>>();
            try
            {
                if (!File.Exists(HistoryFile)) return list;
                string text = File.ReadAllText(HistoryFile);
                foreach (object item in Json.AsList(Json.Parse(text)))
                {
                    var d = item as Dictionary<string, object>;
                    if (d != null) list.Add(d);
                }
            }
            catch (Exception e) { Log.Write("读历史失败: " + e.Message); }
            return list;
        }

        private static void SaveHistory(List<Dictionary<string, object>> items)
        {
            try
            {
                var objs = new List<object>();
                foreach (var d in items) objs.Add(d);
                File.WriteAllText(HistoryFile, Json.Stringify(objs));
            }
            catch (Exception e) { Log.Write("写历史失败: " + e.Message); }
        }

        private static void AddHistory(string path, int w, int h)
        {
            var list = LoadHistory();
            var d = new Dictionary<string, object>();
            d["path"] = path;
            d["name"] = Path.GetFileName(path);
            d["time"] = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
            d["width"] = w;
            d["height"] = h;
            try { d["size"] = new FileInfo(path).Length; } catch { d["size"] = 0; }
            list.Insert(0, d);
            if (list.Count > 200) list = list.GetRange(0, 200);
            SaveHistory(list);
        }

        public static List<Dictionary<string, object>> ListHistory()
        {
            return LoadHistory();
        }

        public static void DeleteHistory(string path, bool deleteFile)
        {
            var list = LoadHistory();
            var keep = new List<Dictionary<string, object>>();
            foreach (var d in list)
            {
                if (Json.GetString(d, "path", "") != path) keep.Add(d);
            }
            SaveHistory(keep);
            if (deleteFile)
            {
                try { if (File.Exists(path)) File.Delete(path); } catch { }
            }
        }

        public static bool ClearHistory()
        {
            SaveHistory(new List<Dictionary<string, object>>());
            return true;
        }
    }
}
