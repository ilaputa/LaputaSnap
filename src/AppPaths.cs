using System;
using System.IO;
using System.Windows.Forms;

namespace LaputaSnap
{
    /// <summary>
    /// 目录策略与 Python 版一致：绿色模式（程序目录有 portable 标记且可写）用程序目录\data，
    /// 否则回退到 %APPDATA%\LaputaSnap。绝不写 Program Files。
    /// </summary>
    public static class AppPaths
    {
        private static string _root;
        private static bool _portable;
        private static readonly object _lock = new object();

        public static string ExeDir
        {
            get { return Path.GetDirectoryName(Application.ExecutablePath); }
        }

        public static void Init()
        {
            lock (_lock)
            {
                if (_root != null) return;
                string dirData = Path.Combine(ExeDir, "data");
                string marker = Path.Combine(ExeDir, "portable");
                bool hasMarker = File.Exists(marker);
                bool writable = false;
                if (hasMarker) writable = ProbeWritable(dirData);
                if (hasMarker && writable)
                {
                    _root = dirData;
                    _portable = true;
                }
                else
                {
                    _root = Path.Combine(
                        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                        "LaputaSnap");
                    _portable = false;
                }
                Directory.CreateDirectory(_root);
                Directory.CreateDirectory(Path.Combine(_root, "pins"));
                Directory.CreateDirectory(Path.Combine(_root, "ocr"));
            }
        }

        private static bool ProbeWritable(string dir)
        {
            try
            {
                Directory.CreateDirectory(dir);
                string probe = Path.Combine(dir, ".write-test");
                File.WriteAllText(probe, "1");
                File.Delete(probe);
                return true;
            }
            catch { return false; }
        }

        public static bool IsPortable { get { Init(); return _portable; } }
        public static string DataRoot { get { Init(); return _root; } }
        public static string ConfigFile { get { return Path.Combine(DataRoot, "settings.json"); } }
        public static string LogFile { get { return Path.Combine(DataRoot, "laputasnap.log"); } }
        public static string PinsDir { get { return Path.Combine(DataRoot, "pins"); } }
        public static string OcrDir { get { return Path.Combine(DataRoot, "ocr"); } }

        /// <summary>截图保存目录：读配置的 saveDir，空则用 图片\LaputaSnap。</summary>
        public static string PicturesDir()
        {
            string configured = Config.GetString("saveDir", "");
            if (!string.IsNullOrEmpty(configured))
            {
                try { Directory.CreateDirectory(configured); return configured; }
                catch { }
            }
            string dir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.MyPictures), "LaputaSnap");
            Directory.CreateDirectory(dir);
            return dir;
        }

        /// <summary>前端静态资源目录：优先程序目录\frontend，开发时回退到 ..\..\frontend。</summary>
        public static string FrontendDir()
        {
            string a = Path.Combine(ExeDir, "frontend");
            if (File.Exists(Path.Combine(a, "index.html"))) return a;
            string b = Path.Combine(ExeDir, "..", "frontend");
            b = Path.GetFullPath(b);
            if (File.Exists(Path.Combine(b, "index.html"))) return b;
            return a;
        }
    }
}
