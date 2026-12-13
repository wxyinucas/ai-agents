"""W12 教师演示：预览、提交或查询一笔长桥港股模拟委托。"""

import argparse
from contextlib import contextmanager
from datetime import datetime, time
from decimal import Decimal, InvalidOperation
import fcntl
from getpass import GetPassWarning, getpass
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import monotonic
from typing import Iterator
from uuid import uuid4
from warnings import catch_warnings, simplefilter
from zoneinfo import ZoneInfo

from longbridge.openapi import (
    Config, OrderDetail, OrderSide, OrderType, QuoteContext, TimeInForceType, TradeContext, TradeStatus,
)

SYMBOL = "3988.HK"
ORDER_LOTS = 10
SHARES_PER_LOT = 1_000
MAX_NOTIONAL_HKD = Decimal("100000")

HK = ZoneInfo("Asia/Hong_Kong")
STATE_DIR = Path.home() / ".local/state/ai-agents/w12-paper"
TERMINAL_STATUSES = {"Filled", "Canceled", "Rejected", "Expired", "PartialWithdrawal"}


class DemoStop(Exception):
    """提示操作者下一步可以做什么。"""


def positive_limit(raw: str) -> Decimal:
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("限价须为正数。") from None
    if not value.is_finite() or value <= 0:
        raise argparse.ArgumentTypeError("限价须为正数。")
    return value


def paper_config() -> Config:
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise DemoStop("请在自己的交互式终端输入 Demo 凭证。")
    # 防止 SDK 从环境变量读入别的账户或端点。变动只在本脚本进程内生效。
    for name in tuple(os.environ):
        if name.startswith(("LONGBRIDGE_", "LONGPORT_")):
            del os.environ[name]
    print("请在长桥开发者中心确认页面顶部是 Demo A/C，并输入该页凭证。", file=sys.stderr)
    with catch_warnings():
        simplefilter("error", GetPassWarning)
        credentials = [getpass(f"Demo {name}: ", stream=sys.stderr).strip()
                       for name in ("App Key", "App Secret", "Access Token")]
    if not all(credentials):
        raise DemoStop("Demo 凭证不完整。")
    return Config.from_apikey(
        *credentials,
        http_url="https://openapi.longbridge.com",
        enable_print_quote_packages=False,
        enable_papertrading=True,
    )


def confirm_demo(trade: TradeContext) -> None:
    channels = trade.stock_positions().channels
    if not channels or any(channel.account_channel != "lb_papertrading" for channel in channels):
        raise DemoStop("长桥返回的持仓渠道未确认为 Demo。")


def status_name(order: OrderDetail) -> str:
    return str(order.status).rsplit(".", 1)[-1]


