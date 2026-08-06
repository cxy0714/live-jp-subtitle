# -*- coding: utf-8 -*-
"""日译中后端：本地 NLLB / 本地 LLM(OpenAI 兼容接口) / 关闭。"""
import json
import re
import urllib.request
from pathlib import Path

import config

SYS = (
    "你是日语综艺节目的实时字幕翻译。把用户给的日语台词翻成自然口语化的简体中文。"
    "只输出译文，不要解释、不要注音、不要加引号。保留人名和节目名。"
    "台词可能不完整或有口误，按当下语境直译即可，不要补写没说的内容。"
)


class NoTranslator:
    name = "none"

    def __call__(self, text):
        return ""


class LLMTranslator:
    """走 Ollama / LM Studio 等 OpenAI 兼容 /chat/completions。"""

    name = "openai"

    def __init__(self, base=None, model=None, key=None, timeout=None):
        self.url = (base or config.OPENAI_BASE).rstrip("/") + "/chat/completions"
        self.model = model or config.OPENAI_MODEL
        self.key = key or config.OPENAI_KEY
        self.timeout = timeout or config.OPENAI_TIMEOUT
        self.history = []
        self.fails = 0

    def _messages(self, text):
        sys = SYS + (" /no_think" if "qwen3" in self.model.lower() else "")
        msgs = [{"role": "system", "content": sys}]
        for ja, zh in self.history[-config.LLM_CONTEXT_PAIRS:]:
            msgs.append({"role": "user", "content": ja})
            msgs.append({"role": "assistant", "content": zh})
        msgs.append({"role": "user", "content": text})
        return msgs

    def __call__(self, text):
        body = json.dumps({
            "model": self.model,
            "messages": self._messages(text),
            "temperature": 0.2,
            "max_tokens": 200,
            "stream": False,
        }).encode("utf-8")
        req = urllib.request.Request(self.url, data=body, method="POST", headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.key}",
        })
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            out = data["choices"][0]["message"]["content"]
            out = re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()
            out = out.strip().strip('"').strip("「」")
            self.fails = 0
            if out:
                self.history.append((text, out))
                self.history = self.history[-8:]
            return out
        except Exception as e:
            self.fails += 1
            if self.fails <= 2:
                print(f"[translate] 请求失败: {e}")
            elif self.fails == 3:
                print("[translate] 连续失败，后续错误不再打印。检查后端是否在跑。")
            return ""


class NLLBTranslator:
    """纯本地专用翻译模型，无需额外服务，但口语意译能力弱于 LLM。"""

    name = "nllb"

    def __init__(self, model=None, threads=0):
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        if threads:
            torch.set_num_threads(threads)
        self.torch = torch
        name = model or config.NLLB_MODEL
        self.tok = AutoTokenizer.from_pretrained(name, src_lang="jpn_Jpan")
        self.model = AutoModelForSeq2SeqLM.from_pretrained(name)
        self.model.eval()
        self.bos = self.tok.convert_tokens_to_ids("zho_Hans")

    def __call__(self, text):
        enc = self.tok(text, return_tensors="pt", truncation=True, max_length=256)
        with self.torch.inference_mode():
            gen = self.model.generate(
                **enc, forced_bos_token_id=self.bos,
                max_new_tokens=128, num_beams=1, do_sample=False,
            )
        return self.tok.batch_decode(gen, skip_special_tokens=True)[0].strip()


class CT2Translator:
    """NLLB 的 CTranslate2 量化版。复用 faster-whisper 已有的 ctranslate2，
    不需要 torch，是默认后端。首次运行自动下载模型（约 1.2GB int8）。"""

    name = "ct2"

    def __init__(self, model=None, threads=0, beam=None):
        import ctranslate2
        from huggingface_hub import snapshot_download
        from tokenizers import Tokenizer

        repo = model or config.CT2_MODEL
        path = repo if Path(repo).is_dir() else snapshot_download(repo)
        if path == repo:
            print(f"[translate] 本地模型 {repo}")
        else:
            print(f"[translate] {repo} 就绪")
        self.tok = Tokenizer.from_file(str(Path(path, "tokenizer.json")))
        self.engine = ctranslate2.Translator(
            path, device="cpu", compute_type="int8",
            inter_threads=1, intra_threads=threads or 0,
        )
        self.beam = config.CT2_BEAM if beam is None else beam
        self.src, self.tgt = "jpn_Jpan", "zho_Hans"

    def __call__(self, text):
        # 必须 add_special_tokens=False。tokenizer.json 的模板是
        # [文本] </s> <unk>，末尾那个 <unk> 是源语言标记的占位符：
        # transformers 的 NllbTokenizer 会替换成 jpn_Jpan，原始 tokenizers
        # 不会。留着它译文会整句跑飞，所以自己拼序列。
        toks = self.tok.encode(text, add_special_tokens=False).tokens
        source = [self.src] + toks + ["</s>"]
        res = self.engine.translate_batch(
            [source], target_prefix=[[self.tgt]],
            beam_size=self.beam, max_decoding_length=200,
        )
        out = [t for t in res[0].hypotheses[0] if t != self.tgt]
        ids = [i for i in (self.tok.token_to_id(t) for t in out) if i is not None]
        return self.tok.decode(ids, skip_special_tokens=True).strip()


def build(kind, **kw):
    kind = (kind or "none").lower()
    if kind == "openai":
        return LLMTranslator(**{k: v for k, v in kw.items() if k in
                                ("base", "model", "key", "timeout")})
    if kind == "ct2":
        return CT2Translator(**{k: v for k, v in kw.items() if k in ("model", "threads")})
    if kind == "nllb":
        return NLLBTranslator(**{k: v for k, v in kw.items() if k in ("model", "threads")})
    return NoTranslator()
