import pandas as pd
import akshare as ak
from typing import List, Dict, Optional
import datetime
import math
import time
from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert
import models

BENCHMARKS = {
    "csi300": {"name": "沪深300", "symbol": "sh000300"},
    "sse50": {"name": "上证50", "symbol": "sh000016"},
    "csi500": {"name": "中证500", "symbol": "sh000905"},
    "cash": {"name": "现金基准", "symbol": None},
}

def get_latest_trading_date() -> str:
    """
    获取最近一个交易日的日期 (YYYY-MM-DD)。
    如果是周六或周日，则返回本周五的日期。
    """
    today = datetime.datetime.now()
    # 0:周一, 1:周二, ..., 5:周六, 6:周日
    weekday = today.weekday()
    if weekday == 5: # 周六
        latest = today - datetime.timedelta(days=1)
    elif weekday == 6: # 周日
        latest = today - datetime.timedelta(days=2)
    else:
        # 如果是周一到周五，但在 15:30 之前，可能还没收盘数据（这里简单化处理，先返回今天）
        latest = today
    return latest.strftime("%Y-%m-%d")

def format_stock_code(code: str) -> str:
    """
    将股票代码统一格式化为带 sh/sz 前缀的形式
    """
    code = code.lower()
    if code.startswith('sh') or code.startswith('sz'):
        return code
    
    code_only = "".join(filter(str.isdigit, code))
    if not code_only:
        return code
        
    # 简单判断：6开头为sh，其它（0/3等）为sz
    prefix = 'sh' if code_only.startswith('6') else 'sz'
    return prefix + code_only

def _compact_date(date_str: str) -> str:
    return date_str.replace("-", "")

def _iso_date(date_str: str) -> str:
    return datetime.datetime.strptime(date_str, "%Y%m%d").strftime("%Y-%m-%d")

def _today_iso() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d")

def _upsert_rows(db: Session, model, rows: List[Dict], conflict_columns: List[str], update_columns: List[str]):
    if not rows:
        return
    stmt = insert(model).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=conflict_columns,
        set_={column: getattr(stmt.excluded, column) for column in update_columns}
    )
    db.execute(stmt)
    db.commit()

def _sync_state_is_fresh(db: Session, key: str, max_age_days: int = 7) -> bool:
    state = db.query(models.SyncState).filter(models.SyncState.key == key).first()
    if not state:
        return False
    try:
        synced_at = datetime.datetime.fromisoformat(state.synced_at)
    except (TypeError, ValueError):
        return False
    return datetime.datetime.now() - synced_at < datetime.timedelta(days=max_age_days)

def _mark_sync_state(db: Session, key: str):
    now = datetime.datetime.now().isoformat(timespec="seconds")
    stmt = insert(models.SyncState).values({"key": key, "synced_at": now})
    stmt = stmt.on_conflict_do_update(
        index_elements=["key"],
        set_={"synced_at": now}
    )
    db.execute(stmt)
    db.commit()

