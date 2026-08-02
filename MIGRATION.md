# 202020Reminder：PySide6 → Tauri 2 迁移审计

## 状态与边界

- 审计日期：2026-08-01。
- 当前可运行参考实现：`src/twenty_twenty_twenty_reminder/`，**不移动、不删除、不覆盖**。
- 新实现位置：`apps/desktop/`；只有迁移矩阵全部验收后才可把它设为默认入口。
- 本文来自源代码、测试、打包脚本和 README 的审计，而非按项目名推断。

## Phase 0：基线保护

| 项目 | 结果 |
| --- | --- |
| Git 分支 | `main`，跟踪 `origin/main` |
| 工作区 | 已有用户未提交的 Python、文档、工作流与截图修改；迁移不修改这些文件 |
| Python 启动 | `uv run 202020reminder`、`python -m twenty_twenty_twenty_reminder`，入口为 `app.main()` |
| Python 打包 | `scripts/build-windows.ps1` → PyInstaller onedir，产物 `dist/202020Reminder/202020Reminder.exe` |
| 基线检查 | `ruff check .` 通过；`pytest` 收集 62 项，38 项通过，24 项在创建 `C:\Users\28191\AppData\Local\Temp\pytest-of-28191` 时被 Windows `WinError 5` 阻断，非断言失败 |

## 现有功能清单

### 用户可见工作流

1. 默认按 20 分钟专注、20 秒休息的确认式流程运行：专注归零后先提醒，用户确认才开始休息倒计时。
2. 可开始、暂停、继续、手动立即休息、重置完整专注时长、跳过休息，以及在 1–10 分钟范围内稍后提醒。
3. 休息结束时可选择开始下一轮或保持暂停；休息窗口也允许提前完成或跳过。
4. 托盘菜单显示倒计时/到期状态，提供开始/继续、暂停、30/60/120 分钟定时暂停、立即休息、重置、控制面板、设置、诊断、关于和退出。
5. 双击托盘图标按当前阶段恢复控制面板、休息确认窗或休息窗；重复启动只激活既有控制面板。
6. 提醒通道可独立启用声音、Windows 托盘通知、普通弹窗、所有已连接显示器的全屏覆盖层；至少保留一个可见提醒通道。
7. 控制面板显示专注/休息计时与进度、当前状态、今日/每周统计、历史趋势，并提供检查更新、设置和低频操作入口。
8. 设置：专注 1–180 分钟、休息 5–600 秒、距离文案、声音、通知、弹窗、全屏、置顶、启动时暂停、开机启动、闲置自动暂停、闲置阈值 1–60 分钟、自动恢复、全屏程序时延后提醒、系统/浅色/深色主题、简体中文/英语。
9. Windows 会话锁定、闲置或检测到睡眠恢复时自动暂停；恢复活动后按设置自动继续。检测到其他程序全屏时延后到期提醒，退出全屏后立即提示。
10. 本地统计按小时记录专注秒数、完成/跳过/稍后提醒次数、休息秒数、最长连续专注；按天/周展示，保留 365 天。
11. 用户主动检查 GitHub Release 更新（不在启动或后台自动联网）；可导出隐去自定义距离文案的本地诊断 JSON。
12. 支持系统/浅色/深色主题、100% 本地数据、无账号/分析/广告/追踪。

## 当前架构

```text
QApplication
  └─ EyeBreakController（app.py，当前编排中心）
     ├─ ReminderClock（timer_state.py，monotonic 截止时间倒计时）
     ├─ FlowState/FlowEvent（flow.py，集中状态转换）
     ├─ QTimer（专注、休息、30 秒统计刷盘、定时继续）
     ├─ SystemActivityMonitor（5 秒轮询 Windows 闲置/锁屏/全屏/睡眠间隔）
     ├─ QSystemTrayIcon + QMenu（tray_menu.py 计算按钮可用性）
     ├─ DashboardDialog / SettingsDialog / BreakPromptWindow / BreakWindow
     ├─ StatsRepository（stats.json，365 天，原子写）
     ├─ settings.json（Settings v4，校验、默认值与原子写）
     ├─ SingleInstanceGuard（Win32 Mutex + Event）
     ├─ startup.py（HKCU Run 注册表项）
     └─ diagnostics.py / update_checker.py
```

`EyeBreakController` 目前既保存业务状态又直接操作 Qt 窗口、托盘、通知、注册表和文件，迁移时必须拆开。`ReminderClock` 使用 `time.monotonic()` 的截止时间而非“每秒减一”，这是必须保留的抗漂移语义。

## 持久化与兼容性

