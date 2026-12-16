# Echo Dot Bridge

[English](README.en.md) · [安装与排障](SETUP.md) · [唤醒配置](config.example.toml) · [灯环方案](ring/README.md) · [MIT](LICENSE)

把第二代 Echo Dot 接到常开的 Linux 主机上。说一句 **Hey Dot** 或 **Hello Dot**，等灯环亮起并接通，就可以用中文和 ChatGPT Dot 对话。短按圆点键也能接通或挂断。

这个项目整理了一台家用音箱的实际改造。它基于 [Buddy Hadry 的 dotdot v0.2.0](https://github.com/buddyh/dotdot/tree/v0.2.0)，提供 Linux 主机脚本、双口令配置、服务恢复设置和只读诊断。需要一台已经运行 Nura / postmarketOS 的 **Echo Dot 2（biscuit）**。原厂系统、其他代际和全尺寸 Echo 不在本次验证范围内。

```mermaid
flowchart LR
    A["Echo Dot 2<br/>本地唤醒 · 圆点键"] <-->|"SSH 隧道"| B["Linux 主机<br/>dotdot · 独立 PipeWire"]
    B <--> C["专用 Chrome 配置"]
    C <-->|"互联网"| D["ChatGPT Dot 通话"]
```

## 哪些改动最有用

| 遇到的问题 | 这套配置的做法 |
| --- | --- |
| 同一个人常要喊几遍 | 把唤醒检测也接到通话收音通道，只给 Hey Dot 设置单独的分数和阈值。 |
| 主机没有常用桌面 | [启动脚本](host/voice-stack)创建独立的 16 kHz 单声道虚拟麦克风和扬声器，浏览器使用单独的 D-Bus 会话。 |
| 重启服务后需要手动重连 | [两个用户服务](systemd/)分别管理语音桥和 SSH 隧道，音箱端可加 [OpenRC 恢复参数](speaker/dotdot-satellite.conf.append)。 |
| 排障时怕挤掉正在用的音箱 | [状态检查](host/status.py)核对实际连接、认证事件和虚拟音频，不新建音箱会话，也不发起通话。 |

## 语音倒计时

唤醒并接通后说「帮我定时十分钟」或「能不能给我定个三分钟的闹铃」。启用[中文计时器](timers/README.md)后，音箱保存倒计时，播报确认，自动回到待机。重新唤醒可查询、加减时间、暂停、恢复或取消。最多同时运行 12 个。到点本机响铃并闪灯，圆点键停铃。普通聊天仍可连续进行。此功能需要额外安装，使用本地语音识别，可能增加对话延迟。

## 灯环效果

[灯环工作室](ring/README.md)提供[18 套动画](ring/animations/)，可点选 12 段灯环、组合情绪、用本地短音频生成光弧。运行 `python3 ring/effects.py my-ring`，打开 `my-ring/index.html` 即可离线编辑、保存配方和导出动画。另有[13 秒通话演示与可选设备端程序](ring/LIVE.md)，支持方向指示与随扬声器响度变化的光弧。默认安装不改变音箱，真实通话中的灯效待实测。

## 先在空目录里试装

用普通 Linux 用户在仓库根目录运行。需要 Bash 和 Python 3.11 或更新版本。测试在临时主目录中安装，不连接设备，不需要账号。

```bash
python3 -B -m unittest discover -s tests -v
```

[按步骤安装](SETUP.md)包括依赖、主机和音箱两个不同的二进制文件、登录、受限转发、首次启动、恢复与卸载。先完成通话测试，再开启自启。

## 一台真机上的结果

同一位使用者在常用位置连续试了三次 Hey Dot，每次都一次唤醒。两句口令和中文通话均已实际使用。单独中断 SSH 隧道、语音桥和音箱进程后，分别约 18、17 和 20 秒恢复待机。这些数据来自原始安装，每项恢复只测了一次。公开安装脚本的测试范围见[验证记录](SETUP.md#validation)。

三段留出的口令录音，原收音识别 0 段，换通话收音识别 2 段，调参后识别 3 段。刻意挑选的 20 个合成近音样例中仍有 13 个误触发。样本很小，不能用来估算日常准确率。**唤醒词不验证身份。** 请按房间环境调整，涉及隐私时结束通话。断电冷启动、真实断网恢复、长期误唤醒率和通话中硬件静音仍待验证。

## 数据与署名

唤醒检测在音箱上进行，接通后音频经主机进入在线通话。需要能打开 Dot 通话页的账号，网页变化或登录失效可能影响接通。项目与 Amazon、OpenAI 无隶属关系。

音箱程序、浏览器通话和音频协议由 [dotdot](https://github.com/buddyh/dotdot/blob/v0.2.0/LICENSE) 提供。系统移植来自 [pmaports-biscuit](https://github.com/liamtw22/pmaports-biscuit)，关键词识别使用 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)。各依赖按上游许可单独取得。本仓库以 MIT 许可发布集成脚本和文档，不附固件、模型、录音、账号资料或设备备份。
