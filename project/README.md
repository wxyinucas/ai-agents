# 持续维护的公共代码

本目录保存跨周持续维护的可复用代码，当前先开发简单、透明的回测器。W10 的 Toy 是使用它的一次实验，不将本周的实验设定作为整个后续系统的默认场景。

- 回测器的源码、组件文档与自身测试在本目录演化，通过 Git 保留版本，不按周复制。
- 每周需求、Prompt、场景配置、样例和验收入口放在 `week-XX/`。W10 的账户配置在 [week-10/config.json](../week-10/config.json)，回测器通过参数接收这些设定，不把它们写死在公共代码中。
- 第一版成交与账本内核在 [backtest.py](backtest.py)。它根据外部给定信号逐日更新账户；月度选日、均线策略和绘图不在这个内核中。
- 不把 `legacy/` 的旧项目直接当作学生起始版本。

## 第一版接口

```python
from project.backtest import run_backtest

result = run_backtest(bars, signals, config)
```

- `bars`：按交易日严格升序的记录列表，每条含 `date,high,low,close`；`date` 为市场当地交易日的 `YYYY-MM-DD` 标签。输入需要提前完成校验和规范化。
- `signals`：日期到 `buy`、`sell` 或 `hold` 的映射；省略的日期保持。内核不替策略生成这些信号。
- `config`：明确传入初始资金、计划股数与账户口径；本版只实现零手续费、收盘价估值和期末不强制卖出，不静默忽略不支持的设置。
- `result`：`trades` 记录实际成交，`daily` 记录每天的请求、数量约束与账户变化，`summary` 汇总末值。金额使用 `Decimal`，CSV／JSON 导出时为十进制字符串。

空仓时买入固定股数，现金不足则缩量；持仓时不重复加仓，卖出实际持仓。缺行情的信号日期、未知动作、非法价格或乱序日期均明确拒绝，不替输入猜测含义。

## 核验方法

在课程仓库根目录运行，使用 W10 管理的 Python 3.12 环境；账本内核与下面这组测试只用标准库，也统一通过 uv 固定解释器和项目环境：

```bash
uv sync --project week-10 --locked
uv run --project week-10 --locked python -m unittest discover -s project/tests -v
uv run --project week-10 --locked python week-10/check_backtest.py
uv run --project week-10 --locked python week-10/demo_backtest.py
```

同步后依次运行公共组件检查、本周基准检查与合成演示。演示生成交易表、每日资产表与汇总；已有演示输出时，换 `--out`，或明确使用 `--overwrite` 重跑。故意漏算持仓的错误版及其拒绝方法见 [W10 使用说明](../week-10/README.md)。

已知答案与不变量检查的是**给定信号后的成交和账户计算**，不据此宣称选日、均线判断或策略效果已经得到验证。

教师参考和学生个人实现的初始化方式随首次项目任务说明；不要求建立 `students/sXX/` 或切换另一个课程仓库。数据与输出的保存和公开范围继续遵守当周 Guide。
