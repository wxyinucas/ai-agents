# 共同固定行情批次

这个目录保存师生共同使用的固定输入，供不同周的策略、测试与图形复用。更新课程仓库即可取得同一批数据，不需要每次联网下载。

## AAPL.US｜2026-05-29 至 2026-11-29

目录：`data/aapl-us-2026-05-29_2026-11-29/`。

- 来源：Longbridge CLI 的最近日 K 响应。
- 标的：`AAPL.US`；日历：`NASDAQ`；交易所时区：`America/New_York`。
- 请求口径：`period=day`、`adjust=none`、`session=intraday`，即日 K、不复权、常规交易时段。
- 固定窗口：按交易所当地日期保留 `2026-05-29` 至 `2026-11-29`，包含两端。窗口结束日未必是交易日，不为凑日期补造行情。
- 实际固定输入：**127 根日 K**，首末交易日为 `2026-05-29` 与 `2026-11-27`。

文件职责：

- `raw.json`：本次最近 **200 根**日 K 的原始响应，范围为 `2026-02-12` 至 `2026-11-27`，保留取数证据；其日期范围宽于固定窗口。
- `bars.csv`：按市场时区确定交易日后，筛入固定窗口的 **127 根**每日行情，后续程序使用这份输入。
- `metadata.json`：来源、请求口径、固定窗口、实际记录范围，以及 `raw.json`、`bars.csv`、`calendar.json` 的 **SHA-256 校验和**，用于核对是否仍是同一批数据。
- `calendar.json`：对应日历、时区、包版本与交易日序列，用于核对数据覆盖。

固定批次不随当前日期移动。新增实验保留原批次；需要另一个窗口或复权口径时，保存为另一个批次，不覆盖这里。

## 离线核验与回测

在课程仓库根目录运行：

```bash
uv sync --project week-10 --locked
uv run --project week-10 --locked python week-10/check_market_batch.py
uv run --project week-10 --locked python week-10/demo_monthly_toy.py --batch data/aapl-us-2026-05-29_2026-11-29 --calendar NASDAQ --out week-10/outputs/monthly-aapl-20261129
```

`check_market_batch.py` 默认检查本批次；`demo_monthly_toy.py` 运行月度 Toy。已有回测输出时，换一个 `--out`，或确认使用同一目录后追加 `--overwrite`。这些命令读取本地文件，不重新请求行情或授权。

已实测离线核验为 `MARKET_BATCH_CHECK=PASS`：文件校验和、W9 字段与 OHLC／数值检查、NASDAQ 日期覆盖及 CSV 与原始响应窗口裁剪的一致性均通过。月度 Toy 跳过缺买卖行情的 5 月，运行 6～11 月六轮、12 笔交易；初始资金 `50000`，最终总资产 `50546.4400`，盈亏 `546.4400`。

真实行情用于观察共同数据上的行为与结果；少量合成数据和手算答案继续用于核验规则与账本。真实回测的收益不能替代正确性测试。
