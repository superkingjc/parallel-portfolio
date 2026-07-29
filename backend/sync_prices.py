import sys
import os
from sqlalchemy.orm import Session
from tqdm import tqdm
import datetime
import time

# 将当前目录添加到 Python 路径，确保可以导入 models, database, utils
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import SessionLocal
import models
from utils import get_raw_stock_data, format_stock_code

def sync_all_stock_prices():
    db: Session = SessionLocal()
    try:
        # 1. 从 stock_info 表获取所有股票代码
        stocks = db.query(models.StockInfo).all()
        if not stocks:
            print("Error: No stocks found in stock_info table. Please run sync_stocks first.")
            return

        print(f"Starting to sync historical prices for {len(stocks)} stocks from 2010-01-01...")

        # 2. 遍历并同步数据，使用 tqdm 显示进度
        pbar = tqdm(stocks, desc="Syncing stocks", unit="stock")
        
        for stock in pbar:
            stock_code = format_stock_code(stock.code)
            # 转换代码格式：有些地方需要带 sh/sz 前缀，有些不需要
            # get_stock_data 内部会处理格式转换
            
            pbar.set_description(f"Syncing {stock_code}")
            
            try:
                # 使用不复权价格；现金分红与送转股由 sync_dividends.py 单独同步
                # 该函数内部已经实现了：
                # - 自动查找数据库中已有的最新日期 (差量抓取)
                # - 使用 ak.stock_zh_a_daily 抓取数据
                # - 过滤并存入数据库 (忽略重复项)
                # 默认 start_date 从 20100101 开始
                get_raw_stock_data(db, stock_code, "20100101")
            except Exception as e:
                print(f"\nError syncing {stock_code}: {e}")
                # 继续处理下一只股票，不因为单只股票失败而中断
                continue
                
        print("\nSync complete!")

    finally:
        db.close()

if __name__ == "__main__":
    sync_all_stock_prices()
