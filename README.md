# Mudlet 4.15.1 Lite — GitHub Actions 自动编译 + NSIS 安装包

这套文件用于在 GitHub 仓库里自动编译一个**纯精简版**的 Mudlet 4.15.1
（Windows 64 位），并产出带安装向导的 NSIS 安装包。

> **本仓库只做精简，不内嵌任何脚本**（如 JHL-mudlet）。编译出来的是一个干净、
> 功能裁剪后的 Mudlet 客户端，用户自行导入自己需要的 profile / 脚本。

## 版本历史

| 版本 | 说明 |
|------|------|
| 1.0 | 初版精简：关闭 Updater、3D 地图、IRC、Discord、语音、拼写检查，内置字体保留。 |
| 1.1 | 在 1.0 基础上同步最新精简项：激进裁剪未使用的 Lua 模块与 Qt 资源、翻译/插件瘦身、Windows Lua 模块搜索路径修复、必备 Lua DLL 自检、安装包提示英文化。**不含** JHL 脚本内嵌。 |

> 需要**内嵌 JHL-mudlet 脚本**的构建，请使用另一个私有仓库中的 2.x 版本
> （`mudlet-4151-embedded-builder`），本仓库 1.x 系列与之相互独立。

## 裁剪掉的功能

| 功能 | 关闭方式 |
|------|----------|
| Updater | 环境变量 `WITH_UPDATER=NO` |
| 3D 地图 | 环境变量 `WITH_3DMAPPER=NO` |
| IRC | 移除菜单入口 + 槽函数置空（`apply_lite_patch.py`） |
| Discord Rich Presence | 移除菜单入口 + 槽函数置空（`apply_lite_patch.py`） |
| 语音 / TextToSpeech | `QT -= texttospeech`，且不安装该 Qt 模块 |
| 拼写检查 / Hunspell | 头文件桩（no-op）+ 去掉链接，安装包不含 hunspell DLL |
| 开发者启动画面 | `WITH_VARIABLE_SPLASH_SCREEN=NO` |
| 未使用的 Lua 模块 | 从 `LuaGlobal.lua` 加载列表移除 Geyser 控件 / GMCP / TTS / CursorShapes，并删除对应文件；`DebugTools.lua` 与 `geyser/GeyserColor.lua` 保留（`DB.lua`、`GUIUtils.lua` 依赖） |
| 未使用的 Qt 资源 | 从 `mudlet.qrc` 移除内置第三方包、MUD 厂商图标、Discord/IRC/Patreon 图标 |
| 多余 Qt 插件 | 删除 bearer / sensors / positioning / virtualkeyboard |
| 多余翻译 | 仅保留简体中文与英文（Mudlet Lua 翻译与 Qt `qtbase_*.qm`） |

> IRC 与 Discord 的类本身与 `Host`/`mudlet.cpp` 深度耦合，直接删源码极易编译失败，
> 因此采用“移除菜单入口 + 槽函数置空”的方式：功能在界面上完全不可达，但代码仍参与
> 编译链接，保证构建可靠。

**保留**：内置 Ubuntu/Vera 字体（`WITH_FONTS=YES`）、Qt5Keychain（内置自有实现，
不要设 `WITH_OWN_QTKEYCHAIN=NO`）、手柄 / Gamepad。

## 附带的 Bug 修复

| 问题 | 修复 |
|------|------|
| `resetProfile()` 每次重置都泄漏整个 Lua 堆（脚本、房间表、闭包、触发器） | 在 `TLuaInterpreter::initLuaGlobals()` 创建新 state 前先 `lua_close(pGlobalLua)`，与上游 4.21.0 的修法一致 |
| Windows MSYS2 构建下 `lfs`/`yajl`/`rex_pcre`/`luasql` 等 Lua C 模块全部加载失败 | 上游仅在 `INCLUDE_MAIN_BUILD_SYSTEM` 下才把 exe 目录加入 `package.cpath/path`；补丁改为所有 Windows 构建都搜索真实应用目录（`appPath`），从根源修复模块查找 |
| 安装包完成提示在非 UTF-8 系统显示乱码 | `.nsi` 全部使用 ASCII 提示文案，避免 makensis 读成 ANSI 后出现 mojibake |
| 精简后启动报 `module 'DebugTools' not found`、Mudlet 判定安装损坏 | `DB.lua` 加载时需要 `require "DebugTools"`，因此保留 `DebugTools.lua`（及 `GUIUtils.lua` 用到的 `geyser/GeyserColor.lua`）；补丁新增“保留模块不得 require 已删模块”的静态校验，构建时并检查这两个文件存在 |

`apply_lite_patch.py` 对上述强制项定位不到目标代码时会直接报错中止构建。

## 目录结构

```
mudlet-4.15.1-build/
├── .github/
│   └── workflows/
│       └── build-mudlet-4151.yml     # GitHub Actions 工作流
├── patches/
│   ├── apply_lite_patch.py           # 功能裁剪 + bug 修复脚本
│   └── stubs/hunspell/               # Hunspell no-op 桩头文件
│       ├── hunspell.h
│       └── hunspell.hxx
├── installer/
│   └── mudlet-4.15.1-lite.nsi        # NSIS 安装向导脚本
└── README.md                         # 本文件
```

## 使用方法

### 1. 新建 GitHub 仓库

