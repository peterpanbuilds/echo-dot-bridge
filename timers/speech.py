"""Host-side inference. Input/output buffers are transient, mono 16 kHz PCM."""
from pathlib import Path
import re
import threading

ASR = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17"
TTS = "vits-melo-tts-zh_en"
_TIMER_HINT = re.compile(r"[定订设计记即秒分时钟剩还加减停消恢复继续号提醒专注番茄休息闹铃缩延]|倒数")
_OPENING = re.compile(r"嗯?(?:请问)?(?:[你您]?(?:能不能|可不可以|可以|能)(?:请[你您]?)?"
                      r"|麻烦[你您]?|请[你您]?)(?:现在)?(?:帮我|给我)?")


class Speech:
    def __init__(self, root):
        import numpy
        import sherpa_onnx as s
        self.np, self.s = numpy, s
        a, v = Path(root) / ASR, Path(root) / TTS
        self.asr = s.OfflineRecognizer.from_sense_voice(
            model=str(a / "model.int8.onnx"), tokens=str(a / "tokens.txt"),
            language="zh", use_itn=False, num_threads=3)
        self.vad = s.VadModelConfig()
        params = self.vad.silero_vad
        params.model = str(Path(root) / "silero_vad.onnx")
        params.threshold = .42
        params.min_speech_duration = .12
        params.min_silence_duration = .4
        params.max_speech_duration = 60.
        self.tts = s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(
            vits=s.OfflineTtsVitsModelConfig(model=str(v / "model.onnx"),
                                             lexicon=str(v / "lexicon.txt"),
                                             tokens=str(v / "tokens.txt")), num_threads=3)))
        self.lock = threading.Lock()

    def decode(self, frames):
        audio = self.np.frombuffer(b"".join(x[5:] for x in frames), "<i2")
        with self.lock:
            stream = self.asr.create_stream()
            stream.accept_waveform(16000, audio.astype(self.np.float32) / 32768)
            self.asr.decode_stream(stream)
            return stream.result.text.strip()

    def render(self, text):
        np = self.np
        with self.lock:
            voice = self.tts.generate(text, sid=0, speed=1.05)
        x = np.asarray(voice.samples)
        if not len(x):
            raise ValueError("Empty reply")
        # Low-pass the 44.1 kHz voice before conversion to the satellite format.
        width = 16
        axis = np.arange(-width, width + 1)
        kernel = np.sinc(axis * (14400 / voice.sample_rate)) * np.hamming(len(axis))
        y = np.convolve(x, kernel / kernel.sum(), mode="same")
        audio = np.interp(np.arange(0, len(y), voice.sample_rate / 16000), np.arange(len(y)), y)
        return (np.clip(audio, -1., 1.) * 24575).astype("<i2").tobytes()


class Detector:
    """Keep short possible commands local. Release unrelated speech early."""
    def __init__(self, model):
        self.model = model
        self.vad = model.s.VoiceActivityDetector(model.vad, buffer_size_in_seconds=12)
        self.reset()

    def reset(self):
        self.vad.reset()
        self.pending = []
        self.tail = b""
        self.talking = self.released = False
        self.prefix_frame = 96

    def drain(self):
        """Return buffered, unsent frames without interpreting a partial phrase."""
        frames = self.pending
        self.reset()
        return frames

    def feed(self, frame):
        self.pending.append(frame)
        self.tail += frame[5:]
        np = self.model.np
        while len(self.tail) >= 1024:
            block, self.tail = self.tail[:1024], self.tail[1024:]
            self.vad.accept_waveform(np.frombuffer(block, "<i2").astype(np.float32) / 32768)
        self.talking |= self.vad.is_speech_detected()
        if not self.vad.empty():
            self.vad.pop()
            text = "" if self.released else self.model.decode(self.pending)
            frames = self.pending
            self.reset()
            return text, frames
        if not self.talking:
            # Keep the beginning of short Mandarin commands, including negations.
            return "", [self.pending.pop(0)] if len(self.pending) > 26 else []
        if not self.released and len(self.pending) == self.prefix_frame:
            prefix = self.model.decode(self.pending)
            if not _TIMER_HINT.search(prefix):
                # A polite opening may end just before the timer verb. Give
                # only this case one more second before releasing normal chat.
                if self.prefix_frame == 96 and _OPENING.fullmatch(re.sub(r"[\s,，。？?]", "", prefix)):
                    self.prefix_frame = 146
                else:
                    self.released = True
        if self.released or len(self.pending) >= 400:
            self.released = True
            frames, self.pending = self.pending, []
            return "", frames
        return "", []
