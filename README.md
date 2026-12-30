# 无悔华夏・唐诗集句

《无悔华夏》手游「唐诗集句」玩法的全自动脚本：通过 MuMu 模拟器高速截图 + OCR 识别界面，自动完成诗句选择、更换、押韵 / 转韵判断与结果入库，同时维护一份可持续扩充的唐诗集句数据库。

## 功能特性



* 全自动流程：截图 → OCR → 解析 → 决策 → 点击 → 结果入库，全程无需手点

* 高速截图与输入：优先调用 MuMu `external_renderer_ipc.dll`，截图约 0.01s、点击几乎零耗时，失败自动回退 adb

* 押韵判断：内置中华新韵十四韵逐字表 + 无奖惩转韵组表，支持多音字和标点 / OCR 纠错

* 显卡 OCR 加速：Windows 下自动用 DirectML 将 OCR 推理放到 GPU（与 MAA 同款思路），CPU 只做解析与流程控制；无 DirectML 时自动回退到限线程 CPU

* 实时策略：优先清未收集的小诗句组（余量 <=5 句）→「押韵 + 相粘」→「押韵不粘」→ 无押韵就主动换韵（优先直接进小诗句组，其次能通向小诗句组的韵组），不再先烧更换死磕当前韵组；没有押韵/转韵时才用免费/付费更换；出韵 1 次后禁止再出韵（`STOP_DANGER` 保护）

* 无多余诗句自动续跑：更换时提示「剩余诗句不足，无法集句」会自动点返回 → 确定放弃 → 回主界面 → 重新点集句继续（默认最多连续重进 5 次，`--max-reenter` 可调），不会直接停机

* 数据库与导出：自动记录诗句、韵脚、押韵组、相粘型、效果、诗人、统计与校准结果，并导出 4 张 CSV 表

* 默认无限连跑：不带参数运行时持续集句，直到灵犀不足或触发保护（`STOP_NO_LINGXI` / `STOP_DANGER`）

## 界面预览



| 主界面                         | 选择诗句                          | 结果页                         |
| --------------------------- | ----------------------------- | --------------------------- |
| ![主界面](docs/images/主界面.png) | ![选择诗句](docs/images/选择诗句.png) | ![结果页](docs/images/结果页.png) |

规则参考图：



* [诗句属性种类表](docs/images/诗句属性种类表.png)

* [押韵逐字表 v2.0](docs/images/押韵逐字表v2.0.png)

* [韵脚效果类别矩阵](docs/images/韵脚效果类别矩阵.png)

更多界面截图见 [docs/images](docs/images)。

## 目录结构



```
无悔华夏集句/
├── README.md
├── LICENSE
├── CHANGELOG.md
├── requirements.txt
├── .gitignore
├── src/
│   ├── 唐诗集句.py          # 主脚本：OCR、解析、决策、点击、入库
│   ├── adb_ctl.py           # MuMu 渲染/输入接口 + adb 回退
│   ├── mumu_ext.py          # external_renderer_ipc.dll 封装
│   ├── rhyme_data.py        # 押韵知识库与关系判断
│   └── export_db.py         # 数据库整理与 CSV 导出
├── tools/
│   ├── analyze_rel.py       # 回放日志统计押韵/转韵预测命中
│   ├── analyze_pool.py      # 统计候选/已出现诗句池
│   ├── analyze_sessions.py  # 分析每局抽卡与更换记录
│   ├── sticky_analysis.py   # 相粘型规则拟合分析
│   └── ocr_test.py          # OCR 单图测试
├── data/
│   ├── poems_db.json        # 主数据库
│   ├── 诗句总表.csv
│   ├── 韵脚转韵表.csv
│   ├── 押韵组表.csv
│   ├── 效果类别表.csv
│   └── logs/                # 运行日志（运行时生成，git 忽略）
├── docs/
│   ├── 说明.md              # 详细规则、策略与历史记录
│   └── images/              # 游戏界面与规则参考图
└── screenshots/             # 脚本运行截图输出（git 忽略）
```

## 环境要求



* Windows 10/11

* Python 3.10+（测试环境：Python 3.12）

* MuMu 模拟器（测试环境：MuMu 15.0，分辨率 1280×720，已登录游戏并停留在「唐诗集句」主界面）

* 依赖库：



```
numpy
opencv-python
pillow
pypinyin
rapidocr-onnxruntime
onnxruntime-directml   # Windows 显卡推理（DirectML）
```

## 安装



```
git clone <你的仓库地址>
cd 无悔华夏集句
pip install -r requirements.txt
# Windows 若之前装过 CPU 版 onnxruntime，需让 DirectML 版最后覆盖：
pip install --force-reinstall onnxruntime-directml
```

启动时脚本会打印 `[OCR] 使用 DirectML 显卡推理` 或 `[OCR] 使用 CPU 推理`。如需强制测试 CPU 模式，可设环境变量 `OCR_DEVICE=cpu`。

## 配置

默认按以下路径寻找 MuMu（可在系统环境变量中覆盖）：



