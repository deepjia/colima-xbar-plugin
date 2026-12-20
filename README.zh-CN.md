# Colima Control

[English](README.md) · **简体中文**

在 macOS 菜单栏按需启动 Colima，查看 Docker 容器和镜像，用完就停。刷新菜单不会启动虚拟机。

## 依赖

- 推荐 **SwiftBar**，它比 [xbar](https://github.com/matryer/xbar/releases) 更新更频繁。请使用 SwiftBar 2.1.2 beta 1 或[更高版本](https://github.com/swiftbar/SwiftBar/releases)，避免刷新后子菜单变灰、无法展开。
- Python 3.9 或更高版本。
- [Colima](https://github.com/abiosoft/colima) 和 Docker CLI，可用 Homebrew 一起安装。

```sh
brew install colima docker
```

## 安装

打开 [colima-plugin.30s.py](colima-plugin.30s.py)，点 **Download raw file**，把下载的文件放进对应的插件目录。

| 应用 | 插件目录 |
| --- | --- |
| SwiftBar | 点 **SwiftBar → 打开插件目录…**，打开首次启动时自己选的目录，例如 `~/SwiftBar/`。 |
| xbar | 放到 `~/Library/Application Support/xbar/plugins/`，或在仓库根目录执行 `make install`。 |

升级时请替换旧脚本。若图标没有出现，在插件目录执行 `chmod +x colima-plugin.30s.py`，然后刷新全部插件。

## 菜单

| 入口 | 可以做什么 |
| --- | --- |
| 已停止 | 直接点「启动 default」，或在「default · 设置与诊断」里修改配置、排查启动问题。 |
| 运行中的实例 | 停止、重启、通过 SSH 登录或执行命令。退出菜单栏应用不会停止虚拟机。 |
| 容器 | 查看端口、打开本地网页、跟踪日志、进入终端或重启容器。 |
| 镜像 | 拉取、查看详情、复制引用或移除镜像。点「刷新镜像列表」可跳过两分钟缓存。 |
| 清理悬空镜像 | 先预览候选镜像，确认后对当前实例执行 `docker image prune --force`。 |

创建实例时按提示依次输入 CPU、内存和磁盘容量，留空使用 Colima 默认值。要调整配置，先停止实例，再选「编辑并启动…」。**数据盘扩容后无法原地缩小。**

## 语言和外观

「语言 / Language」默认跟随 macOS，也可以手动选择简体中文或英文。

| 文件名 | 效果 |
| --- | --- |
| `colima-plugin.30s.py` | 每 30 秒刷新。空心立方体表示全部停止，实心立方体表示有实例运行。 |
| `colima-plugin.10s.py` | 每 10 秒刷新。 |
| `colima-plugin.30s.text.py` | 用 Colima ○ 或 Colima ● 代替图标。 |
| `colima-plugin.py` | SwiftBar 加载时运行，之后不会自动轮询。菜单操作仍可触发刷新。 |

## 常见问题

- **刷新后菜单变灰**，请完全退出再打开 SwiftBar。为避开 [SwiftBar #515](https://github.com/swiftbar/SwiftBar/issues/515)，在 2.1.0 和 2.1.1 上点击分组会原地展开。其他 SwiftBar 版本可将文件改名为 `colima-plugin.30s.fold.py` 强制使用此模式。
- **启动失败**，在「设置与诊断 → 诊断」中选「启动并记录详细日志」，再看最近一次 Colima 日志和 Lima 宿主机日志。插件日志保存在 `~/Library/Logs/ColimaControl/`，分享前请隐去敏感信息。
- **出现 Rosetta 警告**，搭载 Apple 芯片且运行 macOS 27 及以上版本的 Mac 新建实例时默认开启 VZ 的 Linux x86_64 转译。已有实例沿用原配置。宿主机支持转译不能保证虚拟机内已启用。
- **看不到容器**，运行 `docker context ls` 检查连接。默认实例使用 `colima`，其他实例使用 `colima-实例名`。设置 `COLIMA_XBAR_DOCKER=0` 可关闭 Docker 轮询。

基于 [unixorn/lima-xbar-plugin](https://github.com/unixorn/lima-xbar-plugin) 改写，使用 [Apache-2.0 许可证](LICENSE)。
