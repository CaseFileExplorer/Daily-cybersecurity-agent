"""Step 2: offline voiceover with Piper (free, no account), plus word timings for captions.

Each sentence is synthesised separately, so sentence start/end times are exact; words inside a
sentence get times in proportion to their length. Output: voice.wav and timings.json.
"""
import json
import re
import wave
from pathlib import Path

RATE_FALLBACK = 22050


def split_sentences(text):
    parts = re.split(r"(?<=[.!?…])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _weight(word):
    return max(2, len(re.sub(r"[^\w]", "", word)) + (2 if word.endswith(",") else 0))


class PiperTTS:
    def __init__(self, voice_name, voices_dir, length_scale=1.0):
        try:
            from piper_tts import PiperVoice, SynthesisConfig
        except ImportError:  # older package name
            from piper import PiperVoice, SynthesisConfig
        model = Path(voices_dir) / f"{voice_name}.onnx"
        if not model.exists():
            raise FileNotFoundError(f"Piper voice not found: {model}. Download it with:\n"
                                    f"  python -m piper.download_voices {voice_name} --download-dir {voices_dir}")
        self.voice = PiperVoice.load(str(model))
        self.cfg = SynthesisConfig(length_scale=length_scale)
        self.rate = self.voice.config.sample_rate

    def say(self, text):
        """Return mono 16-bit PCM bytes for one sentence."""
        pcm = bytearray()
        for chunk in self.voice.synthesize(text, syn_config=self.cfg):
            pcm += chunk.audio_int16_bytes
        return bytes(pcm)


class FakeTTS:
    """For testing without a voice model: a soft tone whose length matches normal speech speed."""
    rate = RATE_FALLBACK

    def say(self, text):
        import math
        n = int(self.rate * (0.25 + 0.36 * len(text.split())))
        out = bytearray()
        for i in range(n):
            v = int(2500 * math.sin(2 * math.pi * 180 * i / self.rate) * (0.5 + 0.5 * math.sin(i / 900)))
            out += v.to_bytes(2, "little", signed=True)
        return bytes(out)


def make_voiceover(episode, out_dir, cfg, voices_dir, fake=False):
    vc = cfg["voice"]
    tts = FakeTTS() if fake else PiperTTS(vc["piper_voice"], voices_dir, vc.get("length_scale", 1.0))
    rate = tts.rate
    gap_s, gap_scene = vc.get("gap_between_sentences", 0.28), vc.get("gap_between_scenes", 0.55)
    silence = lambda sec: b"\x00\x00" * int(rate * sec)

    audio, t = bytearray(silence(0.35)), 0.35
    words, scenes = [], []
    for si, scene in enumerate(episode["scenes"]):
        s_start = t
        sentences = split_sentences(scene["narration"])
        for k, sentence in enumerate(sentences):
            pcm = tts.say(sentence)
            dur = len(pcm) / 2 / rate
            toks = sentence.split()
            ws = [_weight(w) for w in toks]
            # Piper adds a little lead-in/out silence; keep words inside the middle 92% of the clip
            a0, span = t + dur * 0.04, dur * 0.92
            acc = 0
            for w, wt in zip(toks, ws):
                start = a0 + span * acc / sum(ws)
                acc += wt
                end = a0 + span * acc / sum(ws)
                words.append({"word": w, "start": round(start, 3), "end": round(end, 3), "scene": si})
            audio += pcm
            t += dur
            if k < len(sentences) - 1:
                audio += silence(gap_s); t += gap_s
        scenes.append({"start": round(s_start, 3), "end": round(t, 3)})
        audio += silence(gap_scene); t += gap_scene
    audio += silence(0.8); t += 0.8

    out_dir = Path(out_dir)
    with wave.open(str(out_dir / "voice.wav"), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(rate); wf.writeframes(bytes(audio))
    timings = {"duration": round(t, 3), "words": words, "scenes": scenes}
    (out_dir / "timings.json").write_text(json.dumps(timings, indent=1), encoding="utf-8")
    return timings
