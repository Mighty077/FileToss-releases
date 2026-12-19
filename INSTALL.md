# Installing FileToss

[简体中文](INSTALL.zh-CN.md)

FileToss works without any setup: the apps connect to `drop.filetoss.win`, and you can open the [same address](https://drop.filetoss.win/) in a browser. If you'd rather run your own server, see [Self-hosting](#self-hosting).

## Devices

Download from [Releases](https://github.com/Mighty077/FileToss-releases/releases/latest). No GitHub account needed.

- **macOS (Apple Silicon, macOS 13 or later)** Open the DMG and drag FileToss into Applications.
- **Windows (x64)** Run either the EXE or the MSI installer.
- **Browsers, phones and tablets** Open [drop.filetoss.win](https://drop.filetoss.win/), or your own server over HTTPS. On iPhone or iPad, choose Share → Add to Home Screen in Safari. On Android, install the app from the browser menu.

The installers aren't notarized by Apple or signed with a Windows certificate, so your system may warn you the first time. On a Mac, allow FileToss in System Settings → Privacy & Security. On Windows, choose More info → Run anyway.

The desktop app updates itself: choose **Check for updates…** from the menu bar or tray icon. Test versions (such as 0.5.0-beta.2) are offered every new version, test or final. FileToss 0.4.0 and earlier look for updates in an old place, and test versions 0.4.1-beta.1 to 0.5.0-beta.2 can't find test updates, so install a newer version by hand once.

To use your own server in the desktop app, set its address from the menu bar or tray icon. Devices can only find each other on the same server.

## Self-hosting

Running your own server is optional. With Docker and Docker Compose installed, download [docker-compose.yml](deploy/docker-compose.yml) to a folder on your server and run:

```bash
docker compose up -d
```

Open `http://<your-server>:8080` to try it on your local network. Data stays in the `filetoss_data` volume. The image is built for amd64 and arm64 and is also on Docker Hub as `mighty077/filetoss`.

To update the server, run `docker compose pull && docker compose up -d`. Updating the desktop app doesn't update your server.

### HTTPS

For everyday use, put the server behind **HTTPS**. Browsers require it for Home Screen installation, camera scanning and sealed drops (encrypted delivery to offline devices). Any reverse proxy works: forward to port 8080 and allow WebSocket upgrades. With Caddy, for example:

```caddyfile
toss.example.com {
	# Don't add encode: it breaks download progress for sealed drops.
	reverse_proxy 127.0.0.1:8080 {
		header_up X-Real-IP {remote_host}
		flush_interval -1
	}
}
```

When the proxy runs on the same machine, set `FILETOSS_BIND_HOST=127.0.0.1` so port 8080 isn't reachable from outside.

> [!TIP]
> If your server is reachable from the internet, set `ACCESS_KEY` so only people with the passphrase can connect.

### Settings

Put these in a `.env` file next to `docker-compose.yml`. The defaults work for most people.

| Variable | Default | What it does |
| :--- | :--- | :--- |
| `ACCESS_KEY` | none | Passphrase required to connect |
| `LAN_GROUP_MODE` | `paired-only` | Who can see each other without pairing: `paired-only`, `subnet24`, `private-all` or `exact` |
| `OFFLINE_MAX_FILE_MB` | `500` | Largest sealed drop, in MB |
| `OFFLINE_MAX_STORAGE_MB` | `2048` | Total space for sealed drops, in MB |
| `OFFLINE_TTL_HOURS` | `24` | How long a sealed drop waits before it's deleted |
| `OFFLINE_DEVICE_MAX_MB` | `0` (no limit) | Most data one device can have waiting at once, in MB. Counted per sender and freed when the recipient collects. Requires 0.5.0 or later. |
| `OFFLINE_DEVICE_MAX_ITEMS` | `0` (no limit) | Most sealed drops one device can have waiting at once. Requires 0.5.0 or later. |
| `TURN_URL`, `TURN_USERNAME`, `TURN_CREDENTIAL` | none | Your TURN server, for networks that block direct connections |
| `ICE_SERVERS_JSON` | public STUN | Replaces the full ICE server list. The default uses Cloudflare and Google STUN servers. |
| `TRUST_PROXY` | `true` | Read client addresses from proxy headers. Set it to `false` if there is no proxy. |
| `FILETOSS_BIND_HOST` | `0.0.0.0` | Host address Docker publishes the port on. Use `127.0.0.1` behind a proxy on the same machine. |
| `PORT` | `8080` | Port published on the host |

On a server many people share, limit each device so one person can't fill the space for everyone, for example `OFFLINE_MAX_FILE_MB=100`, `OFFLINE_DEVICE_MAX_MB=200`, `OFFLINE_DEVICE_MAX_ITEMS=5` and `OFFLINE_TTL_HOURS=12`.

## Feedback

Open an [issue](https://github.com/Mighty077/FileToss-releases/issues) with your OS, FileToss version, client type, steps to reproduce and redacted logs. Leave out passwords, private keys, tokens, pairing codes and transfer contents.