| 旧文件 | 位置 | 格式与保护 | 新归属 |
| --- | --- | --- | --- |
| `settings.json` | `%APPDATA%\202020Reminder\` | Settings v4 JSON；字段钳制；无有效提醒通道时强制启用弹窗；同目录临时文件+`replace` 原子写 | `settings.json`，Rust `storage` 读取并一次性转换 |
| `stats.json` | `%APPDATA%\202020Reminder\` | schema v2 JSON；小时桶、365 天；无效/旧结构只备份不伪造 | `stats.json`，Rust `storage` 读取并保留既有历史 |
| `*.corrupt-*.bak` / `*.invalid-*.bak` | 同上 | 内容哈希命名的一次性备份 | 只读保留 |
| 开机启动 | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` | 注册表值 `202020Reminder` | Tauri Autostart 插件；迁移期识别旧注册表值 |

迁移顺序：先退出 Python 版，避免它在复制期间继续写统计 → 检测旧文件 → 解析并逐字段校验 → 写入新格式/版本标记到临时文件 → 原子替换新文件 → 写入 `migration.json` 完成标记。任一步失败不删除或覆盖旧文件；日志只记录文件类别和错误类别，不记录自定义距离文案。迁移完成后两端使用独立数据目录，不能同时运行，否则两套统计会各自继续累积。

## 风险清单

| 风险 | 审计发现 | Tauri 缓解措施 |
| --- | --- | --- |
| 计时漂移 | Qt 仅每秒刷新，但真值为 monotonic deadline | Rust 保存 UTC 目标时间和暂停累计时长；UI 仅基于绝对目标时间显示 |
| 休眠/时钟变化 | 当前检测到长轮询间隔就自动暂停 | Rust 定期比较 `Instant` 与 UTC；睡眠/恢复后按旧产品规则暂停并推送状态 |
| UI 阻塞 | 控制器同时负责 IO 与 UI；更新检查已另起 Qt 线程 | Rust 计时状态与文件 IO 不在 Vue 线程；网络更新保持用户触发且异步 |
| 隐藏窗口 | 当前 `setQuitOnLastWindowClosed(False)` | 关闭请求 `prevent_close + hide`，仅托盘“退出”设置显式退出标志并持久化 |
| 多实例 | 当前 Win32 Mutex/Event | 官方 single-instance 插件必须最先注册，并恢复/聚焦主窗口 |
| 通知重复 | 现有流程以状态保护，但未持久化通知唯一键 | 持久化 `last_notification_id` 与时间；同轮次只发送一次 |
| 配置兼容 | JSON v4，有边界和默认值 | Rust serde DTO 复刻所有边界、版本升级与坏文件保留 |
| 逻辑/UI 耦合 | `EyeBreakController` 同时编排 UI、状态和系统能力 | `timer` 纯 Rust；commands/events 为边界；Vue/Pinia 只保存视图副本 |
| 关闭时丢失统计 | 依赖 Qt aboutToQuit 刷盘 | Rust 显式 `exit_requested` 路径同步刷盘；窗口关闭不退出 |

## 迁移映射

| 旧模块 | 新归属 | 说明 |
| --- | --- | --- |
| `flow.py`、`timer_state.py` | Rust `timer/` | 显式 `TimerState`、事件转换表、绝对截止时间、单元测试 |
| `app.py` 计时/统计编排 | Rust `commands/` + `timer/` | command 返回 typed DTO，状态变更 emit `timer-state-changed` |
| `tray_menu.py`、`QSystemTrayIcon` | Rust `tray/` + Tauri tray API | 菜单从同一状态快照渲染；点击复用 command |
| `windows.py` | Vue `views/`、`components/` | 主计时、设置、统计、休息确认/休息窗口的 Tauri 窗口实现 |
| `config.py`、`storage.py` | Rust `storage/` | 原子 JSON、备份、校验、版本迁移 |
| `stats.py`、`dashboard.py` | Rust `stats/` + Vue `views/StatsView.vue` | 保留小时桶/365 天语义，图表延后按功能验收实现 |
| `system_activity.py` | Rust `system/` | Windows 闲置/锁屏/全屏/睡眠恢复适配层；失败时安全降级且记录日志 |
| `startup.py` | Tauri Autostart 插件 | 最小 capability，兼容旧 Run 注册表检测 |
| `single_instance.py` | Tauri Single Instance 插件 | 插件第一个注册；后续启动聚焦现有窗口 |
| 通知/声音 | Tauri Notification 插件 + Rust 服务 | Windows 已安装包通知；开发态限制记录在验收项 |
| 主题/i18n | Vue CSS 令牌 + `services/i18n.ts` + Rust tray/notification | 保持 `zh_CN` / `en` 和现有可见文案；原生托盘、提示文本也读取同一语言设置，避免主窗口与系统菜单语言不一致 |
| `diagnostics.py`、`update_checker.py` | Rust `diagnostics/`、`update/` | 保留本地隐私诊断和“仅用户触发更新检查”规则 |
| PyInstaller/uv 脚本 | 暂时保留为 legacy | 新建 pnpm/Tauri 构建说明，验收后才切默认入口 |

