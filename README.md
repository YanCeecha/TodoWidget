# Todo 悬浮小组件

一个更接近 Windows 11 Widgets 气质的本地 `todo` 小组件，重点是常驻、轻量、自然提醒。

## 当前版本亮点

- Fluent 风格单列小组件界面
- 四段天光主题：`日出 / 白天 / 日落 / 夜间`
- 自然过渡动画，支持 `reduce motion`
- 多标签任务与组合筛选
- 周期任务：每天 / 每周 / 每月 / 结束日期 / 固定次数
- Windows Toast 提醒，支持 `完成 / 贪睡 / 打开应用`
- 关闭窗口后缩到托盘，提醒继续运行
- SQLite 本地存储 + JSON 导出
- Windows 开机自启
- Windows 11 下可选启用系统材质风格，失败时自动降级

## 运行环境

- Windows 10 / 11
- Python 3.11+

## 本地运行

```powershell
py -m pip install -r requirements.txt
py main.py
```

## 打包 EXE

```powershell
.\build.ps1
```

打包结果默认输出到 `dist/TodoWidget/`。

## 使用方式

- 主界面可以直接快速新增任务
- `详情` 面板里可以设置标签和重复规则
- 顶部状态筛选固定为 `全部 / 今天 / 逾期 / 已完成`
- 标签筛选支持多选，多个标签按 `OR` 逻辑匹配
- `设置` 面板里可以调整天光主题时段、动画强度、自启动、置顶和默认贪睡分钟数

## 从旧版本升级

- 已内置数据库迁移，旧任务和旧设置会保留
- 老版本数据库会自动补齐：
  - 标签表
  - 周期规则表
  - 任务扩展字段
  - 新的主题设置项
- 旧任务默认视为：
  - 无标签
  - 非周期任务
  - 自动主题

## 数据位置

默认数据目录：

`%APPDATA%\TodoFloatingWidget`

可通过环境变量覆盖：

- `TODO_WIDGET_HOME`
- `TODO_WIDGET_STARTUP_DIR`

## 测试

```powershell
py -m unittest discover -s tests
```

## 文档

- [设计规范](./docs/design-system.md)
- [使用说明](./docs/user-guide.md)
- [数据模型](./docs/data-model.md)
