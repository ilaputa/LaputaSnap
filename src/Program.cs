using System;
using System.Diagnostics;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;

namespace LaputaSnap
{
    internal static class Program
    {
        public const string Version = "3.0.0";
        private static Mutex _mutex;

        [STAThread]
        private static void Main(string[] args)
        {
            Native.EnableDpiAwareness();
            AppPaths.Init();
            Log.Write("=== LaputaSnap 启动 (C# " + Environment.Version + ", 便携=" + AppPaths.IsPortable + ") ===");
            InstallCrashHandlers();

            bool created;
            try
            {
                string suffix = Environment.GetEnvironmentVariable("LAPUTASNAP_MUTEX_SUFFIX") ?? "";
                _mutex = new Mutex(true, "Local\\LaputaSnap_SingleInstance" + suffix, out created);
            }
            catch
            {
                created = true;
            }
            if (!created)
            {
                Log.Write("已有 LaputaSnap 实例在运行，本次启动退出");
                return;
            }

            if (!EnsureWebView2()) return;

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try
            {
                Application.Run(new MainForm());
            }
            catch (Exception e)
            {
                ReportFatal("主窗口异常", e);
            }
            finally
            {
                Log.Write("=== LaputaSnap 退出 ===");
                try { if (_mutex != null) _mutex.ReleaseMutex(); } catch { }
            }
        }

        /// <summary>
        /// 启动前检查系统 WebView2 运行时。缺了就明确告知并给出下载入口，
        /// 而不是像旧版那样静默退出——这就是「打不开也不说为什么」的根治点。
        /// </summary>
        private static bool EnsureWebView2()
        {
            string ver = null;
            try { ver = CoreWebView2Environment.GetAvailableBrowserVersionString(null); }
            catch (Exception e) { Log.Write("WebView2 检测异常: " + e.Message); }

            if (!string.IsNullOrEmpty(ver))
            {
                Log.Write("WebView2 运行时版本: " + ver);
                return true;
            }

            Log.Write("未检测到 WebView2 运行时，提示用户安装");
            const string text =
                "LaputaSnap 需要「Microsoft Edge WebView2 运行时」才能运行。\r\n\r\n" +
                "这是微软官方的系统组件（Windows 11 已内置，Windows 10 部分地区/精简系统可能缺失），" +
                "安装后即可正常使用，安装包约 2 MB。\r\n\r\n" +
                "点击「确定」将打开微软官方下载页：\r\n" +
                "https://go.microsoft.com/fwlink/p/?LinkId=2124703";
            Native.MsgBox(text, "LaputaSnap 缺少运行组件", true);
            try
            {
                Process.Start(new ProcessStartInfo("https://go.microsoft.com/fwlink/p/?LinkId=2124703")
                { UseShellExecute = true });
            }
            catch { }
            return false;
        }

        private static void InstallCrashHandlers()
        {
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
            Application.ThreadException += delegate(object s, ThreadExceptionEventArgs e)
            {
                ReportFatal("界面线程异常", e.Exception);
            };
            AppDomain.CurrentDomain.UnhandledException += delegate(object s, UnhandledExceptionEventArgs e)
            {
                ReportFatal("后台线程异常", e.ExceptionObject as Exception);
            };
        }

        /// <summary>崩溃时先落盘再弹中文框：任何一台电脑出问题都能一句话定位。</summary>
        public static void ReportFatal(string where, Exception e)
        {
            string detail = e == null ? "未知错误" : (e.GetType().Name + ": " + e.Message + "\r\n" + e.StackTrace);
            Log.Write("[FATAL] " + where + " -> " + detail);
            try
            {
                string crash = System.IO.Path.Combine(AppPaths.DataRoot, "crash.log");
                System.IO.File.AppendAllText(crash,
                    "[" + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "] " + where + "\r\n" + detail + "\r\n\r\n");
            }
            catch { }
            Native.MsgBox(
                "LaputaSnap 遇到错误，已记录到：\r\n" + AppPaths.DataRoot + "\\crash.log\r\n\r\n" +
                where + "\r\n" + (e == null ? "" : e.GetType().Name + ": " + e.Message),
                "LaputaSnap 出错了", true);
        }
    }
}