## 目标 IPC 契约

Vue 只能调用 `get_timer_state`、`start_or_resume`、`pause`、`pause_for`、`skip_break`、`reset`、`begin_break`、`snooze`、`update_settings`、`get_settings` 等最小 command。Rust 只在状态变化时推送 `timer-state-changed`；前端用 `target_end_at` 做显示刷新，绝不以 `setInterval` 作为计时真值。所有错误序列化为 `{ code, message }`。

## 当前实现记录（截至 2026-08-01）

### Phase 2：骨架

- 已完成：在 `apps/desktop/` 建立 Tauri 2、Vue 3、TypeScript、Vite、Pinia 与 pnpm 锁文件；前端生产构建可通过。
- 关键决定：前端只依据 Rust 给出的绝对 `targetEndAt` 绘制显示秒数，浏览器预览模拟仅用于 UI 开发，绝不进入 Tauri 运行路径。
- 已执行：`pnpm install --frozen-lockfile`、`pnpm typecheck`、`pnpm lint`、`pnpm test`、`pnpm build` 均通过。
- 已完成：Tauri/Rust 已能在本机离线检查、测试、静态检查并制作 Windows 安装包；不能把“安装包已生成”当作最终桌面运行验收，仍须验证策略允许正式 EXE 启动。

### Phase 3/4/6：Rust 核心、系统集成与数据迁移

- 已完成：`timer/` 显式状态机及时间戳快照；显式 `begin_break`、`complete_break`、`pause_for` command；commands/events；一次性 settings/stats 迁移；兼容 schema 2 的小时统计仓储；通知唯一标识去重；托盘动态状态项、每秒本地倒计时刷新、开始/暂停/30-60-120 分钟临时暂停/立即休息/重置/统计/设置/诊断/关于、单实例/关闭隐藏/明确退出前统计刷盘；Windows 闲置、锁屏、全屏延后与睡眠间隔适配层；独立 Tauri 提醒窗口（普通弹窗或全屏，后者为每个已连接显示器创建独立覆盖窗口）与 Windows 默认提示音；本地脱敏诊断导出。托盘菜单与原生通知会读取已保存的 `zh_CN`/`en` 设置，保留语言切换的一致性。独立提醒窗口 capability 仅匹配 `break-reminder-*` 窗口前缀并只包含 `core:default`，未扩大到 shell、文件系统或进程权限。
- 关键决定：设置/统计同目录临时文件写入完成后，Windows 使用 `MoveFileExW` 覆盖提交，避免“先删除旧 JSON 再改名”的数据丢失窗口；统计不依赖前端秒表累加。
- 已执行：`cargo fmt --check`、`cargo check --locked --offline`、`cargo test --locked --offline`（26 项通过）与 `cargo clippy --all-targets --all-features -- -D warnings` 均通过；`pnpm typecheck`、`pnpm lint`、`pnpm test -- --run`（4 个文件、7 项通过）和 `pnpm build` 均通过。当前运行实例锁定默认 `target/release` EXE 时，已用隔离的 `target-next/release` 成功重新生成 MSI 与 NSIS 安装包，未强制结束用户进程；本次代码更新后会在同一隔离目录重新生成产物。
- 已修复：Python 版设置使用 `snake_case`，新端序列化使用 `camelCase`。读取层现同时接受两种格式，并以旧版真实 JSON 样本覆盖迁移测试，避免把有效旧配置错误备份为损坏文件后中止启动。
- 已完成运行时验证：Windows 放行后正式 EXE 可启动且响应正常；新端创建 `migration.json`、`settings.json`、`stats.json`。18 个设置字段已逐项核对等值；计时器暂停后保持不变、恢复后继续递减；关闭主窗口会保留进程并隐藏到托盘，第二次启动会恢复同一实例；日/周统计均成功渲染。验证时发现 Python 版仍在后台写旧 `stats.json`，故新旧统计快照随后产生预期差异，已把“先退出旧版”列为迁移前置条件。
- 已完成：设备管理员放行后，正式 EXE 已完成上述迁移、计时、托盘隐藏与单实例运行时验收；“开机启动”已确认能写入当前用户启动项，随后已关闭并核验注册表项和持久化设置均回到原始状态。
- 已完成：最新正式 EXE 的关闭隐藏、进程保留、重复启动恢复既有窗口和不产生第二进程已再次验收。用户已在 Windows 通知区域实测打开托盘菜单：暂停时显示“已暂停”与静止倒计时，继续专注时显示“正在专注”与递减倒计时；“继续/暂停/定时暂停”等菜单项会随状态正确启用或禁用。Windows 自动化接口未暴露通知区域，托盘各命令的逐项执行结果仍由系统手工验收。
- 已完成：最终 EXE 的独立休息提醒窗口已实测可创建、可读取状态且能提交“开始休息”动作；启动瞬间的显示基准会同步 Rust command 返回时刻，20 秒休息首帧已实测为 `20:00`，不会短暂误显示为 21 秒。
- 已完成实现：托盘的显式退出先同步刷统计，再通过 `tauri-plugin-window-state` 主动保存全部窗口的尺寸、位置、最大化和可见状态。由于主窗口关闭会隐藏而非销毁，不能只依赖插件的默认关闭钩子；实际跨进程位置恢复仍待与安装包退出流程一并手工验收。
- 已完成安装包验收：MSI 需要管理员权限，首次无权限安装返回 1603，详细日志确认原因为 Windows Installer 错误 1925（无权安装到 `C:\Program Files`）；经管理员确认后安装成功，已安装 EXE 可启动，卸载后卸载注册项和安装目录均消失。NSIS 安装到当前用户 `%LOCALAPPDATA%\202020Reminder`，已安装 EXE 同样可启动，静默卸载后注册项和 EXE 均消失。两种卸载前后 `%APPDATA%\com.7ywx.reminder\settings.json`、`stats.json`、`migration.json` 的 SHA-256 完全一致；NSIS 目录因同时存放构建缓存而保留，但安装产物已清除。
- 尚未完成：Windows 原生通知、托盘菜单各命令的逐项执行，以及窗口位置恢复仍需专门的手工验收。

