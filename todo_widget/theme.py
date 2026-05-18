from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .constants import DEFAULT_THEME_TIMES, THEME_PHASE_LABELS, THEME_PHASES
from .models import AppSettings
from .utils import blend_hex, combine_date_and_time, parse_time_string


@dataclass(frozen=True, slots=True)
class ThemePalette:
    phase: str
    label: str
    background_top: str
    background_bottom: str
    glow: str
    shell: str
    shell_border: str
    surface: str
    surface_alt: str
    text: str
    muted: str
    accent: str
    accent_soft: str
    accent_text: str
    chip: str
    chip_active: str
    chip_text: str
    input_bg: str
    pending: str
    done: str
    overdue: str
    snoozed: str
    shadow: str


PALETTES: dict[str, ThemePalette] = {
    "sunrise": ThemePalette(
        phase="sunrise",
        label="日出",
        background_top="#F7DDB4",
        background_bottom="#F4F0FF",
        glow="#FFD08E",
        shell="#FFF9F2",
        shell_border="#E8D8C8",
        surface="#FFFFFF",
        surface_alt="#FFF3E7",
        text="#3E2B24",
        muted="#8F6E60",
        accent="#D97706",
        accent_soft="#FDE7C5",
        accent_text="#8A4A00",
        chip="#F3E6D8",
        chip_active="#FED7AA",
        chip_text="#6B4E3D",
        input_bg="#FFFDFC",
        pending="#FFF1DE",
        done="#DCF7EC",
        overdue="#FFE1DF",
        snoozed="#E2ECFF",
        shadow="#D8B999",
    ),
    "day": ThemePalette(
        phase="day",
        label="白天",
        background_top="#DFF1FF",
        background_bottom="#EEF7FB",
        glow="#B5E1FF",
        shell="#F9FDFF",
        shell_border="#D4E5F4",
        surface="#FFFFFF",
        surface_alt="#EFF7FB",
        text="#18324B",
        muted="#5F788F",
        accent="#0F7CFF",
        accent_soft="#D8EAFE",
        accent_text="#0B4FAD",
        chip="#EAF3F8",
        chip_active="#D2E7FF",
        chip_text="#315272",
        input_bg="#FBFEFF",
        pending="#EEF5FB",
        done="#DBF5E7",
        overdue="#FFE2E0",
        snoozed="#E0EBFF",
        shadow="#BFD6E8",
    ),
    "sunset": ThemePalette(
        phase="sunset",
        label="日落",
        background_top="#FFD8C4",
        background_bottom="#F2E6FF",
        glow="#FFB28F",
        shell="#FFF8F6",
        shell_border="#E8D7DD",
        surface="#FFFDFC",
        surface_alt="#FFF1EB",
        text="#412C38",
        muted="#856173",
        accent="#E85D3E",
        accent_soft="#FFE0D6",
        accent_text="#A43A22",
        chip="#F6E7EA",
        chip_active="#FFD2C7",
        chip_text="#70495A",
        input_bg="#FFFDFC",
        pending="#FFF1EA",
        done="#E0F4E8",
        overdue="#FFDCDD",
        snoozed="#E6E6FF",
        shadow="#D7B0B6",
    ),
    "night": ThemePalette(
        phase="night",
        label="夜间",
        background_top="#1A2742",
        background_bottom="#0E1526",
        glow="#334A70",
        shell="#13203A",
        shell_border="#274061",
        surface="#1A2946",
        surface_alt="#213457",
        text="#F0F7FF",
        muted="#9AB1CB",
        accent="#7CC8FF",
        accent_soft="#1F3F61",
        accent_text="#D7EEFF",
        chip="#1D3353",
        chip_active="#28507A",
        chip_text="#D9E8FA",
        input_bg="#1A2A47",
        pending="#243552",
        done="#193C36",
        overdue="#4B2B37",
        snoozed="#23385B",
        shadow="#09111E",
    ),
}