def plan_order(trade: TradeContext, quote: QuoteContext, limit_hkd: Decimal) -> dict[str, str | int]:
    now = datetime.now(HK)
    if now.weekday() >= 5 or not time(13) <= now.time() < time(15, 55):
        raise DemoStop("演示只在港股下午连续交易窗口 13:00–15:55 预览和提交。")

    infos = quote.static_info([SYMBOL])
    if not infos:
        raise DemoStop("未收到课堂标的的基本信息。")
    info = infos[0]
    if info.symbol != SYMBOL or info.currency != "HKD" or info.lot_size != SHARES_PER_LOT:
        raise DemoStop("无法确认本例每手 1,000 股，或标的不是以港元交易。")
    shares = ORDER_LOTS * info.lot_size
    notional_hkd = limit_hkd * shares
    if notional_hkd > MAX_NOTIONAL_HKD:
        raise DemoStop(f"委托价款超过本次程序演示上限 HK${MAX_NOTIONAL_HKD}。")

    quotes = quote.quote([SYMBOL])
    if not quotes or quotes[0].trade_status != TradeStatus.Normal:
        raise DemoStop("未收到该标的的正常行情。")
    quoted_at = quotes[0].timestamp.astimezone(HK)
    quote_age = (now - quoted_at).total_seconds()
    if now.date() != quoted_at.date() or not -10 <= quote_age <= 1800:
        raise DemoStop("行情不在本交易日的有效时间内。")

    if any(status_name(order) not in TERMINAL_STATUSES for order in trade.today_orders(symbol=SYMBOL)):
        raise DemoStop("这个标的还有未完成委托。先在网页核对前一笔委托的状态。")
    buying_limit = trade.estimate_max_purchase_quantity(SYMBOL, OrderType.LO, OrderSide.Buy, limit_hkd, "HKD")
    if buying_limit.cash_max_qty is None or buying_limit.cash_max_qty < shares:
        raise DemoStop("模拟账户的现金购买力不足以买入 10 手。")

    ask = next((level for level in quote.depth(SYMBOL).asks if level.position == 1), None)
    # 卖一只供观察，发送始终使用操作者确认的限价，且不按卖一数量改委托股数。
    return {
        "mode": "longbridge_paper",
        "symbol": SYMBOL,
        "side": "Buy",
        "order_type": "Limit",
        "time_in_force": "Day",
        "lots": ORDER_LOTS,
        "shares_per_lot": info.lot_size,
        "quantity_shares": shares,
        "limit_hkd": format(limit_hkd, "f"),
        "max_notional_hkd": format(notional_hkd, "f"),
        "observed_ask_hkd": format(ask.price, "f") if ask is not None and ask.price is not None else "未知",
        "quote_time_hkt": quoted_at.isoformat(timespec="seconds"),
    }


