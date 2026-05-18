# 数据模型

## 概览

当前版本仍使用本地 `SQLite`，但在原始待办模型上增加了标签、周期规则和主题设置。

## 主要实体

### tasks

核心字段：

- `id`
- `title`
- `due_at`
- `status`
- `snooze_until`
- `last_notified_at`
- `recurrence_rule_id`
- `generated_successor_task_id`
- `spawned_from_task_id`
- `is_auto_generated`
- `user_modified_after_generation`
- `created_at`
- `updated_at`

说明：

- `generated_successor_task_id` 用来记录当前周期实例生成的下一条
- `spawned_from_task_id` 用来标记一条任务是从哪一条周期实例生成出来的
- `is_auto_generated` 区分自动生成实例和手工创建实例

### tags

- `id`
- `name`
- `color_token`
- `created_at`
- `updated_at`

### task_tags

任务和标签的多对多关联表：

- `task_id`
- `tag_id`

### recurrence_rules

公开规则字段：

- `id`
- `frequency`
- `interval_value`
- `weekdays_csv`
- `month_mode`
- `month_day`
- `week_of_month`
- `weekday`
- `end_kind`
- `until_at`
- `occurrence_limit`
- `anchor_due_at`

内部维护字段：

- `generated_occurrence_count`
- `created_at`
- `updated_at`

`generated_occurrence_count` 用于保证“固定次数”规则在生成下一实例时可正确停止，也便于回滚刚生成的 successor。

### settings

当前保存的主要设置：

- `autostart_enabled`
- `always_on_top`
- `default_snooze_minutes`
- `poll_interval_seconds`
- `window_position`
- `theme_mode`
- `manual_theme_phase`
- `sunrise_start`
- `day_start`
- `sunset_start`
- `night_start`
- `reduce_motion_enabled`

## 迁移策略

迁移为增量式：

- 保留旧 `tasks` 与 `settings`
- 缺失列使用 `ALTER TABLE` 补齐
- 新增 `tags`、`task_tags`、`recurrence_rules`

旧数据默认解释为：

- 无标签
- 非周期任务
- 自动主题

## 导出 JSON

导出格式当前为 `version = 2`，固定包含：

- `version`
- `exported_at`
- `settings`
- `tasks`
- `tags`
- `task_tags`
- `recurrence_rules`

这样后续如果继续做导入、同步或云备份，就不需要再从代码里猜结构。
