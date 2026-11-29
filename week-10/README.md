# W10｜策略、测试与透明回测

本周按“月度 Toy → 均线交叉 → 测试 → 可视化与交易追溯”推进。先单独核验成交与账本，再接月度选日与 **5／20 SMA 交叉**，共同复用同一回测器；离线交互图读取同一次运行的记录。下方保留 W9 复习入口与明确区分的旧均价探索。

## 共同固定输入：AAPL 半年日 K

后续共同测试、策略与图形使用 `data/aapl-us-2026-05-29_2026-11-29/`，文件职责见 [data/README.md](../data/README.md)。标的是 `AAPL.US`，按 `NASDAQ` 日历与 `America/New_York` 时区理解；窗口为市场当地日期 `2026-05-29` 至 `2026-11-29`，不复权、常规交易时段。

- `raw.json` 保留最近 200 根日 K 的原始响应，日期范围可以宽于固定窗口。
- `bars.csv` 保留固定窗口内 **127 根**日 K，首末交易日为 `2026-05-29` 与 `2026-11-27`；`metadata.json` 记录来源、窗口、实际范围与 SHA-256 校验和。
- `calendar.json` 保存日历信息与日期序列；固定批次不会随当前日期改变。

先检查本地批次，再跑同一月度规则：

```bash
uv sync --project week-10 --locked
uv run --project week-10 --locked python week-10/check_market_batch.py
uv run --project week-10 --locked python week-10/demo_monthly_toy.py --batch data/aapl-us-2026-05-29_2026-11-29 --calendar NASDAQ --out week-10/outputs/monthly-aapl-20261129
```

已有输出时，确认重跑原目录则在最后一条命令追加 `--overwrite`；要保留前次结果则换一个 `--out`。全部读取本地文件，不重新取数或授权。**这份真实行情用于共同实验，下面的合成数据与手算答案继续作为规则和账本的独立基准。**

**已实测：** 批次核验为 `MARKET_BATCH_CHECK=PASS`；5 月因规则买卖日未覆盖而跳过，6～11 月完成六轮、12 笔交易，初始资金 `50000`，最终总资产 `50546.4400`、盈亏 `546.4400`。结果保存在上述输出目录；更改策略后重跑本地数据，保持固定输入不变。

## 月度 Toy：先核对日期，再完整回测

### 文件与约定

- `monthly_toy.py`：按交易所日历选日，生成月度买卖信号；公共账本仍复用 `project/backtest.py`。
- `fixtures/monthly-toy.json`：2025 年 1～3 月的演示输入，**NYSE 交易日历与合成价格**，不是某只股票的真实行情。
- `check_monthly_toy.py`：先将动态选日与硬编码预期对照，再检查接入账本的结果。
- `demo_monthly_toy.py`：运行整批回测并导出计划、日历、交易、每日账本与汇总。

每月第一个交易日买入；在同月交易日中，选择离 15 日自然日距离最近的一天卖出，等距时选较早日。**先查询完整月份的日历，再检查行情是否包含买卖两日**；缺任意一天则跳过整轮，不能用行情首末日替代。只缺月末行情、但买卖两日都有时，可以运行该轮。

独立日期预期：

| 月份 | 买入日 | 卖出日 |
| --- | --- | --- |
| 2025-01 | 2025-01-02 | 2025-01-15 |
| 2025-02 | 2025-02-03 | 2025-02-14 |
| 2025-03 | 2025-03-03 | 2025-03-14 |

