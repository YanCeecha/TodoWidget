using System.Collections.ObjectModel;
using System.Windows.Input;
using Microsoft.UI;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Controls.Primitives;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using TodoWidget.Models;
using TodoWidget.Services;
using Windows.Graphics;
using Windows.System;
using WinRT.Interop;

namespace TodoWidget;

public sealed partial class MainWindow : Window
{
    private readonly Database _db = new();
    private readonly ReminderService _reminder;
    private readonly ObservableCollection<TodoTask> _tasks = new();
    private TodoTask? _editingTask;

    public MainWindow()
    {
        InitializeComponent();

        TaskList.ItemsSource = _tasks;
        EditDialog.XamlRoot = Root.XamlRoot;

        _reminder = new ReminderService(_db, DispatcherQueue);
        _reminder.Due += task =>
        {
            NotificationService.ShowDue(task);
            RefreshList();
        };
        NotificationService.Actioned += OnNotificationActioned;
        TrayIcon.LeftClickCommand = new RelayCommand(ToggleWindow);
        // H.NotifyIcon 默认 PopupMenu 模式只执行菜单项的 Command，不触发 Click
        TrayShowHideItem.Command = new RelayCommand(ToggleWindow);
        TrayExitItem.Command = new RelayCommand(ExitApplication);
        SetupTrayIcon();

        ConfigureWindow();
        ConfigureBackdrop();

        DueDatePicker.Date = DateTimeOffset.Now;
        DueTimePicker.Time = DateTimeOffset.Now.AddHours(1).TimeOfDay;

        RefreshList();
        _reminder.Start();
    }

    // ---------- 窗口 ----------

    private void ConfigureWindow()
    {
        Title = "Todo";
        ExtendsContentIntoTitleBar = true;
        SetTitleBar(TitleBarArea);

        var appWindow = AppWindow;
        appWindow.Resize(new SizeInt32(400, 640));
        var work = ScreenHelper.GetPrimaryWorkArea();
        // 悬浮在屏幕右上角
        appWindow.Move(new PointInt32(work.X + work.Width - 416, work.Y + 16));

        ScreenHelper.SetRoundedCorners(WindowNative.GetWindowHandle(this));
    }

    private void ConfigureBackdrop()
    {
        // Win11 玻璃态：优先 Acrylic（毛玻璃），失败降级 Mica；
        // 默认外观自动跟随系统深浅色
        SystemBackdrop = new MicaBackdrop();
    }

    // ---------- 数据 ----------

    private void RefreshList()
    {
        _tasks.Clear();
        foreach (var t in _db.GetAll().Where(MatchesFilter))
        {
            _tasks.Add(t);
        }
        CountText.Text = $"{_tasks.Count} 条";
    }

    private bool MatchesFilter(TodoTask t)
    {
        if (FilterAll.IsChecked == true) return true;
        if (FilterPending.IsChecked == true) return !t.IsDone;
        return t.IsDone;
    }

    private static DateTimeOffset CombineDateAndTime(DateTimeOffset date, TimeSpan time)
    {
        var dt = date.Date.Add(time);
        return new DateTimeOffset(dt, TimeZoneInfo.Local.GetUtcOffset(dt));
    }

    // ---------- 添加 / 编辑 / 删除 / 完成 ----------

    private void AddTask()
    {
        var title = TitleBox.Text.Trim();
        if (title.Length == 0) return;

        DateTimeOffset? due = null;
        if (RemindToggle.IsChecked == true)
        {
            due = CombineDateAndTime(DueDatePicker.Date, DueTimePicker.Time);
        }

        _db.Insert(title, due);
        TitleBox.Text = "";
        RefreshList();
    }

    private void AddButton_Click(object sender, RoutedEventArgs e) => AddTask();

    private void TitleBox_KeyDown(object sender, KeyRoutedEventArgs e)
    {
        if (e.Key == VirtualKey.Enter) AddTask();
    }

    private void RemindToggle_Click(object sender, RoutedEventArgs e) =>
        DueRow.Visibility = RemindToggle.IsChecked == true ? Visibility.Visible : Visibility.Collapsed;

    private void ClearDueButton_Click(object sender, RoutedEventArgs e)
    {
        RemindToggle.IsChecked = false;
        DueRow.Visibility = Visibility.Collapsed;
    }