def save_record(path: Path, record: dict[str, str]) -> None:
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as file:
        json.dump(record, file, indent=2)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)
    # 在发送请求前同步目录，保留原单的查询线索。
    directory = os.open(STATE_DIR, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


@contextmanager
def locked_record() -> Iterator[Path]:
    STATE_DIR.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (STATE_DIR / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise DemoStop("另一个演示或查单进程正在使用本机记录。") from None
        yield STATE_DIR / f"{datetime.now(HK).date()}.json"


def submit_once(trade: TradeContext, quote: QuoteContext, limit_hkd: Decimal) -> None:
    with locked_record() as record_file:
        if record_file.exists():
            raise DemoStop("本机今天已尝试提交这一演示。请用 --status 查询原单。")

        plan = plan_order(trade, quote, limit_hkd)
        show(plan)
        request_id = str(uuid4())
        confirmation = f"SUBMIT {request_id[:8]}"
        print(f"核对以上标的、股数及限价，5 分钟内输入 {confirmation}：", end="", flush=True, file=sys.stderr)
        deadline = monotonic() + 300
        if input().strip() != confirmation or monotonic() > deadline:
            raise DemoStop("确认不匹配或已超时，未提交。")

        plan_order(trade, quote, limit_hkd)
        remark = f"W12 Demo {request_id[:8]}"
        record = {"request_id": request_id, "remark": remark, "stage": "PENDING"}
        save_record(record_file, record)
        try:
            response = trade.submit_order(
                SYMBOL, OrderType.LO, OrderSide.Buy, Decimal(plan["quantity_shares"]), TimeInForceType.Day,
                submitted_price=limit_hkd, remark=remark, client_request_id=request_id,
            )
        except Exception:
            raise DemoStop("提交未得到可确认的结果。请用 --status 查询原单。") from None
        if not response.order_id:
            raise DemoStop("提交返回没有订单号。请用 --status 查询原单。")

        record.update(stage="SUBMITTED", order_id=response.order_id)
        save_record(record_file, record)
        show({"order_id": response.order_id, "event": "received_order_id"})


def snapshot_alias(kind: str, identifier: str) -> str:
    """同一个编号在多次查询中对应同一个别名，不把原号写入快照。"""
    if not identifier.strip():
        raise DemoStop("记录缺少编号，无法可靠地跨次核对。")
    digest = sha256(f"w12:{kind}:{identifier}".encode()).hexdigest()
    return f"{kind}-{digest[:16]}"


def inspect_order(trade: TradeContext, order_id: str) -> dict:
    order = trade.order_detail(order_id)
    if order.order_id != order_id or order.symbol != SYMBOL:
        raise DemoStop("详情与指定委托或课堂标的不符，请核对订单号。")
    if order.submitted_at.astimezone(HK).date() != datetime.now(HK).date():
        raise DemoStop("这个演示查询只读取香港时间当天的委托和成交。")
    executions = trade.today_executions(order_id=order_id)
    # 两次查询有先后。这里记录取数结束时间，不保证两份数据处于同一时刻。
    captured_at = datetime.now(HK)
    if any(fill.order_id != order_id for fill in executions):
        raise DemoStop("成交查询返回了其他订单的记录，请在网页核对。")

    alias = snapshot_alias("order", order_id)
    return {
        "captured_at": captured_at.isoformat(),
        "order": {
            "order_id": alias,
            "status": status_name(order),
            "quantity": format(order.quantity, "f"),
            "executed_quantity": format(order.executed_quantity, "f"),
        },
        "executions": [
            {
                "order_id": alias,
                "trade_id": snapshot_alias("trade", fill.trade_id),
                "traded_at": fill.trade_done_at.astimezone(HK).isoformat(),
                "quantity": format(fill.quantity, "f"),
                "price": format(fill.price, "f"),
            }
            for fill in executions
        ],
    }


def inspect_latest(trade: TradeContext) -> dict:
    with locked_record() as record_file:
        if not record_file.exists():
            raise DemoStop("本机今天没有提交记录。网页单可以通过 --inspect 按订单号查询。")
        record = json.loads(record_file.read_text(encoding="utf-8"))
        order_id = record.get("order_id")
        if not order_id:
            order_matches = [order for order in trade.today_orders(symbol=SYMBOL) if order.remark == record["remark"]]
            if len(order_matches) != 1:
                raise DemoStop("暂时无法按本机备注确认原单。保留记录，去网页核对。")
            order_id = order_matches[0].order_id
            record.update(stage="SUBMITTED", order_id=order_id)
            save_record(record_file, record)
        print(f"本机记录对应订单尾号 {order_id[-6:]}。", file=sys.stderr)
        return inspect_order(trade, order_id)


def show(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--submit", action="store_true", help="在重新预览后由本人确认发送")
    mode.add_argument("--inspect", metavar="ORDER_ID", help="只读查询当天一笔网页单或程序单，输出脱敏 JSON")
    mode.add_argument("--status", action="store_true", help="只读查询本机今天提交的程序单")
    parser.add_argument("--limit", type=positive_limit, help="明确输入每股买入限价，单位港元")
    args = parser.parse_args()

    query = args.inspect is not None or args.status
    if query and args.limit is not None:
        parser.error("查询委托时无需填写限价。")
    if not query and args.limit is None:
        parser.error("预览和提交需要明确指定 --limit。")
    if args.inspect is not None and not args.inspect.strip():
        parser.error("订单号不能为空。")

    os.umask(0o077)
    try:
        config = paper_config()
        trade = TradeContext(config)
        confirm_demo(trade)
        if args.inspect is not None:
            show(inspect_order(trade, args.inspect.strip()))
        elif args.status:
            show(inspect_latest(trade))
        else:
            quote = QuoteContext(config)
            if args.submit:
                submit_once(trade, quote, args.limit)
            else:
                show(plan_order(trade, quote, args.limit))
        return 0
    except DemoStop as error:
        print(f"停止：{error}", file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        print("已停止。如果已经通过提交确认，请用 --status 查询原单。", file=sys.stderr)
    except Exception as error:
        print(f"操作未完成（{type(error).__name__}）。如果已经通过提交确认，请用 --status 查询原单。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
