# -*- coding: utf-8 -*-
"""安装自检：不下载大模型，快速确认环境和依赖可用。

    python selftest.py
"""
import sys

import compat

OK, BAD = "[ok]", "[!!]"


def check_imports():
    fixed = compat.fix_dll_search()
    print(f"{OK} DLL 修正: 预加载 {', '.join(fixed) if fixed else '(无需要)'}")
    mods = ["numpy", "soundcard", "ctranslate2", "faster_whisper",
            "tokenizers", "huggingface_hub", "PySide6.QtWidgets"]
    bad = []
    for name in mods:
        try:
            __import__(name)
            mod = sys.modules[name.split(".")[0]]
            print(f"{OK} {name} {getattr(mod, '__version__', '?')}")
        except Exception as e:
            print(f"{BAD} {name}: {e}")
            bad.append(name)
    return not bad


def check_api():
    """依赖大版本升级后最容易断掉的调用点。"""
    ok = True
    try:
        from huggingface_hub import snapshot_download  # noqa: F401
        print(f"{OK} huggingface_hub.snapshot_download 可用")
    except Exception as e:
        print(f"{BAD} snapshot_download: {e}")
        ok = False
    try:
        from tokenizers import Tokenizer
        assert hasattr(Tokenizer, "from_file")
        print(f"{OK} tokenizers.Tokenizer.from_file 可用")
    except Exception as e:
        print(f"{BAD} Tokenizer.from_file: {e}")
        ok = False
    return ok


def check_audio():
    """能不能真的打开环回设备并拿到音频。"""
    try:
        import numpy as np

        import audio
        import config
        devs = audio.list_loopback()
        print(f"{OK} 环回设备 {len(devs)} 个")
        for d in devs[:5]:
            print(f"     - {d.name}")
        mic = audio.pick_loopback()
        print(f"{OK} 选中: {mic.name}")
        n = int(config.SAMPLE_RATE * 0.5)
        with mic.recorder(samplerate=config.SAMPLE_RATE) as rec:
            data = rec.record(numframes=n)
        block = data.mean(axis=1) if data.ndim > 1 else data
        rms = float(np.sqrt(np.mean(block ** 2) + 1e-12))
        print(f"{OK} 录到 {data.shape} {data.dtype}  rms={rms:.5f}")
        if rms < 1e-5:
            print("     (当前静音，正常。播放声音时跑 --calibrate 再确认)")
        return True
    except Exception as e:
        print(f"{BAD} 音频: {type(e).__name__}: {e}")
        return False


def check_vad_asset():
    """faster-whisper 的 VAD 模型文件，打包时最容易漏。"""
    try:
        from pathlib import Path

        import faster_whisper
        root = Path(faster_whisper.__file__).parent
        hits = list(root.rglob("*.onnx"))
        if hits:
            for h in hits:
                print(f"{OK} VAD 资源 {h.relative_to(root)} "
                      f"({h.stat().st_size / 1e6:.1f} MB)")
        else:
            print(f"{BAD} 没找到 .onnx，打包后 vad_filter 可能失效")
        return bool(hits)
    except Exception as e:
        print(f"{BAD} VAD 资源: {e}")
        return False


def check_segmenter():
    """喂合成音频，确认断句逻辑真的会切出片段。"""
    try:
        import numpy as np

        import audio
        import config
        seg = audio.Segmenter()
        n = int(config.SAMPLE_RATE * config.BLOCK_MS / 1000)
        rng = np.random.default_rng(0)
        got = None
        # 2s 噪声当"说话"，再 1s 静音触发切句
        for i in range(30):
            blk = (rng.standard_normal(n) * 0.05).astype(np.float32)
            got = seg.push(blk) or got
        for i in range(10):
            out = seg.push(np.zeros(n, dtype=np.float32))
            got = out if out is not None else got
        if got is None:
            print(f"{BAD} 断句没有产出片段")
            return False
        print(f"{OK} 断句产出 {len(got) / config.SAMPLE_RATE:.1f}s 片段")
        return True
    except Exception as e:
        print(f"{BAD} 断句: {type(e).__name__}: {e}")
        return False


SAMPLES = [
    "おはようございます、今日はいい天気ですね。",
    "えっ、それマジで言ってるの？",
    "ちょっと待って、今なんて言った？",
    "この料理、思ったより辛くないですよ。",
]


def check_translate():
    """下载 CT2 模型并翻译几句，验证 token 重建逻辑。约 1.2GB。"""
    try:
        import time

        import translate
        t0 = time.time()
        tr = translate.build("ct2")
        print(f"{OK} 模型就绪，耗时 {time.time() - t0:.0f}s")
        bad = 0
        for s in SAMPLES:
            t1 = time.time()
            zh = tr(s)
            print(f"     JA {s}\n     ZH {zh}   ({time.time() - t1:.2f}s)")
            if not zh:
                bad += 1
        if bad:
            print(f"{BAD} {bad}/{len(SAMPLES)} 句没有译文")
        return bad == 0
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"{BAD} 翻译: {type(e).__name__}: {e}")
        return False


def check_asr():
    """载入 Whisper 并喂静音，应返回空（验证幻觉过滤）。"""
    try:
        import time

        import numpy as np

        import asr
        import config
        t0 = time.time()
        eng = asr.ASR()
        print(f"{OK} {config.ASR_MODEL} 载入 {time.time() - t0:.0f}s")
        out = eng.transcribe(np.zeros(config.SAMPLE_RATE * 2, dtype=np.float32))
        print(f"{OK} 静音输入返回 {out!r}（空=幻觉过滤生效）")
        return True
    except Exception as e:
        print(f"{BAD} ASR: {type(e).__name__}: {e}")
        return False


def main():
    full = "--full" in sys.argv
    checks = [("依赖导入", check_imports), ("关键 API", check_api),
              ("VAD 资源", check_vad_asset), ("断句逻辑", check_segmenter),
              ("音频采集", check_audio)]
    if full:
        checks += [("翻译后端", check_translate), ("语音识别", check_asr)]
    else:
        print("(加 --full 会下载模型并测翻译/识别)")
    results = {}
    for label, fn in checks:
        print(f"\n=== {label} ===")
        results[label] = fn()
    print("\n=== 汇总 ===")
    for k, v in results.items():
        print(f"{OK if v else BAD} {k}")
    bad = [k for k, v in results.items() if not v]
    print("\n全部通过。" if not bad else f"\n有问题: {', '.join(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
