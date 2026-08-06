# -*- coding: utf-8 -*-
"""faster-whisper 封装，含幻觉过滤。"""
from faster_whisper import WhisperModel

import config

# Whisper 在纯音乐/静音上最常吐的日语套话，直接丢掉
HALLUCINATIONS = (
    "ご視聴ありがとうございました",
    "ご覧いただきありがとうございました",
    "チャンネル登録",
    "最後までご視聴",
    "字幕",
    "おやすみなさい",
    "ありがとうございました。ありがとうございました",
)


class ASR:
    def __init__(self, model=None, device=None, compute=None, threads=None, beam=None, prompt=None):
        self.beam = config.ASR_BEAM if beam is None else beam
        self.prompt = config.ASR_PROMPT if prompt is None else prompt
        self.model = WhisperModel(
            model or config.ASR_MODEL,
            device=device or config.ASR_DEVICE,
            compute_type=compute or config.ASR_COMPUTE,
            cpu_threads=config.ASR_THREADS if threads is None else threads,
        )

    def transcribe(self, audio):
        segments, _info = self.model.transcribe(
            audio,
            language="ja",
            task="transcribe",
            beam_size=self.beam,
            temperature=0.0,
            condition_on_previous_text=False,   # 流式下防止错误滚雪球
            initial_prompt=self.prompt or None,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 300},
            no_speech_threshold=0.6,
            compression_ratio_threshold=2.4,
            log_prob_threshold=-1.0,
        )
        out = []
        for s in segments:
            t = s.text.strip()
            if not t or s.no_speech_prob > 0.7:
                continue
            if any(h in t for h in HALLUCINATIONS):
                continue
            out.append(t)
        text = "".join(out).strip()
        return text if len(text) > 1 else ""
