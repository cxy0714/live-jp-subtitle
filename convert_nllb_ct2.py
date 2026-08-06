# -*- coding: utf-8 -*-
"""从 Meta 官方权重自己转一份 CTranslate2 模型，不依赖社区转换版。

需要临时装 torch：pip install -r requirements-nllb.txt
转完后 torch 就可以卸掉了，运行时只要 ctranslate2。

    python convert_nllb_ct2.py --out models/nllb-600m-ct2
    python main.py --translator ct2 --ct2-model models/nllb-600m-ct2
"""
import argparse
import subprocess
import sys

import config


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default=config.NLLB_MODEL)
    p.add_argument("--out", default="models/nllb-600m-ct2")
    p.add_argument("--quant", default="int8", help="int8 / int8_float32 / float16 / float32")
    a = p.parse_args()

    cmd = [sys.executable, "-m", "ctranslate2.converters.transformers",
           "--model", a.model, "--output_dir", a.out,
           "--quantization", a.quant, "--copy_files",
           "tokenizer.json", "sentencepiece.bpe.model",
           "special_tokens_map.json", "tokenizer_config.json"]
    print("运行:", " ".join(cmd))
    rc = subprocess.call(cmd)
    print("完成" if rc == 0 else f"失败 rc={rc}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
