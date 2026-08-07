# -*- coding: utf-8 -*-
"""日语实时字幕：抓系统声音 -> Whisper 识别 -> 日译中 -> 屏幕底部显示。"""
import argparse
import queue
import sys
import threading
import time

import compat

compat.fix_dll_search()   # 必须在 PySide6 之前，见 compat.py 说明

import config  # noqa: E402


def parse_args():
    p = argparse.ArgumentParser(description="本地日语实时字幕")
    p.add_argument("--model", default=config.ASR_MODEL, help="Whisper 模型")
    p.add_argument("--compute", default=config.ASR_COMPUTE, help="int8 / int8_float32 / float32")
    p.add_argument("--threads", type=int, default=config.ASR_THREADS)
    p.add_argument("--beam", type=int, default=config.ASR_BEAM)
    p.add_argument("--translator", default=config.TRANSLATOR,
                   choices=["ct2", "sakura", "openai", "nllb", "none"])
    p.add_argument("--llm-model", default=config.OPENAI_MODEL)
    p.add_argument("--llm-base", default=config.OPENAI_BASE)
    p.add_argument("--ct2-model", default=config.CT2_MODEL,
                   help="CT2 翻译模型：HF 仓库名或本地目录")
    p.add_argument("--sakura-model", default=config.SAKURA_MODEL,
                   help="Sakura/GalTransl 在 Ollama 里的模型名")
    p.add_argument("--device-hint", default=config.LOOPBACK_HINT, help="环回设备名关键字")
    p.add_argument("--list-devices", action="store_true")
    p.add_argument("--calibrate", action="store_true", help="打印音量，用来调 VAD 阈值")
    return p.parse_args()


def cmd_list_devices():
    import audio
    for m in audio.list_loopback():
        print(" -", m.name)
    try:
        print("默认扬声器:", __import__("soundcard").default_speaker().name)
    except Exception as e:
        print("默认扬声器读取失败:", e)


def cmd_calibrate(hint):
    import audio
    q = queue.Queue()
    cap = audio.Capture(q, hint)
    print(f"设备: {cap.mic.name}\n播放节目，观察数值。Ctrl+C 结束。")
    last = [0.0]

    def show(rms, floor):
        now = time.time()
        if now - last[0] > 0.4:
            last[0] = now
            bar = "#" * min(40, int(rms * 400))
            print(f"rms={rms:.5f} floor={floor:.5f} 判定={'语音' if rms > max(floor*config.VAD_RATIO, config.VAD_ABS_MIN) else '静音':<4} {bar}")

    cap.on_block = show
    cap.start()
    while True:
        time.sleep(1)


def asr_worker(args, seg_q, tr_q, ui_q, stop):
    """识别线程。只做识别，日文立刻推给界面，翻译交给下一个线程。

    识别和翻译分开是关键：GalTransl 这类高质量模型每句要 6 秒以上，
    串在一起会拖垮识别导致大面积丢句。分开后识别保持实时，中文慢慢补。
    """
    import asr

    print(f"[asr] 载入 {args.model} ({args.compute}) ...")
    engine = asr.ASR(args.model, compute=args.compute, threads=args.threads, beam=args.beam)
    print(f"[ok] 识别就绪")
    seq = 0
    while not stop.is_set():
        try:
            audio_seg = seg_q.get(timeout=0.3)
        except queue.Empty:
            continue
        # 识别跟不上时丢掉积压，只留最新一句
        dropped = 0
        while seg_q.qsize() > 1:
            audio_seg = seg_q.get_nowait()
            dropped += 1
        if dropped:
            print(f"[warn] 识别跟不上，丢弃 {dropped} 句。考虑换更小的 ASR 模型。")

        dur = len(audio_seg) / config.SAMPLE_RATE
        t0 = time.time()
        ja = engine.transcribe(audio_seg)
        t_asr = time.time() - t0
        if not ja:
            continue
        seq += 1
        ui_q.put(("ja", seq, ja))
        print(f"[{seq}] {dur:.1f}s 识别{t_asr:.1f}s(RTF {t_asr / max(dur, 0.1):.2f})"
              f"\n  JA {ja}")
        tr_q.put((seq, ja))


