from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox

import customtkinter as ctk

from .autostart import AutostartManager
from .constants import (
    APP_NAME,
    DEFAULT_SNOOZE_MINUTES,
    DEFAULT_THEME_TIMES,
    MONTHLY_WEEK_OPTIONS,
    RECURRENCE_END_OPTIONS,
    RECURRENCE_FREQUENCY_OPTIONS,
    RECURRENCE_MONTH_MODE_OPTIONS,
    STATUS_FILTERS,
    THEME_PHASE_LABELS,
    THEME_PHASES,
    WEEKDAY_OPTIONS,
    WINDOW_SIZE,
)
from .models import AppSettings, RecurrenceRuleDraft, Tag, Task, TaskDraft
from .motion import MotionController
from .notifications import WindowsNotifier
from .paths import ensure_app_paths, get_app_paths
from .recurrence import describe_recurrence
from .storage import TaskRepository
from .theme import ThemeController, ThemePalette
from .tray import TrayController
from .utils import (
    default_due_datetime,
    format_display_datetime,
    format_input_datetime,
    format_time_string,
    format_timedelta,
    parse_time_string,
    parse_user_datetime,
)
from .windows_style import WindowsSurfaceStyler


class TodoWidgetApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        self.project_root = Path(__file__).resolve().parent.parent
        self.paths = get_app_paths()
        ensure_app_paths(self.paths)
        self.repository = TaskRepository(self.paths.db_path)
        self.settings = self.repository.load_settings()
        self.theme_controller = ThemeController(self.settings)
        self.current_theme_phase = self.theme_controller.active_phase()
        self.palette = self.theme_controller.palette(self.current_theme_phase)
        self.motion = MotionController(self, enabled=not self.settings.reduce_motion_enabled)
        self.window_styler = WindowsSurfaceStyler()

        self.event_queue: Queue[tuple[str, object | None]] = Queue()
        self.notifier = WindowsNotifier(self.paths, self._enqueue_toast_action)
        self.autostart = AutostartManager(self.paths.startup_script_path, self.project_root)
        self.tray = TrayController(self._enqueue_tray_action)
        self.tray_started = False
        self.is_quitting = False

        self.status_filter = "all"
        self.selected_filter_tag_ids: set[int] = set()
        self.filter_tag_buttons: dict[int, ctk.CTkButton] = {}
        self.editor_selected_tag_ids: set[int] = set()
        self.editor_tag_buttons: dict[int, ctk.CTkButton] = {}
        self.editing_task_id: int | None = None
        self.flyout_visible = False
        self.flyout_mode = "task"
        self.flyout_width = 330
        self.current_message = "现在是更贴近 Windows 11 的小组件节奏。"
        self.window_width = 470
        self.window_height = 680
        self.shell_margin = 16
        self.shell_width = 438
        self.shell_height = 648
        self.flyout_gap = 12
        self.expanded_width = self.shell_margin + self.shell_width + self.flyout_gap + self.flyout_width + self.shell_margin
        self._task_render_job_ids: list[str] = []
        self._task_render_generation = 0
        self._configure_redraw_job: str | None = None

        self.title(APP_NAME)
        self.geometry(self._initial_geometry())
        self.minsize(470, 680)
        self.resizable(False, False)
        self.attributes("-topmost", self.settings.always_on_top)
        self.protocol("WM_DELETE_WINDOW", self.hide_window)

        self.phase_label_var = tk.StringVar()
        self.next_transition_var = tk.StringVar()
        self.status_message_var = tk.StringVar(value=self.current_message)
        self.quick_title_var = tk.StringVar()
        self.quick_due_var = tk.StringVar(value=format_input_datetime(default_due_datetime()))

        self.editor_title_var = tk.StringVar()
        self.editor_due_var = tk.StringVar(value=format_input_datetime(default_due_datetime()))
        self.editor_tag_name_var = tk.StringVar()
        self.editor_frequency_var = tk.StringVar(value="不重复")
        self.editor_interval_var = tk.StringVar(value="1")
        self.editor_month_mode_var = tk.StringVar(value="按日期")
        self.editor_month_day_var = tk.StringVar(value="1")
        self.editor_month_week_var = tk.StringVar(value="第 1 周")
        self.editor_month_weekday_var = tk.StringVar(value="一")
        self.editor_end_kind_var = tk.StringVar(value="永不结束")
        self.editor_until_var = tk.StringVar()
        self.editor_count_var = tk.StringVar(value="5")
        self.editor_weekday_vars = {index: tk.BooleanVar(value=False) for index, _ in WEEKDAY_OPTIONS}

        self.settings_autostart_var = tk.BooleanVar(value=self.settings.autostart_enabled)
        self.settings_topmost_var = tk.BooleanVar(value=self.settings.always_on_top)
        self.settings_reduce_motion_var = tk.BooleanVar(value=self.settings.reduce_motion_enabled)
        self.settings_theme_mode_var = tk.StringVar(value=self.settings.theme_mode)
        self.settings_manual_phase_var = tk.StringVar(value=THEME_PHASE_LABELS[self.settings.manual_theme_phase])
        self.settings_sunrise_var = tk.StringVar(value=format_time_string(self.settings.sunrise_start))
        self.settings_day_var = tk.StringVar(value=format_time_string(self.settings.day_start))
        self.settings_sunset_var = tk.StringVar(value=format_time_string(self.settings.sunset_start))
        self.settings_night_var = tk.StringVar(value=format_time_string(self.settings.night_start))
        self.settings_snooze_var = tk.StringVar(value=str(self.settings.default_snooze_minutes))

        self.background_canvas: tk.Canvas | None = None
        self.content_shell: ctk.CTkFrame | None = None
        self.header_card: ctk.CTkFrame | None = None
        self.quick_card: ctk.CTkFrame | None = None
        self.filter_card: ctk.CTkFrame | None = None
        self.footer_frame: ctk.CTkFrame | None = None
        self.phase_pill: ctk.CTkLabel | None = None
        self.next_transition_label: ctk.CTkLabel | None = None
        self.quick_entry: ctk.CTkEntry | None = None
        self.quick_due_entry: ctk.CTkEntry | None = None
        self.status_segmented: ctk.CTkSegmentedButton | None = None
        self.tag_filter_frame: ctk.CTkFrame | None = None
        self.task_count_label: ctk.CTkLabel | None = None
        self.tasks_frame: ctk.CTkScrollableFrame | None = None

        self.flyout_panel: ctk.CTkFrame | None = None
        self.flyout_title_label: ctk.CTkLabel | None = None
        self.task_panel: ctk.CTkScrollableFrame | None = None
        self.settings_panel: ctk.CTkScrollableFrame | None = None
        self.editor_tag_choice_frame: ctk.CTkFrame | None = None
        self.settings_tag_manage_frame: ctk.CTkFrame | None = None
        self.editor_weekly_frame: ctk.CTkFrame | None = None
        self.editor_monthly_frame: ctk.CTkFrame | None = None
        self.editor_end_detail_frame: ctk.CTkFrame | None = None
        self.editor_month_day_entry: ctk.CTkEntry | None = None
        self.editor_month_week_menu: ctk.CTkOptionMenu | None = None
        self.editor_month_weekday_menu: ctk.CTkOptionMenu | None = None
        self.editor_end_until_entry: ctk.CTkEntry | None = None
        self.editor_end_count_entry: ctk.CTkEntry | None = None
        self.settings_manual_phase_menu: ctk.CTkOptionMenu | None = None

        self._build_ui()
        self._sync_autostart_from_settings()
        self._update_theme_labels()
        self._apply_palette(self.palette, redraw_only=False)
        self.refresh_filter_tags()
        self.refresh_tasks(animated=False)

        self.bind("<Configure>", self._on_window_configure)
        self.after(250, self._apply_system_material)
        self.after(300, self._process_events)
        self.after(1000, self._poll_reminders)
        self.after(1500, self._tick_theme_phase)

    def _initial_geometry(self) -> str:
        if self.settings.window_position:
            return f"{WINDOW_SIZE}{self.settings.window_position}"
        return WINDOW_SIZE

    def _scaled(self, value: int) -> int:
        return int(round(value * self._get_window_scaling()))

    def _shell_pixels(self) -> int:
        if self.content_shell is not None:
            return self.content_shell.winfo_reqwidth()
        return self._scaled(self.shell_width)

    def _flyout_pixels(self) -> int:
        if self.flyout_panel is not None:
            return self.flyout_panel.winfo_reqwidth()
        return self._scaled(self.flyout_width)

    def _window_width_for_state(self, expanded: bool) -> int:
        left_margin = self._scaled(self.shell_margin)
        right_margin = self._scaled(self.shell_margin)
        shell_width = self._shell_pixels()
        if not expanded:
            width_pixels = left_margin + shell_width + right_margin
        else:
            width_pixels = left_margin + shell_width + self._scaled(self.flyout_gap) + self._flyout_pixels() + right_margin
        return int(round(width_pixels / self._get_window_scaling()))

    def _build_ui(self) -> None:
        self.background_canvas = tk.Canvas(self, highlightthickness=0, bd=0)
        self.background_canvas.place(x=0, y=0, relwidth=1, relheight=1)

        self.content_shell = ctk.CTkFrame(self, corner_radius=28, border_width=1, width=self.shell_width, height=self.shell_height)
        self.content_shell.place(x=self._scaled(self.shell_margin), y=self._scaled(self.shell_margin))
        self.content_shell.grid_columnconfigure(0, weight=1)
        self.content_shell.grid_rowconfigure(3, weight=1)

        self.header_card = ctk.CTkFrame(self.content_shell, corner_radius=24, border_width=1)
        self.header_card.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 10))
        self.header_card.grid_columnconfigure(0, weight=1)

        header_top = ctk.CTkFrame(self.header_card, fg_color="transparent")
        header_top.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        header_top.grid_columnconfigure(1, weight=1)

        self.phase_pill = ctk.CTkLabel(header_top, textvariable=self.phase_label_var, corner_radius=999, padx=12, pady=6)
        self.phase_pill.grid(row=0, column=0, sticky="w")

        ctk.CTkButton(header_top, text="设置", width=70, command=self.open_settings_panel).grid(row=0, column=2, sticky="e")

        ctk.CTkLabel(
            self.header_card,
            text=APP_NAME,
            font=ctk.CTkFont(size=26, weight="bold"),
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=18)
        ctk.CTkLabel(
            self.header_card,
            text="像 Windows 11 小组件一样轻、稳、自然地提醒你。",
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=18, pady=(4, 4))

        self.next_transition_label = ctk.CTkLabel(self.header_card, textvariable=self.next_transition_var, anchor="w")
        self.next_transition_label.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 16))

        self.quick_card = ctk.CTkFrame(self.content_shell, corner_radius=22, border_width=1)
        self.quick_card.grid(row=1, column=0, sticky="ew", padx=16, pady=10)
        self.quick_card.grid_columnconfigure(0, weight=1)
        self.quick_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self.quick_card, text="快速新增", font=ctk.CTkFont(size=17, weight="bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(14, 8)
        )
        self.quick_entry = ctk.CTkEntry(
            self.quick_card,
            textvariable=self.quick_title_var,
            placeholder_text="写下现在最想完成的一件事",
            height=38,
        )
        self.quick_entry.grid(row=1, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 10))

        self.quick_due_entry = ctk.CTkEntry(
            self.quick_card,
            textvariable=self.quick_due_var,
            placeholder_text="YYYY-MM-DD HH:MM",
            height=36,
        )
        self.quick_due_entry.grid(row=2, column=0, sticky="ew", padx=(16, 8), pady=(0, 14))
        action_row = ctk.CTkFrame(self.quick_card, fg_color="transparent")
        action_row.grid(row=2, column=1, sticky="e", padx=(8, 16), pady=(0, 14))
        ctk.CTkButton(action_row, text="详情", width=68, fg_color="transparent", border_width=1, command=self.open_new_task_panel).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(action_row, text="添加", width=74, command=self.add_quick_task).pack(side="left")

        self.filter_card = ctk.CTkFrame(self.content_shell, corner_radius=22, border_width=1)
        self.filter_card.grid(row=2, column=0, sticky="ew", padx=16, pady=10)
        self.filter_card.grid_columnconfigure(0, weight=1)

        filter_top = ctk.CTkFrame(self.filter_card, fg_color="transparent")
        filter_top.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 10))
        filter_top.grid_columnconfigure(0, weight=1)

        self.task_count_label = ctk.CTkLabel(filter_top, text="", font=ctk.CTkFont(size=14, weight="bold"), anchor="w")
        self.task_count_label.grid(row=0, column=0, sticky="w")
        ctk.CTkButton(filter_top, text="清空标签", width=82, fg_color="transparent", border_width=1, command=self.clear_tag_filter).grid(
            row=0, column=1, sticky="e"
        )

        self.status_segmented = ctk.CTkSegmentedButton(
            self.filter_card,
            values=[label for _, label in STATUS_FILTERS],
            command=self.change_status_filter,
            height=34,
        )
        self.status_segmented.grid(row=1, column=0, sticky="ew", padx=16)
        self.status_segmented.set(dict(STATUS_FILTERS)[self.status_filter] if self.status_filter in dict(STATUS_FILTERS) else "全部")

        self.tag_filter_frame = ctk.CTkFrame(self.filter_card, fg_color="transparent")
        self.tag_filter_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=(10, 14))

        self.tasks_frame = ctk.CTkScrollableFrame(self.content_shell, corner_radius=24, border_width=1)
        self.tasks_frame.grid(row=3, column=0, sticky="nsew", padx=16, pady=(4, 10))
        self.tasks_frame.grid_columnconfigure(0, weight=1)

        self.footer_frame = ctk.CTkFrame(self.content_shell, fg_color="transparent")
        self.footer_frame.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 16))
        self.footer_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self.footer_frame, textvariable=self.status_message_var, anchor="w").grid(row=0, column=0, sticky="ew")

        self._build_flyout()

    def _build_flyout(self) -> None:
        self.flyout_panel = ctk.CTkFrame(self, corner_radius=24, border_width=1, width=self.flyout_width, height=500)
        self.flyout_panel.place(x=self._scaled(self.window_width + 24), y=self._scaled(18))
        self.flyout_panel.grid_columnconfigure(0, weight=1)
        self.flyout_panel.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self.flyout_panel, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        header.grid_columnconfigure(0, weight=1)
        self.flyout_title_label = ctk.CTkLabel(header, text="新建任务", font=ctk.CTkFont(size=18, weight="bold"), anchor="w")
        self.flyout_title_label.grid(row=0, column=0, sticky="w")
        ctk.CTkButton(header, text="关闭", width=64, fg_color="transparent", border_width=1, command=self.close_flyout).grid(
            row=0, column=1, sticky="e"
        )

        self.task_panel = ctk.CTkScrollableFrame(self.flyout_panel, corner_radius=18)
        self.settings_panel = ctk.CTkScrollableFrame(self.flyout_panel, corner_radius=18)
        self.task_panel.grid_columnconfigure(0, weight=1)
        self.settings_panel.grid_columnconfigure(0, weight=1)

        self._build_task_panel()
        self._build_settings_panel()
        self._show_flyout_mode("task")

    def _build_task_panel(self) -> None:
        assert self.task_panel is not None
        ctk.CTkLabel(self.task_panel, text="标题", anchor="w").grid(row=0, column=0, sticky="w", padx=12, pady=(10, 6))
        ctk.CTkEntry(self.task_panel, textvariable=self.editor_title_var, height=38).grid(
            row=1, column=0, sticky="ew", padx=12
        )

        ctk.CTkLabel(self.task_panel, text="截止时间", anchor="w").grid(row=2, column=0, sticky="w", padx=12, pady=(14, 6))
        ctk.CTkEntry(self.task_panel, textvariable=self.editor_due_var, height=38).grid(
            row=3, column=0, sticky="ew", padx=12
        )

        ctk.CTkLabel(self.task_panel, text="标签", anchor="w").grid(row=4, column=0, sticky="w", padx=12, pady=(14, 6))
        tag_creator = ctk.CTkFrame(self.task_panel, fg_color="transparent")
        tag_creator.grid(row=5, column=0, sticky="ew", padx=12)
        tag_creator.grid_columnconfigure(0, weight=1)
        ctk.CTkEntry(tag_creator, textvariable=self.editor_tag_name_var, placeholder_text="创建新标签").grid(
            row=0, column=0, sticky="ew", padx=(0, 8)
        )
        ctk.CTkButton(tag_creator, text="添加标签", width=84, command=self.add_tag_from_editor).grid(row=0, column=1, sticky="e")

        self.editor_tag_choice_frame = ctk.CTkFrame(self.task_panel, fg_color="transparent")
        self.editor_tag_choice_frame.grid(row=6, column=0, sticky="ew", padx=12, pady=(10, 6))

        ctk.CTkLabel(self.task_panel, text="重复规则", anchor="w").grid(row=7, column=0, sticky="w", padx=12, pady=(14, 6))
        recurrence_top = ctk.CTkFrame(self.task_panel, fg_color="transparent")
        recurrence_top.grid(row=8, column=0, sticky="ew", padx=12)
        recurrence_top.grid_columnconfigure(1, weight=1)
        ctk.CTkOptionMenu(
            recurrence_top,
            values=[label for _, label in RECURRENCE_FREQUENCY_OPTIONS],
            variable=self.editor_frequency_var,
            command=lambda _: self._refresh_recurrence_controls(),
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkEntry(recurrence_top, textvariable=self.editor_interval_var, width=68).grid(row=0, column=1, sticky="w", padx=(10, 0))
        ctk.CTkLabel(recurrence_top, text="间隔").grid(row=0, column=2, sticky="w", padx=(8, 0))

        self.editor_weekly_frame = ctk.CTkFrame(self.task_panel, fg_color="transparent")
        self.editor_weekly_frame.grid(row=9, column=0, sticky="ew", padx=12, pady=(10, 0))
        for index, (_, label) in enumerate(WEEKDAY_OPTIONS):
            ctk.CTkCheckBox(
                self.editor_weekly_frame,
                text=label,
                variable=self.editor_weekday_vars[index],
                width=44,
            ).grid(row=0, column=index, padx=(0, 6), pady=4)

        self.editor_monthly_frame = ctk.CTkFrame(self.task_panel, fg_color="transparent")
        self.editor_monthly_frame.grid(row=10, column=0, sticky="ew", padx=12, pady=(10, 0))
        self.editor_monthly_frame.grid_columnconfigure(1, weight=1)
        ctk.CTkOptionMenu(
            self.editor_monthly_frame,
            values=[label for _, label in RECURRENCE_MONTH_MODE_OPTIONS],
            variable=self.editor_month_mode_var,
            command=lambda _: self._refresh_recurrence_controls(),
        ).grid(row=0, column=0, sticky="w")
        self.editor_month_day_entry = ctk.CTkEntry(self.editor_monthly_frame, textvariable=self.editor_month_day_var, width=72)
        self.editor_month_day_entry.grid(
            row=0, column=1, sticky="w", padx=(8, 0)
        )
        self.editor_month_week_menu = ctk.CTkOptionMenu(
            self.editor_monthly_frame,
            values=[label for _, label in MONTHLY_WEEK_OPTIONS],
            variable=self.editor_month_week_var,
        )
        self.editor_month_week_menu.grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.editor_month_weekday_menu = ctk.CTkOptionMenu(
            self.editor_monthly_frame,
            values=[label for _, label in WEEKDAY_OPTIONS],
            variable=self.editor_month_weekday_var,
        )
        self.editor_month_weekday_menu.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(10, 0))

        ctk.CTkLabel(self.task_panel, text="结束条件", anchor="w").grid(row=11, column=0, sticky="w", padx=12, pady=(14, 6))
        end_frame = ctk.CTkFrame(self.task_panel, fg_color="transparent")
        end_frame.grid(row=12, column=0, sticky="ew", padx=12)
        ctk.CTkOptionMenu(
            end_frame,
            values=[label for _, label in RECURRENCE_END_OPTIONS],
            variable=self.editor_end_kind_var,
            command=lambda _: self._refresh_recurrence_controls(),
        ).grid(row=0, column=0, sticky="w")

        self.editor_end_detail_frame = ctk.CTkFrame(self.task_panel, fg_color="transparent")
        self.editor_end_detail_frame.grid(row=13, column=0, sticky="ew", padx=12, pady=(10, 0))
        self.editor_end_until_entry = ctk.CTkEntry(
            self.editor_end_detail_frame,
            textvariable=self.editor_until_var,
            placeholder_text="YYYY-MM-DD HH:MM",
        )
        self.editor_end_until_entry.grid(row=0, column=0, sticky="ew")
        self.editor_end_count_entry = ctk.CTkEntry(self.editor_end_detail_frame, textvariable=self.editor_count_var, width=90)
        self.editor_end_count_entry.grid(row=0, column=1, sticky="w", padx=(10, 0))

        button_row = ctk.CTkFrame(self.task_panel, fg_color="transparent")
        button_row.grid(row=14, column=0, sticky="ew", padx=12, pady=(18, 10))
        button_row.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(button_row, text="保存任务", command=self.save_editor_task).grid(row=0, column=0, sticky="ew")

    def _build_settings_panel(self) -> None:
        assert self.settings_panel is not None
        row = 0
        ctk.CTkLabel(self.settings_panel, text="显示与提醒", font=ctk.CTkFont(size=17, weight="bold"), anchor="w").grid(
            row=row, column=0, sticky="w", padx=12, pady=(10, 8)
        )
        row += 1
        ctk.CTkSwitch(self.settings_panel, text="开机启动", variable=self.settings_autostart_var).grid(
            row=row, column=0, sticky="w", padx=12, pady=4
        )
        row += 1
        ctk.CTkSwitch(self.settings_panel, text="窗口置顶", variable=self.settings_topmost_var).grid(
            row=row, column=0, sticky="w", padx=12, pady=4
        )
        row += 1
        ctk.CTkSwitch(self.settings_panel, text="降低动画", variable=self.settings_reduce_motion_var).grid(
            row=row, column=0, sticky="w", padx=12, pady=4
        )
        row += 1

        snooze_row = ctk.CTkFrame(self.settings_panel, fg_color="transparent")
        snooze_row.grid(row=row, column=0, sticky="ew", padx=12, pady=(8, 0))
        snooze_row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(snooze_row, text="默认贪睡").grid(row=0, column=0, sticky="w")
        ctk.CTkEntry(snooze_row, textvariable=self.settings_snooze_var, width=80).grid(row=0, column=1, sticky="w", padx=(8, 0))
        ctk.CTkLabel(snooze_row, text="分钟").grid(row=0, column=2, sticky="w", padx=(8, 0))
        row += 1

        ctk.CTkLabel(self.settings_panel, text="主题切换", font=ctk.CTkFont(size=17, weight="bold"), anchor="w").grid(
            row=row, column=0, sticky="w", padx=12, pady=(18, 8)
        )
        row += 1
        ctk.CTkOptionMenu(
            self.settings_panel,
            values=["auto", "manual"],
            variable=self.settings_theme_mode_var,
            command=lambda _: self._refresh_theme_setting_visibility(),
        ).grid(row=row, column=0, sticky="w", padx=12)
        row += 1
        self.settings_manual_phase_menu = ctk.CTkOptionMenu(
            self.settings_panel,
            values=[THEME_PHASE_LABELS[phase] for phase in THEME_PHASES],
            variable=self.settings_manual_phase_var,
        )
        self.settings_manual_phase_menu.grid(row=row, column=0, sticky="w", padx=12, pady=(10, 0))
        row += 1

        for label_text, variable in (
            ("日出开始", self.settings_sunrise_var),
            ("白天开始", self.settings_day_var),
            ("日落开始", self.settings_sunset_var),
            ("夜间开始", self.settings_night_var),
        ):
            time_row = ctk.CTkFrame(self.settings_panel, fg_color="transparent")
            time_row.grid(row=row, column=0, sticky="ew", padx=12, pady=(10, 0))
            time_row.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(time_row, text=label_text).grid(row=0, column=0, sticky="w")
            ctk.CTkEntry(time_row, textvariable=variable, width=94).grid(row=0, column=1, sticky="w", padx=(10, 0))
            row += 1

        ctk.CTkLabel(self.settings_panel, text="标签管理", font=ctk.CTkFont(size=17, weight="bold"), anchor="w").grid(
            row=row, column=0, sticky="w", padx=12, pady=(18, 8)
        )
        row += 1
        self.settings_tag_manage_frame = ctk.CTkFrame(self.settings_panel, fg_color="transparent")
        self.settings_tag_manage_frame.grid(row=row, column=0, sticky="ew", padx=12)
        self.settings_tag_manage_frame.grid_columnconfigure(0, weight=1)
        row += 1

        ctk.CTkButton(self.settings_panel, text="保存设置", command=self.save_settings_panel).grid(
            row=row, column=0, sticky="ew", padx=12, pady=(18, 12)
        )

    def _on_window_configure(self, event) -> None:
        _ = event
        self._schedule_window_surface_refresh()

    def _schedule_window_surface_refresh(self) -> None:
        if self._configure_redraw_job is not None:
            try:
                self.after_cancel(self._configure_redraw_job)
            except Exception:
                pass
        self._configure_redraw_job = self.after(16, self._refresh_window_surface)

    def _refresh_window_surface(self) -> None:
        self._configure_redraw_job = None
        if self.content_shell is not None:
            self.content_shell.place_configure(
                x=self._scaled(self.shell_margin),
                y=self._scaled(self.shell_margin),
            )
        self._draw_background(self.palette)
        self._position_flyout(immediate=True)

    def _draw_background(self, palette: ThemePalette) -> None:
        if self.background_canvas is None:
            return

        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        self.background_canvas.delete("all")

        for index in range(height):
            progress = index / max(1, height - 1)
            color = self.theme_controller.blended_palette(palette, palette, progress).background_top
            if palette.background_top != palette.background_bottom:
                from .utils import blend_hex

                color = blend_hex(palette.background_top, palette.background_bottom, progress)
            self.background_canvas.create_line(0, index, width, index, fill=color)

        self.background_canvas.create_oval(
            width * 0.45,
            height * -0.05,
            width * 1.08,
            height * 0.55,
            fill=palette.glow,
            outline="",
        )
        self.background_canvas.create_oval(
            width * -0.25,
            height * 0.55,
            width * 0.35,
            height * 1.15,
            fill=palette.glow,
            outline="",
        )

    def _apply_palette(self, palette: ThemePalette, redraw_only: bool) -> None:
        self.palette = palette
        self.configure(fg_color=palette.background_bottom)
        self._draw_background(palette)

        widgets = [
            self.content_shell,
            self.header_card,
            self.quick_card,
            self.filter_card,
            self.tasks_frame,
            self.flyout_panel,
            self.task_panel,
            self.settings_panel,
        ]
        for widget in widgets:
            if widget is None:
                continue
            widget.configure(fg_color=palette.shell if widget in (self.content_shell, self.flyout_panel) else palette.surface)
            if hasattr(widget, "configure"):
                try:
                    widget.configure(border_color=palette.shell_border)
                except Exception:
                    pass

        for widget in (self.header_card, self.quick_card, self.filter_card, self.tasks_frame, self.task_panel, self.settings_panel):
            if widget is not None:
                widget.configure(fg_color=palette.surface, border_color=palette.shell_border)

        if self.phase_pill is not None:
            self.phase_pill.configure(fg_color=palette.accent_soft, text_color=palette.accent_text)
        if self.next_transition_label is not None:
            self.next_transition_label.configure(text_color=palette.muted)
        if self.task_count_label is not None:
            self.task_count_label.configure(text_color=palette.text)
        if self.status_segmented is not None:
            self.status_segmented.configure(
                fg_color=palette.chip,
                selected_color=palette.accent,
                selected_hover_color=palette.accent,
                unselected_color=palette.chip,
                unselected_hover_color=palette.chip_active,
                text_color=palette.chip_text,
            )

        for entry in (self.quick_entry, self.quick_due_entry):
            if entry is not None:
                entry.configure(fg_color=palette.input_bg, border_color=palette.shell_border, text_color=palette.text)

        if redraw_only:
            return

        self._update_theme_labels()
        self.refresh_filter_tags()
        self.refresh_settings_tags()
        self.refresh_tasks(animated=False)
        self._apply_system_material()

    def _update_theme_labels(self) -> None:
        self.phase_label_var.set(THEME_PHASE_LABELS[self.current_theme_phase])
        self.next_transition_var.set(self.theme_controller.transition_label())

    def _transition_to_active_theme(self, force: bool = False) -> None:
        target_phase = self.theme_controller.active_phase()
        if target_phase == self.current_theme_phase and not force:
            self._update_theme_labels()
            return

        start = self.palette
        target = self.theme_controller.palette(target_phase)

        def finish() -> None:
            self.current_theme_phase = target_phase
            self._apply_palette(target, redraw_only=False)

        self.motion.animate(
            240,
            lambda progress: self._apply_palette(self.theme_controller.blended_palette(start, target, progress), redraw_only=True),
            finish,
            key="theme_transition",
        )

    def _apply_system_material(self) -> None:
        self.window_styler.apply(self, self.palette)

    def _tick_theme_phase(self) -> None:
        if not self.is_quitting:
            self._transition_to_active_theme()
            self.after(30000, self._tick_theme_phase)

    def _sync_autostart_from_settings(self) -> None:
        self.autostart.set_enabled(self.settings.autostart_enabled)

    def _set_status(self, message: str) -> None:
        self.current_message = message
        self.status_message_var.set(message)

    def change_status_filter(self, label: str) -> None:
        mapping = {display: key for key, display in STATUS_FILTERS}
        self.status_filter = mapping.get(label, "all")
        self.refresh_tasks()

    def clear_tag_filter(self) -> None:
        self.selected_filter_tag_ids.clear()
        self.refresh_filter_tags()
        self.refresh_tasks()

    def refresh_filter_tags(self) -> None:
        if self.tag_filter_frame is None:
            return

        for child in self.tag_filter_frame.winfo_children():
            child.destroy()

        self.filter_tag_buttons.clear()
        tags = self.repository.list_tags()
        if not tags:
            ctk.CTkLabel(self.tag_filter_frame, text="还没有标签，点“详情”或“设置”里创建。").grid(
                row=0, column=0, sticky="w", padx=6, pady=4
            )
            return

        row = 0
        column = 0
        for tag in tags:
            button = ctk.CTkButton(
                self.tag_filter_frame,
                text=tag.name,
                height=30,
                corner_radius=999,
                border_width=1,
                width=max(64, len(tag.name) * 18),
                command=lambda tag_id=tag.id: self.toggle_filter_tag(tag_id),
            )
            button.grid(row=row, column=column, padx=4, pady=4, sticky="w")
            self.filter_tag_buttons[tag.id] = button
            column += 1
            if column >= 3:
                row += 1
                column = 0
        self._style_filter_tag_buttons(tags)

    def _style_filter_tag_buttons(self, tags: list[Tag]) -> None:
        for tag in tags:
            button = self.filter_tag_buttons.get(tag.id)
            if button is None:
                continue
            fg, hover, text_color = self._tag_colors(tag.color_token, active=tag.id in self.selected_filter_tag_ids)
            button.configure(
                fg_color=fg,
                hover_color=hover,
                border_color=self.palette.shell_border,
                text_color=text_color,
            )

    def toggle_filter_tag(self, tag_id: int) -> None:
        if tag_id in self.selected_filter_tag_ids:
            self.selected_filter_tag_ids.remove(tag_id)
        else:
            self.selected_filter_tag_ids.add(tag_id)
        self.refresh_filter_tags()
        self.refresh_tasks()

    def add_quick_task(self) -> None:
        title = self.quick_title_var.get().strip()
        if not title:
            messagebox.showwarning("提示", "先写一个任务标题。", parent=self)
            return

        try:
            due_at = parse_user_datetime(self.quick_due_var.get())
        except ValueError:
            messagebox.showwarning("提示", "截止时间格式请使用 YYYY-MM-DD HH:MM。", parent=self)
            return

        self.repository.save_task(TaskDraft(title=title, due_at=due_at))
        self.quick_title_var.set("")
        self.quick_due_var.set(format_input_datetime(default_due_datetime()))
        self.refresh_tasks()
        self._set_status("任务已加入小组件。")
        if self.quick_entry is not None:
            self.quick_entry.focus_set()

    def open_new_task_panel(self) -> None:
        self.editing_task_id = None
        self.editor_title_var.set(self.quick_title_var.get().strip())
        self.editor_due_var.set(self.quick_due_var.get().strip() or format_input_datetime(default_due_datetime()))
        self.editor_selected_tag_ids.clear()
        self._reset_recurrence_form()
        self.refresh_editor_tags()
        self._show_flyout_mode("task")
        self._set_flyout_title("新建任务")
        self.open_flyout()

    def open_task_editor(self, task: Task) -> None:
        self.editing_task_id = task.id
        self.editor_title_var.set(task.title)
        self.editor_due_var.set(format_input_datetime(task.due_at))
        self.editor_selected_tag_ids = set(task.tag_ids)
        self._load_recurrence(task)
        self.refresh_editor_tags()
        self._show_flyout_mode("task")
        self._set_flyout_title("编辑任务")
        self.open_flyout()

    def _set_flyout_title(self, title: str) -> None:
        if self.flyout_title_label is not None:
            self.flyout_title_label.configure(text=title)

    def _load_recurrence(self, task: Task) -> None:
        self._reset_recurrence_form()
        rule = task.recurrence_rule
        if rule is None:
            self._refresh_recurrence_controls()
            return

        self.editor_frequency_var.set(dict(RECURRENCE_FREQUENCY_OPTIONS)[rule.frequency])
        self.editor_interval_var.set(str(rule.interval_value))
        for index, variable in self.editor_weekday_vars.items():
            variable.set(index in rule.weekdays)
        self.editor_month_mode_var.set(dict(RECURRENCE_MONTH_MODE_OPTIONS)[rule.month_mode])
        self.editor_month_day_var.set(str(rule.month_day or task.due_at.day))
        self.editor_month_week_var.set(dict(MONTHLY_WEEK_OPTIONS)[rule.week_of_month if rule.week_of_month is not None else 1])
        self.editor_month_weekday_var.set(dict(WEEKDAY_OPTIONS)[rule.weekday if rule.weekday is not None else task.due_at.weekday()])
        self.editor_end_kind_var.set(dict(RECURRENCE_END_OPTIONS)[rule.end_kind])
        self.editor_until_var.set(format_input_datetime(rule.until_at) if rule.until_at else "")
        self.editor_count_var.set(str(rule.occurrence_limit or 5))
        self._refresh_recurrence_controls()

    def _reset_recurrence_form(self) -> None:
        self.editor_frequency_var.set("不重复")
        self.editor_interval_var.set("1")
        self.editor_month_mode_var.set("按日期")
        self.editor_month_day_var.set("1")
        self.editor_month_week_var.set("第 1 周")
        self.editor_month_weekday_var.set("一")
        self.editor_end_kind_var.set("永不结束")
        self.editor_until_var.set("")
        self.editor_count_var.set("5")
        for index, variable in self.editor_weekday_vars.items():
            variable.set(index == datetime.now().weekday())
        self._refresh_recurrence_controls()

    def _refresh_recurrence_controls(self) -> None:
        if (
            self.editor_weekly_frame is None
            or self.editor_monthly_frame is None
            or self.editor_end_detail_frame is None
            or self.editor_month_day_entry is None
            or self.editor_month_week_menu is None
            or self.editor_month_weekday_menu is None
            or self.editor_end_until_entry is None
            or self.editor_end_count_entry is None
        ):
            return

        frequency_key = {label: key for key, label in RECURRENCE_FREQUENCY_OPTIONS}.get(self.editor_frequency_var.get(), "none")
        if frequency_key == "weekly":
            self.editor_weekly_frame.grid()
        else:
            self.editor_weekly_frame.grid_remove()

        if frequency_key == "monthly":
            self.editor_monthly_frame.grid()
            if self.editor_month_mode_var.get() == "按日期":
                self.editor_month_day_entry.grid()
                self.editor_month_week_menu.grid_remove()
                self.editor_month_weekday_menu.grid_remove()
            else:
                self.editor_month_day_entry.grid_remove()
                self.editor_month_week_menu.grid()
                self.editor_month_weekday_menu.grid()
        else:
            self.editor_monthly_frame.grid_remove()

        end_key = {label: key for key, label in RECURRENCE_END_OPTIONS}.get(self.editor_end_kind_var.get(), "never")
        if end_key == "never":
            self.editor_end_detail_frame.grid_remove()
        else:
            self.editor_end_detail_frame.grid()
            if end_key == "until":
                self.editor_end_until_entry.grid(row=0, column=0, sticky="ew")
                self.editor_end_count_entry.grid_remove()
            else:
                self.editor_end_until_entry.grid_remove()
                self.editor_end_count_entry.grid(row=0, column=0, sticky="w")

    def refresh_editor_tags(self) -> None:
        if self.editor_tag_choice_frame is None:
            return

        for child in self.editor_tag_choice_frame.winfo_children():
            child.destroy()
        self.editor_tag_buttons.clear()

        tags = self.repository.list_tags()
        if not tags:
            ctk.CTkLabel(self.editor_tag_choice_frame, text="还没有标签，可以先新建一个。").grid(row=0, column=0, sticky="w")
            return

        row = 0
        column = 0
        for tag in tags:
            button = ctk.CTkButton(
                self.editor_tag_choice_frame,
                text=tag.name,
                height=30,
                corner_radius=999,
                width=max(70, len(tag.name) * 18),
                border_width=1,
                command=lambda tag_id=tag.id: self.toggle_editor_tag(tag_id),
            )
            button.grid(row=row, column=column, padx=4, pady=4, sticky="w")
            self.editor_tag_buttons[tag.id] = button
            column += 1
            if column >= 3:
                row += 1
                column = 0

        for tag in tags:
            button = self.editor_tag_buttons[tag.id]
            fg, hover, text_color = self._tag_colors(tag.color_token, active=tag.id in self.editor_selected_tag_ids)
            button.configure(
                fg_color=fg,
                hover_color=hover,
                border_color=self.palette.shell_border,
                text_color=text_color,
            )

    def toggle_editor_tag(self, tag_id: int) -> None:
        if tag_id in self.editor_selected_tag_ids:
            self.editor_selected_tag_ids.remove(tag_id)
        else:
            self.editor_selected_tag_ids.add(tag_id)
        self.refresh_editor_tags()

    def add_tag_from_editor(self) -> None:
        name = self.editor_tag_name_var.get().strip()
        if not name:
            return
        tag = self.repository.create_or_get_tag(name)
        self.editor_selected_tag_ids.add(tag.id)
        self.editor_tag_name_var.set("")
        self.refresh_filter_tags()
        self.refresh_editor_tags()
        self.refresh_settings_tags()

    def _draft_from_editor(self) -> TaskDraft | None:
        title = self.editor_title_var.get().strip()
        if not title:
            messagebox.showwarning("提示", "任务标题不能为空。", parent=self)
            return None

        try:
            due_at = parse_user_datetime(self.editor_due_var.get())
        except ValueError:
            messagebox.showwarning("提示", "截止时间格式请使用 YYYY-MM-DD HH:MM。", parent=self)
            return None

        recurrence = self._build_recurrence_draft(due_at)
        tags = [tag.name for tag in self.repository.list_tags() if tag.id in self.editor_selected_tag_ids]
        return TaskDraft(title=title, due_at=due_at, tag_names=tuple(tags), recurrence=recurrence)

    def _build_recurrence_draft(self, due_at: datetime) -> RecurrenceRuleDraft | None:
        frequency_key = {label: key for key, label in RECURRENCE_FREQUENCY_OPTIONS}.get(self.editor_frequency_var.get(), "none")
        if frequency_key == "none":
            return None

        try:
            interval_value = max(1, int(self.editor_interval_var.get().strip() or "1"))
        except ValueError:
            messagebox.showwarning("提示", "重复间隔需要是数字。", parent=self)
            return None

        weekdays: tuple[int, ...] = ()
        month_day: int | None = None
        week_of_month: int | None = None
        weekday: int | None = None
        month_mode_key = {label: key for key, label in RECURRENCE_MONTH_MODE_OPTIONS}.get(self.editor_month_mode_var.get(), "day_of_month")

        if frequency_key == "weekly":
            selected = tuple(index for index, variable in self.editor_weekday_vars.items() if variable.get())
            weekdays = selected or (due_at.weekday(),)

        if frequency_key == "monthly":
            if month_mode_key == "day_of_month":
                try:
                    month_day = max(1, min(31, int(self.editor_month_day_var.get().strip() or str(due_at.day))))
                except ValueError:
                    messagebox.showwarning("提示", "每月日期需要是 1 到 31。", parent=self)
                    return None
            else:
                week_of_month = {label: key for key, label in MONTHLY_WEEK_OPTIONS}.get(self.editor_month_week_var.get(), 1)
                weekday = {label: key for key, label in WEEKDAY_OPTIONS}.get(self.editor_month_weekday_var.get(), due_at.weekday())

        end_key = {label: key for key, label in RECURRENCE_END_OPTIONS}.get(self.editor_end_kind_var.get(), "never")
        until_at = None
        occurrence_limit = None
        if end_key == "until":
            try:
                until_at = parse_user_datetime(self.editor_until_var.get())
            except ValueError:
                messagebox.showwarning("提示", "结束日期格式请使用 YYYY-MM-DD HH:MM。", parent=self)
                return None
        elif end_key == "count":
            try:
                occurrence_limit = max(1, int(self.editor_count_var.get().strip()))
            except ValueError:
                messagebox.showwarning("提示", "结束次数需要是正整数。", parent=self)
                return None

        return RecurrenceRuleDraft(
            frequency=frequency_key,
            interval_value=interval_value,
            weekdays=weekdays,
            month_mode=month_mode_key,
            month_day=month_day,
            week_of_month=week_of_month,
            weekday=weekday,
            end_kind=end_key,
            until_at=until_at,
            occurrence_limit=occurrence_limit,
        )

    def save_editor_task(self) -> None:
        draft = self._draft_from_editor()
        if draft is None:
            return

        self.repository.save_task(draft, self.editing_task_id)
        self.quick_title_var.set("")
        self.quick_due_var.set(format_input_datetime(default_due_datetime()))
        self.close_flyout()
        self.refresh_filter_tags()
        self.refresh_tasks()
        self._set_status("任务已保存，新的节奏也已经生效。")

    def open_settings_panel(self) -> None:
        self.settings_autostart_var.set(self.settings.autostart_enabled)
        self.settings_topmost_var.set(self.settings.always_on_top)
        self.settings_reduce_motion_var.set(self.settings.reduce_motion_enabled)
        self.settings_theme_mode_var.set(self.settings.theme_mode)
        self.settings_manual_phase_var.set(THEME_PHASE_LABELS[self.settings.manual_theme_phase])
        self.settings_sunrise_var.set(format_time_string(self.settings.sunrise_start or DEFAULT_THEME_TIMES["sunrise"]))
        self.settings_day_var.set(format_time_string(self.settings.day_start or DEFAULT_THEME_TIMES["day"]))
        self.settings_sunset_var.set(format_time_string(self.settings.sunset_start or DEFAULT_THEME_TIMES["sunset"]))
        self.settings_night_var.set(format_time_string(self.settings.night_start or DEFAULT_THEME_TIMES["night"]))
        self.settings_snooze_var.set(str(self.settings.default_snooze_minutes))
        self.refresh_settings_tags()
        self._refresh_theme_setting_visibility()
        self._show_flyout_mode("settings")
        self._set_flyout_title("设置")
        self.open_flyout()

    def refresh_settings_tags(self) -> None:
        if self.settings_tag_manage_frame is None:
            return

        for child in self.settings_tag_manage_frame.winfo_children():
            child.destroy()

        tags = self.repository.list_tags()
        if not tags:
            ctk.CTkLabel(self.settings_tag_manage_frame, text="还没有标签。").grid(row=0, column=0, sticky="w")
            return

        for row, tag in enumerate(tags):
            chip_fg, _, chip_text = self._tag_colors(tag.color_token, active=False)
            chip = ctk.CTkLabel(
                self.settings_tag_manage_frame,
                text=tag.name,
                corner_radius=999,
                padx=10,
                pady=4,
                fg_color=chip_fg,
                text_color=chip_text,
            )
            chip.grid(row=row, column=0, sticky="w", pady=4)
            ctk.CTkButton(
                self.settings_tag_manage_frame,
                text="删除标签",
                width=80,
                fg_color="transparent",
                border_width=1,
                command=lambda tag_id=tag.id: self.delete_tag(tag_id),
            ).grid(row=row, column=1, sticky="e", padx=(10, 0), pady=4)

    def delete_tag(self, tag_id: int) -> None:
        tag = self.repository.get_tag(tag_id)
        if tag is None:
            return
        confirmed = messagebox.askyesno("删除标签", f"删除标签“{tag.name}”只会解除关联，不会删除任务。继续吗？", parent=self)
        if not confirmed:
            return
        self.repository.delete_tag(tag_id)
        self.selected_filter_tag_ids.discard(tag_id)
        self.editor_selected_tag_ids.discard(tag_id)
        self.refresh_filter_tags()
        self.refresh_editor_tags()
        self.refresh_settings_tags()
        self.refresh_tasks()
        self._set_status(f"标签“{tag.name}”已删除。")

    def _refresh_theme_setting_visibility(self) -> None:
        if self.settings_manual_phase_menu is None:
            return
        manual_mode = self.settings_theme_mode_var.get() == "manual"
        if manual_mode:
            self.settings_manual_phase_menu.grid()
        else:
            self.settings_manual_phase_menu.grid_remove()

    def save_settings_panel(self) -> None:
        try:
            parse_time_string(self.settings_sunrise_var.get())
            parse_time_string(self.settings_day_var.get())
            parse_time_string(self.settings_sunset_var.get())
            parse_time_string(self.settings_night_var.get())
        except ValueError:
            messagebox.showwarning("提示", "主题时间请使用 HH:MM。", parent=self)
            return

        try:
            snooze_minutes = max(1, int(self.settings_snooze_var.get().strip() or str(DEFAULT_SNOOZE_MINUTES)))
        except ValueError:
            messagebox.showwarning("提示", "默认贪睡分钟数需要是数字。", parent=self)
            return

        self.settings = replace(
            self.settings,
            autostart_enabled=self.settings_autostart_var.get(),
            always_on_top=self.settings_topmost_var.get(),
            reduce_motion_enabled=self.settings_reduce_motion_var.get(),
            theme_mode=self.settings_theme_mode_var.get(),
            manual_theme_phase={label: phase for phase, label in THEME_PHASE_LABELS.items()}.get(
                self.settings_manual_phase_var.get(),
                self.settings.manual_theme_phase,
            ),
            sunrise_start=format_time_string(self.settings_sunrise_var.get()),
            day_start=format_time_string(self.settings_day_var.get()),
            sunset_start=format_time_string(self.settings_sunset_var.get()),
            night_start=format_time_string(self.settings_night_var.get()),
            default_snooze_minutes=snooze_minutes,
        )
        self.repository.save_settings(self.settings)
        self.motion.set_enabled(not self.settings.reduce_motion_enabled)
        self.autostart.set_enabled(self.settings.autostart_enabled)
        self.theme_controller.update_settings(self.settings)
        self.attributes("-topmost", self.settings.always_on_top)
        self._transition_to_active_theme(force=True)
        self._set_status("设置已更新，主题和动画也同步调整好了。")
        self.close_flyout()

    def _show_flyout_mode(self, mode: str) -> None:
        self.flyout_mode = mode
        if self.task_panel is None or self.settings_panel is None:
            return
        if mode == "task":
            self.settings_panel.grid_forget()
            self.task_panel.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        else:
            self.task_panel.grid_forget()
            self.settings_panel.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))

    def open_flyout(self) -> None:
        if self.flyout_visible:
            return
        self.flyout_visible = True
        self._set_window_expanded(True)
        self._position_flyout(immediate=False)

    def close_flyout(self) -> None:
        if not self.flyout_visible:
            return
        self.flyout_visible = False
        self._position_flyout(immediate=False, collapse_after=True)

    def _set_window_expanded(self, expanded: bool) -> None:
        x = self.winfo_x()
        y = self.winfo_y()
        target_width = self._window_width_for_state(expanded)
        self.geometry(f"{target_width}x{self.window_height}+{x}+{y}")

    def _flyout_open_x(self) -> int:
        return self._scaled(self.shell_margin) + self._shell_pixels() + self._scaled(self.flyout_gap)

    def _position_flyout(self, immediate: bool, collapse_after: bool = False) -> None:
        if self.flyout_panel is None:
            return

        width = max(self._scaled(self.window_width), self.winfo_width())
        y = self._scaled(18)
        target_x = self._flyout_open_x() if self.flyout_visible else width + self._scaled(24)
        current_x = self.flyout_panel.winfo_x()
        self.flyout_panel.configure(width=self.flyout_width, height=max(400, self.window_height - 36))
        self.flyout_panel.place_configure(y=y)

        if immediate:
            self.flyout_panel.place_configure(x=target_x)
            if collapse_after:
                self._set_window_expanded(False)
            return

        start_x = current_x if current_x != 1 else width + 24
        delta = target_x - start_x
        def finish() -> None:
            if collapse_after:
                self._set_window_expanded(False)

        self.motion.animate(
            200,
            lambda progress: self.flyout_panel.place_configure(x=int(start_x + delta * progress)),
            complete=finish,
            key="flyout_position",
        )

    def refresh_tasks(self, animated: bool = True) -> None:
        if self.tasks_frame is None:
            return

        self._cancel_task_render_jobs()
        for child in self.tasks_frame.winfo_children():
            child.destroy()

        tasks = self.repository.list_tasks(self.status_filter, tuple(sorted(self.selected_filter_tag_ids)))
        all_tasks = self.repository.list_tasks()
        pending_count = sum(1 for task in all_tasks if not task.is_done)
        done_count = sum(1 for task in all_tasks if task.is_done)
        self.task_count_label.configure(text=f"当前 {len(tasks)} 项 · 待办 {pending_count} · 已完成 {done_count}")

        if not tasks:
            empty = ctk.CTkLabel(
                self.tasks_frame,
                text="当前筛选下还没有任务。\n可以直接快速添加，或点“详情”设置标签和周期。",
                justify="left",
                anchor="w",
            )
            empty.grid(row=0, column=0, sticky="w", padx=16, pady=18)
            return

        if not animated or self.settings.reduce_motion_enabled:
            for index, task in enumerate(tasks):
                self._render_task_card(task, index)
            return

        generation = self._task_render_generation
        for index, task in enumerate(tasks):
            job = self.after(index * 45, self._render_task_card_if_current, task, index, generation)
            self._task_render_job_ids.append(job)

    def _cancel_task_render_jobs(self) -> None:
        self._task_render_generation += 1
        while self._task_render_job_ids:
            job = self._task_render_job_ids.pop()
            try:
                self.after_cancel(job)
            except Exception:
                continue

    def _render_task_card_if_current(self, task: Task, row: int, generation: int) -> None:
        if generation != self._task_render_generation:
            return
        self._render_task_card(task, row)

    def _render_task_card(self, task: Task, row: int) -> None:
        if self.tasks_frame is None:
            return
        if not self.winfo_exists():
            return

        card = ctk.CTkFrame(
            self.tasks_frame,
            corner_radius=22,
            border_width=1,
            border_color=self.palette.shell_border,
            fg_color=self._task_color(task),
        )
        card.grid(row=row, column=0, sticky="ew", padx=8, pady=8)
        card.grid_columnconfigure(2, weight=1)

        indicator = ctk.CTkFrame(card, width=6, corner_radius=999, fg_color=self.palette.accent)
        indicator.grid(row=0, column=0, rowspan=3, sticky="ns", padx=(12, 10), pady=14)

        done_var = tk.BooleanVar(value=task.is_done)
        checkbox = ctk.CTkCheckBox(
            card,
            text="",
            width=24,
            variable=done_var,
            command=lambda task_id=task.id, var=done_var: self.toggle_task_status(task_id, var.get()),
        )
        checkbox.grid(row=0, column=1, sticky="nw", padx=(0, 10), pady=(14, 0))

        title_label = ctk.CTkLabel(
            card,
            text=task.title,
            anchor="w",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=self.palette.text,
            justify="left",
            wraplength=240,
        )
        title_label.grid(row=0, column=2, sticky="ew", padx=(0, 12), pady=(14, 0))

        meta_label = ctk.CTkLabel(
            card,
            text=self._build_task_meta(task),
            anchor="w",
            justify="left",
            text_color=self.palette.muted,
            wraplength=240,
        )
        meta_label.grid(row=1, column=2, sticky="ew", padx=(0, 12), pady=(4, 0))

        chips = ctk.CTkFrame(card, fg_color="transparent")
        chips.grid(row=2, column=2, sticky="ew", padx=(0, 12), pady=(10, 14))
        self._render_task_chips(chips, task)

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=0, column=3, rowspan=3, sticky="ne", padx=(0, 12), pady=12)
        ctk.CTkButton(actions, text="详情", width=60, height=30, fg_color="transparent", border_width=1, command=lambda current=task: self.open_task_editor(current)).pack(
            pady=(0, 6)
        )
        ctk.CTkButton(
            actions,
            text="删除",
            width=60,
            height=30,
            fg_color="#B9505E",
            hover_color="#943C4C",
            command=lambda task_id=task.id: self.delete_task(task_id),
        ).pack()

    def _render_task_chips(self, container: ctk.CTkFrame, task: Task) -> None:
        chip_specs: list[tuple[str, str, str]] = []
        for tag in task.tags:
            chip_fg, _, chip_text = self._tag_colors(tag.color_token, active=False)
            chip_specs.append((tag.name, chip_fg, chip_text))

        if task.recurrence_rule is not None:
            chip_specs.append((describe_recurrence(task.recurrence_rule), self.palette.accent_soft, self.palette.accent_text))

        if task.is_auto_generated:
            chip_specs.append(("自动生成", self.palette.surface_alt, self.palette.muted))

        row = 0
        column = 0
        width_units = 0
        max_units = 28
        for text, fg_color, text_color in chip_specs:
            estimated_units = max(8, len(text) * 2 + 6)
            if column > 0 and width_units + estimated_units > max_units:
                row += 1
                column = 0
                width_units = 0

            chip = ctk.CTkLabel(
                container,
                text=text,
                corner_radius=999,
                padx=10,
                pady=4,
                fg_color=fg_color,
                text_color=text_color,
            )
            chip.grid(row=row, column=column, padx=(0, 6), pady=2, sticky="w")
            width_units += estimated_units
            column += 1

    def _task_color(self, task: Task) -> str:
        if task.is_done:
            return self.palette.done
        if task.due_at <= datetime.now():
            return self.palette.overdue
        if task.snooze_until is not None:
            return self.palette.snoozed
        return self.palette.pending

    def _build_task_meta(self, task: Task) -> str:
        if task.is_done:
            return f"已完成 · 原截止 {format_display_datetime(task.due_at)}"
        if task.due_at <= datetime.now():
            return f"已逾期 {format_timedelta(datetime.now() - task.due_at)} · 截止 {format_display_datetime(task.due_at)}"
        if task.snooze_until is not None:
            return f"贪睡到 {format_display_datetime(task.snooze_until)} · 原截止 {format_display_datetime(task.due_at)}"
        if task.generated_successor_task_id is not None and task.recurrence_rule is not None:
            return f"本轮已完成会续到下一次 · 截止 {format_display_datetime(task.due_at)}"
        return f"截止 {format_display_datetime(task.due_at)}"

    def _tag_colors(self, color_token: str, active: bool) -> tuple[str, str, str]:
        palette_map = {
            "teal": ("#D9F6F1", "#9EEADB", "#1D5E55"),
            "sky": ("#DCEBFF", "#BBD6FF", "#284B79"),
            "amber": ("#FFE9CC", "#FFD39B", "#7A4C12"),
            "rose": ("#FFDDE5", "#FFC0D0", "#7F3650"),
            "violet": ("#E9E0FF", "#D5C3FF", "#533C8A"),
            "lime": ("#E7F7D6", "#CCEEA8", "#456725"),
        }
        base, active_bg, text = palette_map.get(color_token, palette_map["sky"])
        return (active_bg if active else base, self.palette.chip_active if not active else self.palette.accent, text)

    def toggle_task_status(self, task_id: int, done: bool) -> None:
        task = self.repository.set_task_done(task_id, done)
        self.refresh_tasks()
        if task is not None:
            self._set_status(f"任务“{task.title}”已{'完成' if done else '恢复为待办'}。")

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
        self._start_tray()
        self._save_window_position()
        self.withdraw()
        self._set_status("应用已缩到托盘，提醒和主题切换仍会继续。")

    def show_window(self) -> None:
        self.deiconify()
        self.attributes("-topmost", self.settings.always_on_top)
        self.lift()
        self.focus_force()

    def _save_window_position(self) -> None:
        position = f"+{self.winfo_x()}+{self.winfo_y()}"
        self.settings = replace(self.settings, window_position=position)
        self.repository.save_settings(self.settings)

    def _enqueue_toast_action(self, action: str, task_id: int | None) -> None:
        self.event_queue.put(("toast", {"action": action, "task_id": task_id}))

    def _enqueue_tray_action(self, action: str) -> None:
        self.event_queue.put(("tray", action))

    def _process_events(self) -> None:
        try:
            processed = 0
            while processed < 20:
                event_type, payload = self.event_queue.get_nowait()
                if event_type == "toast":
                    self._handle_toast_action(payload)
                elif event_type == "tray":
                    self._handle_tray_action(payload)
                processed += 1
        except Empty:
            pass

        self.after(300, self._process_events)

    def _handle_toast_action(self, payload) -> None:
        action = payload.get("action")
        task_id = payload.get("task_id")

        if action == "open":
            self.show_window()
            self.refresh_tasks(animated=False)
            return

        if task_id is None:
            return

        task = self.repository.get_task(task_id)
        if task is None:
            return

        if action == "complete":
            self.repository.set_task_done(task_id, True)
            self.refresh_tasks(animated=False)
            self._set_status(f"任务“{task.title}”已从提醒里完成。")
            return

        if action == "snooze":
            snooze_until = datetime.now() + timedelta(minutes=self.settings.default_snooze_minutes)
            self.repository.snooze_task(task_id, snooze_until)
            self.refresh_tasks(animated=False)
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
        if self.is_quitting:
            return

        due_tasks = self.repository.due_tasks()
        if due_tasks:
            for task in due_tasks:
                if self.notifier.show_task_due(task, self.settings.default_snooze_minutes):
                    self.repository.mark_notified(task.id)
            self.refresh_tasks(animated=False)

        self.after(self.settings.poll_interval_seconds * 1000, self._poll_reminders)

    def exit_application(self) -> None:
        self.is_quitting = True
        self.motion.cancel_all()
        self._cancel_task_render_jobs()
        if self._configure_redraw_job is not None:
            try:
                self.after_cancel(self._configure_redraw_job)
            except Exception:
                pass
            self._configure_redraw_job = None
        self._save_window_position()
        self.notifier.shutdown()
        self.repository.close()
        if self.tray_started:
            self.tray.stop()
        self.quit()
        self.destroy()


def main() -> None:
    app = TodoWidgetApp()
    app.mainloop()
