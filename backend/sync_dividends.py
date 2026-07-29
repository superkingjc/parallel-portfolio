import argparse
import os
import random
import sys
import time

from tqdm import tqdm

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import SessionLocal
import models
from utils import sync_corporate_actions


def sync_all_dividends(force: bool = False):
    db = SessionLocal()
    try:
        stocks = db.query(models.StockInfo).order_by(models.StockInfo.code.asc()).all()
        if not stocks:
            print("Error: No stocks found in stock_info table.")
            return

        success_count = 0
        pbar = tqdm(stocks, desc="Syncing dividends", unit="stock")
        for stock in pbar:
            pbar.set_description(f"Syncing dividends {stock.code}")
            if sync_corporate_actions(db, stock.code, force=force):
                success_count += 1
            time.sleep(random.uniform(0.15, 0.35))
        print(f"\nDividend sync complete: {success_count}/{len(stocks)} stocks.")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync implemented cash dividends and share actions.")
    parser.add_argument("--force", action="store_true", help="Refresh stocks synced in the last 7 days.")
    args = parser.parse_args()
    sync_all_dividends(force=args.force)
