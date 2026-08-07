# -*- coding: utf-8 -*-
"""默认配置，命令行参数可覆盖大部分项。"""

# ---------- 音频采集 ----------
SAMPLE_RATE = 16000
BLOCK_MS = 100                 # 每次从环回设备读取的长度
LOOPBACK_HINT = ""             # 设备名关键字，空 = 用默认扬声器的环回

# ---------- 断句（能量 VAD）----------
VAD_RATIO = 2.2                # 语音判定：rms > 噪声底 * ratio
VAD_ABS_MIN = 0.0012           # 绝对下限，防止全静音时误判
PREROLL_MS = 300               # 语音起点之前保留多少，避免吃掉字头
SIL_COMMIT_MS = 420            # 尾部静音超过它就切句
SOFT_CUT_MS = 200              # 句子已经较长时，短停顿也切
SOFT_CUT_AFTER_S = 3.5
MIN_SEG_S = 0.8
MAX_SEG_S = 6.0

# ---------- 语音识别 ----------
ASR_MODEL = "small"            # small / medium / kotoba-tech/kotoba-whisper-v2.0-faster
ASR_COMPUTE = "int8"
ASR_DEVICE = "cpu"
ASR_THREADS = 0                # 0 = 交给 ctranslate2 自己定
ASR_BEAM = 1
ASR_PROMPT = "バラエティ番組の会話です。"

# ---------- 翻译 ----------
TRANSLATOR = "ct2"             # ct2 | openai | nllb | none
OPENAI_BASE = "http://127.0.0.1:11434/v1"
OPENAI_MODEL = "qwen3:4b"
OPENAI_KEY = "ollama"
OPENAI_TIMEOUT = 25
LLM_CONTEXT_PAIRS = 2          # 带几轮上文，帮助代词/省略主语
NLLB_MODEL = "facebook/nllb-200-distilled-600M"
CT2_MODEL = "entai2965/nllb-200-distilled-600M-ctranslate2"
CT2_BEAM = 4                   # 实测 beam 4 和 1 耗时几乎一样，白拿的质量
CT2_MAX_TOKENS = 80            # 字幕一句用不了更多；限制它同时也限住了退化重复的代价

# SakuraLLM / GalTransl：日译中专用微调模型，非推理模型（不生成思维链）
SAKURA_MODEL = "galtransl-7b"
SAKURA_TIMEOUT = 40
SAKURA_GLOSSARY = {}           # {"日文名": "中文名"}，固定人名等译法

# ---------- 字幕外观 ----------
FONT_JA_PT = 15
FONT_ZH_PT = 22
SHOW_JA = True
BOTTOM_MARGIN = 90             # 距屏幕底部
WIDTH_RATIO = 0.72             # 字幕条宽度占屏幕比例
BG_ALPHA = 110                 # 背景黑条透明度 0-255
IDLE_CLEAR_MS = 8000           # 多久没有新字幕就自动清空
SHOW_LIVE_JA = True            # 顶部显示实时日文（翻译滞后时能看出识别在跟着走）

# ---------- 队列 ----------
TR_QUEUE_MAX = 3               # 翻译积压超过它就丢旧的：旧译文对应的画面已经过去了
