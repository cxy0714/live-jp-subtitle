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


def clean_degenerate(text, max_run=4, max_ratio=0.5):
    """兜底：砍掉退化重复。解码参数不是万无一失的最后一道防线。

    两种情况：单字符连续重复（想想想想…），以及短语循环
    （没有着,没有着,没有着…）。宁可截断也不要让字幕被垃圾占满。
    """
    if not text:
        return text
    # 单字符长串
    out, run = [], 1
    for i, ch in enumerate(text):
        if i and ch == text[i - 1]:
            run += 1
            if run > max_run:
                continue
        else:
            run = 1
        out.append(ch)
    text = "".join(out)
    # 短语循环：某个 2~8 字片段占了整句一半以上
    n = len(text)
    for size in range(2, 9):
        if n < size * 3:
            break
        for start in (0, 1):
            seg = text[start:start + size]
            if seg and text.count(seg) * size > n * max_ratio:
                first = text.find(seg)
                return text[:first + size].strip(" ,，。.、")
    return text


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

    def _params(self):
        """采样参数，子类可覆盖。"""
        return {"temperature": 0.2}

    def __call__(self, text):
        body = json.dumps({
            "model": self.model,
            "messages": self._messages(text),
            "max_tokens": 200,
            "stream": False,
            **self._params(),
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


SAKURA_SYS = (
    "你是一个视觉小说翻译模型，可以通顺地使用给定的术语表以指定的风格将日文翻译成简体中文，"
    "并联系上下文正确使用人称代词，注意不要混淆使役态和被动态的主语和宾语，"
    "不要擅自添加原文中没有的特殊符号，也不要擅自增加或减少换行。"
)


class SakuraTranslator(LLMTranslator):
    """SakuraLLM / GalTransl 专用后端。

    这类模型是按固定模板微调的翻译专用模型（非推理模型，不生成思维链），
    提示词格式和采样参数都得照官方来，用通用 chat 模板质量会明显下降。
    官方推荐 temperature 0.3 / top_p 0.8。
    """

    name = "sakura"

    def __init__(self, base=None, model=None, key=None, timeout=None, glossary=None):
        super().__init__(base, model or config.SAKURA_MODEL, key,
                         timeout or config.SAKURA_TIMEOUT)
        # 术语表：人名等固定译法，避免同一角色名每句都不一样
        self.glossary = glossary or config.SAKURA_GLOSSARY

    def _messages(self, text):
        parts = []
        if self.history:
            parts.append("历史翻译：" + self.history[-1][1])
        gloss = "\n".join(f"{k}->{v}" for k, v in self.glossary.items())
        parts.append("参考以下术语表（可为空，格式为src->dst #备注）：")
        parts.append(gloss)
        parts.append("根据以上术语表的对应关系和备注，结合历史剧情和上下文，"
                     "将下面的文本从日文翻译成简体中文：")
        parts.append(text)
        return [{"role": "system", "content": SAKURA_SYS},
                {"role": "user", "content": "\n".join(parts)}]

    def _params(self):
        return {"temperature": 0.3, "top_p": 0.8}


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
            beam_size=self.beam,
            # 输入含错字或半句时，NLLB 会陷进重复循环一路生成到长度上限
            # （实测出过「想」字重复 200 遍、单句耗时 18.8s）。这三个参数是防线：
            repetition_penalty=1.15,
            no_repeat_ngram_size=4,
            max_decoding_length=config.CT2_MAX_TOKENS,
        )
        out = [t for t in res[0].hypotheses[0] if t != self.tgt]
        ids = [i for i in (self.tok.token_to_id(t) for t in out) if i is not None]
        return clean_degenerate(self.tok.decode(ids, skip_special_tokens=True).strip())


def build(kind, **kw):
    kind = (kind or "none").lower()
    if kind == "openai":
        return LLMTranslator(**{k: v for k, v in kw.items() if k in
                                ("base", "model", "key", "timeout")})
    if kind == "sakura":
        return SakuraTranslator(**{k: v for k, v in kw.items() if k in
                                   ("base", "model", "key", "timeout", "glossary")})
    if kind == "ct2":
        return CT2Translator(**{k: v for k, v in kw.items() if k in ("model", "threads")})
    if kind == "nllb":
        return NLLBTranslator(**{k: v for k, v in kw.items() if k in ("model", "threads")})
    return NoTranslator()