class ThemeController:
    def __init__(self, settings: AppSettings) -> None:
        self.settings = settings

    def update_settings(self, settings: AppSettings) -> None:
        self.settings = settings

    def active_phase(self, now: datetime | None = None) -> str:
        if self.settings.theme_mode == "manual":
            return self.settings.manual_theme_phase

        current = now or datetime.now()
        schedule = self._schedule_for_day(current)
        active = "night"
        for phase, starts_at in schedule:
            if current >= starts_at:
                active = phase
        return active

    def palette(self, phase: str | None = None) -> ThemePalette:
        resolved = phase or self.active_phase()
        return PALETTES[resolved]

    def next_transition(self, now: datetime | None = None) -> tuple[str, datetime]:
        current = now or datetime.now()
        schedule = self._schedule_for_day(current)
        for phase, starts_at in schedule:
            if starts_at > current:
                return phase, starts_at

        next_day = current + timedelta(days=1)
        sunrise = combine_date_and_time(next_day.date(), parse_time_string(self.settings.sunrise_start))
        return "sunrise", sunrise

    def transition_label(self, now: datetime | None = None) -> str:
        if self.settings.theme_mode == "manual":
            return f"手动主题 · {THEME_PHASE_LABELS[self.active_phase(now)]}"
        phase, starts_at = self.next_transition(now)
        return f"下一次切换 {starts_at.strftime('%H:%M')} · {THEME_PHASE_LABELS[phase]}"

    def blended_palette(self, start: ThemePalette, end: ThemePalette, progress: float) -> ThemePalette:
        ratio = max(0.0, min(1.0, progress))
        return ThemePalette(
            phase=end.phase if ratio >= 1.0 else start.phase,
            label=end.label if ratio >= 1.0 else start.label,
            background_top=blend_hex(start.background_top, end.background_top, ratio),
            background_bottom=blend_hex(start.background_bottom, end.background_bottom, ratio),
            glow=blend_hex(start.glow, end.glow, ratio),
            shell=blend_hex(start.shell, end.shell, ratio),
            shell_border=blend_hex(start.shell_border, end.shell_border, ratio),
            surface=blend_hex(start.surface, end.surface, ratio),
            surface_alt=blend_hex(start.surface_alt, end.surface_alt, ratio),
            text=blend_hex(start.text, end.text, ratio),
            muted=blend_hex(start.muted, end.muted, ratio),
            accent=blend_hex(start.accent, end.accent, ratio),
            accent_soft=blend_hex(start.accent_soft, end.accent_soft, ratio),
            accent_text=blend_hex(start.accent_text, end.accent_text, ratio),
            chip=blend_hex(start.chip, end.chip, ratio),
            chip_active=blend_hex(start.chip_active, end.chip_active, ratio),
            chip_text=blend_hex(start.chip_text, end.chip_text, ratio),
            input_bg=blend_hex(start.input_bg, end.input_bg, ratio),
            pending=blend_hex(start.pending, end.pending, ratio),
            done=blend_hex(start.done, end.done, ratio),
            overdue=blend_hex(start.overdue, end.overdue, ratio),
            snoozed=blend_hex(start.snoozed, end.snoozed, ratio),
            shadow=blend_hex(start.shadow, end.shadow, ratio),
        )

    def _schedule_for_day(self, current: datetime) -> list[tuple[str, datetime]]:
        return [
            ("sunrise", combine_date_and_time(current.date(), parse_time_string(self.settings.sunrise_start or DEFAULT_THEME_TIMES["sunrise"]))),
            ("day", combine_date_and_time(current.date(), parse_time_string(self.settings.day_start or DEFAULT_THEME_TIMES["day"]))),
            ("sunset", combine_date_and_time(current.date(), parse_time_string(self.settings.sunset_start or DEFAULT_THEME_TIMES["sunset"]))),
            ("night", combine_date_and_time(current.date(), parse_time_string(self.settings.night_start or DEFAULT_THEME_TIMES["night"]))),
        ]
