# 202020Reminder

<p align="center">
  <img src="docs/images/hero.png" alt="202020Reminder项目主视觉" width="920" />
</p>

<p align="center">
  <strong>一款轻量、开源、隐私友好的Windows 20-20-20护眼提醒工具。</strong>
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows-2563eb">
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-3776ab">
  <img alt="PySide6" src="https://img.shields.io/badge/UI-PySide6-41cd52">
  <img alt="uv" src="https://img.shields.io/badge/package%20manager-uv-7c3aed">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-16a34a">
  <img alt="Privacy" src="https://img.shields.io/badge/privacy-local--only-0f766e">
  <img alt="Status" src="https://img.shields.io/badge/status-MVP-orange">
</p>

<p align="center">
  <a href="#下载使用">下载使用</a> ·
  <a href="#界面预览">界面预览</a> ·
  <a href="#功能特性">功能特性</a> ·
  <a href="#开发者快速开始">快速开始</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="#参与贡献">参与贡献</a>
</p>

---

## 为什么做202020Reminder？

长时间盯着屏幕时，人很容易忘记眨眼、忘记看远处、忘记短暂休息。**202020Reminder**希望把20-20-20法则做成一个安静、可靠、打开即用的小工具：

- **轻量简单**：不做复杂健康平台，不需要账号，不依赖云服务
- **系统托盘常驻**：不打扰工作流，需要时再打开控制面板
- **倒计时清晰**：20分钟用眼倒计时+20秒休息倒计时
- **提醒方式灵活**：右下角轻提示、小弹窗置顶、全屏遮罩都支持
- **日/周统计只在本地**：按小时和日期记录应用内用眼时长、休息执行与完成率，支持最近365天历史
- **操作入口清晰**：动态主按钮、设置直达入口和低频功能“更多”菜单各司其职
- **手动检查更新**：仅在点击“检查更新”后查询GitHub Releases，不自动下载或安装
- **隐私友好**：无广告、无登录、无埋点、无数据上传

> 说明：本项目不是医疗软件，不能替代专业诊断或治疗。如果长期出现明显眼痛、视物模糊、头痛、飞蚊、闪光感等症状，请及时咨询眼科医生。

---

## 目录