    private void Filter_Click(object sender, RoutedEventArgs e)
    {
        var clicked = (ToggleButton)sender;
        clicked.IsChecked = true;
        if (clicked != FilterPending) FilterPending.IsChecked = false;
        if (clicked != FilterDone) FilterDone.IsChecked = false;
        if (clicked != FilterAll) FilterAll.IsChecked = false;
        RefreshList();
    }

    private void DoneCheckBox_Click(object sender, RoutedEventArgs e)
    {
        if (sender is not CheckBox cb || cb.DataContext is not TodoTask task) return;
        _db.SetDone(task.Id, cb.IsChecked == true);
        RefreshList();
    }

    private void EditButton_Click(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.DataContext is not TodoTask task) return;

        _editingTask = task;
        EditTitleBox.Text = task.Title;
        EditDueToggle.IsChecked = task.DueAt != null;
        EditDuePanel.Visibility = task.DueAt != null ? Visibility.Visible : Visibility.Collapsed;
        if (task.DueAt is { } due)
        {
            EditDatePicker.Date = due;
            EditTimePicker.Time = due.TimeOfDay;
        }
        _ = EditDialog.ShowAsync();
    }

    private void EditDialog_PrimaryButtonClick(ContentDialog sender, ContentDialogButtonClickEventArgs args)
    {
        if (_editingTask is null) return;
        var title = EditTitleBox.Text.Trim();
        if (title.Length == 0)
        {
            args.Cancel = true;
            return;
        }
        _editingTask.Title = title;
        _editingTask.DueAt = EditDueToggle.IsChecked == true
            ? CombineDateAndTime(EditDatePicker.Date, EditTimePicker.Time)
            : null;
        _db.Update(_editingTask);
        RefreshList();
    }

    private void EditDueToggle_Click(object sender, RoutedEventArgs e) =>
        EditDuePanel.Visibility = EditDueToggle.IsChecked == true ? Visibility.Visible : Visibility.Collapsed;

    private async void DeleteButton_Click(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.DataContext is not TodoTask task) return;

        var dialog = new ContentDialog
        {
            Title = "删除任务",
            Content = $"确定删除「{task.Title}」吗？",
            PrimaryButtonText = "删除",
            CloseButtonText = "取消",
            DefaultButton = ContentDialogButton.Close,
            XamlRoot = Root.XamlRoot,
        };
        if (await dialog.ShowAsync() == ContentDialogResult.Primary)
        {
            _db.Delete(task.Id);
            RefreshList();
        }
    }

    // ---------- 托盘 ----------

    /// <summary>直接加载 .ico 设置托盘图标（绕开 ms-appx 解析，unpackaged 下最稳）。</summary>
    private void SetupTrayIcon()
    {
        try
        {
            var iconPath = Path.Combine(AppContext.BaseDirectory, "Assets", "icon.ico");
            if (File.Exists(iconPath))
            {
                TrayIcon.Icon = new System.Drawing.Icon(iconPath);
            }
        }
        catch
        {
            // 托盘图标失败不应导致应用崩溃
        }
    }

    private void ToggleWindow()
    {
        if (Visible) AppWindow.Hide();
        else ShowWindow();
    }

    private void ShowWindow()
    {
        AppWindow.Show();
        Activate();
    }

    private void ExitApplication()
    {
        App.HandleClosedEvents = false;
        TrayIcon.Dispose();
        App.MainWindow?.Close();
        // 保险：窗口关闭后若进程仍存活（托盘残留等），2 秒后强制结束
        _ = Task.Run(async () =>
        {
            await Task.Delay(2000);
            Environment.Exit(0);
        });
    }

    // ---------- 通知回调 ----------

    private void OnNotificationActioned(long taskId, string action)
    {
        DispatcherQueue.TryEnqueue(() =>
        {
            switch (action)
            {
                case "done":
                    _db.SetDone(taskId, true);
                    break;
                case "snooze":
                    _db.Snooze(taskId, DateTimeOffset.Now.AddMinutes(NotificationService.SnoozeMinutes));
                    break;
                case "open":
                    ShowWindow();
                    break;
            }
            RefreshList();
        });
    }

    /// <summary>极简 ICommand（托盘左键命令用）。</summary>
    private sealed class RelayCommand : ICommand
    {
        private readonly Action _execute;

        public RelayCommand(Action execute) => _execute = execute;

#pragma warning disable CS0067 // 事件从未被使用（CanExecute 恒定 true）
        public event EventHandler? CanExecuteChanged;
#pragma warning restore CS0067

        public bool CanExecute(object? parameter) => true;

        public void Execute(object? parameter) => _execute();
    }
}
