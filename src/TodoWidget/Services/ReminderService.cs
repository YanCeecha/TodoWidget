using Microsoft.UI.Dispatching;
using TodoWidget.Models;

namespace TodoWidget.Services;

/// <summary>定时扫描到期任务并触发提醒（UI 线程定时器）。</summary>
public sealed class ReminderService
{
    private readonly Database _db;
    private readonly DispatcherQueueTimer _timer;

    /// <summary>到期任务需要弹通知时触发。</summary>
    public event Action<TodoTask>? Due;

    public ReminderService(Database db, DispatcherQueue dispatcherQueue)
    {
        _db = db;
        _timer = dispatcherQueue.CreateTimer();
        _timer.Interval = TimeSpan.FromSeconds(20);
        _timer.Tick += (_, _) => Check();
    }

    public void Start() => _timer.Start();

    private void Check()
    {
        var now = DateTimeOffset.Now;
        foreach (var task in _db.GetDueForNotification(now))
        {
            _db.MarkNotified(task.Id, now);
            Due?.Invoke(task);
        }
    }
}
