using System;
using System.IO;
using System.Text;

namespace LaputaSnap
{
    /// <summary>与 Python 版同格式的日志：data\laputasnap.log，按 2MB 滚动一次。</summary>
    public static class Log
    {
        private static readonly object _lock = new object();

        public static void Write(string msg)
        {
            try
            {
                lock (_lock)
                {
                    string path = AppPaths.LogFile;
                    try
                    {
                        var fi = new FileInfo(path);
                        if (fi.Exists && fi.Length > 2 * 1024 * 1024)
                            File.Move(path, path + ".1");
                    }
                    catch { }
                    string line = "[" + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "] " + msg +
                                  Environment.NewLine;
                    File.AppendAllText(path, line, new UTF8Encoding(false));
                }
            }
            catch { }
        }
    }
}
