# 日语实时字幕（本地离线）

抓电脑正在播放的声音 → Whisper 识别日文 → 本地模型译成中文 → 屏幕底部悬浮显示。

全程离线，不下载视频、不保存音频，字幕只在内存里过一遍，关掉即消失。
自用辅助理解用，别拿字幕去二次分发。

## 快速开始

### 方式一：下载 exe（推荐）

[Releases](../../releases) 里下 `JPSubtitle-win64.zip`，解压运行 `JPSubtitle.exe`。
首次启动会下载模型（约 1.5GB）到 `~/.cache/huggingface`，需要联网，之后就全离线了。

保留了控制台窗口，不是 bug——首次下载要看进度，运行时的 RTF 日志是你判断
「模型是否跑得动」的唯一依据。

### 方式二：源码运行

```powershell
git clone <repo-url>
cd live-jp-subtitle
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

Windows 上双击 `启动字幕.bat` 也行。

## 命令

```powershell
python main.py --list-devices     # 看有哪些环回设备
python main.py --calibrate        # 播放节目，确认音量数值在跳
python bench.py --secs 6          # 用实际节目音频测各档模型，选 RTF < 0.5 的
python main.py                    # 正式跑
python main.py --model medium --translator openai   # 换配置
```

字幕条可鼠标拖动。右键（或托盘蓝色图标）菜单：开关日文原文、调字号、锁定位置
（锁定后鼠标穿透，点视频不会点到字幕；解锁走托盘图标）、退出。

## 先测速，别信估算

CPU 上跑得动哪档模型，取决于你的机器。判断标准是 **RTF**（识别耗时 ÷ 音频长度），
要明显小于 1，最好 0.5 以下，否则句子会越积越多，字幕持续往后落。

```powershell
python bench.py --secs 6     # 播放节目时跑，用真实音频测
```

参考（6 核 CPU、int8、无独显）：

| 模型 | 日文识别质量 | 实时性 |
|---|---|---|
| `tiny` / `base` | 差，综艺听不清 | 轻松 |
| `small` | 够看懂剧情，偶有错字 | 可以，默认 |
| `medium` | 明显更好 | 悬，务必先测 |
| `large-v3`、kotoba-whisper-v2 | 最好 | CPU 上大概率不行 |

有 NVIDIA 卡的话加 `--compute float16`，`ASR_DEVICE` 改 `cuda`，就能直接上 `large-v3`。
AMD/Intel 集显帮不上忙，ctranslate2 不支持。

综艺是最难的场景：语速快、多人抢话、笑声掌声、BGM 不停。识别质量会比朗读类内容差。

## 延迟

一句说完约 0.4s 静音后才开始识别，加识别和翻译，字幕比声音慢 **1.5～4 秒**。
这是逐句识别的固有代价——要更准就得等更完整的句子。想更快就改 `config.py` 的
`SIL_COMMIT_MS` 和 `MAX_SEG_S`，代价是句子被切碎、翻译质量下降。

## 翻译后端

用 `--translator` 切换：

| 值 | 说明 | 额外依赖 |
|---|---|---|
| `ct2`（默认） | NLLB-600M 的 CTranslate2 int8 版。纯本地，每句约 0.7s，质量一般 | 无 |
| `sakura` | SakuraLLM / GalTransl，日译中专用微调。质量最好，CPU 上太慢 | Ollama |
| `openai` | 接 Ollama / LM Studio 等 OpenAI 兼容接口的通用 LLM | 需自行装服务 |
| `nllb` | 官方 NLLB + transformers，质量同 `ct2` 但慢、依赖重 | torch，约 3GB |
| `none` | 只显示日文原文，最省资源 | 无 |

### 用 SakuraLLM 换质量

装 [Ollama](https://ollama.com) 后下 GalTransl（日译中专用微调，非推理模型）：

```powershell
python -c "from huggingface_hub import hf_hub_download as d; d(repo_id='SakuraLLM/Sakura-GalTransl-7B-v3.7', filename='Sakura-Galtransl-7B-v3.7-IQ4_XS.gguf', local_dir='models/galtransl')"
cd models/galtransl; ollama create galtransl-7b -f Modelfile; cd ../..
python main.py --translator sakura
```

`sakura` 后端按官方模板构造提示词（temperature 0.3 / top_p 0.8），
支持 `config.SAKURA_GLOSSARY` 固定人名译法。质量对比见上面的「局限」一节——
译得明显好，但 CPU 上每句 6~18 秒，实时用不了；有独显再考虑。

**别用推理模型。** qwen3 之类会先生成一大段思维链才给答案，实测每句 34 秒。
翻译不需要推理能力。要用通用 LLM 就挑非推理的（`qwen2.5:3b` 等）：

```powershell
python main.py --translator openai --llm-model qwen2.5:3b
```

比较几个后端：

```powershell
python compare_translate.py --backends ct2 sakura
```

样例标注了每句在探测什么（人称、一词多义、综艺行话），不懂日语也能判断谁译对了。

默认的 CT2 权重是社区转换版。不想用第三方转换的话，可以从 Meta 官方权重自己转：

```powershell
pip install -r requirements-nllb.txt        # 临时装 torch
python convert_nllb_ct2.py --out models/nllb-600m-ct2
python main.py --translator ct2 --ct2-model models/nllb-600m-ct2
```

转完 torch 就能卸了，运行时只需要 ctranslate2。

## 局限（实测，别抱不切实际的期待）

在 6 核 CPU（Ryzen 5 8645H，无独显）上跑了几百句真实综艺，结论：

**翻译质量和实时性只能二选一。**

| 后端 | 每句耗时 | 队列积压 | 中文落后画面 | 质量 |
|---|---|---|---|---|
| `ct2`（NLLB-600M） | 0.7~2s | 0 | 4~6s | 大意能懂，细节常错 |
| `sakura`（GalTransl-7B） | 6~18s | 4~6 句 | **40~60s** | 明显好，接近人工 |

同一句话的差别：

| 日文 | NLLB | GalTransl |
|---|---|---|
| ちょっと待って、今なんて言った？ | 待一点，**我**怎么说? | 等等，**你**刚才说了什么？ |
| この料理、思ったより辛くないですよ | 这种菜不比你想象的更**难** | 这道菜没有想象中那么**辣**哦 |
| 次のコーナーは、罰ゲームです | 接下来的**角落**是惩罚游戏 | 下一个**环节**是惩罚游戏 |

NLLB 的问题是模型能力上限，不是配置或调参能解决的：人称译反、一词多义选错、
综艺行话不懂。GalTransl 全都译对了，但 7B 模型在 6 核 CPU 上每秒只能生成
5~8 个 token，实时用不了。

**其他固有限制：**

- **不区分说话人。** Whisper 只输出文字，多人对话会被识别成一整段连续文字。
  说话人分离要另加 pyannote 这类模型，CPU 上没有余量。
- **延迟消不掉。** 要等句子说完（约 0.4s 静音确认）才能识别，加上 Whisper
  每句约 2s 的固定开销（encoder 把任何长度都补齐到 30 秒算），字幕最快也比
  声音慢 3 秒左右。
- **26% 的句子被 6 秒硬切。** 综艺的 BGM 和笑声让 VAD 找不到停顿，只能硬切，
  切在词句中间会让翻译拿到半句。
- **短句密集时会丢句。** 每句 2s 固定开销撞上连续的 1.5s 短句，处理速度就跟不上。
  实测丢弃率约 6%。

## 换 GPU 能改善吗

能，而且是质变。以 RTX 4070（12GB）为参考：

| | 当前 CPU | 4070 预期 |
|---|---|---|
| 识别模型 | `small`（质量一般） | `large-v3`（最好的日语识别） |
| 识别耗时 | 2~4s | 0.3~0.6s |
| 翻译 | NLLB 凑合 / GalTransl 太慢 | GalTransl-7B，每句 0.5~1s |
| 中文落后 | 4~6s（差）或 60s（好） | **2~3s，且质量最好** |
| 说话人分离 | 跑不动 | 可行 |

关键在于两件事同时解决：Whisper 的 encoder 是高度并行的计算，GPU 上加速比 CPU
显著；LLM 生成受内存带宽制约，4070 的显存带宽是 DDR5 内存的十倍以上，7B 模型
每秒能生成几十个 token 而不是 5~8 个。

唯一消不掉的还是「必须等句子说完」这约 1~2 秒，那是逐句识别的固有代价。

以上是按已知的模型特性和硬件参数估算，没有实机验证。

## 常见问题

**没字幕 / 音量一直是 0** — 跑 `--calibrate` 看 rms。一直接近 0 说明抓错设备了，
用 `--list-devices` 找到实际在出声的那个（比如耳机），再 `--device-hint "耳机"` 指定。

**全屏看不见字幕** — 浏览器 F11 全屏没问题；某些播放器的独占全屏会盖住悬浮窗，
改用窗口化或无边框全屏。

**背景音乐被当人声** — 综艺 BGM 多，会触发无意义识别。已过滤 Whisper 常吐的套话
（「ご視聴ありがとうございました」这类），还是太多就把 `config.py` 的 `VAD_RATIO`
往上调，比如 3.0。

**字幕越来越慢** — 终端出现「跟不上，丢弃 N 句」就是模型太重，换 `--model small`
或 `tiny`。

**装完 exe 杀软报警** — PyInstaller 打的包常被误报，介意的话用源码方式跑。

**`DLL load failed while importing QtCore: 找不到指定的程序`** — conda 环境特有。
conda 把 `Library\bin` 加进 DLL 搜索目录且排在 System32 前，那里的 ICU 版本
（如 73）和 PySide6 编译时用的 System32 版本（Win11 为 72）不一致，而 ICU 的
导出符号带版本后缀，于是找不到符号。`compat.py` 已自动修正（预加载 System32
的 ICU），正常不会遇到。要自己查是哪个 DLL 冲突：

```powershell
python tools/inspect_pe_imports.py .venv/Lib/site-packages/PySide6/Qt6Core.dll
```

## 结构

```
main.py               主程序：线程编排、命令行
audio.py              环回采集 + 能量 VAD 断句
asr.py                faster-whisper 封装 + 幻觉过滤
translate.py          五个翻译后端 + 退化重复兜底
overlay.py            置顶半透明字幕条
compat.py             Windows DLL 冲突修正（conda 环境必需）
config.py             配置
selftest.py           安装自检
bench.py              ASR 模型测速
compare_translate.py  翻译后端对比
tools/                排错小工具
```

四个线程，队列连接：

```
采集 --seg_q--> 识别 --tr_q--> 翻译 --ui_q--> 界面(Qt 主线程)
                  |                            ^
                  +--------- ui_q（日文即时）---+
