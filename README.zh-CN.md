# Colima Control

[English](README.md) · **简体中文**

在 macOS 菜单栏中按需启动和停止 Colima，查看 Docker 容器、镜像和磁盘占用。支持 SwiftBar 和 xbar。插件刷新不会启动虚拟机。退出菜单栏应用也不会自动停止虚拟机。

## 安装与升级

需要 Python 3.9 或更新版本、支持 `list --json` 和 `--profile` 的 Colima，以及 SwiftBar 或 xbar。管理容器和镜像还需要 Docker CLI。插件只使用 Python 标准库，无需安装 jq、Poetry 或额外的 Python 包。

1. 如果装过旧版，请先把旧脚本移到插件目录之外备份，避免菜单栏出现两个图标。
2. 下载 [colima-plugin.py](colima-plugin.py) 的原始文件，改名为 `colima-plugin.30s.py`，放入 SwiftBar 或 xbar 的插件目录。
3. 在插件目录中执行 `chmod +x colima-plugin.30s.py`，然后在菜单栏应用中刷新全部插件。

也可以在仓库根目录通过 Makefile 安装。以下两种方式任选一种，同名文件会被替换。

```bash
# xbar 默认插件目录
make install

# SwiftBar，请替换为你选定的插件目录
make install PLUGIN_DIR="/你的路径/SwiftBar/plugins"
```

如果在终端可以运行，菜单栏却报告找不到 Python，请把脚本首行改为本机 Python 3 解释器的绝对路径。插件会将常用的 Homebrew 路径加入命令搜索路径。

## 语言、图标和刷新

打开 **语言 / Language**，选择「跟随系统」「简体中文」或「English」。首次使用跟随 macOS 首选语言。中文环境显示简体中文，其余环境显示英文。设置保存在 `~/Library/Application Support/ColimaControl/language`，升级脚本时仍然有效。实例名、镜像名、命令和底层日志保留原文，方便复制和排错。

| 文件名 | 效果 |
| --- | --- |
| `colima-plugin.30s.py` | 每 30 秒刷新，推荐 |
| `colima-plugin.10s.py` | 每 10 秒刷新 |
| `colima-plugin.1m.py` | 每分钟刷新 |
| `colima-plugin.30s.text.py` | 文字图标，每 30 秒刷新 |
| `colima-plugin.py` | SwiftBar 加载时运行，不定时轮询 |

旧文件名 `colima-plugin.sf_simple.10s` 仍可使用。新安装建议保留刷新周期和 `.py` 后缀。菜单操作会请求刷新。如果经常从终端操作 Docker，建议设置定时刷新。

SwiftBar 使用单色立方体，xbar 使用六边形。空心表示没有实例运行，实心表示至少一个实例在运行。启停过程中会显示进度，并临时隐藏该实例的冲突操作。若宿主应用拦截刷新请求，状态会在下一次定时刷新时更新。

## 日常操作

| 入口 | 用途 |
| --- | --- |
| 启动 default | 已停止的实例直接在主菜单启动。其他实例会显示对应名称 |
| 实例名 · 设置与诊断 | 编辑并启动、删除、检查转译能力或查看启动日志 |
| 运行中的实例 | 停止、重启、执行命令、在终端中通过 SSH 连接 |
| 容器 | 查看状态和端口、启停容器、打开本地 HTTP 地址、查看日志和详情 |
| 镜像 | 查看标签与大小、复制引用、拉取或移除镜像 |
| 磁盘占用 | 按需运行 `docker system df` |
| 清理悬空镜像 | 预览候选镜像，核对本地连接，确认后清理 |

容器列表每次刷新时读取。镜像列表按实例缓存两分钟，可点「刷新镜像列表」立即更新。停止的实例不会查询 Docker。设置环境变量 `COLIMA_XBAR_DOCKER=0` 可关闭 Docker 轮询。

「执行命令」适合非交互式命令，参数包含空格时请加引号，弹窗最多显示 1800 个字符。容器终端需要镜像内提供 `sh`。日志从最近 150 行开始跟踪，按 Ctrl+C 退出。浏览器快捷入口只适用于提供 HTTP 服务的端口。

默认实例使用 Docker 上下文 `colima`，其他实例使用 `colima-实例名`。可用 `docker context ls` 核对。插件不会猜测自定义上下文。Colima 启动时可能根据自己的配置切换当前上下文。

## 创建与扩容

在同一窗口中填写实例名称、CPU 核数、内存和数据盘大小。新建时留空使用 Colima 默认值，编辑时留空保留原值。输入有误时可修改相应字段，其他输入会保留。

**数据盘扩容后无法原地缩小。** 插件会拦截缩盘请求。扩容时会单独列出原容量和新容量，请核对后再确认。调整 CPU 或内存不会修改磁盘大小。

Apple 芯片 Mac 在 macOS 27 及以上新建实例时，默认勾选 VZ 的 Linux x86_64 转译。在 macOS 13 至 26 上可以手动勾选。已有实例按保存的配置启动。已停止的 VZ 实例可在「诊断」中选择开启或关闭转译并启动，Colima 可能会保存该选择。

## 清理与删除

清理悬空镜像前后会核对当前 Docker 上下文的本地套接字和候选列表。列表变化时会取消操作。确认后执行 `docker image prune --force`，实际清理范围由 Docker 在执行时判断。建议避开正在构建镜像的时段。插件不批量删除带标签的镜像、容器或数据卷。

删除实例前请备份重要数据。只有已停止的实例提供删除入口，确认后调用 `colima delete --profile NAME --force`，不会额外传入 `--data`。

## 启动故障排查

1. 打开已停止实例的「设置与诊断 → 诊断 → 启动并记录详细日志」。这会保留原转译设置并使用 `--very-verbose`。
2. 查看「最近一次 Colima 日志」，必要时查看「Lima 宿主机日志」。启动成功时，Rosetta 警告只记入日志。
3. 如果日志明确显示 Lima 拒绝缩小现有根盘，插件会提供「保留原容量并启动」。核对容量后确认，插件使用 `--root-disk` 指定原根盘大小，不改数据盘参数 `--disk`，也不重建实例。需要 Colima 支持该参数。
4. 若提示已有操作，请根据操作名称、进程号和开始时间检查是否有未处理的对话框。锁文件存在不代表仍被占用。外部命令不受插件锁控制。超时后请先执行 `colima list --json` 核实状态。

「检查 Linux x86_64 转译能力」通过 Swift 调用 Apple Virtualization.framework。没有可用的 Swift 工具链时会显示未知。宿主机支持转译并不能保证 Colima 已在虚拟机内启用它。插件不会自行安装 Rosetta。详见 [Apple 开发者文档](https://developer.apple.com/documentation/virtualization/running-intel-binaries-in-linux-vms) 和 [Colima 问题 #1069](https://github.com/abiosoft/colima/issues/1069)。

每个实例在 `~/Library/Logs/ColimaControl/` 保留最近两次启停、重启或删除操作的日志，仅当前用户可读写。继续尝试前请先另存需要保留的日志。分享前请检查并遮盖敏感信息。插件不会上传日志。

## 开发与许可

运行 `make test` 执行离线测试。运行 `./colima-plugin.py` 可查看菜单输出，不会启动实例。真机验证建议使用临时实例，避免中断工作负载。

本项目基于 [unixorn/lima-xbar-plugin](https://github.com/unixorn/lima-xbar-plugin) 改写，保留原作者署名。使用 [Apache-2.0 许可证](LICENSE)。
