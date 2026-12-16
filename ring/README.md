# Echo Dot 2 灯环工作室 · Ring Studio

[中文](#cn) · [English](#english) · [18 个动画文件 / Animation files](animations/)

<a id="cn"></a>
## 离线编辑

在仓库根目录执行。Python 3.11 及以上，无第三方依赖。目标目录必须是新目录。浏览器打开输出目录里的 `index.html` 即可播放对话、暂停、逐帧查看、下载当前动画。

```bash
python3 ring/effects.py my-ring
python3 ring/effects.py my-ring-night --level 35 --offset 0
python3 -B -m unittest discover -s tests -v
```

默认版本和[现成文件](animations/)一致。每帧 50 毫秒，12 段 RGB。所有动作只播一遍，最后一帧全黑，待机不留光。`--level` 从 1 到 100，缩放输出值，100 时单通道最高 220。实机另受环境亮度控制。`--offset` 从 0 到 11，每格转动 30°。先看笑弧，再校准真实朝向。

| 动作 / Cue | 时长 / Seconds | 表达 / Motion |
| --- | ---: | --- |
| [接通中 / Connect](animations/fx_dot_connect.animation) | 2.0 | 紫光绕一圈 / Violet orbit |
| [聆听 / Listen](animations/fx_dot_listen.animation) | 3.0 | 青色缓慢起伏 / Teal breathing arc |
| [说话 / Speak](animations/fx_dot_speak.animation) | 2.4 | 蓝色预设音节 / Scripted blue pulses |
| [结束 / Goodbye](animations/fx_dot_finish.animation) | 1.0 | 薄荷绿向内收拢 / Mint fade inward |
| [未接通 / Failure](animations/fx_dot_error.animation) | 2.2 | 琥珀色两次起伏 / Two amber pulses |
| [开心 / Joy](animations/fx_dot_happy.animation) | 1.8 | 金色笑弧 / Golden smile |
| [安慰 / Comfort](animations/fx_dot_comfort.animation) | 4.2 | 暖杏色呼吸 / Warm apricot breath |
| [好奇 / Curiosity](animations/fx_dot_curious.animation) | 2.4 | 两点绿光左右探望 / Two glancing green lights |
| [朝向 / Focus](animations/fx_dot_focus.animation) | 2.5 | 指向手选角度 / Manually aimed arc |
| [思考 / Thinking](animations/fx_dot_ponder.animation) | 3.2 | 紫色双彗星 / Violet comets |
| [大笑 / Laugh](animations/fx_dot_laugh.animation) | 2.2 | 三次跳动 / Three bounces |
| [害羞 / Blush](animations/fx_dot_blush.animation) | 3.0 | 两侧泛粉 / Rose cheeks |
| [惊喜 / Surprise](animations/fx_dot_surprise.animation) | 1.6 | 冰蓝波纹 / Ice blue ripple |
| [难过 / Sad](animations/fx_dot_sad.animation) | 3.4 | 蓝光下落 / Falling blue |
| [心动 / Heartbeat](animations/fx_dot_love.animation) | 2.8 | 双心跳 / Paired pulses |
| [晚安 / Sleep](animations/fx_dot_sleep.animation) | 4.4 | 暖月牙 / Warm crescent |
| [极光 / Aurora](animations/fx_dot_aurora.animation) | 4.2 | 双色流动 / Two flowing colours |
| [萤火虫 / Fireflies](animations/fx_dot_fireflies.animation) | 4.0 | 微光交替 / Scattered sparks |

### 做一段自己的灯光

1. 先点「情绪演示」看 13.7 秒的连续动作。选「朝向」，点击灯环改变基准角度。选择「逐段绘制」后可以直接点环上色，也可以按从顶部开始的顺时针编号绘制。支持撤销、擦除、旋转、呼吸和双心跳。亮度、角度、速度、拖尾、着色、镜像只改当前片段。
2. 「音频律动」以合成节奏开场。选择浏览器可解码的短音频，建议 WAV，最多 8 MB。浏览器在本机解码整个文件，只把前 12 秒转为每 50 毫秒一组的响度。预览静音，不使用麦克风。配方只保留响度，仍可反映原录音的节奏。安静段在默认无拖尾时熄灭。
3. 「加入编排」按当时的设置保留副本，最多 8 段。点击片段可修改副本再追加，原编排不会跟着改变。先清空再从头搭配，或撤回最后一段。「导出灯效」下载当前片段，「导出整段」顺序连接编排中的片段。循环仅供预览，导出总是有限时长。
4. 关闭页面前用「保存配方」下载 JSON，保留当前片段和编排。用相同生成强度和偏移的页面载入。页面不会自动存档、访问设备或上传文件。可选浏览器回归测试需要 Python Playwright 和 Chromium，在仓库根目录运行 `python3 tests/browser_ring.py my-ring/index.html`，使用默认生成参数。

## 通话联动

[13 秒合成演示与可选适配器](LIVE.md)使用独立的事件管道。适配器让原方向服务负责聆听指示，回答时依据扬声器输出的响度和节奏变化。默认安装不启用。八种情绪仍由人选择，不从语义判断情绪。

编辑器内的 11.4 秒对话使用预设节奏。[切换模型](routing.py)留作离线演练。设备上的源程序请求 `act_speaking` 和 `act_error`，现有动画却命名为 `act_tts_speaking` 和 `act_pipeline_error`。聆听的优先级也高于说话。适配器识别这两组名称并复用单个专属灯层。

**验证边界。** 18 个预设的 1,006 帧及 3 个编辑器样例的 435 帧经一台二代音箱已装的动画解析器在内存中读回，逐帧核对时长和 RGB。以上文件校验不点灯。另在一台设备上启用了可选适配器，验证了灯光驱动输出、合成音频响应、音量提示让位及模拟通话退灯。见[设备端实测与限制](LIVE.md)。

<a id="english"></a>
## English

From the repository root, run the commands above with Python 3.11+ and a new output directory. Open `index.html` locally to play one conversation, pause, step through frames or download a cue. The generator uses only the standard library. Defaults reproduce the [published animations](animations/). Each cue runs once in 50 ms frames with 12 RGB segments and ends on black. Set `--level` to 1–100 for intensity scaling, with a channel ceiling of 220 at 100. Ambient brightness still applies. Each `--offset` step (0–11) rotates by 30 degrees.

The 11.4-second example plays connect, listen, speak, listen and goodbye. Real state changes determine timing. Speech triggers a brief scripted pattern. The eight expressions, direction and thinking cue are manual. No microphone, transcript or emotion classifier is involved. The installer does not change the speaker.

### Make a custom clip

1. **Mood demo** plays a 13.7-second sequence. Select Focus and click the ring to change the reference angle. In Paint, use the ring or numbered buttons to draw clockwise from the top. Choose hold, rotation, breathing or double pulse. Adjust brightness, angle, speed, trail, tint and mirror per clip.
2. **Audio** starts with synthetic beats. Choose a short browser-decodable file up to 8 MB, preferably WAV. The browser decodes the entire file locally and converts up to the first 12 seconds into 50 ms energy levels. Playback is silent. The recipe retains the loudness pattern only, which can still reveal timing.
3. **Add to mix** snapshots a clip. Use up to eight clips. Click to edit a copy and append it as a new clip. Remove the last item or clear the mix to start over. Export the current effect or the full mix. Loop only affects preview.
4. **Save recipe** downloads the clip and mix as JSON. Reload with the same build level and offset. No autosave, uploads or device access. Optional browser tests use Python Playwright and Chromium. Run `python3 tests/browser_ring.py my-ring/index.html` against a default build.

### Call lighting

The [13-second demo and optional adapter](LIVE.md#english) use a separate event interface. The adapter requests the existing direction overlay while listening and follows speaker energy during a reply. Both sets of speaking and error names map to one dedicated layer so that an old listening cue cannot mask a reply. The [original model](routing.py) remains an offline exercise.

**Validation.** An installed Echo Dot 2 parser read 1,006 frames across 18 presets and 435 frames from three editor outputs in memory. Durations and RGB values matched. This file check was unlit. A separate trial with the optional adapter installed on one device verified LED driver output, tone response, volume preemption and cleanup after simulated calls. See [hardware results and limitations](LIVE.md#english).

### 依据 / Sources

- [dotdot v0.2.0 · ring events](https://github.com/buddyh/dotdot/blob/v0.2.0/src/satellite/hardware.rs#L40-L75) · [voice detection](https://github.com/buddyh/dotdot/blob/v0.2.0/src/backends/browser_call.rs#L277-L315)
- [biscuit v1.0 · frame format](https://github.com/liamtw22/pmaports-biscuit/blob/v1.0/device/testing/device-amazon-biscuit/biscuit-ring.py#L9-L25) · [loading and priorities](https://github.com/liamtw22/pmaports-biscuit/blob/v1.0/device/testing/device-amazon-biscuit/biscuit-ring.py#L751-L793) · [priority table](https://github.com/liamtw22/pmaports-biscuit/blob/v1.0/device/testing/device-amazon-biscuit/biscuit-ring-priorities.json#L54-L79)
- [Web Audio · decodeAudioData](https://developer.mozilla.org/en-US/docs/Web/API/BaseAudioContext/decodeAudioData) · [PCM channels](https://developer.mozilla.org/en-US/docs/Web/API/AudioBuffer/getChannelData)