```

**识别和翻译分开是关键设计。** 串在一起时慢后端会拖垮识别导致大面积丢句
（GalTransl 每句 6~18 秒，实测积压到 4~6 句）。分开后识别保持实时，
日文即时显示，中文慢慢补。两个队列各自有丢弃策略：识别端丢积压只留最新，
翻译端超过 `TR_QUEUE_MAX` 就丢旧的——旧译文对应的画面已经过去了。

字幕条因此分三段：顶行是最新识别的日文（证明识别在跟着走），中下两行是
互相对应的日文和译文。翻译快时三行几乎同步，翻译慢时顶行会跑在前面。

## 打包

```powershell
pip install pyinstaller
python build.py        # 产物 dist/JPSubtitle/
```

打 tag 推上去，GitHub Actions 会自动构建并发布 Release（CI 用 python.org 的
Python，没有下面这些 conda 麻烦）。

在 conda 环境下本地打包要注意两点，`build.py` 已经处理：

- PyInstaller 会把 conda 的 ICU 当依赖打进包，而 Qt 要的是 System32 那版，
  结果 exe 在所有机器上都报 WinError 127。构建时清空 PATH 让它解析到系统版本
  （系统 DLL 会被自动排除，不打进包），产物里再检查一遍有没有混入 `icu*.dll`。
- PyInstaller 的 PySide6 hook 在隔离子进程里 import QtCore 探测依赖，那个进程
  不执行 `main.py`，拿不到 `compat.py` 的修正。用 `tools/buildhook/sitecustomize.py`
  让修正在解释器启动阶段生效，`PYTHONPATH` 会被子进程继承。

想省事就用 python.org 的 Python 建 venv 来打包。

## 致谢

[faster-whisper](https://github.com/SYSTRAN/faster-whisper) ·
[CTranslate2](https://github.com/OpenNMT/CTranslate2) ·
[NLLB-200](https://huggingface.co/facebook/nllb-200-distilled-600M) ·
[soundcard](https://github.com/bastibe/SoundCard)

MIT License
