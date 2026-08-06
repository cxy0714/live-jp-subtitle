# -*- coding: utf-8 -*-
"""系统声音环回采集 + 能量 VAD 断句。"""
import threading

import numpy as np
import soundcard as sc

import config


def list_loopback():
    return [m for m in sc.all_microphones(include_loopback=True) if m.isloopback]


def pick_loopback(hint=""):
    mics = list_loopback()
    if hint:
        for m in mics:
            if hint.lower() in m.name.lower():
                return m
        raise RuntimeError(f"没找到名字含 {hint!r} 的环回设备")
    try:
        return sc.get_microphone(sc.default_speaker().name, include_loopback=True)
    except Exception:
        if mics:
            return mics[0]
        raise RuntimeError("没有可用的环回设备")


class Segmenter:
    """把连续音频切成一句一句。返回 float32 单声道数组。"""

    def __init__(self, sr=config.SAMPLE_RATE, block_ms=config.BLOCK_MS):
        self.sr = sr
        self.block_s = block_ms / 1000.0
        self.floor = config.VAD_ABS_MIN
        self.rms = 0.0
        self.speaking = False
        self.buf = []
        self.pre = []
        self.pre_max = max(1, int(config.PREROLL_MS / block_ms))
        self.seg_s = 0.0
        self.sil_s = 0.0

    def _flush(self):
        seg = np.concatenate(self.buf) if self.buf else None
        self.buf, self.pre = [], []
        self.speaking = False
        self.seg_s = self.sil_s = 0.0
        return seg

    def push(self, block):
        """喂一小块音频，返回切好的整句或 None。"""
        rms = float(np.sqrt(np.mean(block * block) + 1e-12))
        self.rms = rms
        # 噪声底：慢升快降，跟得上背景音乐但不会被人声抬高
        if rms < self.floor:
            self.floor = 0.9 * self.floor + 0.1 * rms
        else:
            self.floor = 0.999 * self.floor + 0.001 * rms
        self.floor = max(self.floor, config.VAD_ABS_MIN * 0.5)
        loud = rms > max(self.floor * config.VAD_RATIO, config.VAD_ABS_MIN)

        if not self.speaking:
            if loud:
                self.speaking = True
                self.buf = list(self.pre) + [block]
                self.pre = []
                self.seg_s = len(self.buf) * self.block_s
                self.sil_s = 0.0
            else:
                self.pre.append(block)
                if len(self.pre) > self.pre_max:
                    self.pre.pop(0)
            return None

        self.buf.append(block)
        self.seg_s += self.block_s
        self.sil_s = 0.0 if loud else self.sil_s + self.block_s

        if self.seg_s >= config.MAX_SEG_S:
            return self._flush()
        if self.seg_s < config.MIN_SEG_S:
            return None
        if self.sil_s * 1000 >= config.SIL_COMMIT_MS:
            return self._flush()
        if self.seg_s >= config.SOFT_CUT_AFTER_S and self.sil_s * 1000 >= config.SOFT_CUT_MS:
            return self._flush()
        return None


class Capture(threading.Thread):
    """后台线程：读环回音频 -> 断句 -> 丢进队列。"""

    daemon = True

    def __init__(self, out_queue, hint="", on_block=None):
        super().__init__(name="capture")
        self.q = out_queue
        self.mic = pick_loopback(hint or config.LOOPBACK_HINT)
        self.seg = Segmenter()
        self.on_block = on_block
        self.stop_flag = threading.Event()

    def run(self):
        frames = int(config.SAMPLE_RATE * config.BLOCK_MS / 1000)
        with self.mic.recorder(samplerate=config.SAMPLE_RATE, blocksize=frames) as rec:
            while not self.stop_flag.is_set():
                data = rec.record(numframes=frames)
                block = data.mean(axis=1) if data.ndim > 1 else data
                block = np.ascontiguousarray(block, dtype=np.float32)
                out = self.seg.push(block)
                if self.on_block:
                    self.on_block(self.seg.rms, self.seg.floor)
                if out is not None:
                    self.q.put(out)
