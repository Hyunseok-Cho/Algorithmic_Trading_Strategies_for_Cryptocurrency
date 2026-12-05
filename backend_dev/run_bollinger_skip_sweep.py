"""Run the V4 short-stop/skip experiment with resumable complete reports."""

import csv
import hashlib
import html
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend/src"))

from trading_lab.application.backtest_service import code_identity, fingerprint
from trading_lab.application.dto import BacktestRequest, BacktestResult
from trading_lab.backtesting.metrics import calculate_metrics
from trading_lab.config import Settings
from trading_lab.infrastructure.database.engine import build_engine, build_session_factory
from trading_lab.infrastructure.database.unit_of_work import data_unit_factory
from trading_lab.interfaces.cli import load_request

from backend_dev.backtesting.engine import run_engine
from backend_dev.backtesting.service import load_market_data
from backend_dev.reporting.service import ReportService
from backend_dev.run_backtest import development_hash
from backend_dev.strategies.bollinger_mr.v4 import UserStrategy

OUTPUT = ROOT / "backend_dev/reports/skip_sweep"


def initialize(data, identity, source_hash):
    global DATA, IDENTITY, SOURCE_HASH
    DATA, IDENTITY, SOURCE_HASH = data, identity, source_hash


def run_case(payload):
    request = BacktestRequest.model_validate(payload)
    strategy = UserStrategy(**request.strategy_parameters)
    strategy.validate_request(request)
    market, candles, funding, data_hash = DATA
    portfolio, curve, assumptions, warnings = run_engine(request, candles, strategy, funding)
    summary, daily = calculate_metrics(request, portfolio, curve, candles)
    counts = Counter(trade.exit_reason for trade in portfolio.trades)
    summary.update(
        skipped_short_signals=strategy.skipped_short_signals,
        short_stop_events=strategy.short_stop_events,
        remaining_short_skips=strategy.remaining_short_skips,
        maximum_holding_hours=max(
            (trade.duration_seconds / 3600 for trade in portfolio.trades), default=0
        ),
        **{f"{reason}_exits": counts[reason] for reason in (
            "signal", "stop_loss", "liquidation", "end_of_test", "take_profit"
        )},
    )
    for side in ("long", "short"):
        summary[f"{side}_net_pnl"] = sum(
            (trade.net_pnl for trade in portfolio.trades if trade.position_side == side),
            Decimal(0),
        )
    result = BacktestResult(
        model_version="bollinger-v4-short-skip-1",
        code_revision=IDENTITY[0],
        request=request,
        summary=summary,
        trades=tuple(portfolio.trades),
        equity_curve=curve,
        daily_statistics=daily,
        assumptions=assumptions + (
            "After a short SL, skip N eligible flat-state short reentry signals; longs do not consume skips.",
        ),
        warnings=warnings,
        order_count=portfolio.order_count,
        data_quality={
            "data_sha256": data_hash,
            "development_source_sha256": SOURCE_HASH,
            "source_sha256": IDENTITY[1],
            "candle_count": len(candles),
            "funding_event_count": len(funding),
            "strategy_effective_parameters": strategy.parameters,
            "market": market.symbol,
        },
    )
    path = ReportService(OUTPUT / "runs").export(result, signal_bands=strategy.signal_bands)
    return {
        "request": request.model_dump(mode="json"),
        "summary": json.loads(json.dumps(summary, default=str)),
        "report_directory": str(path),
        "run_id": str(result.run_id),
        "data_sha256": data_hash,
        "source_sha256": SOURCE_HASH,
    }


def case_key(request):
    p = request["strategy_parameters"]
    return f'{request["direction_mode"]}-{request["leverage"]}-SL{p["short_stop_loss_pct"]}-N{p["short_skip_signals"]}'


def intact(record, source_hash, data_hash):
    if record["source_sha256"] != source_hash or record["data_sha256"] != data_hash:
        return False
    path = Path(record["report_directory"])
    try:
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        return all(
            hashlib.sha256((path / name).read_bytes()).hexdigest() == meta["sha256"]
            for name, meta in manifest["files"].items()
        )
    except (OSError, ValueError):
        return False


def flatten(value, prefix=""):
    out = {}
    for key, item in value.items():
        name = f"{prefix}.{key}" if prefix else key
        if isinstance(item, dict) and item:
            out.update(flatten(item, name))
        else:
            out[name] = json.dumps(item, ensure_ascii=False) if isinstance(item, (list, dict)) else item
    return out