def translate_worker(args, tr_q, ui_q, stop):
    """翻译线程。落后于识别，但不阻塞它。"""
    import translate

    tr_model = {"openai": args.llm_model, "ct2": args.ct2_model,
                "sakura": args.sakura_model}.get(args.translator)
    tr = translate.build(args.translator, model=tr_model, base=args.llm_base)
    print(f"[ok] 翻译就绪，后端 = {tr.name}。开始播放节目吧。")
    ui_q.put(("ready", tr.name))
    while not stop.is_set():
        try:
            seq, ja = tr_q.get(timeout=0.3)
        except queue.Empty:
            continue
        # 翻译积压超过上限就丢旧的——旧译文对应的画面早过去了，补上也没用
        skipped = 0
        while tr_q.qsize() > config.TR_QUEUE_MAX:
            seq, ja = tr_q.get_nowait()
            skipped += 1
        if skipped:
            print(f"[warn] 翻译落后太多，跳过 {skipped} 句")
        t1 = time.time()
        zh = tr(ja)
        lag = tr_q.qsize()
        print(f"[{seq}] 翻译{time.time() - t1:.1f}s"
              f"{f'（队列积压 {lag}）' if lag else ''}\n  ZH {zh}")
        ui_q.put(("zh", seq, zh))


def run_gui(args):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    import audio
    import overlay

    app = QApplication(sys.argv)
    stop = threading.Event()
    win = overlay.Overlay(on_quit=stop.set)
    win.cap.set_text("", "启动中，正在载入模型…")
    win.show()

    seg_q, tr_q, ui_q = queue.Queue(), queue.Queue(), queue.Queue()
    cap = audio.Capture(seg_q, args.device_hint)
    print(f"[audio] {cap.mic.name}")
    cap.start()
    threading.Thread(target=asr_worker, args=(args, seg_q, tr_q, ui_q, stop),
                     daemon=True, name="asr").start()
    threading.Thread(target=translate_worker, args=(args, tr_q, ui_q, stop),
                     daemon=True, name="translate").start()

    # 翻译落后于识别，所以日文分两处显示：
    #   live —— 最新识别结果，证明识别在跟着走
    #   ja/zh —— 成对的日文和译文，内容对应但整体滞后
    state = {"last": time.time(), "pending": {}}

    def pump():
        while True:
            try:
                msg = ui_q.get_nowait()
            except queue.Empty:
                break
            if msg[0] == "ready":
                win.cap.set_text("", "")
            elif msg[0] == "ja":
                state["last"] = time.time()
                state["pending"][msg[1]] = msg[2]
                win.cap.set_live(msg[2])
                if not win.cap.ja:          # 第一句还没译好前先把日文顶上
                    win.cap.set_text(ja=msg[2], zh="…")
            elif msg[0] == "zh":
                state["last"] = time.time()
                ja = state["pending"].pop(msg[1], None)
                # 丢弃比当前更早的迟到译文
                for k in [k for k in state["pending"] if k < msg[1]]:
                    state["pending"].pop(k, None)
                win.cap.set_text(ja=ja if ja is not None else win.cap.ja,
                                 zh=msg[2] or "")
        if (time.time() - state["last"]) * 1000 > config.IDLE_CLEAR_MS:
            if win.cap.ja or win.cap.zh or win.cap.live:
                win.cap.set_text("", "")
                win.cap.set_live("")
                state["pending"].clear()

    t = QTimer()
    t.timeout.connect(pump)
    t.start(80)
    code = app.exec()
    stop.set()
    cap.stop_flag.set()
    sys.exit(code)


def main():
    args = parse_args()
    if args.list_devices:
        return cmd_list_devices()
    if args.calibrate:
        return cmd_calibrate(args.device_hint)
    run_gui(args)


if __name__ == "__main__":
    main()
