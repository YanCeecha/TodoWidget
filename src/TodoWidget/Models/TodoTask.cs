using Microsoft.UI.Xaml.Media;
using Windows.UI;
using Windows.UI.Text;

namespace TodoWidget.Models;

/// <summary>一条待办任务（MVP 模型）。</summary>
public class TodoTask
{
    public long Id { get; set; }
    public string Title { get; set; } = "";
    public DateTimeOffset? DueAt { get; set; }
    public bool IsDone { get; set; }
    public DateTimeOffset? SnoozeUntil { get; set; }
    public DateTimeOffset? LastNotifiedAt { get; set; }
    public DateTimeOffset CreatedAt { get; set; }
    public DateTimeOffset UpdatedAt { get; set; }

    public bool IsOverdue => !IsDone && DueAt is { } d && d < DateTimeOffset.Now;

    public TextDecorations Decorations => IsDone ? TextDecorations.Strikethrough : TextDecorations.None;

    public string DueText
    {
        get
        {
            if (DueAt is not { } due) return "无截止时间";
            var prefix = IsDone ? "完成于" : IsOverdue ? "已逾期" : "截止";
            return $"{prefix} {due:MM-dd HH:mm}";
        }
    }

    public Brush DueBrush
    {
        get
        {
            if (IsDone) return new SolidColorBrush(Color.FromArgb(255, 112, 130, 140));
            if (IsOverdue) return new SolidColorBrush(Color.FromArgb(255, 226, 96, 96));
            return new SolidColorBrush(Color.FromArgb(255, 122, 122, 130));
        }
    }
}
