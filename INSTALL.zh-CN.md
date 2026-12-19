# 安装 FileToss

[English](INSTALL.md)

FileToss 下载即可使用：客户端默认连接 `drop.filetoss.win`，也可以在浏览器打开[同一地址](https://drop.filetoss.win/)。想用自己的服务器，见[自托管服务器](#自托管服务器)。

## 设备

从 [Releases](https://github.com/Mighty077/FileToss-releases/releases/latest) 下载，不需要 GitHub 账号。

- **macOS（Apple Silicon，macOS 13 或更新）** 打开 DMG，将 FileToss 拖到「应用程序」。
- **Windows（x64）** 选择 EXE 或 MSI 其中一个，运行安装程序。
- **电脑浏览器、手机和平板** 打开 [drop.filetoss.win](https://drop.filetoss.win/) 或你自己部署的 HTTPS 站点。iPhone 和 iPad 可在 Safari 中选择「分享 → 添加到主屏幕」。安卓设备可在浏览器菜单中安装。

安装包没有经过 Apple 公证，也没有 Windows 证书签名，第一次打开时系统可能会提示。Mac 上到「系统设置 → 隐私与安全性」允许打开 FileToss；Windows 上点「更多信息 → 仍要运行」。

桌面客户端可以自动更新：在菜单栏或托盘图标里选「检查更新…」。测试版（如 0.5.0-beta.2）会收到之后的每个版本，包括测试版和正式版。0.4.0 及更早版本会去旧地址找更新，0.4.1-beta.1 到 0.5.0-beta.2 的测试版找不到测试版更新，都需要手动安装一次新版本。

想让桌面客户端连接自己的服务器，在菜单栏或托盘图标里修改服务器地址。同一台服务器上的设备才能互相发现。

## 自托管服务器

自己部署服务器是可选的。装好 Docker 和 Docker Compose 后，把 [docker-compose.yml](deploy/docker-compose.yml) 下载到服务器上的一个文件夹，然后运行：

```bash
docker compose up -d
```

在局域网打开 `http://<服务器地址>:8080` 即可试用。数据保存在 `filetoss_data` 数据卷里。镜像同时支持 amd64 和 arm64，Docker Hub 上也有同名镜像 `mighty077/filetoss`。

更新服务器时运行 `docker compose pull && docker compose up -d`。更新桌面客户端不会更新服务器。

### HTTPS

日常使用请给服务器配上 **HTTPS**。添加到主屏幕、扫码和离线加密暂存都要求 HTTPS。任何反向代理都可以：转发到 8080 端口，并允许 WebSocket 升级。以 Caddy 为例：

```caddyfile
toss.example.com {
	# 不要加 encode，否则离线暂存的下载进度会出错。
	reverse_proxy 127.0.0.1:8080 {
		header_up X-Real-IP {remote_host}
		flush_interval -1
	}
}
```

反向代理和 FileToss 在同一台机器上时，设置 `FILETOSS_BIND_HOST=127.0.0.1`，外部就访问不到 8080 端口。

> [!TIP]
> 服务器能从公网访问时，请设置 `ACCESS_KEY`，只有知道口令的人才能连接。

### 设置

写在 `docker-compose.yml` 同目录的 `.env` 文件里。大多数情况用默认值即可。

| 变量 | 默认值 | 作用 |
| :--- | :--- | :--- |
| `ACCESS_KEY` | 无 | 连接时需要的口令 |
| `LAN_GROUP_MODE` | `paired-only` | 不配对时谁能互相看到：`paired-only`、`subnet24`、`private-all` 或 `exact` |
| `OFFLINE_MAX_FILE_MB` | `500` | 单个离线暂存的上限，单位 MB |
| `OFFLINE_MAX_STORAGE_MB` | `2048` | 离线暂存的总空间，单位 MB |
| `OFFLINE_TTL_HOURS` | `24` | 离线暂存保留多久后删除 |
| `OFFLINE_DEVICE_MAX_MB` | `0`（不限） | 每台设备同时最多暂存多少 MB。按发送方计算，对方接收后释放。需要 0.5.0 或更新版本。 |
| `OFFLINE_DEVICE_MAX_ITEMS` | `0`（不限） | 每台设备同时最多暂存几个文件。需要 0.5.0 或更新版本。 |
| `TURN_URL`、`TURN_USERNAME`、`TURN_CREDENTIAL` | 无 | 自己的 TURN 服务器，用于无法直连的网络 |
| `ICE_SERVERS_JSON` | 公共 STUN | 替换完整的 ICE 服务器列表。默认使用 Cloudflare 和 Google 的 STUN 服务器。 |
| `TRUST_PROXY` | `true` | 从代理请求头读取客户端地址。没有代理时设为 `false`。 |
| `FILETOSS_BIND_HOST` | `0.0.0.0` | Docker 在主机上发布端口的地址。代理在同一台机器上时用 `127.0.0.1`。 |
| `PORT` | `8080` | 主机上发布的端口 |

多人共用的服务器建议按设备限制，免得一个人占满所有人的空间，例如 `OFFLINE_MAX_FILE_MB=100`、`OFFLINE_DEVICE_MAX_MB=200`、`OFFLINE_DEVICE_MAX_ITEMS=5`、`OFFLINE_TTL_HOURS=12`。

## 反馈

请到 [Issues](https://github.com/Mighty077/FileToss-releases/issues) 提交，附上操作系统、FileToss 版本、客户端类型、复现步骤和脱敏日志。请勿提交密码、私钥、令牌、配对码或传输内容。
