# 架构说明（WinUI 3 版）

## 定位

原 Python 版是「接近 Win11 Widgets 的常驻小组件」。重写为 WinUI 3 后定位不变：
**常驻、轻量、自然提醒**。MVP 只保留核心闭环：

添加任务 → SQLite 持久化 → 定时扫描 → 到期 Toast → 完成/贪睡/打开应用，以及托盘常驻（关窗不退出，通知不中断）。

## 关键设计

### 1. 免安装部署（unpackaged + 自包含）

- `WindowsPackageType=None` + `WindowsAppSDKSelfContained=true`：无需安装 Windows App Runtime，双击 EXE 即用
- 代价：输出目录 ~150MB（WinAppSDK 运行时全量）
- `resources.pri`：unpackaged 应用的资源索引，必须与 EXE 同目录（构建时通过 `ProjectPriFileName=resources.pri` 命名，publish 时显式补拷）

### 2. 玻璃态窗口

- `SystemBackdrop` 使用 `MicaBackdrop`（Win11 Widgets 同款材质，跟随系统深浅色）
- 注意：`DesktopAcrylicBackdrop` 在 WinAppSDK 2.x 自包含部署下不渲染（窗口全透明），故改用 Mica
- 默认外观自动跟随系统深浅色（`RequestedTheme=Default`）
- DWM 圆角（`DWMWA_WINDOW_CORNER_PREFERENCE`）+ 自定义标题栏拖拽区（`SetTitleBar`）
- 窗口固定 400×640，初始悬浮在屏幕右上角

### 3. 通知（unpackaged Toast）

- 使用 Windows App SDK `AppNotificationManager`：`Register()` 自动注册 AUMID（注册表 `HKCU\\Software\\Classes\\AppUserModelId\\<AUMID>` + 开始菜单快捷方式）
- Toast 参数：`id`（任务号）+ `action`（done/snooze/open），点击后通过 `NotificationInvoked` 回调解析，经 `Actioned` 事件路由到主窗口
- 注意：自包含部署缺 `Microsoft.WindowsAppRuntime.Insights.Resource.dll`，已从运行时 MSIX 提取并随应用分发（见 src/TodoWidget/WindowsAppRuntime/）

### 4. 提醒扫描

- `ReminderService`：UI 线程 `DispatcherQueueTimer`，每 20 秒查询到期任务
- 通知去重：`last_notified_at` + `snooze_until` 双字段
  - 已提醒且未贪睡 → 不再提醒
  - 贪睡 → `snooze_until` 到期前不提醒，到期后再提醒
- 贪睡固定 10 分钟（MVP）

### 5. 托盘

- H.NotifyIcon.WinUI `TaskbarIcon`，左键命令显示/隐藏，右键菜单 显示/隐藏、退出
- 关闭窗口：`Window.Closed` 里 `Handled=true` 并 `AppWindow.Hide()`，进程继续
- 退出：`HandleClosedEvents=false` + `Dispose()` + `Close()`
- 图标用 `System.Drawing.Icon` 从 `Assets/icon.ico` 直接加载（`IconSource` 走 ms-appx 解析，unpackaged 下不可靠，曾导致启动崩溃）

### 6. 数据

- SQLite 单表 `tasks`：id / title / due_at / status / snooze_until / last_notified_at / created_at / updated_at
- 时间为 ISO8601 字符串（`o` 格式），便于字典序比较
- 每次操作独立连接，天然线程安全（MVP 够用）

## 与原版的差异

| 项目 | 原版（Python） | 新版（MVP） |
| --- | --- | --- |
| 技术栈 | customtkinter + pystray | WinUI 3 + H.NotifyIcon |
| 部署 | PyInstaller 目录 | 免安装目录（自包含运行时） |
| 标签/周期任务 | ✓ | ✗（砍掉） |
| 天光主题 | 四段自动切换 | ✗（跟随系统深浅色） |
| 设置面板 | ✓ | ✗（MVP 无设置） |
| 通知 | windows-toasts | AppNotificationManager |
| 旧库迁移 | ✓ | ✗（全新应用） |

## 后续可扩展方向

- 标签 / 周期任务（数据模型预留扩展空间）
- 设置面板（主题、贪睡分钟数、开机自启、置顶）
- 多实例互斥（当前允许多开）
