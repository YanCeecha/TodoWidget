using Microsoft.Windows.AppNotifications;
using Microsoft.Windows.AppNotifications.Builder;
using TodoWidget.Models;

namespace TodoWidget.Services;

/// <summary>
/// Windows Toast 通知（Windows App SDK，unpackaged 应用直接 Register() 即可）。
/// 动作：完成 / 贪睡 / 打开应用。
/// </summary>
public static class NotificationService
{
    /// <summary>通知按钮被点击时触发：参数为 (taskId, action)，action ∈ done | snooze | open。</summary>
    public static event Action<long, string>? Actioned;

    public const int SnoozeMinutes = 10;

    public static void Initialize()
    {
        AppNotificationManager.Default.NotificationInvoked += OnNotificationInvoked;
        AppNotificationManager.Default.Register();
    }

    public static void ShowDue(TodoTask task)
    {
        var notification = new AppNotificationBuilder()
            .AddArgument("id", task.Id.ToString())
            .AddText("任务到期")
            .AddText(task.Title)
            .AddButton(new AppNotificationButton("完成").AddArgument("action", "done"))
            .AddButton(new AppNotificationButton($"贪睡 {SnoozeMinutes} 分钟").AddArgument("action", "snooze"))
            .AddButton(new AppNotificationButton("打开应用").AddArgument("action", "open"))
            .BuildNotification();

        AppNotificationManager.Default.Show(notification);
    }

    private static void OnNotificationInvoked(AppNotificationManager sender, AppNotificationActivatedEventArgs args)
    {
        var kv = ParseArguments(args.Argument);
        if (!long.TryParse(kv.GetValueOrDefault("id"), out var id)) return;
        var action = kv.GetValueOrDefault("action") ?? "open";
        Actioned?.Invoke(id, action);
    }

    private static Dictionary<string, string> ParseArguments(string argument)
    {
        var result = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (var part in argument.Split(';', StringSplitOptions.RemoveEmptyEntries))
        {
            var eq = part.IndexOf('=');
            if (eq > 0) result[part[..eq]] = part[(eq + 1)..];
        }
        return result;
    }
}