def get_raw_stock_data(
    db: Session,
    stock_code: str,
    start_date_str: str,
    end_date_str: Optional[str] = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """
    获取不复权行情。原始价格不会因后续除权而重写，因此可以安全增量更新。
    """
    stock_code = format_stock_code(stock_code)
    start_iso = _iso_date(start_date_str)
    end_date_str = end_date_str or datetime.datetime.now().strftime("%Y%m%d")
    end_iso = _iso_date(end_date_str)

    cached = db.query(models.StockRawPrice).filter(
        models.StockRawPrice.stock_code == stock_code,
        models.StockRawPrice.date >= start_iso,
        models.StockRawPrice.date <= end_iso,
    ).order_by(models.StockRawPrice.date.asc()).all()

    fetch_start = start_date_str
    if cached and not force_refresh:
        last_date = cached[-1].date
        if last_date >= min(end_iso, get_latest_trading_date()):
            return pd.DataFrame([{"date": row.date, "close": row.close_price} for row in cached])
        next_date = datetime.datetime.strptime(last_date, "%Y-%m-%d") + datetime.timedelta(days=1)
        fetch_start = next_date.strftime("%Y%m%d")

    try:
        df = ak.stock_zh_a_daily(
            symbol=stock_code,
            start_date=fetch_start,
            end_date=end_date_str,
            adjust="",
        )
        if df is not None and not df.empty:
            if "date" not in df.columns and "日期" in df.columns:
                df = df.rename(columns={"日期": "date", "收盘": "close"})
            df = df[["date", "close"]].copy()
            df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
            rows = [
                {
                    "stock_code": stock_code,
                    "date": row["date"],
                    "close_price": float(row["close"]),
                }
                for _, row in df.iterrows()
                if pd.notna(row["close"])
            ]
            _upsert_rows(
                db,
                models.StockRawPrice,
                rows,
                ["stock_code", "date"],
                ["close_price"],
            )
    except Exception as exc:
        db.rollback()
        print(f"Error fetching raw prices for {stock_code}: {exc}")

    cached = db.query(models.StockRawPrice).filter(
        models.StockRawPrice.stock_code == stock_code,
        models.StockRawPrice.date >= start_iso,
        models.StockRawPrice.date <= end_iso,
    ).order_by(models.StockRawPrice.date.asc()).all()
    return pd.DataFrame([{"date": row.date, "close": row.close_price} for row in cached])

def sync_corporate_actions(db: Session, stock_code: str, force: bool = False) -> bool:
    """同步单只股票已经实施的税前现金分红和送转股。"""
    stock_code = format_stock_code(stock_code)
    sync_key = f"corporate-actions:{stock_code}"
    if not force and _sync_state_is_fresh(db, sync_key):
        return True

    plain_code = "".join(filter(str.isdigit, stock_code))
    try:
        df = ak.stock_fhps_detail_em(symbol=plain_code)
        rows = []
        if df is not None and not df.empty:
            for _, row in df.iterrows():
                ex_date = row.get("除权除息日")
                status = str(row.get("方案进度") or "")
                if pd.isna(ex_date) or "实施" not in status:
                    continue
                ex_date = pd.to_datetime(ex_date).strftime("%Y-%m-%d")
                report_date = row.get("报告期")
                report_date = "" if pd.isna(report_date) else pd.to_datetime(report_date).strftime("%Y-%m-%d")
                cash_per_ten = pd.to_numeric(row.get("现金分红-现金分红比例"), errors="coerce")
                shares_per_ten = pd.to_numeric(row.get("送转股份-送转总比例"), errors="coerce")
                cash_per_share = 0.0 if pd.isna(cash_per_ten) else float(cash_per_ten) / 10.0
                share_ratio = 0.0 if pd.isna(shares_per_ten) else float(shares_per_ten) / 10.0
                if cash_per_share == 0 and share_ratio == 0:
                    continue
                rows.append({
                    "stock_code": stock_code,
                    "ex_date": ex_date,
                    "report_date": report_date,
                    "cash_dividend_per_share": cash_per_share,
                    "share_ratio": share_ratio,
                    "description": str(row.get("现金分红-现金分红比例描述") or ""),
                })
        _upsert_rows(
            db,
            models.CorporateAction,
            rows,
            ["stock_code", "ex_date", "report_date"],
            ["cash_dividend_per_share", "share_ratio", "description"],
        )
        _mark_sync_state(db, sync_key)
        return True
    except Exception as exc:
        db.rollback()
        print(f"Error fetching corporate actions for {stock_code}: {exc}")
        return False

def get_corporate_actions(
    db: Session,
    stock_code: str,
    start_iso: str,
    end_iso: str,
    auto_sync: bool = True,
) -> List[models.CorporateAction]:
    stock_code = format_stock_code(stock_code)
    if auto_sync:
        sync_corporate_actions(db, stock_code)
    return db.query(models.CorporateAction).filter(
        models.CorporateAction.stock_code == stock_code,
        models.CorporateAction.ex_date > start_iso,
        models.CorporateAction.ex_date <= end_iso,
    ).order_by(models.CorporateAction.ex_date.asc()).all()

def get_benchmark_data(
    db: Session,
    benchmark_code: str,
    start_date_str: str,
    end_date_str: str,
) -> pd.DataFrame:
    config = BENCHMARKS.get(benchmark_code)
    if not config or not config["symbol"]:
        return pd.DataFrame()
    start_iso = _iso_date(start_date_str)
    end_iso = _iso_date(end_date_str)
    cached = db.query(models.BenchmarkPrice).filter(
        models.BenchmarkPrice.benchmark_code == benchmark_code,
        models.BenchmarkPrice.date >= start_iso,
        models.BenchmarkPrice.date <= end_iso,
    ).order_by(models.BenchmarkPrice.date.asc()).all()
    if not cached or cached[-1].date < min(end_iso, get_latest_trading_date()):
        df = None
        try:
            df = ak.stock_zh_index_daily_em(
                symbol=config["symbol"],
                start_date=start_date_str,
                end_date=end_date_str,
            )
        except Exception as exc:
            print(f"Primary benchmark source failed for {benchmark_code}: {exc}")
            try:
                df = ak.stock_zh_index_daily(symbol=config["symbol"])
                if df is not None and not df.empty:
                    df = df.copy()
                    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
                    df = df[(df["date"] >= start_iso) & (df["date"] <= end_iso)]
            except Exception as fallback_exc:
                db.rollback()
                print(f"Fallback benchmark source failed for {benchmark_code}: {fallback_exc}")
        if df is not None and not df.empty:
            rows = [
                {
                    "benchmark_code": benchmark_code,
                    "date": pd.to_datetime(row["date"]).strftime("%Y-%m-%d"),
                    "close_price": float(row["close"]),
                }
                for _, row in df.iterrows()
                if pd.notna(row["close"])
            ]
            _upsert_rows(
                db,
                models.BenchmarkPrice,
                rows,
                ["benchmark_code", "date"],
                ["close_price"],
            )
    cached = db.query(models.BenchmarkPrice).filter(
        models.BenchmarkPrice.benchmark_code == benchmark_code,
        models.BenchmarkPrice.date >= start_iso,
        models.BenchmarkPrice.date <= end_iso,
    ).order_by(models.BenchmarkPrice.date.asc()).all()
    return pd.DataFrame([{"date": row.date, "close": row.close_price} for row in cached])

def calculate_metrics(values: List[float], dates: List[str]) -> Dict:
    if not values:
        return {
            "total_return": 0.0,
            "annualized_return": 0.0,
            "max_drawdown": 0.0,
            "annualized_volatility": 0.0,
        }
    series = pd.Series(values, dtype="float64")
    initial = float(series.iloc[0])
    final = float(series.iloc[-1])
    total_return = final / initial - 1 if initial > 0 else 0.0
    days = max((datetime.date.fromisoformat(dates[-1]) - datetime.date.fromisoformat(dates[0])).days, 0)
    annualized_return = (final / initial) ** (365.0 / days) - 1 if initial > 0 and final > 0 and days > 0 else total_return
    daily_returns = series.pct_change().replace([math.inf, -math.inf], pd.NA).dropna()
    volatility = float(daily_returns.std(ddof=1) * math.sqrt(252)) if len(daily_returns) > 1 else 0.0
    running_max = series.cummax()
    drawdown = (series / running_max - 1).fillna(0.0)
    return {
        "total_return": float(total_return),
        "annualized_return": float(annualized_return),
        "max_drawdown": float(drawdown.min()),
        "annualized_volatility": volatility,
    }

def get_stock_data(db: Session, stock_code: str, start_date_str: str) -> pd.DataFrame:
    """
    获取单只股票历史价格数据 (优先本地全量读取，避免不必要的 API 检查)
    """
    stock_code = format_stock_code(stock_code)
    start_date_fmt = datetime.datetime.strptime(start_date_str, "%Y%m%d").strftime("%Y-%m-%d")
    latest_trading_date = get_latest_trading_date()

    # 1. 尝试直接从本地读取所需范围的数据
    cached_data = db.query(models.StockPrice).filter(
        models.StockPrice.stock_code == stock_code,
        models.StockPrice.date >= start_date_fmt
    ).order_by(models.StockPrice.date.asc()).all()

    if cached_data:
        # 如果本地数据的最新日期 >= 最近交易日，则认为已最新
        if cached_data[-1].date >= latest_trading_date:
            return pd.DataFrame([{"date": d.date, "close": d.close_price} for d in cached_data])

    # 2. 如果本地没有数据，或者数据不是最新，则尝试增量抓取
    # 找出数据库中该股票的最晚日期，用于作为 API 的起始抓取日期
    last_record = db.query(models.StockPrice.date).filter(
        models.StockPrice.stock_code == stock_code
    ).order_by(models.StockPrice.date.desc()).first()

    fetch_start_date = start_date_str
    if last_record:
        # 仅当数据库中已有数据的最新日期比我们需要查询的开始日期还要晚时，才使用它作为抓取起点
        if last_record[0] >= start_date_fmt:
            fetch_start_date = last_record[0].replace("-", "")

    # 3. 通过 API 获取数据
    max_retries = 2
    api_today_str = datetime.datetime.now().strftime("%Y%m%d")
    
    for attempt in range(max_retries):
        try:
            df = ak.stock_zh_a_daily(
                symbol=stock_code, 
                start_date=fetch_start_date, 
                end_date=api_today_str, 
                adjust="qfq"
            )
            
            if df is not None and not df.empty:
                if 'date' not in df.columns and '日期' in df.columns:
                    df.rename(columns={'日期': 'date', '收盘': 'close'}, inplace=True)
                
                df = df[['date', 'close']]
                df['date'] = pd.to_datetime(df['date']).dt.strftime('%Y-%m-%d')

                # 4. 批量插入新抓取的数据 (使用 insert().on_conflict_do_nothing 避免冲突)
                new_records = []
                for _, row in df.iterrows():
                    new_records.append({
                        "stock_code": stock_code,
                        "date": row['date'],
                        "close_price": float(row['close'])
                    })
                
                if new_records:
                    from sqlalchemy.dialects.sqlite import insert
                    stmt = insert(models.StockPrice).values(new_records)
                    stmt = stmt.on_conflict_do_nothing(index_elements=['stock_code', 'date'])
                    db.execute(stmt)
                    db.commit()
                
                # 重新从数据库获取
                cached_data = db.query(models.StockPrice).filter(
                    models.StockPrice.stock_code == stock_code,
                    models.StockPrice.date >= start_date_fmt
                ).order_by(models.StockPrice.date.asc()).all()
                
                return pd.DataFrame([{"date": d.date, "close": d.close_price} for d in cached_data])
            
            break # API 返回空

        except Exception as e:
            db.rollback()
            print(f"Error fetching {stock_code} (attempt {attempt + 1}): {e}")
            if attempt < max_retries - 1:
                time.sleep(1)

    # 返回已有的本地数据
    if cached_data:
        return pd.DataFrame([{"date": d.date, "close": d.close_price} for d in cached_data])
    return pd.DataFrame()

def calculate_portfolio_values(
    db: Session,
    portfolios: List[Dict],
    start_date_str: str,
    end_date_str: Optional[str] = None,
    benchmark_codes: Optional[List[str]] = None,
):
    """
    使用不复权价格计算组合总财富：
    证券市值 + 原有现金 + 税前现金分红；送股/转股在除权日增加持股数。
    """
    end_date_str = end_date_str or datetime.datetime.now().strftime("%Y%m%d")
    benchmark_codes = [code for code in (benchmark_codes or []) if code in BENCHMARKS]
    start_iso = _iso_date(start_date_str)
    end_iso = _iso_date(end_date_str)
    all_dates = set()
    stock_prices = {}
    stock_actions = {}
    warnings = []

    unique_codes = {
        format_stock_code(item["stock_code"])
        for portfolio in portfolios
        for item in portfolio["items"]
        if item["stock_code"].upper() != "CASH"
    }
    for code in unique_codes:
        df = get_raw_stock_data(db, code, start_date_str, end_date_str)
        if not df.empty:
            stock_prices[code] = df.set_index("date")["close"]
            all_dates.update(df["date"].tolist())
        else:
            warnings.append(f"{code} 缺少不复权行情，暂以手工初始价估值")
        sync_ok = sync_corporate_actions(db, code)
        if not sync_ok:
            warnings.append(f"{code} 分红数据同步失败，已使用本地缓存")
        actions = get_corporate_actions(db, code, start_iso, end_iso, auto_sync=False)
        stock_actions[code] = actions

    benchmark_frames = {}
    for code in benchmark_codes:
        if code == "cash":
            continue
        frame = get_benchmark_data(db, code, start_date_str, end_date_str)
        if frame.empty:
            warnings.append(f"{BENCHMARKS[code]['name']} 基准行情获取失败")
            continue
        benchmark_frames[code] = frame.set_index("date")["close"]
        all_dates.update(frame["date"].tolist())

    if not all_dates:
        # 纯现金组合仍尽量沿用本地交易日历。
        local_dates = db.query(models.StockPrice.date).filter(
            models.StockPrice.date >= start_iso,
            models.StockPrice.date <= end_iso,
        ).distinct().order_by(models.StockPrice.date.asc()).all()
        all_dates.update(row[0] for row in local_dates)
    sorted_dates = sorted(date for date in all_dates if start_iso <= date <= end_iso)
    if not sorted_dates:
        return {
            "xAxis": [],
            "series": [],
            "warnings": warnings + ["所选区间没有可用交易日数据"],
            "methodology": _portfolio_methodology(),
        }

    series_data = []
    for portfolio in portfolios:
        cash_balance = 0.0
        dividend_income = 0.0
        states = []
        for item in portfolio["items"]:
            code = item["stock_code"]
            shares = float(item["shares"])
            start_price = float(item.get("start_price") or 0)
            if code.upper() == "CASH":
                cash_balance += shares
                continue
            code = format_stock_code(code)
            price_series = stock_prices.get(code)
            first_market_price = 0.0
            if price_series is not None and not price_series.empty:
                first_market_price = float(price_series.iloc[0])
            initial_price = start_price if start_price > 0 else first_market_price
            states.append({
                "code": code,
                "shares": shares,
                "last_price": initial_price,
                "initial_price": initial_price,
                "actions": stock_actions.get(code, []),
                "action_index": 0,
            })

        initial_value = cash_balance + sum(state["shares"] * state["initial_price"] for state in states)
        values = []
        for date_index, date in enumerate(sorted_dates):
            if date_index == 0:
                values.append(round(float(initial_value), 2))
                continue
            for state in states:
                actions = state["actions"]
                while state["action_index"] < len(actions) and actions[state["action_index"]].ex_date <= date:
                    action = actions[state["action_index"]]
                    dividend = state["shares"] * float(action.cash_dividend_per_share or 0)
                    cash_balance += dividend
                    dividend_income += dividend
                    state["shares"] *= 1.0 + float(action.share_ratio or 0)
                    state["action_index"] += 1
                price_series = stock_prices.get(state["code"])
                if price_series is not None:
                    price = price_series.get(date)
                    if price is not None and not pd.isna(price):
                        state["last_price"] = float(price)
            total_value = cash_balance + sum(state["shares"] * state["last_price"] for state in states)
            values.append(round(float(total_value), 2))

        nav = [round(value / values[0] * 100, 4) if values[0] > 0 else 0.0 for value in values]
        running_peak = 0.0
        drawdown = []
        for value in nav:
            running_peak = max(running_peak, value)
            drawdown.append(round((value / running_peak - 1) * 100, 4) if running_peak > 0 else 0.0)
        metrics = calculate_metrics(values, sorted_dates)
        metrics.update({
            "initial_value": float(values[0]),
            "ending_value": float(values[-1]),
            "dividend_income": round(float(dividend_income), 2),
            "ending_cash": round(float(cash_balance), 2),
        })
        series_data.append({
            "name": portfolio["name"],
            "kind": "portfolio",
            "data": values,
            "values": values,
            "nav": nav,
            "drawdown": drawdown,
            "metrics": metrics,
        })

    comparison_capital = series_data[0]["metrics"]["initial_value"] if series_data else 100.0
    for code in benchmark_codes:
        config = BENCHMARKS[code]
        if code == "cash":
            values = [round(comparison_capital, 2)] * len(sorted_dates)
        else:
            price_series = benchmark_frames.get(code)
            if price_series is None or price_series.empty:
                continue
            aligned = price_series.reindex(sorted_dates).ffill().bfill()
            if aligned.empty or pd.isna(aligned.iloc[0]) or float(aligned.iloc[0]) == 0:
                continue
            values = [
                round(comparison_capital * float(price) / float(aligned.iloc[0]), 2)
                for price in aligned
            ]
        nav = [round(value / values[0] * 100, 4) if values[0] > 0 else 0.0 for value in values]
        running_peak = 0.0
        drawdown = []
        for value in nav:
            running_peak = max(running_peak, value)
            drawdown.append(round((value / running_peak - 1) * 100, 4) if running_peak > 0 else 0.0)
        metrics = calculate_metrics(values, sorted_dates)
        metrics.update({
            "initial_value": float(values[0]),
            "ending_value": float(values[-1]),
            "dividend_income": 0.0,
            "ending_cash": float(values[-1]) if code == "cash" else 0.0,
        })
        series_data.append({
            "name": config["name"],
            "kind": "benchmark",
            "benchmark_code": code,
            "data": values,
            "values": values,
            "nav": nav,
            "drawdown": drawdown,
            "metrics": metrics,
        })

    return {
        "xAxis": sorted_dates,
        "series": series_data,
        "warnings": list(dict.fromkeys(warnings)),
        "methodology": _portfolio_methodology(),
    }

def _portfolio_methodology() -> Dict:
    return {
        "price_basis": "不复权收盘价",
        "dividends": "税前现金分红计入现金，不自动再投资",
        "share_actions": "送股和转股在除权除息日增加持股数",
        "benchmark": "价格指数基准，不含指数成分股现金分红",
    }

def get_market_yearly_stats(db: Session, year: int, month: int = 0, stock_type: str = "all", weighted: bool = True):
    """
    按年/月统计全市场股票收益情况，支持按市值档位筛选
    month: 0表示全年，1-12表示特定月份
    stock_type: all, large, mid, small, micro
    weighted: 是否按市值加权计算平均值和中位数
    基准：以统计周期之前的最后一个交易日的收盘市值作为分类依据
    """
    import calendar
    if month > 0:
        start_date = f"{year}-{month:02d}-01"
        _, last_day = calendar.monthrange(year, month)
        end_date = f"{year}-{month:02d}-{last_day:02d}"
    else:
        start_date = f"{year}-01-01"
        end_date = f"{year}-12-31"

    from sqlalchemy import text

    raw_stock_count = db.execute(text(
        f"SELECT COUNT(DISTINCT stock_code) FROM stock_raw_prices "
        f"WHERE date >= '{start_date}' AND date <= '{end_date}'"
    )).scalar() or 0
    legacy_stock_count = db.execute(text(
        f"SELECT COUNT(DISTINCT stock_code) FROM stock_prices "
        f"WHERE date >= '{start_date}' AND date <= '{end_date}'"
    )).scalar() or 0
    raw_is_complete = raw_stock_count > 0 and (
        legacy_stock_count == 0 or raw_stock_count >= legacy_stock_count * 0.8
    )
    action_sync_count = db.execute(text(
        "SELECT COUNT(*) FROM sync_states WHERE key LIKE 'corporate-actions:%'"
    )).scalar() or 0
    actions_are_complete = raw_is_complete and action_sync_count >= raw_stock_count * 0.8
    price_table = "stock_raw_prices" if raw_is_complete else "stock_prices"
    if actions_are_complete:
        data_basis = "raw_with_corporate_actions"
    elif raw_is_complete:
        data_basis = "raw_with_partial_corporate_actions"
    else:
        data_basis = "legacy_adjusted_prices"

    benchmark_date = db.execute(text(
        f"SELECT MAX(date) FROM {price_table} WHERE date < '{start_date}'"
    )).scalar()
    if not benchmark_date:
        benchmark_date = db.execute(text(
            f"SELECT MIN(date) FROM {price_table} WHERE date >= '{start_date}'"
        )).scalar()
    if not benchmark_date:
        return _empty_market_stats(weighted, data_basis, "所选期间没有行情数据")

    mc_results = db.execute(text(f"""
        SELECT si.code, sp.close_price * si.total_shares AS market_cap
        FROM stock_info si
        JOIN {price_table} sp ON si.code = sp.stock_code
        WHERE sp.date = '{benchmark_date}'
          AND si.total_shares IS NOT NULL AND si.total_shares > 0
        ORDER BY market_cap DESC
    """)).fetchall()

    ranges = {
        "all": (0, None),
        "large": (0, 300),
        "mid": (300, 800),
        "small": (800, 2000),
        "micro": (2000, None),
    }
    range_start, range_end = ranges.get(stock_type, ranges["all"])
    filtered_mc_data = mc_results[range_start:range_end]
    if not filtered_mc_data:
        return _empty_market_stats(weighted, data_basis, "没有匹配当前市值分组的股票")

    min_mc = float(filtered_mc_data[-1].market_cap)
    max_mc = float(filtered_mc_data[0].market_cap)
    codes_str = ",".join(f"'{row.code}'" for row in filtered_mc_data)
    result = db.execute(text(f"""
        WITH PeriodRange AS (
            SELECT sp.stock_code, MIN(sp.date) AS first_date, MAX(sp.date) AS last_date
            FROM {price_table} sp
            JOIN stock_info si ON sp.stock_code = si.code
            WHERE sp.date >= '{start_date}' AND sp.date <= '{end_date}'
              AND (si.listing_date IS NULL OR si.listing_date < '{start_date}')
              AND si.code IN ({codes_str})
            GROUP BY sp.stock_code
        )
        SELECT
            r.stock_code,
            r.first_date,
            r.last_date,
            p_start.close_price AS start_price,
            p_end.close_price AS end_price,
            COALESCE(si.total_shares * p_bench.close_price, 0) AS weight
        FROM PeriodRange r
        JOIN {price_table} p_start
          ON r.stock_code = p_start.stock_code AND r.first_date = p_start.date
        JOIN {price_table} p_end
          ON r.stock_code = p_end.stock_code AND r.last_date = p_end.date
        JOIN stock_info si ON r.stock_code = si.code
        LEFT JOIN {price_table} p_bench
          ON r.stock_code = p_bench.stock_code AND p_bench.date = '{benchmark_date}'
        WHERE p_start.close_price > 0
    """)).fetchall()
    if not result:
        return _empty_market_stats(weighted, data_basis, "没有满足条件的完整价格记录")

    actions_by_code = {}
    if raw_is_complete:
        action_rows = db.query(models.CorporateAction).filter(
            models.CorporateAction.ex_date > start_date,
            models.CorporateAction.ex_date <= end_date,
        ).order_by(models.CorporateAction.ex_date.asc()).all()
        for action in action_rows:
            actions_by_code.setdefault(action.stock_code, []).append(action)

    return_rows = []
    for row in result:
        if raw_is_complete:
            shares = 1.0
            dividend_cash = 0.0
            for action in actions_by_code.get(row.stock_code, []):
                if row.first_date < action.ex_date <= row.last_date:
                    dividend_cash += shares * float(action.cash_dividend_per_share or 0)
                    shares *= 1.0 + float(action.share_ratio or 0)
            total_return = (shares * float(row.end_price) + dividend_cash) / float(row.start_price) - 1
        else:
            total_return = (float(row.end_price) - float(row.start_price)) / float(row.start_price)
        return_rows.append({
            "stock_code": row.stock_code,
            "yearly_return": total_return,
            "weight": float(row.weight or 0),
        })

    up_count = sum(row["yearly_return"] > 0.0001 for row in return_rows)
    down_count = sum(row["yearly_return"] < -0.0001 for row in return_rows)
    total_count = len(return_rows)
    flat_count = total_count - up_count - down_count
    sorted_returns = sorted(row["yearly_return"] for row in return_rows)
    if weighted:
        valid = sorted(
            (row for row in return_rows if row["weight"] > 0),
            key=lambda row: row["yearly_return"],
        )
    else:
        valid = []
    if not valid:
        avg_return = sum(sorted_returns) / total_count
        middle = total_count // 2
        median_return = (
            sorted_returns[middle]
            if total_count % 2
            else (sorted_returns[middle - 1] + sorted_returns[middle]) / 2
        )
    else:
        total_weight = sum(row["weight"] for row in valid)
        avg_return = sum(row["yearly_return"] * row["weight"] for row in valid) / total_weight
        threshold = total_weight / 2
        cumulative = 0.0
        median_return = valid[-1]["yearly_return"]
        for row in valid:
            cumulative += row["weight"]
            if cumulative >= threshold:
                median_return = row["yearly_return"]
                break

    warning = None
    if not raw_is_complete:
        warning = "当前仍使用旧复权行情；请运行 sync_prices.py 和 sync_dividends.py 后获得显式含分红统计"
    elif not actions_are_complete:
        warning = "不复权行情已就绪，但分红数据尚未完整；请运行 sync_dividends.py"
    return {
        "avg_return": float(avg_return),
        "median_return": float(median_return),
        "up_count": int(up_count),
        "down_count": int(down_count),
        "flat_count": int(flat_count),
        "total_count": int(total_count),
        "min_market_cap": min_mc,
        "max_market_cap": max_mc,
        "weighted": weighted,
        "data_basis": data_basis,
        "includes_dividends": actions_are_complete,
        "data_warning": warning,
        "raw_stock_count": int(raw_stock_count),
        "legacy_stock_count": int(legacy_stock_count),
        "action_sync_count": int(action_sync_count),
    }

def _empty_market_stats(weighted: bool, data_basis: str, warning: str) -> Dict:
    return {
        "avg_return": 0.0,
        "median_return": 0.0,
        "up_count": 0,
        "down_count": 0,
        "flat_count": 0,
        "total_count": 0,
        "min_market_cap": 0.0,
        "max_market_cap": 0.0,
        "weighted": weighted,
        "data_basis": data_basis,
        "includes_dividends": data_basis == "raw_with_corporate_actions",
        "data_warning": warning,
    }

def get_stock_detail_xq(db: Session, stock_code: str):
    """
    使用雪球接口获取股票详细信息 (总股本、流通股、发行日期等)
    """
    # stock_code 已经是带前缀的（如 sz000001），雪球接口通常需要大写
    formatted_code = stock_code.upper()
    try:
        df = ak.stock_individual_spot_xq(symbol=formatted_code)
        if df is not None and not df.empty:
            # 将 DataFrame 转为字典方便查找
            data = dict(zip(df['item'], df['value']))
            
            updates = {}
            if '基金份额/总股本' in data:
                updates['total_shares'] = float(data['基金份额/总股本'])
            if '流通股' in data:
                updates['float_shares'] = float(data['流通股'])
            if '发行日期' in data:
                # 转换日期格式 1999-11-10 00:00:00 -> 1999-11-10
                raw_date = str(data['发行日期'])
                if ' ' in raw_date:
                    updates['listing_date'] = raw_date.split(' ')[0]
                else:
                    updates['listing_date'] = raw_date

            if updates:
                db.query(models.StockInfo).filter(models.StockInfo.code == stock_code.lower()).update(updates)
                db.commit()
                return True
    except Exception as e:
        db.rollback()
        print(f"Error fetching detail for {stock_code}: {e}")
    return False

def sync_stock_info(db: Session):
    """
    从 AkShare 同步所有 A 股股票代码 and 名称
    """
    try:
        print("Fetching stock info from AkShare...")
        df = ak.stock_info_a_code_name()
        if df is not None and not df.empty:
            # 获取数据库中已有的代码，用于区分新增和更新
            all_existing = db.query(models.StockInfo.code).all()
            existing_codes = {c[0] for c in all_existing}
            
            added_count = 0
            updated_count = 0
            
            for _, row in df.iterrows():
                code = format_stock_code(str(row['code']))
                name = str(row['name'])
                
                if code in existing_codes:
                    # 如果需要更新名称，可以在这里处理
                    # db.query(models.StockInfo).filter(models.StockInfo.code == code).update({"name": name})
                    # updated_count += 1
                    pass
                else:
                    new_info = models.StockInfo(code=code, name=name)
                    db.add(new_info)
                    added_count += 1
            
            db.commit()
            print(f"Stock info sync complete. Added: {added_count}, Updated: {updated_count}")
            return True
    except Exception as e:
        db.rollback()
        print(f"Error syncing stock info: {e}")
        return False
    return False