- [202020Reminder](#202020reminder)
  - [为什么做202020Reminder？](#为什么做202020reminder)
  - [目录](#目录)
  - [下载使用](#下载使用)
    - [普通用户](#普通用户)
    - [开发者](#开发者)
  - [界面预览](#界面预览)
    - [所有界面总览](#所有界面总览)
    - [主要界面](#主要界面)
  - [交互流程](#交互流程)
  - [功能特性](#功能特性)
  - [开发者快速开始](#开发者快速开始)
  - [打包Windows可执行文件](#打包windows可执行文件)
  - [也可以使用仓库中已经配置好的GitHub Actions，在发布版本时自动生成构建产物。](#也可以使用仓库中已经配置好的github-actions在发布版本时自动生成构建产物)
  - [项目结构](#项目结构)
  - [Roadmap](#roadmap)
  - [隐私承诺](#隐私承诺)
  - [参与贡献](#参与贡献)
  - [Star支持](#star支持)
  - [开源协议](#开源协议)

---

## 下载使用

### 普通用户

从 **GitHub Releases** 下载最新的 **`windows-x64-onedir.zip`**，解压后双击 **`202020Reminder.exe`**。

> 使用打包好的exe不需要安装Python。

### 开发者

使用`uv`运行项目：

```bash
git clone https://github.com/7ywx/202020Reminder.git
cd 202020Reminder
uv sync
uv run 202020reminder
```

---

## 界面预览

### 所有界面总览

<p align="center">
  <img src="docs/images/screenshots/all-interfaces-overview.png" alt="202020Reminder所有界面总览" width="1000" />
</p>

### 主要界面

| 控制面板 | 设置窗口 |
|---|---|
| <img src="docs/images/screenshots/control-panel.png" alt="控制面板" width="480" /> | <img src="docs/images/screenshots/settings-dialog.png" alt="设置窗口" width="480" /> |

| 休息提醒弹窗 | 全屏休息遮罩 |
|---|---|
| <img src="docs/images/screenshots/break-prompt.png" alt="休息提醒弹窗" width="480" /> | <img src="docs/images/screenshots/fullscreen-break.png" alt="全屏休息遮罩" width="480" /> |

### 深色模式

| 深色控制面板 | 深色设置窗口 | 深色“更多”菜单 |
|---|---|---|
| <img src="docs/images/screenshots/control-panel-dark.png" alt="深色控制面板" width="390" /> | <img src="docs/images/screenshots/settings-dialog-dark.png" alt="深色设置窗口" width="240" /> | <img src="docs/images/screenshots/more-menu-dark.png" alt="深色更多菜单" width="190" /> |

---

## 交互流程

```text
启动程序
→ 点击开始
→ 进入20分钟用眼倒计时
→ 倒计时到00:00后弹出护眼提醒
→ 点击“开始休息20秒”
→ 进入20秒休息倒计时
→ 休息完成后提示
→ 开始下一轮或暂停
```

202020Reminder采用**确认式休息流程**。20分钟到点后，程序先提醒用户；只有用户点击“开始休息20秒”后，才真正进入休息倒计时。这样可以避免用户还在处理工作时，程序已经把时间误统计为休息。

---

## 功能特性

- Windows系统托盘常驻
- 防止重复启动；再次运行会唤起已有实例
- 20分钟用眼倒计时和进度条
- 20秒休息倒计时
- 支持右下角轻提示、小弹窗置顶、全屏遮罩
- 日/周本地统计（保留最近365天）：
  - 按小时记录应用内用眼时长
  - 已完成休息次数
  - 跳过休息次数
  - 稍后提醒次数
  - 累计休息时间
  - 完成率
  - 最长连续用眼时间
- 可配置：
  - 用眼时长
  - 休息时长
  - 稍后提醒时长
  - 提醒方式
  - 提示音
  - 窗口置顶
  - 空闲/锁屏自动暂停与返回后继续
  - 全屏应用中暂缓弹窗
  - 跟随系统/浅色/深色主题
  - 简体中文/English界面
- 支持从托盘暂停30分钟、1小时或2小时
- 全屏提醒覆盖所有已连接显示器
- 支持导出不含用户名、完整路径和前台应用名称的本地诊断信息
- 支持最小化到任务栏和隐藏到托盘
- 基于PySide6实现
- 使用`uv`管理虚拟环境、依赖、测试和打包
- MIT开源协议

---

## 开发者快速开始

先安装`uv`：

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

运行项目：

```bash
git clone https://github.com/7ywx/202020Reminder.git
cd 202020Reminder
uv sync
uv run 202020reminder
```

也可以用模块方式运行：

```bash
uv run python -m twenty_twenty_twenty_reminder
```

运行测试和代码检查：

```bash
uv sync --extra dev
uv run pytest
uv run ruff check .
```

---

## 打包Windows可执行文件

### 本地构建

推荐使用统一构建脚本。脚本会锁定依赖版本，然后调用PyInstaller：

```powershell
.\scripts\build-windows.ps1
```

如果刚刚修改了`pyproject.toml`中的依赖，需要同步更新`uv.lock`，可以执行：

```powershell
.\scripts\build-windows.ps1 -UpdateLock
```

需要在本地执行与GitHub相同的测试、代码检查和打包流程时，可以执行：

```powershell
.\scripts\build-windows.ps1 -RunChecks
```

也可以继续手动执行原始命令：

```bash
uv sync --extra dev
uv run python -m PyInstaller 202020Reminder.spec
```

打包结果位于：

```text
dist/202020Reminder/202020Reminder.exe
```

需要一键完成“拉取`develop`分支最新代码并打包”时，确保工作区没有未提交修改，然后执行：

```powershell
.\scripts\update-and-build.ps1
```

该脚本使用`git pull --ff-only`，分支发生分叉时会停止，不会自动创建合并提交，也不会自动覆盖或暂存本地修改。

如果希望拉取后同时运行测试和代码检查，可以执行：

```powershell
.\scripts\update-and-build.ps1 -RunChecks
```

### GitHub自动构建

`.github/workflows/release.yml`会在以下情况使用GitHub提供的Windows构建环境自动运行相同的构建脚本，并强制执行测试和代码检查：

- 向`main`或`develop`提交PR（只运行质量检查）；
- 向`develop`分支推送代码；
- 推送`v*`格式的版本标签，例如`v0.4.3`；
- 在GitHub Actions页面手动运行工作流。

分支构建成功后，可在GitHub Actions运行记录的`Artifacts`区域下载产物。推送`v*`标签还会自动创建或更新GitHub Release，并附带exe和SHA-256校验文件。

---

## 项目结构

```text
202020Reminder/
├─ src/twenty_twenty_twenty_reminder/
│  ├─ app.py
│  ├─ config.py
│  ├─ dashboard.py
│  ├─ theme.py
│  ├─ update_checker.py
│  ├─ windows.py
│  ├─ assets/
│  │  └─ icon.svg
│  ├─ __init__.py
│  └─ __main__.py
├─ scripts/
│  ├─ build-windows.ps1
│  ├─ render-theme-previews.py
│  ├─ update-and-build.ps1
│  └─ run_202020reminder.py
├─ tests/
│  └─ test_config.py
├─ docs/images/
│  ├─ hero.svg
│  ├─ icon.svg
│  └─ screenshots/
├─ .github/
│  ├─ workflows/release.yml
│  └─ ISSUE_TEMPLATE/
├─ pyproject.toml
├─ CONTRIBUTING.md
├─ LICENSE
├─ README.md
└─ README.zh-CN.md
```

---

## Roadmap

- [x] Windows系统托盘常驻
- [x] 20分钟用眼倒计时
- [x] 20秒休息倒计时
- [x] 日/周本地统计与历史趋势
- [x] 小弹窗/右下角通知/全屏遮罩提醒
- [x] 控制面板和设置窗口
- [x] 适合GitHub展示的截图和中英文README
- [x] 开机自启动
- [x] 系统空闲、锁屏与睡眠恢复检测
- [x] 应用内中英文切换
- [x] 标签自动发布快速启动版 `onedir` ZIP 和 SHA-256 校验文件
- [x] 跟随系统的深色模式
- [x] 全屏应用检测/免打扰模式
- [x] 暂停30分钟/1小时/2小时
- [x] 显示今日完成次数的休息正反馈
- [x] 手动检查GitHub正式发行版，不后台联网、不自动更新
- [x] 深色控制面板、设置窗口和“更多”菜单的统一主题

---

## 隐私承诺

**202020Reminder不会收集、上传、出售或分享任何数据。**

所有设置和统计信息都只保存在用户本机。没有账号系统，没有广告，没有分析SDK，也没有跟踪行为。

唯一的可选联网行为是用户主动点击“检查更新”：程序会向GitHub Releases公共接口请求最新正式版本号。程序不会在启动时或后台自动请求，不会上传配置、统计或诊断信息，也不会自动下载或覆盖程序。与普通网络请求相同，GitHub能够看到请求的来源IP地址。

---

## 参与贡献

欢迎提交PR。适合新贡献者的方向包括：

- 修复界面文字或翻译
- 优化README截图
- 为配置和统计逻辑补充测试
- 改进Windows打包流程
- 实现Roadmap中的功能，例如开机自启动、空闲检测、深色模式等

提交PR前建议先运行：

```bash
uv sync --extra dev
uv run pytest
uv run ruff check .
```

如果修改了界面，请尽量附上截图或录屏，方便维护者评审。

更多说明见[CONTRIBUTING.md](CONTRIBUTING.md)。

---

## Star支持

如果这个项目对你有帮助，欢迎给一个Star。它能帮助更多人发现这个轻量、隐私友好的护眼工具。

---

## 开源协议

MIT License。详见[LICENSE](LICENSE)。
