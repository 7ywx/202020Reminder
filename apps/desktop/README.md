# 202020Reminder Desktop（迁移中）

这是 202020Reminder 的新桌面实现，使用 Tauri 2（桌面应用框架）、Vue 3、TypeScript、Vite、Pinia、Rust 与 pnpm。它与根目录的 PySide6 版本并存；在 `MIGRATION.md` 的功能矩阵全部通过前，Python 版本仍是默认参考实现。

## 环境

- Windows 10/11、WebView2 Runtime。
- Node.js 24+、pnpm 11+。
- Rust stable（MSVC 工具链，最低 Rust 1.77.2）。
- Visual Studio Build Tools 的「Desktop development with C++」工作负载，用于 Windows 原生编译与打包。

## 安装与启动

```powershell
cd D:\Projects\202020Reminder\apps\desktop
pnpm install --frozen-lockfile
pnpm tauri dev
```

若刚安装 Rust，请重新打开 PowerShell，或将 `$env:USERPROFILE\.cargo\bin` 加入当前 `PATH`。浏览器预览可使用 `pnpm dev`；它使用内存中的演示状态，仅用于视觉检查，正式计时真值只在 Tauri/Rust 中运行。

## 质量命令

```powershell
pnpm typecheck
pnpm lint
pnpm test
pnpm build
Set-Location src-tauri
cargo fmt --check
cargo clippy --all-targets --all-features -- -D warnings
cargo test
Set-Location ..
pnpm tauri build
```

## 项目结构

```text
apps/desktop/
├─ src/
│  ├─ components/       # 小型可复用界面组件
│  ├─ views/            # 主计时、设置与统计视图
│  ├─ stores/           # Pinia 视图状态副本
│  ├─ services/         # 受限 Tauri IPC 与中英文词典
│  └─ types/            # Rust command/event 对应类型
├─ src-tauri/src/
│  ├─ commands/         # 严格输入/输出的 Tauri command
│  ├─ timer/            # Rust 计时状态机与单元测试
│  ├─ storage/          # JSON 校验与原子写入
│  ├─ stats/            # 兼容旧 schema 2 的本地小时统计
│  ├─ notification/     # 原生通知去重投递
│  ├─ break_window.rs   # 独立弹窗/全屏提醒窗口协调
│  ├─ sound.rs          # Windows 默认提示音适配
│  ├─ system_activity/  # Windows 闲置、锁屏和全屏检测
│  ├─ migration/        # Python 本地数据一次性迁移
│  ├─ error.rs          # 可序列化的错误边界
│  └─ lib.rs            # 插件、窗口生命周期和调度器
└─ pnpm-lock.yaml       # 锁定前端依赖
```

## 核心功能与注意事项

- Rust 使用绝对目标时间作为计时真值。Vue 只基于 `targetEndAt` 刷新显示，窗口隐藏或前端卡顿不会造成“每秒减一”漂移。
- 关闭主窗口会隐藏到托盘；托盘可开始/继续、暂停、临时暂停 30/60/120 分钟、立即休息、重置、打开统计/设置、导出诊断、查看关于和退出。仅显式“退出”才应结束进程；系统集成验收进度见根目录 `MIGRATION.md`。
- 首次启动前请先退出 Python 版；新端会从 `%APPDATA%\202020Reminder\settings.json` 与 `stats.json` 复制并校验旧数据，迁移完成前不会删除 Python 文件。完成迁移后两端数据目录独立，不能同时运行，否则各自统计会继续累积。
- Tauri capability 采用最小权限，前端没有 shell、文件系统或进程执行权限。
- 设置可切换简体中文/英语；语言与主题均由 Rust 设置文件持久化，避免页面局部语言不一致。
- 到期后 Rust 会按设置创建独立提醒窗口；开启全屏时优先使用全屏提醒，普通弹窗会应用“始终置顶”。窗口中的“我已休息完毕”和“跳过本次”是不同的状态转换与统计结果。
- 设置页的“检查更新”只会在用户点击时访问 GitHub 的项目发布接口；发现新版本后仍需用户再次点击，才会打开固定的项目下载页。导出的诊断文件会写入“下载”目录（不可用时回退至应用数据目录），并对自定义距离文案脱敏。
- Windows 原生通知仅在已安装包中可完全验证；开发态显示效果与最终安装包可能不同。

## 常见问题

**`cargo` 未找到**：安装 Rustup 后重启 PowerShell，或临时运行：`$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"`。

**Tauri 构建提示 C++ 链接器缺失**：安装 Visual Studio Build Tools 的「Desktop development with C++」后重新打开终端。

**正式 EXE 提示“应用程序控制策略已阻止此文件”**：本机事件 3077 已确认策略拒绝未签名的 `twenty_twenty_twenty_reminder.exe`。构建成功不代表可运行：请由设备管理员为开发产物建立 WDAC/Smart App Control 允许规则，或在发布前使用受企业策略信任的代码签名证书签名 EXE 与安装包；不要通过关闭整台设备的代码完整性策略来绕过。

**`pnpm install --frozen-lockfile` 报 esbuild 脚本未获批准**：本项目在 `pnpm-workspace.yaml` 只显式允许 Vite 必需的 `esbuild` 构建脚本；不要全局放开未知依赖脚本。

**需要回到稳定版本**：根目录 Python 版本仍可用 `uv run 202020reminder` 启动，且未被此次迁移修改。
