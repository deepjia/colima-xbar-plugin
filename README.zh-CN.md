# Container Control

[English](README.md) · **简体中文**

在一个 macOS 菜单栏图标里管理 Apple Container 和 Colima。刷新菜单不会启动虚拟机。

## 依赖

- 推荐 **SwiftBar**，它比 [xbar](https://github.com/matryer/xbar/releases) 更新更频繁。请使用 SwiftBar 2.1.2 beta 1 或[更高版本](https://github.com/swiftbar/SwiftBar/releases)，避免刷新后子菜单变灰、无法展开。
- Python 3.9 或更高版本。

以下两种环境任选其一，也可以同时安装。插件自动识别已安装的命令。

| 环境 | Homebrew 安装命令 |
| --- | --- |
| [Apple Container](https://formulae.brew.sh/formula/container) | `brew install container` |
| [Colima](https://github.com/abiosoft/colima) + Docker CLI | `brew install colima docker` |

Apple Container 需要 Apple 芯片和 macOS 26 或更高版本，无需安装 Docker。升级前先运行 `container system stop`，这会同时停止该服务下的容器。通过 Homebrew 安装的版本用 `brew upgrade container` 升级，通过 [Apple 官方安装包](https://github.com/apple/container#upgrade-or-downgrade) 安装的版本用 `/usr/local/bin/update-container.sh` 升级。

## 安装

打开 [container-control.30s.py](container-control.30s.py)，点 **Download raw file**，把下载的文件放进对应的插件目录。

| 应用 | 插件目录 |
| --- | --- |
| SwiftBar | 点 **SwiftBar → 打开插件目录…**，打开首次启动时自己选的目录，例如 `~/SwiftBar/`。 |
| xbar | 放到 `~/Library/Application Support/xbar/plugins/`，或在仓库根目录执行 `make install`。 |

升级时请将旧版 `colima-plugin.30s.py` 移出插件目录。若图标没有出现，在插件目录执行 `chmod +x container-control.30s.py`，然后刷新全部插件。

## 菜单

Apple Container 和每个 Colima 实例各占一行，状态变化时都能展开。已停止时展开选「启动」。启停过程中可查看后端日志、刷新状态。首次启动时，Lima 宿主机日志可能需要稍等片刻才会生成。

运行中的 Apple Container 和使用 Docker 的 Colima 实例，前三项都是「容器」「镜像」「存储」。在「存储」里查看磁盘占用、清理悬空镜像。运行中的 Colima 还有「实例工具」，用于查看配置和 Docker 上下文、连接 SSH、执行命令及排查问题。重启和停止放在分隔线下方。

主菜单底部的「打开插件日志目录」会打开 `~/Library/Logs/ContainerControl/`。其中 `Colima` 按实例保存虚拟机日志，`AppleContainer` 记录通过插件执行的变更操作。要看容器本身的输出，请在对应容器下打开日志。

## Apple Container

点「Apple Container → 启动」启动服务，缺少默认 Linux 内核时会自动下载安装。停止服务会同时停止其容器，插件会先请你确认。

- 在「镜像 → 拉取新镜像…」中输入镜像名。选中镜像后点「后台运行…」，按默认命令启动。可选填 `8080:80` 这样的 TCP 端口映射，仅允许本机访问。
- 在「容器」中启停容器、查看日志和详情、进入终端或删除已停止的容器。日志和交互式命令在终端中打开。
- 「磁盘占用」执行 `container system df`。「清理悬空镜像」确认后执行 `container image prune`，不带 `--all`。

「系统工具」可查看版本信息，也可以在终端查看最近五分钟的系统日志并跟踪新日志。按 Ctrl+C 退出。

Apple Container 和 Colima 各自管理容器、镜像和存储。Apple 服务或任一 Colima 实例运行时，立方体图标为实心。

## Colima

| 入口 | 可以做什么 |
| --- | --- |
| 已停止 | 展开「Colima (default) · 已停止」，可以启动、编辑、诊断或删除实例。 |
| 运行中的实例 | 停止、重启、通过 SSH 登录或执行命令。退出菜单栏应用不会停止虚拟机。 |
| 容器 | 查看端口、打开本地网页、跟踪日志、进入终端或重启容器。 |
| 镜像 | 拉取、查看详情、复制引用或移除镜像。点「刷新镜像列表」可跳过两分钟缓存。 |
| 清理悬空镜像 | 先预览候选镜像，确认后对当前实例执行 `docker image prune --force`。 |

在主菜单点「创建并启动 Colima 实例…」，先输入实例名。重名时插件会建议一个可用名称。再依次输入 CPU、内存和磁盘容量，留空使用 Colima 默认值。要调整配置，先停止实例，再选「编辑并启动…」。**数据盘扩容后无法原地缩小。**

「存储 → 磁盘占用」先显示虚拟机内的已用空间和总容量，再列出 Docker 资源。即使 Docker 为空，虚拟机系统本身也会占用空间。两组数字有重叠，不能相加，也不代表 Mac 上的实际占用。

## 语言和外观

「语言 / Language」默认跟随 macOS，也可以手动选择简体中文或英文。

| 文件名 | 效果 |
| --- | --- |
| `container-control.30s.py` | 每 30 秒刷新。适用于两种环境。 |
| `container-control.10s.py` | 每 10 秒刷新。 |
| `container-control.30s.text.py` | 用 Containers ○ 或 Containers ● 代替图标。 |
| `container-control.py` | SwiftBar 加载时运行，之后不会自动轮询。菜单操作仍可触发刷新。 |

## 常见问题

- **刷新后菜单变灰**，请完全退出再打开 SwiftBar。为避开 [SwiftBar #515](https://github.com/swiftbar/SwiftBar/issues/515)，在 2.1.0 和 2.1.1 上点击分组会原地展开。其他 SwiftBar 版本可将文件改名为 `container-control.30s.fold.py` 强制使用此模式。
- **启动失败**，在「Colima (default) → 诊断」中选「启动并记录详细日志」，再看最近一次 Colima 日志和 Lima 宿主机日志。分享前请隐去敏感信息。
- **出现 Rosetta 警告**，搭载 Apple 芯片且运行 macOS 27 及以上版本的 Mac 新建实例时默认开启 VZ 的 Linux x86_64 转译。已有实例沿用原配置。宿主机支持转译不能保证虚拟机内已启用。
- **看不到容器**，运行 `docker context ls` 检查连接。默认实例使用 `colima`，其他实例使用 `colima-实例名`。设置 `COLIMA_XBAR_DOCKER=0` 可关闭 Docker 轮询。

基于 [unixorn/lima-xbar-plugin](https://github.com/unixorn/lima-xbar-plugin) 改写，使用 [Apache-2.0 许可证](LICENSE)。
