"""W14：把逐日收盘决定交给 W10 的账户，再从账本复查表现。"""

import pandas as pd

from project.backtest import run_backtest


def collect_decisions(bars, strategy, input_mode="close"):
    """输入按日期升序的行情表和 W13 函数，返回以决策日为索引的信号。

    每次只传入截至当天的历史。bars 模式下每天是独立的高、低、收盘价字典。
    """
    if input_mode not in ("close", "bars"):
        raise ValueError("input_mode 应为 close 或 bars")
    if not bars.index.is_unique or not bars.index.is_monotonic_increasing:
        raise ValueError("交易日须升序且无重复")
    directions = []
    for end in range(1, len(bars) + 1):
        past = bars.iloc[:end]
        if input_mode == "close":
            history = past["close"].tolist()
        else:
            history = past[["high", "low", "close"]].to_dict("records")
        direction = strategy(history)
        if direction not in ("buy", "sell", "hold"):
            raise ValueError(f"{past.index[-1]} 收到无效信号 {direction!r}")
        directions.append(direction)
    return pd.Series(directions, index=bars.index, name="decision")


def schedule(decisions):
    """输入收盘信号序列，返回按执行日排列的动作。首日没有前一日信号。"""
    return decisions.shift(1, fill_value="hold").rename("action")


def replay(bars, decisions, config):
    """输入日行情、同一批决策和 W10 账户约定，返回逐日账户表。

    decision 是今天收盘后才知道的信号，action 来自前一个交易日。
    fill 只在成交日有值。现金与持仓仍由公共回测器用 Decimal 结算。
    """
    if bars.empty or not decisions.index.equals(bars.index):
        raise ValueError("行情和收盘信号必须覆盖同一组非空、顺序一致的日期")
    if not decisions.isin(["buy", "sell", "hold"]).all():
        raise ValueError("每个交易日必须有一个有效的收盘信号，包括最后一天")
    actions = schedule(decisions)
    records = bars[["high", "low", "close"]].rename_axis("date").reset_index().to_dict("records")
    result = run_backtest(records, actions.to_dict(), config)
    ledger = pd.DataFrame(result["daily"]).set_index("date").rename(columns={"signal": "action"})
    ledger.insert(0, "decision", decisions)
    ledger.insert(1, "source_day", bars.index.to_series().shift(1))
    # 计算完毕后才转为浮点数，便于作图和计算比例。
    for key in ["close", "sim_price", "cash_before", "cash", "market_value", "equity", "pnl"]:
        ledger[key] = ledger[key].astype(float)
    ledger["fill"] = ledger["sim_price"].where(ledger["executed_shares"] > 0)
    return ledger


def drawdown_pct(equity):
    """输入正的逐日总资产，返回相对各日历史高点的变化百分数，-2 表示回撤 2%。"""
    if equity.empty or equity.isna().any() or (equity <= 0).any():
        raise ValueError("总资产序列应当非空、无缺失且为正")
    return (equity / equity.cummax() - 1) * 100


def worst_drawdown(equity):
    """返回首次最深谷底、此前最近的对应峰值和首次恢复日。没有下跌时日期留空。"""
    path = drawdown_pct(equity)
    trough = path.idxmin()
    if path.loc[trough] == 0:
        return dict(peak=None, trough=None, recovery=None, loss=0.0, depth_pct=0.0)
    before = equity.loc[:trough]
    peak = before[before == before.max()].index[-1]
    after = equity.loc[trough:]
    recovered = after[after >= equity.loc[peak]]
    return dict(
        peak=peak, trough=trough,
        recovery=recovered.index[0] if not recovered.empty else None,
        loss=float(equity.loc[peak] - equity.loc[trough]),
        depth_pct=float(-path.loc[trough]),
    )
