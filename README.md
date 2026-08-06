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
| `openai` | 接 Ollama / LM Studio 等 OpenAI 兼容接口，口语翻译明显更好 | 需自行装服务 |
| `nllb` | 官方 NLLB + transformers，质量同 `ct2` 但慢、依赖重 | torch，约 3GB |
| `none` | 只显示日文原文，最省资源 | 无 |

### 说清楚：默认的 `ct2` 只够应急

NLLB-600M 是通用翻译模型，对口语日语能力有限。实测：

| 日文 | `ct2` 输出 | 问题 |
|---|---|---|
| ちょっと待って、今なんて言った？ | 待一点，我怎么说？ | 人称反了 |
| この料理、思ったより辛くないですよ | 这种菜不比你想象的更**难** | 「辛い」(辣) 当成「難しい」 |
| 次のコーナーは、罰ゲームです | 接下来的**角落**是惩罚游戏 | コーナー 在综艺里指「环节」 |

人称错、一词多义选错、综艺行话不懂，这些会实质影响理解。
**看综艺建议直接上 LLM 后端**，装 [Ollama](https://ollama.com)：

```powershell
ollama pull qwen3:4b
python main.py --translator openai --llm-model qwen3:4b
```

CPU 上 4B 每句约 1～3 秒。日译中还有个更对口的选择是 **SakuraLLM**，专门针对
日文娱乐内容微调过，HuggingFace 找 GGUF 版本，用 Ollama 或 LM Studio 起服务，
接口一样，只改 `--llm-model`。

默认的 CT2 权重是社区转换版。不想用第三方转换的话，可以从 Meta 官方权重自己转：

```powershell
pip install -r requirements-nllb.txt        # 临时装 torch
python convert_nllb_ct2.py --out models/nllb-600m-ct2
python main.py --translator ct2 --ct2-model models/nllb-600m-ct2
```

转完 torch 就能卸了，运行时只需要 ctranslate2。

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
main.py        主程序：线程编排、命令行
audio.py       环回采集 + 能量 VAD 断句
asr.py         faster-whisper 封装 + 幻觉过滤
translate.py   四个翻译后端
overlay.py     置顶半透明字幕条
compat.py      Windows DLL 冲突修正（conda 环境必需）
config.py      配置
selftest.py    安装自检
bench.py       模型测速
tools/         排错小工具
```

三个线程：采集（读环回、断句）、识别翻译（Whisper + 译文）、界面（Qt 主线程）。
中间用队列连接，识别跟不上时丢弃积压只留最新一句，避免字幕越走越慢。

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
