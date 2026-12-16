# Echo Dot Bridge

[简体中文](README.md) · [Setup and troubleshooting](SETUP.md) · [Wake words](config.example.toml) · [Light ring](ring/README.md) · [MIT](LICENSE)

Say **Hey Dot** or **Hello Dot** to a second-generation Echo Dot, wait for the call to connect, then talk to ChatGPT Dot. The Action button can also start or end the call. The original installation was tested with conversations in Mandarin.

Built on [Buddy Hadry’s dotdot v0.2.0](https://github.com/buddyh/dotdot/tree/v0.2.0), this repository packages the Linux host scripts, two wake phrases, service recovery settings and read-only diagnostics from one home installation. It requires an **Echo Dot 2 (biscuit)** already running Nura / postmarketOS. Stock firmware, other generations and full-size Echo speakers are outside the tested setup.

```mermaid
flowchart LR
    A["Echo Dot 2<br/>Local wake words · Action button"] <-->|"SSH tunnel"| B["Linux host<br/>dotdot · Private PipeWire"]
    B <--> C["Dedicated Chrome profile"]
    C <-->|"Internet"| D["ChatGPT Dot call"]
```

## What changed

| Problem | Approach |
| --- | --- |
| One speaker often had to repeat the wake phrase | Use the call microphone stream for keyword detection too. Give Hey Dot its own score and threshold. |
| No regular desktop on the server | The [launcher](host/voice-stack) creates private 16 kHz mono virtual devices and starts the browser backend in a separate D-Bus session. |
| Manual reconnection after a service failure | Two [systemd user services](systemd/) supervise the bridge and SSH tunnel separately. An optional [OpenRC override](speaker/dotdot-satellite.conf.append) supervises the satellite. |
| A test connection can displace the real speaker | The [status command](host/status.py) checks the current connection, authenticated greeting and audio devices without opening another satellite session or placing a call. |

## Voice countdowns

With the optional [Mandarin timer relay](timers/README.md#english), say “帮我定时十分钟” or “能不能给我定个三分钟的闹铃” after connecting. The speaker saves the countdown locally. A spoken confirmation ends the call. Wake it again to check, adjust, pause, resume or cancel up to 12 timers. The speaker chimes and flashes at expiry. Press Action to dismiss. Regular conversations stay open. Local speech detection introduces some delay.

## Light ring

[Ring Studio](ring/README.md#english) offers [18 animations](ring/animations/), a 12-segment editor, a sequence builder and local audio-to-light conversion. Run `python3 ring/effects.py my-ring` and open `my-ring/index.html` to edit offline, save recipes and export animations. The [13-second call demo and optional adapter](ring/LIVE.md#english) cover direction and speaker-responsive light. The installer leaves the speaker unchanged. Live call lighting still needs hardware testing.

## Try a temporary install

Run the tests from the repository root as a regular Linux user with Bash and Python 3.11+. They install into temporary home directories and need no account or speaker.

```bash
python3 -B -m unittest discover -s tests -v
```

[Follow the setup guide](SETUP.md) for dependencies, the two different binaries, login, restricted forwarding, first use, recovery and removal. Test a call before enabling startup at boot.

## Results from one speaker

One person tried Hey Dot three times from their usual spot. All three attempts worked on the first try. Both wake phrases and Mandarin calls worked. Interrupting the tunnel, bridge or speaker process individually returned the device to standby in about 18, 17 and 20 seconds respectively. These were single trials on the original installation. See [validation](SETUP.md#validation) for the scope of the packaged tests.

On three held-out recordings, the original input detected zero phrases, the call input detected two and the tuned settings detected all three. Thirteen of 20 deliberately similar synthetic phrases still triggered the detector. These small samples cannot predict everyday accuracy. **A wake phrase does not verify who is speaking.** Tune it in your own room and end calls before private conversations. Cold boot, real Wi-Fi loss, long-term false wakes and hardware mute during calls still need testing.

## Data and credits

Wake detection runs on the speaker. Once connected, audio goes through the host to an online call. You need an account with access to Dot calls. Login expiry or page changes can break the call flow. This project is independent of Amazon and OpenAI.

[dotdot](https://github.com/buddyh/dotdot/blob/v0.2.0/LICENSE) supplies the satellite, browser call backend and audio protocol. [pmaports-biscuit](https://github.com/liamtw22/pmaports-biscuit) provides the OS port. [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) handles keyword spotting. Obtain dependencies separately under their upstream licenses. The scripts and documentation here use the MIT license. No firmware, models, recordings, account data or device backups are bundled.
