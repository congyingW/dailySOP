# Daily SOP

**Windows 个人每日工作计划与复盘工具** —— 每天第一次解锁屏幕时提醒写今日计划，17:00 提醒复盘，历史可追溯，数据全部留在本机。

没有账号、不联网、不需要安装服务端；一个文件夹拷走就能换电脑用。

## 功能

| 模块 | 说明 |
| --- | --- |
| 今日计划 | 当日日期、完成进度、任务列表；快速新增（回车即加）、批量录入、优先级（普通/重要/紧急）、备注、编辑、软删除 |
| 首次解锁提醒 | 每天第一次解锁 Windows 后弹出录入窗口；当天已弹过不重复。锁屏/休眠错过的提醒会在下次可交互时补上 |
| 日终复盘 | 默认 17:00 系统通知 + 复盘窗口；每项必须选"已完成/未完成"，未完成必须填原因（时间不足 / 临时工作插入 / 等待他人反馈 / 任务取消 / 其他+说明），校验通过才能提交 |
| 补录标记 | 当天已有计划后新建的当天任务标记为"补录"（复盘入口未开启时的新建不标记） |
| 复制到明天 | 未完成任务一键生成次日的待完成任务（新 ID，保留 `source_task_id`），原任务不动，不自动延期 |
| 历史记录 | 月历视图、日期切换、关键词搜索、状态/优先级/来源筛选，历史任务可编辑 |
| 修改日志 | 新增/修改/状态变化/删除全部写入日志，与任务表在同一事务内提交；删除为软删除 |
| 数据统计 | 日/周/月任务数、完成数、未完成数、完成率趋势（完成率 = 已完成 ÷ 当日有效任务，软删除不计入） |
| Excel 导出 | 三张工作表：任务明细 / 每日统计 / 修改日志；支持全部、指定月份、自定义日期范围 |
| 本地备份 | 每天首次启动自动备份数据库，默认保留 30 份，目录和份数可在设置里改 |
| 系统设置 | 开机启动、首次解锁弹窗开关、复盘提醒时间与开关、备份设置、导出、数据目录 |

## 快速开始

### 使用便携版（推荐）

1. 拿到 `dist\DailySOP.exe`（单文件，约 46MB，不需要任何附属目录），放到任意文件夹，**同目录放一份 `portable.txt`**——打包脚本会自动带上；
2. 双击 `DailySOP.exe`，首次运行会在 exe 旁边创建 `data\` 并弹出今日计划录入；
3. 关闭主窗口 = 隐藏到托盘；托盘右键可打开主界面 / 加计划 / 日终复盘 / 退出。

> **便携模式**：exe 同目录有 `portable.txt` 时，数据库、备份、日志都在 `data\` 下，exe + `data` 文件夹拷到 U 盘或别的电脑即可继续用；没有 `portable.txt` 则使用标准模式（数据在 `%LOCALAPPDATA%\DailySOP`）。程序被移动位置后会自动修复开机自启的路径。单文件 exe 每次启动会先把自己解压到系统临时目录，首次启动比源码版慢 1~3 秒。

### 从源码运行

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install PySide6
.venv\Scripts\python.exe main.py
```

环境：Windows 10/11 + Python 3.11+，唯一第三方依赖是 PySide6（Excel 导出使用内置的零依赖写入器 `services/xlsx_writer.py`）。

## 打包便携版

```bat
打包便携版.bat
```

脚本会：建虚拟环境并装依赖 → 生成图标 → 用 PyInstaller（`packaging/DailySOP.spec`）打成 **onefile 单文件 exe** → 在 `dist\` 下生成 `DailySOP.exe`、`portable.txt`、`README_便携版.txt`。

手动打包：

```bat
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\DailySOP.spec
```

只用到的 Qt 模块（Core / Gui / Widgets + 图标插件）会被收集，PySide6 的其他模块（WebEngine、Quick、Multimedia 等）全部排除。

## 目录结构

```
main.py                 程序入口：单实例、托盘、通知、弹窗决策、定时器
app/                    配置（路径/常量/便携模式）、上下文装配、数据模型
database/               SQLite 连接、建表与迁移、仓储层
services/               任务、设置、排程（纯函数规则）、备份、Excel 导出（xlsx_writer 零依赖写入器）
ui/                     主窗口、今日/历史/统计/设置页、录入/复盘/编辑/原因对话框、托盘、主题与通用控件
windows/                开机自启、单实例、解锁监听（WTS）、系统通知
packaging/              PyInstaller spec（单文件）、图标生成
resources/              图标资源
smoke_test.py           冒烟测试（数据库、业务规则、排程规则、导出、窗口构造）
ui_shot.py              无人工交互地生成各页面截图，便于回归 UI
```

## 数据位置

| 模式 | 数据库 | 备份 |
| --- | --- | --- |
| 便携模式（exe 同目录存在 `portable.txt`） | `<exe目录>\data\dailysop.db` | `<exe目录>\data\backups\` |
| 标准模式 | `%LOCALAPPDATA%\DailySOP\dailysop.db` | `%LOCALAPPDATA%\DailySOP\backups\` |

数据只保存在本机；换电脑时连同 `data` 目录一起复制即可。

## 常见问题

- **双击没反应**：程序是单实例的，可能已在托盘运行；点击托盘图标，或结束任务管理器里的 `DailySOP.exe`。
- **解锁没弹窗**：检查设置里"每天首次解锁屏幕后弹出计划"是否开启；当天已弹过不会重复；远程桌面登录不算本机解锁。
- **杀毒误报**：PyInstaller 打包的 exe 偶有误报，加入信任即可。

## 文档

- [便携版使用说明](README_便携版.txt)
