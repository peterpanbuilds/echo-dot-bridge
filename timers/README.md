# 语音计时器 · Voice countdowns

[English](#english) · [安装 / Installation](#install) · [撤销 / Rollback](#rollback)

## 使用

先说 **Hey Dot** 或 **Hello Dot**，听到接通提示后再说计时指令。请等音箱复述名称和时间。每次处理完计时指令都回到待机，下一次说话需要重新唤醒。普通对话仍能连续聊天。响铃时，短按圆点键，或说一次唤醒词停铃。此时要接着聊天，请再唤醒一次。

| 目的 | 说法 |
| --- | --- |
| 开始 | 帮我定时十分钟 / 帮我倒计时二十秒 |
| 按时长设闹铃 | 能不能给我定个三分钟的闹铃 / 帮我设一个五分钟的闹钟 |
| 多项计时 | 帮我定一个八分钟的煮面计时器 / 开一个烤箱计时器，二十五分钟 |
| 查询 | 还剩多久 / 帮我看一下闹铃还有多久 |
| 调整 | 再给我加一分钟 / 把一号计时器减去三十秒 |
| 暂停或恢复 | 可以帮我把计时器暂停一下吗 / 恢复一号闹钟 |
| 取消 | 取消一号计时器 / 帮我取消所有的闹钟 |
| 单次专注或休息 | 开个番茄钟（25 分钟） / 开始专注十五分钟 / 开始短休息（5 分钟） |
| 管理专注或休息 | 番茄钟还剩多久 / 取消短休息 |
| 按用途命名 | 请在十分钟后提醒我喝水 / 喝水计时器还剩多久 |

说「一个半小时」会设为 90 分钟，半小时请说「三十分钟」。有多个计时器时，只说「暂停计时器」会得到提示，原计时保持不变。重新唤醒后说完整口令，例如「暂停一号计时器」。提醒内容用作名称，到点播放铃声。

支持 1 秒到 24 小时，最多同时 12 项，未命名的自动编号。多项时查询优先播报已到期或最先到期的一项，修改时要说名称或编号。倒计时显示剩余比例，最后一分钟变橙色。通话、静音灯及系统提示优先。到点本机播放短铃声，间隔约三秒，最长一分钟。停铃只结束已响的项目。已有计时不依赖通话或主机在线，离线可按圆点键停铃。扬声器仍需供电，音量沿用系统设置。重启后恢复依赖正确的系统时钟。

[语音桥](gateway.py)在已配对的主机上用 [SenseVoice](https://k2-fsa.github.io/sherpa/onnx/sense-voice/pretrained.html) 和 Silero VAD 检测简短中文指令，音箱[计时服务](speaker.py)确认后由 [MeloTTS](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/vits.html) 播报。通话仍须先联网。请在对方停下说话后单独说口令。识别会增加一定延迟，可能漏识或听错。未匹配的请求和打断回答的语音可能随普通对话发给在线服务。本模块不保存录音或转写，音箱仅保存名称与计时状态。请以实际听到的本机确认和查询结果为准。失败或不确定时先查询，避免重复创建。仅支持相对倒计时，不含日历闹钟或自动循环。

「三分钟的闹铃」从设好时开始倒数。「明早三点的闹钟」和每天重复的闹钟不在本地功能范围内。如果音箱只口头答应，通话仍在继续，请先问「还剩多久」核实，避免重复设置。请等音箱说完再下令。识别已开始的口令时，音箱切换到回答状态仍允许本地识别收尾。

接通后在线服务通常先说一句问候。问候一响，音箱会改用回声消除收音，刚开口的第一句容易漏听。语音桥因此先把开场的在线音频存起来，等第一句说完再播放：你说话时已经说完的问候会跳过，回答完整播放，通常晚 0 到 1 秒开始。最多存 6 秒。环境很吵、本地没听出人声时，回答可能晚几秒。

「定十六分钟」与「定时六分钟」读音相同，识别结果常常一样。遇到「定十X分钟」，语音桥不设置，只问是六分钟还是十六分钟。请重新唤醒，说「六分钟计时器」或「十六分钟计时器」。

<a id="english"></a>
## English

This opt-in timer layer recognizes Mandarin. Wake the speaker and wait for the connection before speaking. The examples above cover starting, naming, querying, adjusting, pausing, resuming, cancelling and one-shot focus or break timers. A local reply ends the interaction. Wake again to ask another question. Ordinary conversations stay open. Press Action to silence a ringing timer, even offline. A wake word also dismisses it when connected. Wake again to talk.

Run up to twelve 1-second to 24-hour timers. Unnamed timers receive numbers. Specify a name or number to change one of several timers. The light arc shows time remaining, turns orange in the last minute and pulses at expiry. System indicators and calls take precedence. Chimes follow speaker volume and expire after one minute. Confirmed timers survive a lost connection. Power is required and recovery across boots depends on an accurate clock.

Calls still need connectivity. Speech detection adds latency. Speak short standalone commands while the speaker is listening. Interruptions and unrecognized audio can reach the normal cloud call. This add-on saves no audio or transcripts. The speaker stores names and timing metadata. Verify the spoken duration and query before retrying if unsure. Recognition can fail. These are relative countdowns, with no recurring jobs or time-of-day alarms.

A request such as “能不能给我定个三分钟的闹铃” starts a three-minute countdown. If the assistant agrees but the call stays open, ask “还剩多久” to check before trying again. Let the speaker finish before starting a command. The relay can finish recognizing an utterance already in progress when playback starts.

The online call usually greets you first. Playback switches the speaker to its echo-suppressed microphone path, so a first sentence spoken over the greeting is easily missed. The relay therefore holds the call's opening audio until your first sentence ends. A greeting that finished while you spoke is skipped. The reply plays in full, usually starting 0 to 1 second later. Audio is held for at most 6 seconds. If noise hides your voice from local detection, the reply can start a few seconds late.

“定十六分钟” and “定时六分钟” sound the same and often transcribe identically. For “定十X分钟” the relay sets nothing and asks whether six or sixteen minutes was meant. Wake it again and say “六分钟计时器” or “十六分钟计时器”.

“一个半小时” means 90 minutes. Say “三十分钟” for half an hour. When a change could apply to several timers, the relay leaves them alone. Wake it again and give a complete command such as “暂停一号计时器” to pause timer one. You can also check the focus timer with “番茄钟还剩多久” or end a short break with “取消短休息”. A relative reminder uses the activity as the timer name and plays the usual chime.

<a id="install"></a>
## 安装 / Installation

仅限已完成[语音桥](../SETUP.md)与[通话灯环](../ring/LIVE.md)配置的二代 biscuit。仅安装到一台音箱。先确认固定的 SSH 别名、按键名称和实际的 PipeWire 设备，停用已有计时器或同名服务时请先核对归属。下列命令从发行仓根目录运行，适用于全新附加安装，遇到已有文件请停下核对。不要扩大 SSH 权限。

For one paired biscuit with the [bridge](../SETUP.md) and [ring files](../ring/LIVE.md) already in place. Check SSH host key, Action input (mt6779-keypad, key 583), biscuit_speaker and existing noninteractive administration first. Run from the repository root on a compatible Linux host. Use a fresh destination, preserve existing overrides and keep the original loopback-only SSH policy. Python 3.11+ on both ends. The host needs compatible CPU wheels, several hundred MB of RAM and about 1 GB of disk. Download models separately subject to their licenses. No model weights, pairing keys or personal settings are included.

### 1. 主机依赖 / Host dependencies

```bash
set -eu
umask 077
B="$HOME/.local/share/echo-dotdot"
K="$B/timer-kit"
U="$HOME/.config/systemd/user"
D="$U/echo-dotdot-tunnel.service.d"
test ! -e "$K" && test ! -e "$U/dot-timer.service" && test ! -e "$D/60-timer.conf" || exit 1
mkdir -m 700 "$K" "$K/assets"
cp -r timers "$K/"
python3 -m pip install --target "$K/lib" sherpa-onnx==2.0.4 websockets==15.0.1 numpy
(
 cd "$K/assets"
 src=https://github.com/k2-fsa/sherpa-onnx/releases/download
 curl -fLsS "$src/asr-models/silero_vad.onnx" -o silero_vad.onnx
 curl -fLsS "$src/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2" -o asr.tar.bz2
 curl -fLsS "$src/tts-models/vits-melo-tts-zh_en.tar.bz2" -o tts.tar.bz2
 sha256sum -c <<'HASHES'
9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6  silero_vad.onnx
7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e  asr.tar.bz2
e58351ed7149f290a54534538badd4077cdbe6fddc964b24d0bee870415d1514  tts.tar.bz2
HASHES
 tar -xjf asr.tar.bz2
 tar -xjf tts.tar.bz2
)
python3 -B -m unittest discover -s tests -v
```

### 2. 音箱 / Speaker

复制这三个文件到音箱自己的空目录。在音箱端以管理员身份从该目录执行以下命令。Copy the three source files below to an empty staging directory on the speaker, retaining their relative paths. Run there as root. The existing ring library must already be installed.

```sh
set -eu
L=/var/lib/dotdot/light
test -f "$L/ring/live.py"
test ! -e /etc/init.d/dot-timer
test ! -e /var/lib/dotdot/countdowns
mkdir -m 700 "$L/timers"
install -m 600 timers/speaker.py timers/clock.py "$L/timers/"
install -m 755 speaker/dot-timer.openrc /etc/init.d/dot-timer
rc-service dot-timer start
rc-update add dot-timer default
```

### 3. 主机切换 / Activate on the host

在无通话时切换。保留第 1 步的变量。空闲时检查配对成功，再做一次十秒倒计时。Use the shell variables from step 1. Activate with no call running. Verify the single paired session and test a ten-second timer before relying on the feature.

```bash
ssh -T -o BatchMode=yes biscuit sudo -n /usr/bin/python3 -I -B /var/lib/dotdot/light/timers/speaker.py request <<<'{"op":"snapshot"}'
install -m 600 systemd/dot-timer.service "$U/"
systemctl --user daemon-reload
systemctl --user enable --now dot-timer.service
for i in {1..100}; do test -S "$XDG_RUNTIME_DIR/dot-timer/voice.sock" && break; sleep .2; done
test -S "$XDG_RUNTIME_DIR/dot-timer/voice.sock"
mkdir -p "$D"
install -m 600 systemd/timer-tunnel.conf "$D/60-timer.conf"
systemctl --user daemon-reload
systemctl --user restart echo-dotdot-tunnel.service
sleep 10
python3 -B "$B/status.py" --mic  # use this revision of host/status.py in the installation
```

<a id="rollback"></a>
## 撤销 / Rollback

先取消不再需要的倒计时。主机端恢复原直连，音箱端再停止计时服务。Cancel unwanted countdowns first. Restore the direct tunnel on the host before disabling the speaker service. This leaves code and state intact.

```bash
# Host
mv "$HOME/.config/systemd/user/echo-dotdot-tunnel.service.d/60-timer.conf" "$HOME/.local/share/echo-dotdot/timer-kit/tunnel.disabled"
systemctl --user daemon-reload
systemctl --user restart echo-dotdot-tunnel.service
systemctl --user disable --now dot-timer.service
# Speaker (root)
rc-service dot-timer stop
rc-update del dot-timer default
```

## 验证范围 / Verification

两台二代音箱分别用合成中文触发三分钟计时，模拟通话结束后回读剩余时间。另用文本输入验证实机查询、加减、暂停、恢复、专注、休息、多项消歧和取消。隔离浏览器和本地模拟网页验证普通聊天、计时挂断和再次唤醒。此前的八秒响铃测试核对了扬声器回送和灯环驱动。停铃用模拟按键。真人端到端计时、实际按键、完整断电和其他机型待验证。

开场暂存按一台音箱 22 次通话的状态记录设定时间。单元测试和故意改坏代码的检查之外，还在主机上用真实 SenseVoice 和 Silero VAD 实时跑了合成中文语音：20 个场景里问候没有盖住人声，16 个对话场景的回答完整，其中一个嘈杂场景晚了约 4 秒。日常实际使用仍在验证。

On two second-generation speakers, a synthetic Mandarin request started a three-minute countdown. Readback confirmed it continued after the simulated call. Scripted transcripts exercised queries, adjustments, pause, resume, focus, breaks, ambiguous changes and cancellation on each speaker. Isolated browsers with local mock pages tested conversation, hangup and reactivation. Earlier eight-second tests checked chimes and LEDs through the speaker monitor and driver. Button events were simulated. Human voice commands in real calls, physical button presses, power cycles and other models remain unverified.

The opening hold is tuned on state logs from 22 calls on one speaker. Beyond unit and mutation tests, synthetic Mandarin speech ran in real time through SenseVoice and Silero VAD on the host. In 20 scenarios the greeting never played over the voice and all 16 conversational replies played in full, one noisy case about 4 seconds late. Everyday use is still being checked.
