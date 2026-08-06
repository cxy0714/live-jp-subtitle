# -*- coding: utf-8 -*-
"""录一段实际节目音频，逐个模型测速，用来决定用哪档。

用法：先播放节目，然后 python bench.py [--secs 6] [--models small medium]
判断标准：RTF（识别耗时/音频长度）要明显小于 1，最好在 0.5 以下，
否则句子会越积越多，字幕会持续落后。
"""
import argparse
import time

import numpy as np

import config

DEFAULT = ["tiny", "base", "small", "medium", "kotoba-tech/kotoba-whisper-v2.0-faster"]


def record(secs, hint=""):
    import audio
    mic = audio.pick_loopback(hint)
    frames = int(config.SAMPLE_RATE * secs)
    print(f"[audio] {mic.name}\n录制 {secs}s ...")
    with mic.recorder(samplerate=config.SAMPLE_RATE) as rec:
        data = rec.record(numframes=frames)
    block = data.mean(axis=1) if data.ndim > 1 else data
    a = np.ascontiguousarray(block, dtype=np.float32)
    print(f"平均音量 rms={float(np.sqrt(np.mean(a*a))):.5f}（太小说明没抓到声音）")
    return a


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--secs", type=float, default=6.0)
    p.add_argument("--models", nargs="*", default=DEFAULT)
    p.add_argument("--compute", default="int8")
    p.add_argument("--device-hint", default="")
    a = p.parse_args()
    clip = record(a.secs, a.device_hint)

    import asr
    for name in a.models:
        try:
            t0 = time.time()
            eng = asr.ASR(name, compute=a.compute, beam=1)
            load = time.time() - t0
            t1 = time.time()
            text = eng.transcribe(clip)
            dt = time.time() - t1
            print(f"\n{name}\n  载入 {load:.1f}s  识别 {dt:.2f}s  RTF {dt/a.secs:.2f}\n  {text}")
        except Exception as e:
            print(f"\n{name}\n  失败: {e}")


if __name__ == "__main__":
    main()
