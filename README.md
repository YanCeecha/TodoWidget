# Todo 悬浮小组件

一个给自己提效用的 Windows `todo` 小组件，特性偏向“随手记 + 到点提醒 + 托盘常驻”。

## 功能

- 悬浮小窗，默认置顶
- 待办新增、编辑、完成、删除
- 截止时间提醒，Windows Toast 弹窗动作支持 `完成`、`贪睡 10 分钟`、`打开应用`
- 逾期任务持续高亮
- 关闭窗口后缩到系统托盘，提醒继续运行
- SQLite 本地存储
- JSON 导出
- Windows 开机自启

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

## 数据位置

默认数据目录：

`%APPDATA%\TodoFloatingWidget`

可通过环境变量覆盖，方便调试或测试：

- `TODO_WIDGET_HOME`
- `TODO_WIDGET_STARTUP_DIR`

## 测试

```powershell
py -m unittest discover -s tests
```