### Phase 5：Vue 界面

- 已完成：主计时页、完整设置页（含启动时暂停、置顶、闲置恢复、全屏延后）、可按日/周切换与前后导航的本地统计趋势页、独立提醒窗口页面、Pinia 状态镜像、错误区、深浅主题令牌、简体中文/英语轻量词典及通知权限的显式用户入口；用户主动的 GitHub 更新检查与受限下载页跳转。
- 手工界面验证：浏览器预览可进入统计页；500px 宽度下 `scrollWidth == clientWidth == 485`，无横向溢出；通知权限按钮在预览模式显示“浏览器预览不会请求 Windows 通知权限”。
- 已完成：浅色主题的文字令牌已加深；浏览器预览、500px 窄窗口及正式 EXE 截图均确认品牌名、今日统计和说明文字具备清晰对比度。正式 EXE 也已实际显示独立休息提醒窗。
- 尚未完成：Windows 原生通知与窗口位置恢复仍需专门手工验收。

## 阶段验收矩阵

| 阶段 | 退出条件 | 状态 |
| --- | --- | --- |
| 0 基线保护 | 保留 Python、记录状态与基线 | 已完成 |
| 1 审计与文档 | 本文、功能和映射完整 | 已完成 |
| 2 骨架 | `apps/desktop` 的 Tauri 2/Vue/TS/pnpm 可构建 | 已完成 |
| 3 Rust 核心 | 状态机、commands/events、单测 | 自动检查与正式 EXE 状态转换运行验收均已通过 |
| 4 系统集成 | 托盘、隐藏、单实例、通知、开机启动、窗口状态 | 托盘隐藏/单实例/开机启动及托盘动态状态/菜单可见性已验收，独立提醒窗已显示；原生通知、托盘命令逐项执行与窗口状态恢复待专门手工验证 |
| 5 Vue 界面 | 主界面、设置、主题、错误和 Pinia 同步 | 主界面、设置、日/周统计、浅色对比度与独立提醒窗均已运行验收 |
| 6 数据迁移 | settings/stats 一次性迁移与测试 | 已完成；首次迁移必须先退出旧版 |
| 7 完整验收 | 自动/手工/Windows 打包矩阵通过 | 自动检查、EXE 运行与 MSI/NSIS 安装卸载及托盘动态菜单显示已通过；通知、托盘命令逐项执行和窗口状态恢复待手工验证 |
| 8 切换入口 | 全矩阵通过后更新默认入口 | 未开始；本次不得提前切换 |