新建一个仓库，把本目录内容（含隐藏的 `.github` 目录）提交进去：

```bash
git init
git add -A
git commit -m "Add Mudlet 4.15.1 lite build"
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main
```

> 注意：`.github` 是隐藏目录，`git add -A` 会一并加入；如果用图形界面提交，请确认它被包含。

### 2. 触发编译

- 进入仓库的 **Actions** 页面；
- 左侧选择工作流 **Build Mudlet 4.15.1 Lite (NSIS Installer)**；
- 点击 **Run workflow**，选择 `main` 分支，再点绿色按钮。

也可以直接 `git push` 到 `main` 分支自动触发（`pull_request` 到 `main` 也会触发）。

### 3. 下载产物

编译完成后（约 20–60 分钟，取决于缓存和机器），在本次运行页面底部
**Artifacts** 区域下载 `Mudlet-4.15.1-Lite-Windows`，里面包含
`Mudlet-4.15.1-Lite-Setup.exe`（NSIS 安装向导）。

> GitHub 免费账户的 artifact 默认保留 90 天；私有仓库的 artifact 也可以下载。
> 如果 Actions 报 “Resource not accessible by integration”，请把仓库设为公开，
> 或在 Settings → Actions → General → Workflow permissions 里勾选 “Read and write permissions”。

## 编译环境（工作流已配置，无需手动干预）

旧方案依赖 Mudlet 官方 `appveyor.install.ps1`，它从十几个老下载站拉取并源码编译依赖，
目前这些源大量失效。因此本方案改为**全程 MSYS2**，所有依赖从 MSYS2 的软件仓库安装：

- Runner：`windows-2022`
- 环境：MSYS2 **UCRT64**（必须用这个环境，因为只有 UCRT64/CLANG64 还提供 Lua 5.1）
- Qt：`5.15.x`（MSYS2 包 `mingw-w64-ucrt-x86_64-qt5-*`）
- 依赖：`pacman` 安装 lua51 / pcre / zlib / libzip / pugixml / boost / yajl / sqlite /
  openssl / luarocks 及常用 Lua 5.1 模块（argparse、lunajson 已移除）
- 构建：`WITH_MAIN_BUILD_SYSTEM=NO` + `WITH_UPDATER=NO` + `WITH_3DMAPPER=NO` +
  `WITH_FONTS=YES` + `WITH_VARIABLE_SPLASH_SCREEN=NO`，然后 `qmake` + `mingw32-make`
- 部署：`windeployqt` + 从 `/ucrt64/bin` 复制非 Qt DLL；递归解析传递依赖；
  最后对必备 Lua DLL 做 fail-fast 自检
- 打包：NSIS（`choco install nsis`）

## 已知注意事项

1. **首次运行可能需微调**：MSYS2 的包版本会更新，若某次编译因库名/头文件路径变化失败，
   请按 Actions 日志里的报错调整 workflow 的包名或 `apply_lite_patch.py` 的库名适配。
   已处理的适配点：PCRE 链接名 `-lpcre-1` → `-lpcre`；Hunspell 用桩头文件；
   Windows Lua 模块搜索 `appPath`。
2. **裁剪脚本对 tag 敏感**：`apply_lite_patch.py` 用正则匹配 `Mudlet-4.15.1` 的源码。
   若更换 tag，脚本会打印 `[WARN] ... no match` 提示哪些替换未命中，请据此调整脚本。
   Lua 泄漏修复与 Windows 路径修复是强制项，定位不到会直接报错中止构建。
3. **Hunspell 桩的兼容性**：桩头文件 `patches/stubs/hunspell/` 实现了 Mudlet 4.15.1
   用到的 C/C++ Hunspell API。如编译时报某个 `Hunspell_*` / `Hunspell::` 方法未定义，
   按报错把对应 no-op 函数补进 `hunspell.h` / `hunspell.hxx` 即可。
4. **GPL 合规**：Mudlet 是 GPL 项目。发布这个自定义构建时，请随安装包附上
   `LICENSE` 和对应源码（可将本构建仓库设为公开，并在 About 里注明是基于
   Mudlet 4.15.1 修改的构建）。

## 本地等价构建（可选）

如果你想在本地 Windows 上复现，不依赖 GitHub Actions：

1. 安装 MSYS2，打开 **UCRT64** 终端；
2. 按 workflow 里的 `pacman -S` 清单安装依赖；
3. Clone Mudlet 并切到 tag：`git clone -b Mudlet-4.15.1 https://github.com/Mudlet/Mudlet.git`；
4. 运行 `python patches/apply_lite_patch.py <Mudlet目录>`；
5. `cd Mudlet/src`，设置 `MINGW_BASE_DIR=/ucrt64`、`WITH_MAIN_BUILD_SYSTEM=NO`、
   `WITH_UPDATER=NO`、`WITH_3DMAPPER=NO`、`WITH_VARIABLE_SPLASH_SCREEN=NO`，
   并显式设置 `WITH_FONTS=YES`（保留内置字体），再执行：
   ```bash
   qmake CONFIG+=release mudlet.pro
   mingw32-make -j1
   ```
6. `cd release`，执行 `windeployqt` 并按工作流里的清单复制 DLL 和数据文件；
7. 用 `makensis /DMUDLET_VERSION=4.15.1 /DRELEASE_DIR=<release目录> installer\mudlet-4.15.1-lite.nsi` 打包。
