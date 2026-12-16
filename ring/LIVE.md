# 通话灯光 · Call lighting

[中文](#cn) · [English](#english) · [灯环编辑器 / Editor](README.md)

<a id="cn"></a>
## 先在电脑上看

在仓库根目录运行下方命令。生成路径必须是新文件。第一行只生成本地网页，不连接设备，不访问麦克风或音频服务。点「完整演示」播放 13 秒合成信号，拖动方向或切换颜色。

```sh
python3 -B -m ring.live_demo demo.html
python3 -B -m unittest discover -s tests -v
```

## 可选的设备端适配器

[适配器](live.py)默认关闭，主安装脚本不安装它。目标为已运行 Nura / postmarketOS、biscuit-ring 和 dotdot v0.2.0 的 Echo Dot 第二代。只会向原灯环播放器提交一个短时自定义层。

| 事件 | 显示 | 单次状态上限 |
| --- | --- | ---: |
| 接通中 | 紫光环绕 | 10 秒 |
| 聆听 | 用原有方向服务指向说话一侧。没有方向时显示暗青背景 | 30 秒 |
| 回答 | 随扬声器响度改变光弧宽度和亮度 | 60 秒 |
| 错误 | 两次琥珀色起伏 | 2.2 秒 |
| 结束 | 只停止自己的灯效 | 立即 |

每 50 毫秒取一组输出强度。轻声偏青，平稳偏蓝，一秒内三次明显起伏转为暖金。这里只描述节奏，不推断心情。语音程序不提供语义情绪标签。如果将来有可信的本地调用方，它可在回答时向专用事件管道写入一行 `mood happy` 等指令。仅接受编辑器现有的八种情绪键，最长 4 秒，下一次状态转换时清除。不会发送对话、转写或调用外部模型。

仅回答期间启动 `parec` 读取 `biscuit_speaker.monitor`。这一路也可能混入音箱同时播放的其他声音。只在内存计算强度，不保存原声。读不到时显示低亮蓝光。静音、系统灯光占用、设备状态不明或音乐可视化活动时退出当前效果，下一条有效状态才重新参与。单次播放最多 0.8 秒，需要程序续播。若上游消失且未送达停止事件，由表内上限收回。

## 部署边界与恢复

仅在已授权、空闲、未静音的目标音箱上进行。先核对设备、版本、系统播放器和方向服务，确认系统扬声器回送的准确名称。保留原卫星配置和运行状态。以下是管理员核对清单，默认安装不会运行这些步骤。

1. 在新建且仅管理员可写的 `/var/lib/dotdot/light/ring/` 下放入 `live.py`、`routing.py` 和 `effects.py`，均用本项目同一版文件。以 `/var/lib/dotdot/light` 为工作目录。先运行 `python3 -E -s -B -m ring.live preview`，仅显示 4.2 秒的暖光，不启动音频读取。核对结束熄灭和系统提示。若有异常，不继续。
2. 用 [OpenRC 服务模板](../speaker/dot-ring.openrc) 配置独立服务 `dot-ring`。先单独启动，确认 `/run/dot-ring/events` 为管理员专用 FIFO。保持 `/run/biscuit-ring/control` 归系统所有。不要从系统控制管道读取。只把卫星配置中已有的 `ring_control_fifo` 值改为新管道，重启语音端。确认服务、方向、打断、静音、音量、正常挂断、断线和重新连接。通过前不要加入开机启动。
3. 回退时先恢复此前备份的灯环管道配置并重启语音端，确认原通话和灯光恢复，再停止并移除自建服务及其独立目录。不要覆盖后来改过的其他配置。无需改音频、唤醒词、登录或配对。

**验证范围。** 隔离 Linux FIFO 测试采用合成音，覆盖亮度、节奏、切换、静音和退出。设备端在内存中解析 48 组灯光数据并模拟了 12 个方向。在一台 Echo Dot 二代上启用后，检查了 12 段共 36 路 LED 驱动的亮度读数。三声强弱不同的测试音分别点亮最多 5、9 和 7 段，停顿时归零。使用原卫星程序和隔离的本地模拟通话验证了聆听、扬声器回送、回答、挂断和断线退灯。系统音量提示可抢占显示。方向指示与传感器的读数一致，未以真实站位校准。

这些是单台设备上的驱动读数和受控测试。实际视觉亮度、物理静音键、真人通话和整机断电重启仍需单独验证。

<a id="english"></a>
## English

Run the commands above at the repository root with Python 3.11+ and a new output filename. The standalone 13-second demo uses synthetic data only. Select **Full demo** or adjust the angle and reply colour. The primary installer does not install or enable the optional [device adapter](live.py).

The target is a second-generation Echo Dot running Nura / postmarketOS, biscuit-ring and dotdot v0.2.0. Connecting uses a violet orbit for up to 10 seconds. Listening requests the existing speaker-direction overlay for up to 30 seconds. An unavailable angle leaves a dim teal background. During replies, the arc follows output energy for up to 60 seconds. Errors get an amber cue for 2.2 seconds. Idle stops only our layer. Each play expires within 0.8 seconds unless refreshed. A missed upstream stop falls back to the state limit.

During speech only, `parec` targets `biscuit_speaker.monitor`, which can include concurrent playback. No raw audio is saved. The adapter computes a level every 50 ms. Soft, steady and lively patterns follow energy and rhythm. Unavailable audio falls back to a dim indicator. No text analysis or emotion inference takes place. A trusted local producer can optionally send one of the eight editor mood keys as a line such as `mood happy` on the private FIFO during speech. The tint lasts at most four seconds or until a state change. Competing activities, mute, unknown state and the music visualiser retire the cue until a new event.

### Opt-in operator checklist

1. Verify the authorized speaker is idle and unmuted. Confirm versions, monitor, renderer and direction service. Back up the current satellite configuration. In a new, administrator-owned `/var/lib/dotdot/light/ring/` directory, place the matching `live.py`, `routing.py` and `effects.py`. From `/var/lib/dotdot/light`, run `python3 -E -s -B -m ring.live preview`. Check the 4.2-second warm fade and return to idle. The preview never opens audio.
2. Use the [OpenRC template](../speaker/dot-ring.openrc) for a separate `dot-ring` service. Start it first. Verify the root-only FIFO at `/run/dot-ring/events`. Never read from the system control FIFO. Point only the existing satellite `ring_control_fifo` setting at the private FIFO and restart the satellite. Verify direction, interruption, mute, volume, call end and reconnect before opting into boot startup.
3. To roll back, restore the prior FIFO setting without disturbing later changes. Restart and verify the satellite, then disable and remove the dedicated service and its own files. Keep audio, wake words and credentials unchanged.

**Validation.** Isolated Linux tests exercise real FIFOs and synthetic PCM. The device parser accepted 48 inputs in memory and 12 simulated directions. On one Echo Dot 2, all 36 LED driver channels across 12 segments showed activity. Three test tones of different amplitudes lit up to 5, 9 and 7 segments respectively, returning to zero in the gaps. An isolated local call fixture exercised the actual satellite program, device speaker, output monitor, listening and speaking transitions, hangup and disconnect. The system volume indicator preempted the custom layer. The light followed sensor readings, without calibration against the actual position of a person.

These results cover one unit under controlled conditions. Optical brightness, physical mute-button behavior, live conversation and full power-cycle recovery still require separate checks.

### 依据 / Sources

- [dotdot v0.2.0 · events](https://github.com/buddyh/dotdot/blob/v0.2.0/src/satellite/hardware.rs#L43-L76) · [state changes](https://github.com/buddyh/dotdot/blob/v0.2.0/src/satellite/daemon.rs#L417-L475) · [browser audio](https://github.com/buddyh/dotdot/blob/v0.2.0/src/backends/browser_call.rs#L266-L316)
- [biscuit v1.0 · direction](https://github.com/liamtw22/pmaports-biscuit/blob/v1.0/device/testing/device-amazon-biscuit/biscuit-ring.py#L422-L433) · [effect loading](https://github.com/liamtw22/pmaports-biscuit/blob/v1.0/device/testing/device-amazon-biscuit/biscuit-ring.py#L751-L793)
