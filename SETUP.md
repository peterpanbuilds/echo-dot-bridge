# 安装与排障 · Setup and troubleshooting

[中文](README.md) · [English](README.en.md) · [dotdot v0.2.0](https://github.com/buddyh/dotdot/tree/v0.2.0)

## 1. 准备 · Prerequisites

- 音箱需已运行 Nura / postmarketOS，具备麦克风、灯环、按键和 SSH。先核对 [biscuit 机型与系统说明](https://github.com/liamtw22/pmaports-biscuit/blob/main/installer/INSTALL.md)。本项目不刷机。保留本机恢复备份。
- 主机参考环境为 Ubuntu Server 26.04 x86-64、systemd 用户服务、Bash、Python 3.11+、OpenSSH、Chrome、PipeWire 1.6、WirePlumber 0.5。需要能通过图形会话在这台主机上完成一次登录，之后可无桌面运行。
- 免按键唤醒还需在音箱准备 ONNX Runtime、兼容的 sherpa-onnx 动态库和模型。按 [上游唤醒指南](https://github.com/buddyh/dotdot/blob/v0.2.0/docs/WAKEWORD.md)准备，实机使用 sherpa-onnx 2.0.4。只试按键可先设置 `enable_wake_word = false`。
- 以专用普通用户运行。以下命令在同一 Bash 会话执行。先检查默认位置没有存量安装，脚本会拒绝覆盖。

Use a second-generation **biscuit** already running Nura / postmarketOS with working audio, buttons, ring and SSH. Check [device support](https://github.com/liamtw22/pmaports-biscuit/blob/main/installer/INSTALL.md) and keep your own recovery backup. No flashing is performed here.

Reference host: Ubuntu Server 26.04 x86-64, systemd user services, Bash, Python 3.11+, OpenSSH, Chrome, PipeWire 1.6 and WirePlumber 0.5. Use a dedicated regular user and the same Bash session. A graphical session on the host is needed for initial login. The bridge then runs headless. For hands-free use, follow the [wake guide](https://github.com/buddyh/dotdot/blob/v0.2.0/docs/WAKEWORD.md) for ONNX Runtime, sherpa-onnx (2.0.4 in the original setup) and the model. For a button-only trial, set `enable_wake_word = false` before deploying.

```bash
# Ubuntu host, with Chrome installed separately
sudo apt install python3 openssh-client iproute2 dbus-daemon pipewire-bin pipewire-pulse wireplumber pulseaudio-utils
for tool in ssh ss dbus-run-session pipewire pw-cli wireplumber pipewire-pulse pactl; do
    command -v "$tool" || echo "Missing $tool"
done
# From the repository root
python3 -B -m unittest discover -s tests -v
bash install.sh
base="$HOME/.local/share/echo-dotdot"
```

安装脚本只在此用户的 `~/.local/share/echo-dotdot` 与 `~/.config/systemd/user` 放置文件，创建独立密钥。遇到报错先停止。它不会下载二进制文件、登录、部署音箱或启动服务。

The installer stages files in the two directories above and generates a local pairing secret. Stop on any error. It refuses existing paths. It does not download binaries, sign in, deploy to the speaker or start services.

## 2. 版本与配置 · Binaries and configuration

从 [v0.2.0 发行页](https://github.com/buddyh/dotdot/releases/tag/v0.2.0) 分别取得下表两个压缩包，按发行页 `SHA256SUMS.txt` 比对哈希。分开解压，把包内的 `dotdot` 安装到对应位置。两个文件不能互换。

Get both archives from the [v0.2.0 release](https://github.com/buddyh/dotdot/releases/tag/v0.2.0). Verify them against its `SHA256SUMS.txt`. Extract separately and install each enclosed `dotdot` at its designated path on the Linux host.

| 压缩包 · Archive | 本机目标 · Destination | 用途 · Use |
| --- | --- | --- |
| `dotdot-linux-x86_64.tar.gz` | `$base/bin/dotdot` | Linux 主机 / host |
| `dotdot-linux-aarch64-musl.tar.gz` | `$base/bin/dotdot-satellite` | 部署到音箱 / deployment payload |

```bash
chmod 700 "$base/bin/dotdot" "$base/bin/dotdot-satellite"
"$base/bin/dotdot" --version
cd "$base/bridge"
python3 -B ../status.py --config-only
```

直接编辑安装后的 `config.local.toml`。配置从[示例](config.example.toml)生成，省略项沿用 [v0.2.0 默认值](https://github.com/buddyh/dotdot/blob/v0.2.0/src/config.rs)。使用独立的 `.chromium-profile`，保留 `127.0.0.1` 和 `biscuit`。不要上传配置、`.env`、浏览器资料、录音、日志或备份。不要在此目录再运行 `dotdot init`。配置检查只核对端点及文件权限。

Edit the installed `config.local.toml`. The [example](config.example.toml) inherits [v0.2.0 defaults](https://github.com/buddyh/dotdot/blob/v0.2.0/src/config.rs). Keep the dedicated `.chromium-profile`, loopback endpoints and `biscuit` alias. Keep your local configuration, `.env`, browser data, recordings, logs and backups private. Skip `dotdot init` here. The config check only verifies endpoints and file permissions.

## 3. 连接与登录 · SSH and login

在主机的 `~/.ssh/config` 把 `biscuit` 指向自己的音箱，使用独立 SSH 密钥。通过可信方式核对主机指纹后，确认无需交互就能登录。音箱 SSH 服务需允许该主机和用户远程转发到音箱的 `127.0.0.1:8765`。将权限限于该来源和监听地址，保持 `GatewayPorts no`。见 [OpenSSH 服务端说明](https://man.openbsd.org/sshd_config#PermitListen)。先保留原管理通道，切勿将此端口开放给局域网或公网。

In the host's `~/.ssh/config`, map `biscuit` to your speaker using a dedicated key. Verify the host fingerprint independently before testing unattended login. On the speaker, restrict remote forwarding to the intended user and source host, with [PermitListen](https://man.openbsd.org/sshd_config#PermitListen) limited to `127.0.0.1:8765` and `GatewayPorts no`. Keep an independent management session available. Keep both ends off the LAN and public Internet.

```bash
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes biscuit true
# Use a trusted graphical session on the Linux host, in $base/bridge
../bin/dotdot login --config config.local.toml
```

本人在专用浏览器中登录，核对目标 Dot 和通话按钮，再关闭该浏览器。下面的预演应指向 `biscuit`。确认目标和所有步骤后再部署。部署会写音箱并启动音箱服务。

Sign in yourself in the dedicated browser. Verify the intended Dot and call button, then close that browser. Check that the preview targets `biscuit`. The actual deploy writes to the speaker and starts its satellite service.

```bash
../bin/dotdot deploy --dry-run
```

```bash
# After reviewing the preview
../bin/dotdot deploy
systemctl --user daemon-reload
systemctl --user start echo-dotdot.service echo-dotdot-tunnel.service
python3 -B ../status.py
```

## 4. 使用与恢复 · Operation and recovery

先按圆点键试一次，再测试两个口令。每次接通后说话，短按圆点键结束。等灯环熄灭约 5 秒后再试。若经常误触发，先把 `hey dot :1.5 #0.12 @hey_dot` 换成 `hey dot @hey_dot`，保留第二句，重新预演并部署。建议记录 10 次常用位置测试和有背景声时的误触发。

Try the Action button first, then both phrases. Speak once connected. Press Action to end and wait about five seconds after the ring goes dark. For frequent false wakes, replace `hey dot :1.5 #0.12 @hey_dot` with `hey dot @hey_dot`, keep the second phrase, preview and redeploy. Try ten calls from your usual position and track false wakes with background sound.

```bash
# Optional, after a successful call
systemctl --user enable echo-dotdot.service echo-dotdot-tunnel.service
# Only if this account should run services before interactive login
sudo loginctl enable-linger "$USER"
python3 -B "$base/status.py"
```

音箱可选设置见 [OpenRC 片段](speaker/dotdot-satellite.conf.append)。先备份音箱 `/etc/conf.d/dotdot-satellite`，在文件末尾合并这三项，空闲时重启该服务后核对。再次部署可能覆盖片段。不要把不同设备指向同一条现役连接。

For optional speaker recovery, back up `/etc/conf.d/dotdot-satellite` on the speaker, merge the three [OpenRC settings](speaker/dotdot-satellite.conf.append) at the end, restart the satellite when idle and verify. Recheck after each deployment. Pair a single speaker to this bridge.

| 现象 · Symptom | 处理 · Action |
| --- | --- |
| 未自启 · Boot warning | 首次手动测试期间属预期。检查两个服务和 linger。Expected before enabling boot. Check both units and linger. |
| 无灯 · No ring | 检查硬件静音，再试圆点键。Check hardware mute and try the Action button. |
| 闪一下就灭 · Brief flash | 运行 `status.py`。若登录过期，先停止语音桥，重复登录后再启动。If login expired, stop the bridge, repeat login and start the bridge again. |
| 无连接 · Not paired | 检查 SSH 主机指纹、转发权限和端口占用。Check SSH host keys, forwarding policy and port conflicts. |
| 需要麦克风状态 · Check mic | `python3 -B "$base/status.py" --mic` 需音箱已有免交互读取状态文件的权限。Requires existing noninteractive permission to read speaker mic status. |

Windows 可为主机设置 SSH 别名 `dot-host`，再运行 [status.cmd](host/status.cmd)。最近一次接通只代表当时的登录状态。脚本不拨号。

On Windows, configure the host alias `dot-host` and run [status.cmd](host/status.cmd). A past success only reflects login at that time. The command places no calls.

```bash
# Host shutdown / 停止主机端并取消两个服务自启
systemctl --user disable --now echo-dotdot-tunnel.service echo-dotdot.service
```

卸载时只移除安装的两个用户服务文件，执行 `systemctl --user daemon-reload`。按个人需要另行保管或移除主机安装目录。音箱服务单独停用并还原原有转发设置。linger 影响整个用户，确认没有其他服务依赖再调整。

To uninstall, remove just the two installed user unit files and run `systemctl --user daemon-reload`. Handle the private install directory separately. Disable the speaker service separately and restore forwarding settings. Linger affects the whole user account. Check other services before changing it.

<a id="validation"></a>
## 5. 验证范围 · Validation

13 项测试覆盖临时安装、防覆盖、密钥文件权限、双口令、回环限制、连接身份、通话状态和脚本语法。另在独立的临时主目录中验证了上游部署预演和模拟通话。使用已安装的 Ubuntu 音频依赖、临时 Chrome 配置、本地模拟页、独立音频套接字和合成音。两段测试音均已回传并确认挂断。未在空白机器上从头安装所有系统依赖，也未用公开包重刷或重配家用音箱。

The 13 tests cover temporary installation, overwrite protection, key permissions, wake phrases, loopback checks, session identity, call status and shell syntax. A separate integration run verified the upstream dry run and a mock call in a temporary home using existing Ubuntu audio dependencies, a fresh Chrome profile, a local test page, separate audio sockets and synthetic tones. Both tones came back and hangup was confirmed. System dependencies were not installed from scratch on a blank host. The packaged release was not redeployed to the home speaker.