def export(records):
    rows = []
    for record in records.values():
        result = json.loads((Path(record["report_directory"]) / "result.json").read_text(encoding="utf-8"))
        req, summary = result["request"], result["summary"]
        rows.append({
            "direction": req["direction_mode"],
            "leverage": req["leverage"],
            "short_sl_pct": req["strategy_parameters"]["short_stop_loss_pct"],
            "skip_n": req["strategy_parameters"]["short_skip_signals"],
            **flatten(summary),
            **flatten(req, "request"),
            **flatten(result["data_quality"], "data_quality"),
            "run_id": result["run_id"],
            "report_directory": record["report_directory"],
            "model_version": result["model_version"],
            "created_at": result["created_at"],
            "assumptions": json.dumps(result["assumptions"], ensure_ascii=False),
            "warnings": json.dumps(result["warnings"], ensure_ascii=False),
        })
    rows.sort(key=lambda r: (r["direction"], int(r["leverage"]), int(r["short_sl_pct"]), r["skip_n"]))
    fields = list(dict.fromkeys(field for row in rows for field in row))
    for name, selected in (
        ("all_270_results.csv", [r for r in rows if r["skip_n"] > 0]),
        ("baseline_90_results.csv", [r for r in rows if r["skip_n"] == 0]),
    ):
        with (OUTPUT / name).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(selected)
    (OUTPUT / "all_360_results.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    document = ['<!doctype html><meta charset="utf-8"><title>V4 숏 신호 N회 건너뛰기</title>',
        '<style>body{font:14px system-ui;margin:24px}.scroll{overflow:auto;max-height:80vh}table{border-collapse:collapse}th,td{border:1px solid #ccd;padding:7px;white-space:nowrap}th{position:sticky;top:0;background:#e8edf3}</style>',
        '<h1>V4 숏 SL 이후 신호 N회 건너뛰기</h1><p>가용 현금 100% 배정. 270개 요청 조합과 N=0 기준선 90개. 모든 요약 지표, 설정, 실행 가정을 독립 컬럼에 수록했다. 금액은 USDT, 비율은 %, 시간은 seconds 또는 hours로 컬럼에 표시한다.</p>']
    for mode in ("short_only", "long_short"):
        for n in range(4):
            selected = [r for r in rows if r["direction"] == mode and r["skip_n"] == n]
            document.append(f'<h2>{mode} · N={n}</h2><div class="scroll"><table><thead><tr>')
            document.extend(f"<th>{html.escape(f)}</th>" for f in fields)
            document.append("</tr></thead><tbody>")
            for row in selected:
                document.append("<tr>")
                document.extend(f'<td>{html.escape(str(row.get(f, "N/A")))}</td>' for f in fields)
                document.append("</tr>")
            document.append("</tbody></table></div>")
    (OUTPUT / "full_comparison.html").write_text("".join(document), encoding="utf-8")
    print(f"Exported 270 requested cases and 90 baselines, {len(fields)} columns.", flush=True)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    base = load_request(ROOT / "backend_dev/config/bollinger_mr/v4/btc_perpetual_1h_short_only_1x_sl2.yaml")
    engine = build_engine(Settings())
    try:
        market, candles, funding = load_market_data(base, data_unit_factory(build_session_factory(engine)))
    finally:
        engine.dispose()
    data_hash, source_hash = fingerprint(candles, funding), development_hash()
    state_path = OUTPUT / "state.json"
    records = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    records = {k: r for k, r in records.items() if intact(r, source_hash, data_hash)}
    for manifest_path in (OUTPUT / "runs").rglob("manifest.json"):
        directory = manifest_path.parent
        result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
        quality = result["data_quality"]
        record = {
            "request": result["request"], "summary": result["summary"],
            "report_directory": str(directory), "run_id": result["run_id"],
            "data_sha256": quality["data_sha256"],
            "source_sha256": quality["development_source_sha256"],
        }
        if intact(record, source_hash, data_hash):
            records[case_key(record["request"])] = record
    jobs = []
    for mode in ("short_only", "long_short"):
        for leverage in range(1, 6):
            for sl in range(2, 11):
                for n in range(4):
                    payload = base.model_dump(mode="json")
                    payload.update(direction_mode=mode, leverage=str(leverage), allocation_pct="100",
                        strategy_parameters={"period": 20, "deviations": "2",
                                             "short_stop_loss_pct": str(sl), "short_skip_signals": n})
                    request = BacktestRequest.model_validate(payload)
                    jobs.append(request.model_dump(mode="json"))
    pending = [job for job in jobs if case_key(job) not in records]
    identity = code_identity(UserStrategy(short_stop_loss_pct=2))
    print(f"Data {len(candles)} candles, funding {len(funding)}; pending {len(pending)}/360", flush=True)
    failures = {}
    with ProcessPoolExecutor(max_workers=3, initializer=initialize,
        initargs=((market, candles, funding, data_hash), identity, source_hash)) as pool:
        futures = {pool.submit(run_case, job): case_key(job) for job in pending}
        for future in as_completed(futures):
            try:
                record = future.result()
            except Exception as exc:
                failures[futures[future]] = f"{type(exc).__name__}: {exc}"
                print(f"FAILED {futures[future]}: {failures[futures[future]]}", flush=True)
                continue
            records[futures[future]] = record
            temp = state_path.with_suffix(".tmp")
            temp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(state_path)
            if len(records) % 10 == 0:
                print(f"{len(records)}/360 complete", flush=True)
    if failures:
        (OUTPUT / "failures.json").write_text(json.dumps(failures, indent=2), encoding="utf-8")
        raise RuntimeError(f"{len(failures)} cases failed; rerun to resume.")
    assert len(records) == 360
    export(records)


if __name__ == "__main__":
    main()
