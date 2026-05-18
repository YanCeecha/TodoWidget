from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox

import customtkinter as ctk

from .autostart import AutostartManager
from .constants import APP_NAME, DEFAULT_SNOOZE_MINUTES, WINDOW_SIZE
from .models import AppSettings, Task
from .notifications import WindowsNotifier
from .paths import ensure_app_paths, get_app_paths
from .storage import TaskRepository
from .tray import TrayController
from .utils import (
    default_due_datetime,
    format_display_datetime,
    format_input_datetime,
    format_timedelta,
    parse_user_datetime,
)


class TaskEditorDialog(ctk.CTkToplevel):
    def __init__(self, master: "TodoWidgetApp", task: Task, on_save) -> None:
        super().__init__(master)
        self.title("编辑待办")
        self.geometry("360x210")
        self.resizable(False, False)
        self.task = task
        self.on_save = on_save

        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self, text="任务标题").grid(row=0, column=0, sticky="w", padx=18, pady=(18, 6))
        self.title_entry = ctk.CTkEntry(self, placeholder_text="例如：准备周会材料")
        self.title_entry.insert(0, task.title)
        self.title_entry.grid(row=1, column=0, sticky="ew", padx=18)

        ctk.CTkLabel(self, text="截止时间").grid(row=2, column=0, sticky="w", padx=18, pady=(14, 6))
        self.due_entry = ctk.CTkEntry(self, placeholder_text="YYYY-MM-DD HH:MM")
        self.due_entry.insert(0, format_input_datetime(task.due_at))
        self.due_entry.grid(row=3, column=0, sticky="ew", padx=18)

        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=4, column=0, sticky="e", padx=18, pady=18)

        ctk.CTkButton(actions, text="取消", width=88, fg_color="gray60", hover_color="gray45", command=self.destroy).pack(
            side="left", padx=(0, 10)
        )
        ctk.CTkButton(actions, text="保存", width=88, command=self._submit).pack(side="left")

        self.after(10, self._focus_first)
        self.grab_set()
        self.transient(master)

    def _focus_first(self) -> None:
        self.title_entry.focus_set()
        self.title_entry.select_range(0, "end")

    def _submit(self) -> None:
        title = self.title_entry.get().strip()
        if not title:
            messagebox.showwarning("提示", "任务标题不能为空。", parent=self)
            return

        try:
            due_at = parse_user_datetime(self.due_entry.get())
        except ValueError:
            messagebox.showwarning("提示", "截止时间格式请使用 YYYY-MM-DD HH:MM。", parent=self)
            return

        self.on_save(title, due_at)
        self.destroy()


class TodoWidgetApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("blue")

        self.project_root = Path(__file__).resolve().parent.parent
        self.paths = get_app_paths()
        ensure_app_paths(self.paths)
        self.repository = TaskRepository(self.paths.db_path)
        self.settings = self.repository.load_settings()
        self.event_queue: Queue[tuple[str, object | None]] = Queue()
        self.notifier = WindowsNotifier(self.paths, self._enqueue_toast_action)
        self.autostart = AutostartManager(self.paths.startup_script_path, self.project_root)
        self.tray = TrayController(self._enqueue_tray_action)
        self.tray_started = False
        self.is_quitting = False
        self.task_count_label: ctk.CTkLabel | None = None
        self.status_label: ctk.CTkLabel | None = None
        self.tasks_frame: ctk.CTkScrollableFrame | None = None

        self.title(APP_NAME)
        self.geometry(self._initial_geometry())
        self.minsize(430, 620)
        self.attributes("-topmost", self.settings.always_on_top)
        self.protocol("WM_DELETE_WINDOW", self.hide_window)

        self.title_var = tk.StringVar()
        self.due_var = tk.StringVar(value=format_input_datetime(default_due_datetime()))
        self.autostart_var = tk.BooleanVar(value=self.settings.autostart_enabled)
        self.topmost_var = tk.BooleanVar(value=self.settings.always_on_top)

        self._build_ui()
        self._sync_autostart_from_settings()
        self.refresh_tasks()

        self.after(150, self._start_tray)
        self.after(300, self._process_events)
        self.after(1000, self._poll_reminders)

    def _initial_geometry(self) -> str:
        if self.settings.window_position:
            return f"{WINDOW_SIZE}{self.settings.window_position}"
        return WINDOW_SIZE

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        header = ctk.CTkFrame(self, corner_radius=18)
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 10))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(header, text=APP_NAME, font=ctk.CTkFont(size=22, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=16, pady=(16, 4)
        )
        ctk.CTkLabel(header, text="桌面常驻，到点就提醒。").grid(row=1, column=0, sticky="w", padx=16, pady=(0, 16))

        quick_add = ctk.CTkFrame(self, corner_radius=18)
        quick_add.grid(row=1, column=0, sticky="ew", padx=16, pady=10)
        quick_add.grid_columnconfigure(0, weight=1)
        quick_add.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(quick_add, text="快速新增").grid(row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(14, 8))
        self.title_entry = ctk.CTkEntry(quick_add, textvariable=self.title_var, placeholder_text="例如：整理明天要做的 3 件事")
        self.title_entry.grid(row=1, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 10))

        self.due_entry = ctk.CTkEntry(quick_add, textvariable=self.due_var, placeholder_text="YYYY-MM-DD HH:MM")
        self.due_entry.grid(row=2, column=0, sticky="ew", padx=(16, 8), pady=(0, 14))
        ctk.CTkButton(quick_add, text="添加", width=96, command=self.add_task).grid(
            row=2, column=1, sticky="e", padx=(8, 16), pady=(0, 14)
        )

        controls = ctk.CTkFrame(self, fg_color="transparent")
        controls.grid(row=2, column=0, sticky="ew", padx=16, pady=(4, 8))
        controls.grid_columnconfigure(0, weight=1)
        controls.grid_columnconfigure(1, weight=1)
        controls.grid_columnconfigure(2, weight=1)

        ctk.CTkCheckBox(controls, text="开机启动", variable=self.autostart_var, command=self.toggle_autostart).grid(
            row=0, column=0, sticky="w"
        )
        ctk.CTkCheckBox(controls, text="窗口置顶", variable=self.topmost_var, command=self.toggle_topmost).grid(
            row=0, column=1, sticky="w"
        )
        ctk.CTkButton(controls, text="导出 JSON", width=110, command=self.export_json).grid(row=0, column=2, sticky="e")

        self.task_count_label = ctk.CTkLabel(self, text="")
        self.task_count_label.grid(row=3, column=0, sticky="w", padx=18, pady=(0, 8))

        self.tasks_frame = ctk.CTkScrollableFrame(self, corner_radius=18)
        self.tasks_frame.grid(row=4, column=0, sticky="nsew", padx=16, pady=(0, 10))
        self.tasks_frame.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(self, text="关闭窗口后会缩到托盘继续提醒。", anchor="w")
        self.status_label.grid(row=5, column=0, sticky="ew", padx=18, pady=(0, 14))

    def _sync_autostart_from_settings(self) -> None:
        self.autostart.set_enabled(self.settings.autostart_enabled)

    def _save_settings(self) -> None:
        self.repository.save_settings(self.settings)

    def _set_status(self, message: str) -> None:
        if self.status_label is not None:
            self.status_label.configure(text=message)

    def add_task(self) -> None:
        title = self.title_var.get().strip()
        if not title:
            messagebox.showwarning("提示", "任务标题不能为空。", parent=self)
            return

        try:
            due_at = parse_user_datetime(self.due_var.get())
        except ValueError:
            messagebox.showwarning("提示", "截止时间格式请使用 YYYY-MM-DD HH:MM。", parent=self)
            return

        self.repository.add_task(title, due_at)
        self.title_var.set("")
        self.due_var.set(format_input_datetime(default_due_datetime()))
        self.refresh_tasks()
        self._set_status("任务已添加。")
        self.title_entry.focus_set()

    def refresh_tasks(self) -> None:
        if self.tasks_frame is None:
            return

        for child in self.tasks_frame.winfo_children():
            child.destroy()

        tasks = self.repository.list_tasks()
        now = datetime.now()
        pending_count = sum(1 for task in tasks if not task.is_done)
        done_count = sum(1 for task in tasks if task.is_done)

        if self.task_count_label is not None:
            self.task_count_label.configure(text=f"待办 {pending_count} 项，已完成 {done_count} 项")

        if not tasks:
            empty = ctk.CTkLabel(self.tasks_frame, text="还没有任务，先加一条吧。")
            empty.grid(row=0, column=0, padx=12, pady=18)
            return

        for index, task in enumerate(tasks):
            card = ctk.CTkFrame(self.tasks_frame, fg_color=self._task_color(task, now), corner_radius=16)
            card.grid(row=index, column=0, sticky="ew", padx=6, pady=6)
            card.grid_columnconfigure(1, weight=1)

            done_var = tk.BooleanVar(value=task.is_done)
            checkbox = ctk.CTkCheckBox(
                card,
                text="",
                width=24,
                variable=done_var,
                command=lambda task_id=task.id, var=done_var: self.toggle_task_status(task_id, var.get()),
            )
            checkbox.grid(row=0, column=0, rowspan=2, padx=(14, 10), pady=14)

            title_label = ctk.CTkLabel(
                card,
                text=task.title,
                anchor="w",
                font=ctk.CTkFont(size=15, weight="bold"),
            )
            title_label.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=(14, 0))

            due_text = self._build_task_meta(task, now)
            due_label = ctk.CTkLabel(card, text=due_text, anchor="w")
            due_label.grid(row=1, column=1, sticky="ew", padx=(0, 8), pady=(2, 14))

            actions = ctk.CTkFrame(card, fg_color="transparent")
            actions.grid(row=0, column=2, rowspan=2, padx=(0, 12), pady=12)
            ctk.CTkButton(actions, text="编辑", width=58, height=28, command=lambda current=task: self.open_editor(current)).pack(
                pady=(0, 6)
            )
            ctk.CTkButton(
                actions,
                text="删除",
                width=58,
                height=28,
                fg_color="#C2410C",
                hover_color="#9A3412",
                command=lambda task_id=task.id: self.delete_task(task_id),
            ).pack()

    def _task_color(self, task: Task, now: datetime) -> tuple[str, str] | str:
        if task.is_done:
            return ("#DCFCE7", "#173B2D")
        if task.due_at <= now:
            return ("#FEE2E2", "#5E2323")
        if task.snooze_until is not None:
            return ("#DBEAFE", "#1D3557")
        return ("#F3F4F6", "#2B2D31")

    def _build_task_meta(self, task: Task, now: datetime) -> str:
        if task.is_done:
            return f"已完成 · 原截止 {format_display_datetime(task.due_at)}"

        if task.due_at <= now:
            delta = now - task.due_at
            return f"已逾期 {format_timedelta(delta)} · 截止 {format_display_datetime(task.due_at)}"

        if task.snooze_until is not None:
            return f"贪睡到 {format_display_datetime(task.snooze_until)} · 原截止 {format_display_datetime(task.due_at)}"

        return f"截止 {format_display_datetime(task.due_at)}"

    def toggle_task_status(self, task_id: int, done: bool) -> None:
        task = self.repository.set_task_done(task_id, done)
        self.refresh_tasks()
        if task is not None:
            self._set_status(f"任务“{task.title}”已{'完成' if done else '恢复为待办'}。")

    def open_editor(self, task: Task) -> None:
        def save_changes(title: str, due_at: datetime) -> None:
            self.repository.update_task(task.id, title, due_at)
            self.refresh_tasks()
            self._set_status("任务已更新。")

        dialog = TaskEditorDialog(self, task, save_changes)
        dialog.focus()

    def delete_task(self, task_id: int) -> None:
        task = self.repository.get_task(task_id)
        if task is None:
            return

        confirmed = messagebox.askyesno("确认删除", f"要删除“{task.title}”吗？", parent=self)
        if not confirmed:
            return

        self.repository.delete_task(task_id)
        self.refresh_tasks()
        self._set_status("任务已删除。")

    def toggle_autostart(self) -> None:
        enabled = self.autostart_var.get()
        self.settings = replace(self.settings, autostart_enabled=enabled)
        self.autostart.set_enabled(enabled)
        self._save_settings()
        self._set_status("已更新开机启动设置。")

    def toggle_topmost(self) -> None:
        enabled = self.topmost_var.get()
        self.settings = replace(self.settings, always_on_top=enabled)
        self.attributes("-topmost", enabled)
        self._save_settings()
        self._set_status("已更新窗口置顶设置。")

    def export_json(self) -> None:
        default_name = datetime.now().strftime("todo-widget-%Y%m%d-%H%M%S.json")
        target = filedialog.asksaveasfilename(
            parent=self,
            title="导出待办数据",
            defaultextension=".json",
            initialdir=self.paths.exports_dir,
            initialfile=default_name,
            filetypes=[("JSON 文件", "*.json")],
        )
        if not target:
            return

        exported = self.repository.export_json(Path(target))
        self._set_status(f"已导出到：{exported}")
        messagebox.showinfo("导出完成", f"数据已导出到：\n{exported}", parent=self)

    def hide_window(self) -> None:
        if self.is_quitting:
            return
        self._save_window_position()
        self.withdraw()
        self._set_status("应用已缩到托盘，提醒仍会继续。")

    def show_window(self) -> None:
        self.deiconify()
        self.attributes("-topmost", self.topmost_var.get())
        self.lift()
        self.focus_force()

    def _save_window_position(self) -> None:
        position = f"+{self.winfo_x()}+{self.winfo_y()}"
        self.settings = replace(self.settings, window_position=position)
        self._save_settings()

    def _enqueue_toast_action(self, action: str, task_id: int | None) -> None:
        self.event_queue.put(("toast", {"action": action, "task_id": task_id}))

    def _enqueue_tray_action(self, action: str) -> None:
        self.event_queue.put(("tray", action))

    def _process_events(self) -> None:
        try:
            while True:
                event_type, payload = self.event_queue.get_nowait()
                if event_type == "toast":
                    self._handle_toast_action(payload)
                elif event_type == "tray":
                    self._handle_tray_action(payload)
        except Empty:
            pass

        self.after(300, self._process_events)

    def _handle_toast_action(self, payload) -> None:
        action = payload.get("action")
        task_id = payload.get("task_id")

        if action == "open":
            self.show_window()
            self.refresh_tasks()
            return

        if task_id is None:
            return

        task = self.repository.get_task(task_id)
        if task is None:
            return

        if action == "complete":
            self.repository.set_task_done(task_id, True)
            self.refresh_tasks()
            self._set_status(f"任务“{task.title}”已从提醒里完成。")
            return

        if action == "snooze":
            snooze_until = datetime.now() + timedelta(minutes=self.settings.default_snooze_minutes)
            self.repository.snooze_task(task_id, snooze_until)
            self.refresh_tasks()
            self._set_status(f"任务“{task.title}”已贪睡 {self.settings.default_snooze_minutes} 分钟。")

    def _handle_tray_action(self, action: str) -> None:
        if action == "toggle":
            if self.state() == "withdrawn":
                self.show_window()
            else:
                self.hide_window()
            return

        if action == "export":
            self.show_window()
            self.export_json()
            return

        if action == "quit":
            self.exit_application()

    def _start_tray(self) -> None:
        if self.tray_started:
            return
        self.tray.run()
        self.tray_started = True

    def _poll_reminders(self) -> None:
        due_tasks = self.repository.due_tasks()
        if due_tasks:
            for task in due_tasks:
                if self.notifier.show_task_due(task):
                    self.repository.mark_notified(task.id)
            self.refresh_tasks()

        self.after(self.settings.poll_interval_seconds * 1000, self._poll_reminders)

    def exit_application(self) -> None:
        self.is_quitting = True
        self._save_window_position()
        self.repository.close()
        if self.tray_started:
            self.tray.stop()
        self.destroy()


def main() -> None:
    app = TodoWidgetApp()
    app.mainloop()