| 环境变量              | 默认值                                                              | 说明        |
| ----------------- | ---------------------------------------------------------------- | --------- |
| `MUMU_HOME`       | `F:\mumu\MuMuPlayer`                                             | MuMu 安装目录 |
| `MUMU_ADB`        | `%MUMU_HOME%\nx_device\15.0\shell\adb.exe`                       | adb 路径    |
| `MUMU_RENDER_DLL` | `%MUMU_HOME%\nx_device\15.0\shell\sdk\external_renderer_ipc.dll` | 渲染接口 DLL  |
| `MUMU_SERIAL`     | `127.0.0.1:5555`                                                 | adb 设备地址  |
| `OCR_DEVICE`      | `auto`                                                           | `auto` 优先 DirectML，`cpu` 强制 CPU，`dml` 仅显卡 |
| `OCR_CPU_THREADS` | 自动（最多 4）                                                   | 限制 OCR 的 CPU 线程上限 |

如果 MuMu 安装在其他目录，设置 `MUMU_HOME` 即可，例如 PowerShell：



```
$env:MUMU_HOME = "D:\MuMuPlayer"
```

## 快速开始



```
cd src

# 默认：持续自动集句；提示剩余诗句不足会自动退回重进并主动换韵
python 唐诗集句.py

# 只查看当前画面并解析（不点击）
python 唐诗集句.py inspect

# 只执行一次完整集句
python 唐诗集句.py step

# 指定最多连续集句 N 次；小诗句组阈值 5，连续重进上限 5
python 唐诗集句.py run --steps 5 --max-reroll 5 --safety 15 --small-group-max 5 --max-reenter 5
```

在 VS Code 中直接点击运行按钮也可以（无参数默认执行 `run`）。

每次运行会输出日志到终端，并写入 `data/logs/bot.log` 与 `data/logs/observations.jsonl`；结果页截图保存为 `screenshots/last_result.png`。

## 决策规则



0. **保守模式**：集句消耗 >= 7 或当前灵犀 <= 40 时自动生效。优先选押韵候选（押韵+相粘 → 押韵不粘）；无押韵时先用免费更换，免费次数用完仍无押韵时转入当前池里剩余较多的大韵组，不再直接停手；关闭小诗句组优先和付费更换。已累计 1 次出韵且没有安全转韵候选时才返回主界面停机（`STOP_CONSERVE`）。

1. **小诗句组优先**：未收集且所在韵组剩余 <=5 句（`--small-group-max`）时，只要候选是押韵或转韵，优先选它清掉小诗句组，哪怕同页有已收集的大组「押韵 + 相粘」。

2. 没有小诗句组目标时：有「押韵 + 相粘」直接选；否则有「押韵（不粘）」直接选（押韵 +7 优先于相粘 +2）。

3. 没有押韵就**主动换韵**：只要画面有转韵候选就选它，不再先花免费/付费更换死磕当前韵组。落点优先：直接进小诗句组 → 能通向小诗句组的韵组 → 剩余存量多、下一轮可相粘、效果收益高。只有押韵和转韵都没有时，才用免费更换、付费更换。

4. 换不到押韵/转韵、只能用出韵兜底时，优先选未收集的小诗句组，其次才按余量/相粘面/效果兜底。已出韵 1 次（`chuyun_pending = 1`）时进入保护：禁止再选任何预测出韵项，仍无解则 `STOP_DANGER` 停机。

5. 更换被拒绝或出现「剩余诗句不足 / 没有多余诗词」提示时：自动点左上返回 → 确认「放弃集句」→ 回主界面 → 重新点「集句」换一批继续（会再消耗一次集句灵犀；默认最多连续重进 5 次，`--max-reenter` 可调；灵犀不足则 `STOP_NO_LINGXI` 停机）。

游戏规则要点：集句消耗灵犀（基础 8，激活杜甫效果 -2）；押韵 +7 灵犀；相粘 +2 灵犀；不粘扣 5 诗意；每累计 2 次出韵，后续集句消耗永久 +1；押对韵脚会清空出韵计数，转韵不清空。

详细规则、OCR 纠错表与历史实测记录见 [docs / 说明.md](docs/说明.md)。

## 数据文件



| 文件                   | 内容                                         |
| -------------------- | ------------------------------------------ |
| `data/poems_db.json` | 主数据库：诗句、出句 / 对句、末字、押韵组、相粘型、效果、诗人、收集次数、校准记录 |
| `data/诗句总表.csv`      | 当前收录诗句及韵部、相粘型、效果、诗人、收集情况                   |
| `data/韵脚转韵表.csv`     | 各韵母的押韵组与可转韵组号                              |
| `data/押韵组表.csv`      | 14 个押韵组的句数、常见韵脚字与转韵关系                      |
| `data/效果类别表.csv`     | 9 类诗句效果与数量                                 |

整理数据库并重新导出 CSV：



```
cd src
python export_db.py
```

分析工具（使用前先 `cd tools`）：



```
python analyze_rel.py       # 回放 bot.log，统计押韵/转韵预测命中
python analyze_pool.py      # 统计候选诗句池
python analyze_sessions.py  # 分析各局抽卡记录
python sticky_analysis.py   # 拟合相粘型规则
```

## 注意事项



* 仅在游戏窗口处于 1280×720、已登录并停留在主界面或集句界面时使用。

* 模拟器升级后，DLL/adb 路径可能变化，请相应设置 `MUMU_HOME`。

* 默认无限运行模式会在诗库抽空或触发保护时自动停止，运行期间请不要手动操作游戏。

* 本项目仅供学习与个人交流使用，请遵守游戏用户协议；游戏机制更新可能导致规则失效，需重新校准 `src/rhyme_data.py` 与 `src/export_db.py` 中的规则表。

## 许可证

[MIT License](LICENSE)