核验来源：[NYSE 2025 交易日历](https://www.nyse.com/publicdocs/ICE_NYSE_2025_Yearly_Trading_Calendar.pdf)。

选日使用锁定的 `pandas-market-calendars==5.7.0`；日历名称、时区、包版本及完整日期序列随运行结果保存。日历索引是交易日标签，不把它当 UTC 瞬时再转成本地日期。W9 原始 `time` 则先按所选市场时区转换，再取交易日。

### 检查与演示

以下命令均从课程仓库根目录执行：

```bash
uv sync --project week-10 --locked
uv run --project week-10 --locked python week-10/check_monthly_toy.py
uv run --project week-10 --locked python week-10/demo_monthly_toy.py
```

检查应先显示 `MONTHLY_DATES=PASS`，再显示 `MONTHLY_BACKTEST=PASS`，最终为 `MONTHLY_CHECK=PASS`、退出码 `0`。日期检查没有通过时，不把后续回测当作有效基准。

故意只向前找卖出日的版本，用同一套日期检查拒绝：

```bash
uv run --project week-10 --locked python week-10/check_monthly_toy.py --candidate week-10/faults/only_previous_day.py
```

这是预期失败：合成日历中，离 15 日最近的两个候选是 13 日与 16 日，正确选 16 日，错误版选 13 日。应显示 `MONTHLY_DATES=FAIL`、`MONTHLY_CHECK=FAIL`，退出码 `1`。

默认合成价格中的三轮买卖价分别为 `100 → 110`、`120 → 115`、`80 → 95`；每轮 10 股、零手续费，事先可算出三轮盈亏为 `+100、-50、+150`，最终总资产应为 **50,200**、累计盈亏 **200**、实际交易 **6 笔**。这是独立预期，须与本轮实际输出对照；不代表真实收益。

**已实测：** 使用 W10 的 uv Python 3.12.14 与日历包 5.7.0，12 项日期检查、7 项月度集成检查及原 17 项账本检查通过；故意错误的日期选择被拒绝。默认演示的三个月日期与上表一致，六笔成交后现金与总资产均为 `50200`，盈亏为 `200`。

默认输出目录为 `week-10/outputs/monthly-toy/`：

- `plan.csv`：每月原定买卖日、是否运行与跳过原因。
- `calendar.json`：日历名称、时区、包版本与完整交易日序列。
- `trades.csv`：实际买卖日期、股数、价格和交易前后状态。
- `daily.csv`：整批行情对应的每日现金、持仓、资产与盈亏。
- `summary.json`：本次账户配置与回测汇总。

默认演示结果已在开发机生成。保留已有结果时用 `--out week-10/outputs/monthly-toy-2`；确认重跑原目录时执行：

```bash
uv run --project week-10 --locked python week-10/demo_monthly_toy.py --overwrite
```

### 读取自己的 W9 批次

把路径替换为已有批次目录，明确选择对应市场的日历。例如 W9 的 AAPL 使用 `NASDAQ`：

```bash
uv run --project week-10 --locked python week-10/demo_monthly_toy.py --batch ~/course/w09-market-data/data/自己的批次名 --calendar NASDAQ --out week-10/outputs/my-monthly-toy
```

读取已有 `bars.csv` 与 `metadata.json`，不重新联网取数或授权。输入首尾月份可能被跳过，先看 `plan.csv` 的原因；不要为了产生交易而挪动规则日期。数据来源以批次元数据为准，不能把 W9 的合成批次当真实行情。

已用 W9 的 `fixture-demo` 合成批次验证读取入口：1 月原计划仍是 `02 → 15`，因缺卖出日行情而整月跳过，零交易、资产保持 `50000`。师生共同的真实行情入口改用上方固定的 AAPL 批次；学生仍可另接自己的 W9 批次。

### 与 Agent 合作

```text
先读 week-10/monthly_toy.py、config.json 和 fixtures/monthly-toy.json。
按文字规则独立写出2025年1～3月买卖日，再用W10的uv环境运行日期检查与完整演示。
对照plan.csv、calendar.json和trades.csv，说明日期如何选出；
用三轮买卖价手算盈亏，核对daily.csv与summary.json。
再试一份缺买入日或卖出日的输入，确认整月跳过而非挪动日期。
沿用公共回测器，不修改预期或删除断言来迎合结果。
```

## SMA 交叉：5／20 展示，2／3 手算测试

### 规则与文件

- `sma_config.json`：短窗 `5`、长窗 `20`；窗口按收盘价记录条数计算，作为课堂共同基线。
- `sma_strategy.py`：计算均线、交叉和信号；账户更新仍调用 `project/backtest.py`，沿用 `config.json` 的初始资金、股数与估值口径。
- `check_sma.py`：用小窗口与独立预期检查规则及账本接续。
- `demo_sma.py`：默认读取共同固定的 AAPL 批次，运行完整回测。

每条均线需要完整窗口；不足时为 `None`，导出留空，不补零。当前与前一日的两条均线都有效，才比较交叉，因此 5／20 最早从第 **21 条**记录判断。

- 金叉：前一日 `short <= long`，当日 `short > long`；空仓时买入。
- 死叉：前一日 `short >= long`，当日 `short < long`；卖出实际持仓。
- 其余保持，不重复加仓、不做空；当前刚好相等不触发买卖。

小样例用 **2／3** 窗口：收盘价 `[3, 2, 1, 4, 5, 2, 1]`，第 4 条上穿、第 6 条下穿；第 5 条虽仍高于长均线，不能当作再次上穿。均值与预期由手算确定，追加未来数据也不能改写过去的判断。

样例已在 `fixtures/sma-crossover.json`，日期 `2025-01-01` 至 `01-07` 只作合成步骤编号，不是真实交易日历：

```bash
uv run --project week-10 --locked python week-10/demo_sma.py --fixture week-10/fixtures/sma-crossover.json --short-window 2 --long-window 3 --out week-10/outputs/sma-hand-example
```

沿用本周账户配置，1 月 4 日按 4 买入 10 股，1 月 6 日按 2 卖出，最终应为 `49980`、盈亏 `-20`。单元测试可以另设较小初始资金，展示时以 `config.json` 为准。已有输出时追加 `--overwrite`，或改用新目录。

### 检查与完整演示

在课程仓库根目录执行：

```bash
uv run --project week-10 --locked python week-10/check_sma.py
uv run --project week-10 --locked python week-10/demo_sma.py
```

检查完整通过应为 `SMA_CHECK=PASS`、退出码 `0`。默认演示输出到 `week-10/outputs/sma-aapl-20261129/`：

- `decisions.csv`：每个交易日实际计算的前后均线、交叉、信号及实际成交／账户前后状态，供代码导读和后续图形追溯。
- `trades.csv`：实际成交；技术信号与实际成交分别查看。
- `daily.csv`：每日现金、持仓、市值、总资产与盈亏。
- `summary.json`：批次来源、策略参数、账户配置与最终结果。

**已实测：** 14 项 SMA 检查通过。固定 AAPL 批次从 `2026-06-29` 起可比较前后两日均线，产生 4 次金叉、3 次死叉和 7 笔实际成交；期末持有 10 股。现金 `46593.1450` 加按末日收盘价 `358.54` 计算的市值 `3585.40`，总资产 `50178.5450`、盈亏 `178.5450`，与独立手算一致。

故意把持续高于／低于当作每天新交叉的版本，应被拒绝：

```bash
uv run --project week-10 --locked python week-10/check_sma.py --candidate week-10/faults/only_above.py
```

已实测为 `SMA_CHECK=FAIL`、退出码 `1`。小样例第 5 条本应保持，错误版再次发出买入信号；公共回测器忽略了重复请求，账户手算检查仍能通过。故障说明不能只用最终资产判断策略是否正确，还要核对交叉与信号。

沿用既定同日 `(high + low) / 2` 模拟成交、每日收盘价估值和期末不强制卖出。需要保留旧输出时用 `--out` 指定新目录；确认重跑原目录时：

```bash
uv run --project week-10 --locked python week-10/demo_sma.py --overwrite
```

### 与 Agent 合作

```text
读取 week-10/sma_config.json、sma_strategy.py 和公开测试。
先用2/3窗口手算[3,2,1,4,5,2,1]的均值与信号，
解释第4条上穿、第6条下穿，以及第5条为何不能重复产生上穿。
在W10的uv环境运行check_sma.py，再对固定AAPL批次运行demo_sma.py。
选择decisions.csv的一次交叉，沿前后均线、信号、实际成交与账户记录读代码。
保留固定输入与旧输出，不修改预期或删除断言来迎合结果。
```

## 第四段练习：自己写一条能拒绝错误的测试

打开 `exercises/test_monthly_intent.py`：初始普通月的合成日历含 15 日，正确选日与“只向前找”的错误版都会通过。修改这**一条测试**，自定合成日历并硬编码买卖日预期，使正确版通过、错误版失败：

```bash
uv run --project week-10 --locked python week-10/check_monthly_toy.py --test-file week-10/exercises/test_monthly_intent.py
uv run --project week-10 --locked python week-10/check_monthly_toy.py --test-file week-10/exercises/test_monthly_intent.py --candidate week-10/faults/only_previous_day.py
```

`--test-file` 只运行指定文件里的 `StudentDateChecks`，不混入教师完整测试。运行器将候选实现注入 `self.select_dates(sessions, available)`；只改输入、固定预期与一句理由，不改算法。留下测试和两次实际结果即可。

做完可用 `reference/test_monthly_intent.py` 对照：把上述两条命令的 `--test-file` 路径换成该文件，正确版应通过、错误版应失败。完整操作见课程网站 Guide 的“自己写一个能拒绝错误的测试”。

已实测：起始弱例对两个版本均通过；参考例对正确版通过，对错误版因 `2025-05-13 != 2025-05-16` 的日期断言失败。每次只运行所选文件的一条测试。

## 第五段：从整体表现进入具体记录

先运行 SMA 演示，保留 `decisions.csv`、`trades.csv`、`daily.csv` 与 `summary.json`。本次新增了锁定的 Plotly 绘图依赖，更新材料后先同步环境，再生成本地交互图：

```bash
uv sync --project week-10 --locked
uv run --project week-10 --locked python week-10/plot_backtest.py
```

完成应看到 `PLOT_REPORT=PASS`、退出码 `0`。默认读取共同 AAPL 批次与 `outputs/sma-aapl-20261129/`，在该运行目录生成 `report.html` 和 `plot-data.json`。报告内嵌 Plotly，完全离线；不重跑策略、不修改行情与账本。已有报告时追加 `--overwrite`，或用 `--out DIR` 保留另一份。

- 共享时间轴分三区：价格 K 线＋日频均线＋实际买卖点、总资产／盈亏切换、持仓。
- 自动模式在范围超过 45 个自然日时显示周 K，放大到不超过 45 日时显示日 K；也可手动选择。聚合只改变价格显示，日频均线与原有交易、账户值保持。
- 点周 K 先进入该周，点日 K 或成交点查看实际前后均线、交叉、成交状态与账户前后值；这些值来自本次运行记录，不重新计算理由。

**已实测：** PC 与 834×1112 的 iPad 尺寸下，周 K 点击进入该周日 K、近 1 月自动日 K 和成交点查看均通过，iPad 无横向溢出。`2026-08-25` 的买入点显示实际买入 10 股、价格 `310.90`，现金 `49952.70 → 46843.70`，与保存的记录一致。报告完全离线内嵌 Plotly，生成过程只写 `report.html` 和 `plot-data.json`，保留原输入与账本。

默认 adapter 为 `plot_adapter.py`；不同文件格式可通过 `--adapter PATH` 指定导出 `load_plot_data(batch_dir, run_dir)` 的模块，返回统一 `meta/bars/daily/trades/decisions`。`--batch PATH`、`--run PATH` 指定输入，公共绘图数据与渲染逻辑在 `project/`。学生也可自选呈现方式，保留同等信息与交易追溯能力。

用本机浏览器打开生成的 `report.html`；需要本地 HTTP 时，在仓库根目录执行：

```bash
uv run --project week-10 --locked python -m http.server 8000 --bind 127.0.0.1 --directory week-10/outputs/sma-aapl-20261129
```

然后打开 `http://127.0.0.1:8000/report.html`，查看结束后按 `Ctrl+C` 停止服务。该地址由自己的本地文件提供，不新增课程网站路由。

## 第六段：从图追溯一次交易

在 `report.html` 中选日 K，窗口设为 `2026-08-17 → 2026-08-31`，用“定位一笔成交”选 `2026-08-25`：前日均线 `311.57 ≤ 313.01`，当日 `311.544 > 311.501`，实际买入 10 股，价格 `310.90`，现金 `49952.70 → 46843.70`。

沿 `decisions.csv → week-10/sma_strategy.py` 的 `generate_sma_decisions`／`run_sma_backtest → project/backtest.py` 的 `run_backtest`，再核对 `trades.csv` 与 `daily.csv`。随后看 `08-26`：仍高于但没有新上穿，信号保持，资产变化来自收盘估值。

学生另选一笔实际成交，说明原意，指出图点、记录与关键代码，代入一次条件或手算一次现金变化；不另建测试套件。完整操作与短 Prompt 见课程 Guide 的“从图追溯一次交易”。

## 账本单独核验：共同需求、样例与演示效果

### 本轮解决什么

- 可复用回测器放在 `project/`；W10 的场景与 [账户配置](config.json) 留在 `week-10/`。
- 初始资金 **50,000**，每轮计划买 **10 股**，零手续费；资金不足时缩减为现金可买到的最大整数股数，不追加资金、不融资。
- 买卖信号已经给定；模拟成交价为当日 `(high + low) / 2`。空仓买入、卖出实际持仓，其余时间持有；已有持仓时不因重复买入信号再次加仓。
- 每日持仓按 `close` 估值；期末仍有持仓时不强制卖出，仍计入总资产。
- 总资产＝现金＋实际持仓股数×当日收盘价；累计盈亏＝总资产－初始资金。

输入见 [ledger-roundtrip.json](fixtures/ledger-roundtrip.json)。它明确标为 `source=fixture`、`scope=accounting-only`，其中 `date` 是 `YYYY-MM-DD` 形式的规范化交易日标签。日期和价格都是本轮合成样例，买卖信号已给定：**本轮不查询真实日历，也不验证月度选日或均线策略**。

真实行情接入时，W9 原始 `time` 应先按市场时区转换为交易日；账本内核不自行猜测时区。

### 先看人工可验算的答案

买入日 `low=98, high=102, close=100`，模拟买价为 100；卖出日 `low=108, high=112, close=110`，模拟卖价为 110。

| 状态 | 现金 | 持仓股数 | 收盘价 | 总资产 | 累计盈亏 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 初始 | 50,000 | 0 | — | 50,000 | 0 |
| 按 100 买入 10 股 | 49,000 | 10 | 100 | 50,000 | 0 |
| 持有，收盘价变为 105 | 49,000 | 10 | 105 | 50,050 | 50 |
| 按 110 卖出实际持仓 | 50,100 | 0 | 110 | 50,100 | 100 |

上表是事先确定的预期，运行程序后再用实际文件对照，不从被测程序重新生成“标准答案”。

### 运行并查看实际结果

在课程代码仓库根目录执行以下命令。W10 使用自己的 uv 项目与 Python 3.12 环境；月度选日所需的交易日历包已锁定，执行 `uv sync` 时一并安装。下面这轮账本单独检查仍只用标准库，也统一使用同一环境。

```bash
uv sync --project week-10 --locked
uv run --project week-10 --locked python week-10/demo_backtest.py
```

默认读取本周配置与合成场景，打印账本，并写入 `week-10/outputs/ledger-roundtrip/`：

- `trades.csv`：两笔实际模拟交易，核对日期、股数、成交价和交易前后状态。
- `daily.csv`：三条日记录，现金应为 `49000、49000、50100`，总资产应为 `50000、50050、50100`。
- `summary.json`：最终现金与总资产均为 `50100`，持仓为 `0`，累计盈亏为 `100`，交易笔数为 `2`。

金额在内核中使用 `Decimal`，导出为十进制字符串；JSON 中的股数和笔数保留整数。绘图接入时由 adapter 按约定读取，不修改账本数值。

已有输出默认不覆盖。需要保留第一轮时换一个输出目录；明确重跑同一目录时使用 `--overwrite`：

```bash
uv run --project week-10 --locked python week-10/demo_backtest.py --out week-10/outputs/ledger-roundtrip-2
uv run --project week-10 --locked python week-10/demo_backtest.py --overwrite
```

也可通过 `--scenario PATH` 和 `--config PATH` 指定另一份输入及配置。本轮只有合成数据，程序不联网、不登录账户、不提交订单。

## 账本核验 Prompt

```text
在当前课程仓库核验第一版公共回测器。
先读 week-10/config.json 和 week-10/fixtures/ledger-roundtrip.json，
先不运行：列出买入后、持有日、卖出后的现金、股数、总资产和盈亏预期，说明依据。
使用 W10 的 uv 项目环境，先执行 uv sync --project week-10 --locked，
再用 uv run --project week-10 --locked python 分别运行
week-10/demo_backtest.py 与 week-10/check_backtest.py，对照实际输出；不用全局 python3。
沿用给定回测器；如果有差异，先沿信号、模拟价格、现金和持仓更新定位，
说明证据与最小修复，不通过修改预期或删除断言来迎合结果。
这轮只检查合成行情和给定信号的账户计算；月度选日另按上方入口检查。
```

## 账本测试套件与使用方法

### 检查正常实现

```bash
uv run --project week-10 --locked python week-10/check_backtest.py
```

它运行公共账本检查，并用本周合成输入核对上面的独立预期。完整通过应退出 `0`；失败时先读具体断言、预期与实际值。

只检查公共组件时，可运行：

```bash
uv run --project week-10 --locked python -m unittest discover -s project/tests -v
```

### 确认测试能拒绝错误

```bash
uv run --project week-10 --locked python week-10/check_backtest.py --candidate week-10/faults/omit_holdings.py
```

这个候选故意把总资产写成现金、漏掉持仓市值，**预期检查失败并非 0 退出**。教师公共实现保持原样；这里只替换被检查的候选，不需要先改坏公共代码。

### 本轮能说明什么

- 核对成交与账本的已知答案、浮动盈亏、期末持仓、资金不足时缩量、实际卖出股数和重复信号处理。
- 验证输入保持、重复运行独立，以及约定内重要非法输入被拒绝；逐项覆盖以实际测试代码为准。
- 测试支持的是本版约定下的账户计算，不能据此证明策略正确、能够盈利，或券商会按这个合成价格成交。
- **uv 环境实测：** 使用 `week-10/.venv/bin/python`（Python 3.12.14）完成离线锁定与同步；公共组件 16 项、本周合计 17 项检查通过，漏算持仓候选按预期非 `0` 退出。演示现金为 `49000、49000、50100`，总资产为 `50000、50050、50100`；W9 复习检查也通过。

## 开场复习：数据能整理，也能拒绝

复用 W9 的 `validate_bars(rows)` 和原有两份合成样例，不引入策略知识：

- `unordered.json`：输入日期为 `01-06、01-02、01-03`；返回日期按时间升序，close 对应 `100、110、99`，原输入保持不变。
- `missing-close.json`：第二行缺少 close，应以 `ValueError` 明确拒绝；不能补零后当作正常数据。

### 双机课前试跑

两台电脑取得同一份课程材料，在课程仓库根目录完成上文的 `uv sync` 后，分别执行：

```bash
uv run --project week-10 --locked python week-10/review_data.py
```

默认检查教师的 W9 参考，展示实际输入、返回记录和拒绝原因；最后应为 `RESULT: PASS (2/2 cases)`，退出码为 0。脚本只用标准库，直接读取 `week-09/fixtures/`，不另复制样例。

### 学生复用自己的 W9 项目

已有的 `checks.py` 才是这次复习的对象。切回自己的 W9 项目，使用原来的 uv 环境：

```bash
cd ~/course/w09-market-data
uv run python ~/course/ai-agents/week-10/review_data.py --candidate checks.py
```

课程仓库仍叫 `w02-workbench` 或项目另有位置，只替换相应路径；不重新 clone。检查脚本没有新依赖，个人实现在用的第三方库仍由自己的 W9 环境提供。

- 开始前说明：稍后请一位学生展示这两项旧功能的实际结果。
- 固定留约 5 分钟：学生到投影机的 W9 独立副本重跑，指出日期与价格的对应、原输入保持，以及缺字段时的拒绝。失败也展示真实失败，不临时改成检查新策略。
- 不需要 Live Share 或新平台。这次展示结束后，再介绍策略规则。

## 旧探索：过去的决定，会被后来的价格改写吗？

下面保留的是旧版三日均价探索，供按需参考；它不是新版月度 Toy 或双均线交叉的实现，也不构成本周必做要求。

### 规则与已知答案

- 输入是按时间排列、已经过数据校验的收盘价。`fixtures/closes.csv` 是合成数据，`step` 表示先后顺序。
- 在每个已结束的交易日，用**包含当日在内的最近 3 日**计算均价。
  - 当日收盘价**严格大于**均价：目标持仓为 200 股；否则为 0。
  - 不足 3 日：返回 `None`，表示尚不作决策，不能当成卖出指令。
- 统一入口：`decide_targets(closes, window=3, units=200) -> list[int | None]`。
  - `[98, 99, 103, 100, 100]` → `[None, None, 200, 0, 0]`。
  - 第 3 条的均价为 100；`103 > 100`，目标为 200。
  - 只把最后一条从 100 改成 1000，第 3 条仍应得到 200：当时不能看到后来的价格。

### 教师课前试跑策略练习

两台电脑取得相同的课程材料，在课程仓库根目录完成上文的 `uv sync` 后，使用 W10 的 Python 3.12 环境：

```bash
uv run --project week-10 --locked python week-10/demo_check.py
uv run --project week-10 --locked python week-10/demo_check.py --candidate week-10/faults/future_mean.py
```

- 第一条是正确参考：显示两份表，最后为 `RESULT: PASS (9/9 checks)`，退出码为 0。
- 第二条是故障样例：**预期失败**，最后为 `RESULT: FAIL (6/9 checks)`，退出码为 1。它能通过原始数据的已知答案，但不能通过未来数据和 `window=2` 的变更检查。
- 正确参考显示：`Step 3 target: before=200; after=200; expected=200 in both`。
- 故障样例显示：`Step 3 target: before=200; after=0; expected=200 in both`。
- 表里的 `mean_by_spec` 按规则独立展示；`candidate_target` 是候选函数真正返回的结果。它们不是候选函数自己声称的计算过程。

程序只读取文件和打印结果；不会生成、覆盖 `project/` 文件或提交 Git。

要在展示时把最后一条改成其他值，例如 500：

```bash
uv run --project week-10 --locked python week-10/demo_check.py --future-close 500
```

`--future-close` 默认是 1000，只影响两份演示表的对照，不会改写原 CSV，也不改变公开检查：其中未来价格扰动仍固定用 1000。可以与 `--candidate` 同时使用。

### 讲解后的学生练习

保留 `reference/` 和 `faults/` 原样。此处是独立旧探索，修改个人临时副本，并通过 `--candidate` 指定路径，不将练习实现放入公共回测器目录。已有自己的实现则直接使用其路径；先试着修故障时，可在 Bash 中创建临时副本：

```bash
w10_demo_dir=$(mktemp -d)
cp week-10/faults/future_mean.py "$w10_demo_dir/strategy.py"
code "$w10_demo_dir/strategy.py"
uv run --project week-10 --locked python week-10/demo_check.py --candidate "$w10_demo_dir/strategy.py"
```

- 先运行、观察失败；再编辑这个副本，修正均价所使用的数据范围，并重跑同一命令。
- 有需要可与 Agent 合作；应能指出自己改了哪一处，以及它为何影响第 3 条结果。
- 此处按新课练习推进，指认修改位置与重跑结果；开场固定展示已在前面的 W9 数据复习中完成。

### 检查说明什么

检查包括人工可算的答案、不足窗口、等号、追加或修改未来数据，以及改变窗口和目标股数：

- `window=2` → `[None, 200, 200, 0, 0]`；`window=4` → `[None, None, None, 0, 0]`。
- `units=500` → `[None, None, 500, 0, 0]`；`units=100` → `[None, None, 100, 0, 0]`。

通过说明这批行为符合约定，并能拒绝给出的错误案例；不能据此证明排除了所有未来数据泄漏。

这里的 200 是**目标持有量**，不是“再买 200 股”。尚未模拟执行、费用、现金或收益；测试通过也不说明策略能赚钱。输入异常处理沿用数据层，本实验不扩写完整交易框架。
