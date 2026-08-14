# Todo 悬浮小组件（WinUI 3）

一个 Windows 11 玻璃态（Acrylic/Mica）本地待办小组件，C# / WinUI 3 重写版。

> 本版本为 **MVP**：推倒了原 Python + customtkinter 实现，保留核心体验
> （常驻、轻量、自然提醒），砍掉了标签、周期任务、天光主题等扩展功能。

## 功能（MVP）

- **任务增删改查**：标题 + 可选截止时间，完成 / 编辑 / 删除
- **到期 Toast 提醒**：通知内直接「完成 / 贪睡 10 分钟 / 打开应用」
- **托盘常驻**：关闭窗口缩到托盘，提醒不中断；托盘菜单可显示/隐藏、退出
- **SQLite 本地存储**：`%LOCALAPPDATA%\\TodoWidget\\todo.db`
- **Win11 玻璃态**：Mica 材质背景（Win11 Widgets 同款），圆角窗口，跟随系统深浅色

## 技术栈

| 组件 | 选型 |
| --- | --- |
| 语言 / 框架 | C# / WinUI 3（Windows App SDK 2.4） |
| 运行时 | .NET 10（`net10.0-windows10.0.19041.0`） |
| 部署形态 | unpackaged 免安装，WinAppSDK 自包含（`WindowsAppSDKSelfContained`） |
| 存储 | Microsoft.Data.Sqlite |
| 托盘 | H.NotifyIcon.WinUI |
| 通知 | Windows App SDK `AppNotificationManager`（unpackaged 自动注册 AUMID） |

## 环境要求

- Windows 11（玻璃态背景特性依赖 Win11）
- 构建机需要 .NET 10 SDK；运行机需要 .NET 10 运行时（或用 `-SelfContained` 打包）

## 构建

```powershell
# 开发构建（默认 x64）
dotnet build src/TodoWidget/TodoWidget.csproj -c Debug

# 发布到 dist/TodoWidget（框架依赖）
.\build.ps1

# 自包含发布（无需目标机装 .NET 运行时）
.\build.ps1 -SelfContained
```

构建产物为免安装目录：`dist/TodoWidget/TodoWidget.exe`，双击即用。

换架构：`dotnet build -p:Platform=ARM64`（RID 自动跟随）。

## 使用

- 输入框写标题，点「⏰」可设置提醒时间，回车或点「添加」创建任务
- 点任务行右侧 ✎ 编辑、🗑 删除
- 底部切换 进行中 / 已完成 / 全部
- 到期任务弹 Windows Toast：完成 / 贪睡 / 打开应用
- 点窗口右上角 × 关闭 → 缩到托盘继续运行；托盘右键菜单可退出

## 数据

- 数据库：`%LOCALAPPDATA%\\TodoWidget\\todo.db`
- Toast AUMID 在首次启动时自动注册（注册表 + 开始菜单快捷方式）

## 目录结构

```
src/TodoWidget/
├── App.xaml(.cs)          # 应用入口，Toast 回调注册，关窗缩托盘
├── MainWindow.xaml(.cs)   # 主窗口（玻璃态、任务列表、托盘）
├── Models/TodoTask.cs     # 任务模型
├── Services/
│   ├── Database.cs        # SQLite 存储
│   ├── ReminderService.cs # 到期扫描定时器
│   ├── NotificationService.cs # Toast 通知 + 动作处理
│   └── ScreenHelper.cs    # 工作区查询 + DWM 圆角
└── WindowsAppRuntime/     # 从 WinAppSDK 运行时 MSIX 提取的补充 DLL
```

## 已知事项

- 自包含部署下 `AppNotificationManager` 需要的 `Microsoft.WindowsAppRuntime.Insights.Resource.dll`
  不会自动拷贝（WinAppSDK 2.4 部署缺口），已手动随应用分发
- 托盘图标从 `Assets/icon.ico` 直接加载（绕开 ms-appx 解析，unpackaged 下更稳）
- 到期提醒每 20 秒扫描一次；贪睡固定 10 分钟
- 文档：[架构说明](./docs/architecture.md)、[使用说明](./docs/usage.md)
