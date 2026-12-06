"""W11: preview, submit and trace one Longbridge HK paper order."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation
import fcntl
from getpass import GetPassWarning, getpass
import json
import os
from pathlib import Path
import sys
from time import monotonic, sleep
from uuid import uuid4
from warnings import catch_warnings, simplefilter
from zoneinfo import ZoneInfo

from longbridge.openapi import (
    Config, OrderSide, OrderType, QuoteContext, TimeInForceType, TradeContext, TradeStatus,
)

# 练习参数
SYMBOL = "3988.HK"  # 本例固定使用中国银行港股
TARGET_LOTS = 1     # 目标总手数；若已持有一手且打算再买一手，填 2
LIMIT_HKD = None    # None 使用卖一价；也可填每股限价字符串，例如 "5.835"

HK = ZoneInfo("Asia/Hong_Kong")
MAX_ORDER_VALUE = Decimal("10000")
STATE_DIR = Path.home() / ".local/state/ai-agents/w11-paper"
TERMINAL = {"Filled", "Canceled", "Rejected", "Expired", "PartialWithdrawal"}


class DemoStop(Exception):
    """A reason the operator can act on without sharing credentials."""


@dataclass(frozen=True)
class Snapshot:
    shares: Decimal
    cash: Decimal


def confirmed_demo(trade):
    channels = trade.stock_positions().channels
    if not channels or any(channel.account_channel != "lb_papertrading" for channel in channels):
        raise DemoStop("长桥返回的持仓渠道未确认为 Demo。")
    return channels


def account_snapshot(trade):
    channels = confirmed_demo(trade)
    shares = sum((p.quantity for c in channels for p in c.positions if p.symbol == SYMBOL), Decimal(0))
    hkd = next((row for row in trade.account_balance("HKD") if row.currency == "HKD"), None)
    if hkd is None:
        raise DemoStop("未收到港币余额。")
    return Snapshot(shares, hkd.total_cash)


def paper_config():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise DemoStop("请在自己的交互式终端运行，凭证使用隐藏提示输入。")
    for name in tuple(os.environ):
        if name.startswith(("LONGBRIDGE_", "LONGPORT_")):
            del os.environ[name]
    print("在长桥开发者中心确认页面顶部是 Demo A/C，然后输入该页凭证。")
    with catch_warnings():
        simplefilter("error", GetPassWarning)
        credentials = [getpass(f"Demo {name}: ").strip() for name in ("App Key", "App Secret", "Access Token")]
    if not all(credentials):
        raise DemoStop("Demo 凭证不完整。")
    return Config.from_apikey(
        *credentials,
        http_url="https://openapi.longbridge.com",
        enable_print_quote_packages=False,
        enable_papertrading=True,
    )


def check_session(now):
    if now.weekday() >= 5 or not time(13) <= now.time() < time(15, 55):
        raise DemoStop("演示仅在港股下午连续交易窗口 13:00–15:55 预览和提交。可随时查账户或历史记录。")


def best_ask(quote, quantity):
    now = datetime.now(HK)
    check_session(now)
    rows = quote.quote([SYMBOL])
    if not rows:
        raise DemoStop("未收到行情。")
    current = rows[0]
    # SDK on the test Mac returned a naive local timestamp; astimezone also
    # handles an aware timestamp or a machine whose system timezone differs.
    quoted_at = current.timestamp.astimezone(HK)
    age = (now - quoted_at).total_seconds()
    if current.trade_status != TradeStatus.Normal or now.date() != quoted_at.date() or not -10 <= age <= 1800:
        raise DemoStop(f"未收到本交易日的正常行情，行情时间 {quoted_at.isoformat(timespec='seconds')}。")
    ask = next((level for level in quote.depth(SYMBOL).asks if level.position == 1), None)
    if ask is None or ask.price is None or ask.price <= 0 or ask.volume < quantity:
        raise DemoStop("卖一价格或数量无法支持一手演示。")
    return ask.price, quoted_at


def one_lot(held, target_lots, lot_size):
    needed = Decimal(target_lots * lot_size) - held
    if needed <= 0:
        return Decimal(0)
    if needed != lot_size:
        raise DemoStop("演示只提交恰好差一手的买单。请核对持仓股数与本次固定目标。")
    return needed


def status_name(order):
    return str(order.status).rsplit(".", 1)[-1]


def check_buy(trade, quantity, price):
    if price * quantity > MAX_ORDER_VALUE:
        raise DemoStop(f"订单金额超过本次演示上限 HK${MAX_ORDER_VALUE}。")
    if any(status_name(order) not in TERMINAL for order in trade.today_orders(symbol=SYMBOL)):
        raise DemoStop("该标的还有未完成或状态不明确的委托，请先查单。")
    buying_limit = trade.estimate_max_purchase_quantity(SYMBOL, OrderType.LO, OrderSide.Buy, price, "HKD")
    if buying_limit.cash_max_qty is None or buying_limit.cash_max_qty < quantity:
        raise DemoStop("现金可买数量未达到一手。")


@contextmanager
def locked_journal():
    STATE_DIR.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (STATE_DIR / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise DemoStop("已有另一个演示或查单进程在运行。") from None
        yield


def read_receipts():
    return [(path, json.loads(path.read_text())) for path in sorted(STATE_DIR.glob("w11-*.json"))]


def save_receipt(path, row):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w") as output:
        json.dump(row, output, ensure_ascii=False, indent=2)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)


def find_order(trade, receipt, start):
    if receipt.get("order_id"):
        return trade.order_detail(receipt["order_id"])
    if start.date() == datetime.now(HK).date():
        orders = trade.today_orders(symbol=SYMBOL)
    else:
        orders = trade.history_orders(symbol=SYMBOL, start_at=start, end_at=start + timedelta(days=1))
    matched = [order for order in orders if order.remark == receipt["remark"]]
    if len(matched) != 1:
        raise DemoStop("还无法用本次备注唯一确认订单。保持当前记录，去平台核对；请勿重复提交。")
    return trade.order_detail(matched[0].order_id)


def trace_order(trade, path, receipt):
    current = datetime.now(HK)
    start = datetime.fromisoformat(receipt["created_at"]).replace(hour=0, minute=0, second=0, microsecond=0)
    order = find_order(trade, receipt, start)
    if order.symbol != SYMBOL or order.remark != receipt["remark"] or order.quantity != Decimal(receipt["quantity"]):
        raise DemoStop("平台订单与本地记录不符，保留记录等待核对。")
    already_final = receipt["stage"] == "FINAL"
    if receipt["stage"] == "PENDING":
        receipt.update(order_id=order.order_id, stage="SUBMITTED")
        save_receipt(path, receipt)
    if start.date() == current.date():
        executions = trade.today_executions(order_id=order.order_id)
    else:
        executions = trade.history_executions(symbol=SYMBOL, start_at=start, end_at=start + timedelta(days=1))
    fills = [fill for fill in executions if fill.order_id == order.order_id]
    filled = sum((fill.quantity for fill in fills), Decimal(0))
    after = account_snapshot(trade)
    consistent = filled == order.executed_quantity
    position_delta = after.shares - Decimal(receipt["before"]["shares"])
    changes = {
        "position_delta_shares": str(position_delta),
        "observed_cash_delta_hkd": str(after.cash - Decimal(receipt["before"]["cash_hkd"])),
    }
    result = {
        "mode": "longbridge_paper",
        "symbol": SYMBOL,
        "order_suffix": order.order_id[-6:],
        "status": status_name(order),
        "requested_limit_hkd": receipt["limit_hkd"],
        "reported_limit_hkd": str(order.price),
        "ordered_shares": str(order.quantity),
        "reported_filled_shares": str(order.executed_quantity),
        "execution_qty_matches_status": consistent,
        "position_delta_matches_execution": position_delta == filled,
        "executions": [{"shares": str(fill.quantity), "price_hkd": str(fill.price)} for fill in fills],
        "execution_value_hkd": str(sum((fill.quantity * fill.price for fill in fills), Decimal(0))),
        **changes,
    }
    final = already_final or (result["status"] in TERMINAL and consistent and position_delta == filled)
    receipt.update(stage="FINAL" if final else "SUBMITTED", last_check=result)
    save_receipt(path, receipt)
    return final, result


def show(data):
    print(json.dumps(data, ensure_ascii=False, indent=2), flush=True)


def preview(trade, quote, target_lots, limit):
    check_session(datetime.now(HK))
    current = account_snapshot(trade)
    infos = quote.static_info([SYMBOL])
    if not infos or infos[0].symbol != SYMBOL or infos[0].currency != "HKD" or infos[0].lot_size <= 0:
        raise DemoStop("无法核验该港股的每手股数和币种。")
    lot_size = infos[0].lot_size
    quantity = one_lot(current.shares, target_lots, lot_size)
    print(f"{SYMBOL} 当前 {current.shares} 股，目标 {target_lots * lot_size} 股，每手 {lot_size} 股。")
    if not quantity:
        print("SKIP 已达目标。")
        return None
    ask, quote_time = best_ask(quote, quantity)
    price = limit if limit is not None else ask
    check_buy(trade, quantity, price)
    show({"mode": "longbridge_paper", "action": "Buy", "symbol": SYMBOL, "quantity_shares": str(quantity),
          "limit_hkd": str(price), "max_notional_hkd": str(quantity * price), "time_in_force": "Day",
          "observed_ask_hkd": str(ask), "quote_time_hkt": quote_time.isoformat(timespec="seconds")})
    return current, quantity, price


def submit_once(trade, quote, target_lots, limit):
    with locked_journal():
        if any(row["stage"] != "FINAL" for _, row in read_receipts()):
            raise DemoStop("还有未核对完的演示记录。先运行 --status。")
        plan = preview(trade, quote, target_lots, limit)
        if plan is None:
            return
        before, quantity, price = plan
        plan_id = str(uuid4())
        phrase = f"SUBMIT {plan_id[:8]}"
        deadline = monotonic() + 300
        if input(f"确认只提交以上一笔 Demo 委托，请在 5 分钟内输入 {phrase}：").strip() != phrase or monotonic() > deadline:
            raise DemoStop("确认不匹配或已过期，未提交。")
        check_session(datetime.now(HK))
        checked = account_snapshot(trade)
        if checked.shares != before.shares:
            raise DemoStop("预览后的持仓已变化，请重新预览。")
        check_buy(trade, quantity, price)
        best_ask(quote, quantity)
        remark = f"W11 Demo {plan_id[:8]}"
        path = STATE_DIR / f"w11-{plan_id}.json"
        receipt = {"stage": "PENDING", "created_at": datetime.now(HK).isoformat(), "client_request_id": plan_id,
                   "remark": remark, "quantity": str(quantity), "limit_hkd": str(price),
                   "before": {"shares": str(checked.shares), "cash_hkd": str(checked.cash)}}
        save_receipt(path, receipt)
        try:
            response = trade.submit_order(SYMBOL, OrderType.LO, OrderSide.Buy, quantity, TimeInForceType.Day,
                                          submitted_price=price, remark=remark, client_request_id=plan_id)
        except Exception as error:
            code = getattr(error, "code", None)
            raise DemoStop(f"提交未得到可确认的结果（API 状态 {code}）。请运行 --status。") from None
        if not response.order_id:
            raise DemoStop("提交返回中没有订单号。请运行 --status。")
        receipt.update(stage="SUBMITTED", order_id=response.order_id)
        save_receipt(path, receipt)
        print(f"平台返回订单尾号 {response.order_id[-6:]}，开始核对状态与成交。", flush=True)
        for attempt in range(5):
            final, result = trace_order(trade, path, receipt)
            if final or attempt == 4:
                break
            sleep(2)
        show(result)
        if not final:
            print("订单尚未核对完，稍后运行 --status。")


def positive_limit(raw):
    try:
        amount = Decimal(raw)
    except (InvalidOperation, TypeError):
        raise argparse.ArgumentTypeError("限价须为正数") from None
    if not amount.is_finite() or amount <= 0:
        raise argparse.ArgumentTypeError("限价须为正数")
    return amount


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--account", action="store_true", help="查 Demo 余额与本标的持仓")
    mode.add_argument("--status", action="store_true", help="查最近一笔演示订单")
    mode.add_argument("--submit", action="store_true", help="本人核对预览后输入确认短语")
    parser.add_argument("--target-lots", type=int, help="覆盖文件顶部的 TARGET_LOTS")
    parser.add_argument("--limit", type=positive_limit, help="覆盖文件顶部的每股限价 LIMIT_HKD")
    args = parser.parse_args()
    query = args.account or args.status
    target_lots = args.target_lots
    limit = args.limit
    if query:
        if target_lots is not None or limit is not None:
            parser.error("查账户或查单无需指定目标或限价。")
    else:
        if target_lots is None:
            target_lots = TARGET_LOTS
        if type(target_lots) is not int or target_lots < 0:
            parser.error("目标手数须为非负整数；可先用 --account 查看持仓。")
        if limit is None and LIMIT_HKD is not None:
            try:
                limit = positive_limit(LIMIT_HKD)
            except argparse.ArgumentTypeError as error:
                parser.error(f"文件顶部的 LIMIT_HKD：{error}")
    os.umask(0o077)
    try:
        cfg = paper_config()
        trade = TradeContext(cfg)
        if args.account:
            snapshot = account_snapshot(trade)
            show({"mode": "longbridge_paper", "symbol": SYMBOL, "shares": str(snapshot.shares), "cash_hkd": str(snapshot.cash)})
        elif args.status:
            confirmed_demo(trade)
            with locked_journal():
                records = read_receipts()
                if not records:
                    raise DemoStop("本机没有可查的演示记录。")
                unfinished = [(path, row) for path, row in records if row["stage"] != "FINAL"]
                path, receipt = max(unfinished or records, key=lambda item: item[1]["created_at"])
                _, result = trace_order(trade, path, receipt)
                show(result)
        else:
            confirmed_demo(trade)
            quote = QuoteContext(cfg)
            if args.submit:
                submit_once(trade, quote, target_lots, limit)
            else:
                preview(trade, quote, target_lots, limit)
        return 0
    except DemoStop as error:
        print(f"停止：{error}", file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        print("演示结束。若已按确认，请先用 --status 查单。", file=sys.stderr)
    except Exception as error:
        print(f"操作未完成（{type(error).__name__}，API 状态 {getattr(error, 'code', None)}）。若已确认提交，请先查单。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
