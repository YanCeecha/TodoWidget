APP_NAME = "Todo 悬浮小组件"
APP_ID = "YangZiCong.TodoFloatingWidget"
WINDOW_SIZE = "470x680"
DEFAULT_SNOOZE_MINUTES = 10
DEFAULT_POLL_INTERVAL_SECONDS = 30

THEME_PHASES = ("sunrise", "day", "sunset", "night")
THEME_PHASE_LABELS = {
    "sunrise": "日出",
    "day": "白天",
    "sunset": "日落",
    "night": "夜间",
}

DEFAULT_THEME_TIMES = {
    "sunrise": "06:00",
    "day": "08:00",
    "sunset": "17:30",
    "night": "20:00",
}

STATUS_FILTERS = (
    ("all", "全部"),
    ("today", "今天"),
    ("overdue", "逾期"),
    ("done", "已完成"),
)

RECURRENCE_FREQUENCY_OPTIONS = (
    ("none", "不重复"),
    ("daily", "每天"),
    ("weekly", "每周"),
    ("monthly", "每月"),
)

RECURRENCE_END_OPTIONS = (
    ("never", "永不结束"),
    ("until", "截止日期"),
    ("count", "固定次数"),
)

RECURRENCE_MONTH_MODE_OPTIONS = (
    ("day_of_month", "按日期"),
    ("nth_weekday", "按第几周几"),
)

WEEKDAY_OPTIONS = (
    (0, "一"),
    (1, "二"),
    (2, "三"),
    (3, "四"),
    (4, "五"),
    (5, "六"),
    (6, "日"),
)

MONTHLY_WEEK_OPTIONS = (
    (1, "第 1 周"),
    (2, "第 2 周"),
    (3, "第 3 周"),
    (4, "第 4 周"),
    (-1, "最后一周"),
)

TAG_COLOR_TOKENS = ("teal", "sky", "amber", "rose", "violet", "lime")
EXPORT_VERSION = 2
