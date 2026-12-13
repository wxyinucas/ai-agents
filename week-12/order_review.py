"""只核对一张委托在一次查询中的成交证据，全程离线。"""

import argparse
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path


# 沿用 Python SDK 的状态名称。未识别的值不能用来宣布订单结束。
TERMINAL_STATUSES = {"Filled", "Canceled", "Expired", "Rejected", "PartialWithdrawal"}
ACTIVE_STATUSES = {
    "New", "PartialFilled", "WaitToCancel", "PendingCancel",
    "NotReported", "WaitToNew", "WaitToReplace", "PendingReplace", "Replaced",
    "ReplacedNotReported", "ProtectedNotReported", "VarietiesNotReported", "DelayedNotReported",
}


def _whole_shares(value: str | int) -> int:
    """课堂样例用非负整数表示股数。"""
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"股数格式无效：{value!r}") from None
    if not number.is_finite() or number < 0 or number != number.to_integral_value():
        raise ValueError(f"股数须为非负整数：{value!r}")
    return int(number)


def read_evidence(payload: dict) -> dict:
    """只汇总本次快照中属于同一订单的明细。"""
    order = payload["order"]
    order_id = order["order_id"]
    ordered_shares = _whole_shares(order["quantity"])
    reported_filled_shares = _whole_shares(order["executed_quantity"])

    # 取得空列表可以合计为 0。没有取得明细则保留 None。
    executions = payload.get("executions")
    detail_filled_shares = None
    if executions is not None:
        detail_filled_shares = 0
        for fill in executions:
            if fill["order_id"] == order_id:
                detail_filled_shares += _whole_shares(fill["quantity"])

    return {
        "order_id": order_id,
        "order_status": order.get("status"),
        "ordered_shares": ordered_shares,
        "reported_filled_shares": reported_filled_shares,
        "detail_filled_shares": detail_filled_shares,
    }


def review_order(evidence: dict) -> dict:
    """分别判断本次股数能否核实，以及这笔委托是否已经结束。"""
    status = evidence["order_status"]
    ordered = evidence["ordered_shares"]
    reported = evidence["reported_filled_shares"]
    detailed = evidence["detail_filled_shares"]

    # 问题一：两处股数能对上吗？若状态是全成，还必须买足原委托量。
    incomplete_fill = status == "Filled" and reported != ordered
    if detailed is None:
        check = "missing_executions"
        evidence_consistent = None
    elif detailed != reported or reported > ordered or incomplete_fill:
        check = "quantity_conflict"
        evidence_consistent = False
    else:
        check = "matched"
        evidence_consistent = True

    # 问题二：平台是否已经给出终态？撤单申请与撤单确认要分开。
    if status in TERMINAL_STATUSES:
        order_finished = True
    elif status in ACTIVE_STATUSES:
        order_finished = False
    else:
        order_finished = None

    # 本课的结案只表示可以报告最终成交股数。
    return {
        **evidence,
        "check": check,
        "confirmed_filled_shares": detailed if evidence_consistent else None,
        "evidence_consistent": evidence_consistent,
        "order_finished": order_finished,
        "can_close": order_finished is True and evidence_consistent is True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Path to a teaching or sanitized order snapshot")
    args = parser.parse_args()
    payload = json.loads(args.snapshot.read_text(encoding="utf-8"))
    summary = review_order(read_evidence(payload))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
