using Microsoft.UI.Xaml;
using TodoWidget.Services;

namespace TodoWidget;

public partial class App : Application
{
    public static Window? MainWindow { get; private set; }

    /// <summary>关闭窗口时是否拦截并缩到托盘；退出时置为 false 放行。</summary>
    public static bool HandleClosedEvents { get; set; } = true;

    private static Mutex? _singleInstanceMutex;

    public App()
    {
        InitializeComponent();

        // 崩溃诊断：把未处理异常写到 %TEMP%\TodoWidget-crash.log
        UnhandledException += (s, e) =>
        {
            try
            {
                File.WriteAllText(
                    Path.Combine(Path.GetTempPath(), "TodoWidget-crash.log"),
                    $"[{DateTime.Now:HH:mm:ss}] {e.Exception}\n");
            }
            catch { /* ignore */ }
        };
    }

    protected override void OnLaunched(LaunchActivatedEventArgs args)
    {
        // 单实例：已有实例运行时，新实例直接退出
        _singleInstanceMutex = new Mutex(true, "TodoWidget_SingleInstance", out var isFirstInstance);
        if (!isFirstInstance)
        {
            Exit();
            return;
        }

        // 先注册通知回调，再创建窗口（保证托盘/通知激活时已就绪）
        try
        {
            NotificationService.Initialize();
        }
        catch (Exception ex)
        {
            try
            {
                File.AppendAllText(Path.Combine(Path.GetTempPath(), "TodoWidget-crash.log"),
                    $"[{DateTime.Now:HH:mm:ss}] NotificationService.Initialize: {ex}\n");
            }
            catch { }
        }

        MainWindow = new MainWindow();
        MainWindow.Closed += (s, e) =>
        {
            if (HandleClosedEvents)
            {
                e.Handled = true;
                MainWindow.AppWindow.Hide();
            }
        };
        MainWindow.Activate();
    }
}
