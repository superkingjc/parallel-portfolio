import sys
import os
from sqlalchemy.orm import Session
from tqdm import tqdm
import time
import random

# 将当前目录添加到 Python 路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import SessionLocal
import models
from utils import get_stock_detail_xq, sync_stock_info

def sync_all_stock_details(force=False):
    db: Session = SessionLocal()
    try:
        # 0. 先同步所有股票的基础代码和名称 (对应 api/stocks/sync)
        print("Syncing basic stock list (code and name)...")
        sync_stock_info(db)

        # 1. 获取所有股票信息
        query = db.query(models.StockInfo)
        if not force:
            # 默认只同步没有总股本信息的股票
            query = query.filter(models.StockInfo.total_shares == None)
            
        stocks = query.all()
        if not stocks:
            print("No stocks need detail synchronization. Use --force to update all.")
            return

        print(f"Starting to sync details for {len(stocks)} stocks...")

        # 2. 遍历并同步
        pbar = tqdm(stocks, desc="Syncing details", unit="stock")
        
        success_count = 0
        for stock in pbar:
            stock_code = stock.code
            pbar.set_description(f"Syncing {stock_code}")
            
            try:
                if get_stock_detail_xq(db, stock_code):
                    success_count += 1
                
                # 适当延时防止被封
                time.sleep(random.uniform(0.3, 0.6))
            except Exception as e:
                print(f"\nError syncing {stock_code}: {e}")
                continue
                
        print(f"\nSync complete! Successfully updated {success_count} stocks.")

    finally:
        db.close()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Sync stock detailed info from Snowball.")
    parser.add_argument("--force", action="store_true", help="Force sync all stocks even if they already have info.")
    args = parser.parse_args()
    
    sync_all_stock_details(force=args.force)
