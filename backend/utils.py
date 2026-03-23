import pandas as pd
import akshare as ak
from typing import List, Dict
import datetime
import time
from sqlalchemy.orm import Session
import models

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

def calculate_portfolio_values(db: Session, portfolios: List[Dict], start_date_str: str):
    """
    计算多个组合的每日市值
    portfolios: list of dicts with 'name', 'items' (stock_code, shares)
    start_date_str: 'YYYYMMDD'
    """
    all_dates = set()
    stock_dfs = {}
    
    # 1. 收集所有涉及的股票数据
    unique_codes = set()
    for p in portfolios:
        for item in p['items']:
            unique_codes.add(item['stock_code'])
    
    # 将 unique_codes 转换为列表以便后续可能需要的排序或批量操作
    unique_codes_list = list(unique_codes)
            
    for code in unique_codes_list:
        if code.upper() == 'CASH':
            continue
        # get_stock_data 内部已经优化了本地优先读取
        df = get_stock_data(db, code, start_date_str)
        if not df.empty:
            # 仅保留日期和收盘价，减少内存占用
            stock_dfs[code] = df.set_index('date')['close']
            all_dates.update(df['date'].tolist())
            
    if not all_dates:
        return {"xAxis": [], "series": []}
        
    # 2. 创建统一的时间轴并排序
    sorted_dates = sorted(list(all_dates))
    
    # 过滤日期，仅保留大于或等于前端指定日期的数据
    start_date_fmt = datetime.datetime.strptime(start_date_str, "%Y%m%d").strftime("%Y-%m-%d")
    sorted_dates = [d for d in sorted_dates if d >= start_date_fmt]
    
    series_data = []
    
    # 3. 计算每个组合的每日总市值
    # 预处理：将 stock_dfs 转换为更高效的字典访问方式
    for p in portfolios:
        portfolio_values = []
        # 初始化每个 item 的最后价格为 start_price
        for item in p['items']:
            item['_last_price'] = item['start_price']

        for date in sorted_dates:
            total_value = 0
            for item in p['items']:
                code = item['stock_code']
                shares = item['shares']
                
                if code.upper() == 'CASH':
                    total_value += 1.0 * shares
                elif code in stock_dfs:
                    prices_series = stock_dfs[code]
                    # 使用 get 避开异常，提高效率
                    price = prices_series.get(date)
                    if price is not None:
                        item['_last_price'] = price
                        total_value += price * shares
                    else:
                        # 停牌处理：使用之前最后一次有效价格
                        total_value += item['_last_price'] * shares
                else:
                    # 获取不到数据的情况
                    total_value += item['start_price'] * shares
            portfolio_values.append(round(float(total_value), 2))
            
        series_data.append({
            "name": p['name'],
            "data": portfolio_values
        })
        
    return {
        "xAxis": sorted_dates,
        "series": series_data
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

    # 1. 确定基准日期（该周期之前的最后一个交易日）
    benchmark_date_query = f"SELECT MAX(date) FROM stock_prices WHERE date < '{start_date}'"
    benchmark_date = db.execute(text(benchmark_date_query)).scalar()
    
    if not benchmark_date:
        # 如果没有历史数据，则退而求其次使用当周期的第一个交易日
        benchmark_date_query = f"SELECT MIN(date) FROM stock_prices WHERE date >= '{start_date}'"
        benchmark_date = db.execute(text(benchmark_date_query)).scalar()

    # 2. 计算基准日期的市值排名
    # 逻辑：找出 benchmark_date 的价格，关联 stock_info 的 total_shares
    market_cap_query = f"""
    SELECT si.code, sp.close_price * si.total_shares as market_cap
    FROM stock_info si
    JOIN stock_prices sp ON si.code = sp.stock_code
    WHERE sp.date = '{benchmark_date}' 
      AND si.total_shares IS NOT NULL AND si.total_shares > 0
    ORDER BY market_cap DESC
    """
    mc_results = db.execute(text(market_cap_query)).fetchall()
    
    # 筛选目标股票池
    filtered_mc_data = []
    if stock_type == "all":
        filtered_mc_data = mc_results
    elif stock_type == "large":
        filtered_mc_data = mc_results[:300]
    elif stock_type == "mid":
        filtered_mc_data = mc_results[300:800]
    elif stock_type == "small":
        filtered_mc_data = mc_results[800:2000]
    elif stock_type == "micro":
        filtered_mc_data = mc_results[2000:]

    filter_codes = [r.code for r in filtered_mc_data]
    
    # 计算该筛选范围内的市值区间
    if filtered_mc_data:
        min_mc = float(filtered_mc_data[-1].market_cap)
        max_mc = float(filtered_mc_data[0].market_cap)
    else:
        min_mc = 0
        max_mc = 0

    # 2. 构建统计查询
    extra_filter = ""
    if filter_codes is not None:
        if not filter_codes: # 如果没匹配到任何股票（比如没同步过股本），返回空
            return {
                "avg_return": 0, "median_return": 0, "up_count": 0, "down_count": 0, 
                "flat_count": 0, "total_count": 0
            }
        codes_str = ",".join([f"'{c}'" for c in filter_codes])
        extra_filter = f"AND si.code IN ({codes_str})"

    # 3. 构建统计查询 (增加基准市值用于加权计算)
    # 统计排除在该周期开始之后上市的股票，以保证有起始价格
    query = f"""
    WITH YearlyRange AS (
        SELECT 
            sp.stock_code,
            MIN(sp.date) as first_date,
            MAX(sp.date) as last_date
        FROM stock_prices sp
        JOIN stock_info si ON sp.stock_code = si.code
        WHERE sp.date >= '{start_date}' AND sp.date <= '{end_date}'
          AND (si.listing_date IS NULL OR si.listing_date < '{start_date}')
          {extra_filter}
        GROUP BY sp.stock_code
    ),
    YearlyPrices AS (
        SELECT 
            r.stock_code,
            p_start.close_price as start_price,
            p_end.close_price as end_price,
            si.total_shares * p_bench.close_price as bench_market_cap
        FROM YearlyRange r
        JOIN stock_prices p_start ON r.stock_code = p_start.stock_code AND r.first_date = p_start.date
        JOIN stock_prices p_end ON r.stock_code = p_end.stock_code AND r.last_date = p_end.date
        JOIN stock_info si ON r.stock_code = si.code
        LEFT JOIN stock_prices p_bench ON r.stock_code = p_bench.stock_code AND p_bench.date = '{benchmark_date}'
    )
    SELECT 
        stock_code,
        start_price,
        end_price,
        (end_price - start_price) / start_price as yearly_return,
        COALESCE(bench_market_cap, 0) as weight
    FROM YearlyPrices
    WHERE start_price > 0
    """
    
    from sqlalchemy import text
    result = db.execute(text(query)).fetchall()
    
    if not result:
        return {
            "avg_return": 0,
            "median_return": 0,
            "up_count": 0,
            "down_count": 0,
            "flat_count": 0,
            "total_count": 0,
            "min_market_cap": min_mc,
            "max_market_cap": max_mc,
            "weighted": weighted
        }

    # 计算涨跌分布（无论是否加权都一致）
    up_count = sum(1 for row in result if row.yearly_return > 0.0001)
    down_count = sum(1 for row in result if row.yearly_return < -0.0001)
    total_count = len(result)
    flat_count = total_count - up_count - down_count

    if not weighted:
        # 不加权逻辑
        returns = [row.yearly_return for row in result]
        returns.sort()
        avg_return = sum(returns) / total_count
        # 中位数
        if total_count % 2 == 1:
            median_return = returns[total_count // 2]
        else:
            median_return = (returns[total_count // 2 - 1] + returns[total_count // 2]) / 2
    else:
        # 加权逻辑
        valid_data = [row for row in result if row.weight > 0]
        if not valid_data:
            # 如果没有有效的权重，回退到不加权
            returns = [row.yearly_return for row in result]
            returns.sort()
            avg_return = sum(returns) / total_count
            if total_count % 2 == 1:
                median_return = returns[total_count // 2]
            else:
                median_return = (returns[total_count // 2 - 1] + returns[total_count // 2]) / 2
        else:
            total_weight = sum(row.weight for row in valid_data)
            # 加权平均
            avg_return = sum(row.yearly_return * row.weight for row in valid_data) / total_weight
            
            # 加权中位数: 按收益率排序，找累计权重达到 50% 的点
            valid_data.sort(key=lambda x: x.yearly_return)
            cumulative_weight = 0
            target_weight = total_weight * 0.5
            median_return = valid_data[0].yearly_return
            for row in valid_data:
                cumulative_weight += row.weight
                if cumulative_weight >= target_weight:
                    median_return = row.yearly_return
                    break

    return {
        "avg_return": float(avg_return),
        "median_return": float(median_return),
        "up_count": int(up_count),
        "down_count": int(down_count),
        "flat_count": int(flat_count),
        "total_count": int(total_count),
        "min_market_cap": min_mc,
        "max_market_cap": max_mc,
        "weighted": weighted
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
