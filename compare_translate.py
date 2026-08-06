# -*- coding: utf-8 -*-
"""并排比较翻译后端的质量和速度。

    python compare_translate.py                          # ct2 vs ollama
    python compare_translate.py --llm-model qwen3:8b
    python compare_translate.py --backends ct2 openai nllb

样例是自己编的日常/综艺口语，专门针对 NLLB 已知的几类错误：
人称与省略主语、一词多义、综艺行话、口语缩约。
"""
import argparse
import time

# (日文, 这句在探测什么)
SAMPLES = [
    ("ちょっと待って、今なんて言った？", "人称：说的是「你」不是「我」"),
    ("この料理、思ったより辛くないですよ。", "一词多义：辛い=辣，不是難しい=难"),
    ("次のコーナーは、罰ゲームです。", "综艺行话：コーナー=环节，不是角落"),
    ("えっ、それマジで言ってるの？", "口语：マジで=真的假的"),
    ("すみません、もう一度お願いします。", "省略：请再说一遍"),
    ("彼、さっきから全然しゃべってないよね。", "省略主语 + 副词否定"),
    ("これ、めっちゃ美味しいんだけど！", "口语强调 + 语尾"),
    ("じゃあ、そういうことで。", "高度依赖语境的收尾语"),
]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--backends", nargs="+", default=["ct2", "openai"])
    p.add_argument("--llm-model", default="qwen3:4b")
    a = p.parse_args()

    import translate
    engines = {}
    for kind in a.backends:
        try:
            t0 = time.time()
            engines[kind] = translate.build(
                kind, model=(a.llm_model if kind == "openai" else None))
            label = f"{kind}({a.llm_model})" if kind == "openai" else kind
            print(f"[ok] {label} 就绪 {time.time() - t0:.1f}s")
        except Exception as e:
            print(f"[!!] {kind} 起不来: {type(e).__name__}: {e}")
    if not engines:
        return 1
    run(engines, a)
    return 0


def run(engines, args):
    stats = {k: [] for k in engines}
    for ja, probe in SAMPLES:
        print(f"\nJA  {ja}\n    ({probe})")
        for kind, eng in engines.items():
            t0 = time.time()
            try:
                zh = eng(ja)
            except Exception as e:
                zh = f"<失败 {type(e).__name__}>"
            dt = time.time() - t0
            stats[kind].append(dt)
            print(f"    {kind:<7} {zh}   [{dt:.1f}s]")

    print("\n=== 速度 ===")
    for kind, ts in stats.items():
        if ts:
            ts_sorted = sorted(ts)
            print(f"{kind:<7} 平均 {sum(ts) / len(ts):.1f}s   "
                  f"中位 {ts_sorted[len(ts) // 2]:.1f}s   最大 {max(ts):.1f}s")
    print("\n质量要你自己判断：看上面每句的『探测什么』，比对哪个后端译对了。")


if __name__ == "__main__":
    raise SystemExit(main())
