from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List
import models, schemas, database, utils

# 初始化数据库
models.Base.metadata.create_all(bind=database.engine)

app = FastAPI(title="平行时空投资组合对比 API")

# 解决跨域 (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 获取数据库 Session 的依赖
def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.post("/api/portfolios", response_model=schemas.Portfolio)
def create_portfolio(portfolio: schemas.PortfolioCreate, db: Session = Depends(get_db)):
    db_portfolio = models.Portfolio(name=portfolio.name)
    db.add(db_portfolio)
    db.commit()
    db.refresh(db_portfolio)
    
    for item in portfolio.items:
        db_item = models.StockItem(**item.model_dump(), portfolio_id=db_portfolio.id)
        db.add(db_item)
    
    db.commit()
    db.refresh(db_portfolio)
    return db_portfolio

@app.get("/api/portfolios", response_model=List[schemas.Portfolio])
def get_portfolios(db: Session = Depends(get_db)):
    return db.query(models.Portfolio).all()

@app.put("/api/portfolios/{id}", response_model=schemas.Portfolio)
def update_portfolio(id: int, portfolio: schemas.PortfolioCreate, db: Session = Depends(get_db)):
    db_portfolio = db.query(models.Portfolio).filter(models.Portfolio.id == id).first()
    if not db_portfolio:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    
    db_portfolio.name = portfolio.name
    
    # 删除旧的股票项
    db.query(models.StockItem).filter(models.StockItem.portfolio_id == id).delete()
    
    # 添加新的股票项
    for item in portfolio.items:
        db_item = models.StockItem(**item.model_dump(), portfolio_id=id)
        db.add(db_item)
    
    db.commit()
    db.refresh(db_portfolio)
    return db_portfolio

@app.delete("/api/portfolios/{id}")
def delete_portfolio(id: int, db: Session = Depends(get_db)):
    db_portfolio = db.query(models.Portfolio).filter(models.Portfolio.id == id).first()
    if not db_portfolio:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    
    # 由于 models.py 中通常会设置级联删除，或者需要手动删除关联项
    # 先检查 models.py 的定义
    db.delete(db_portfolio)
    db.commit()
    return {"message": "Portfolio deleted successfully"}

@app.get("/api/stocks/search", response_model=List[schemas.StockInfo])
def search_stocks(keyword: str, db: Session = Depends(get_db)):
    if not keyword:
        return []
        
    results = []
    # 模拟现金项
    if "现" in keyword or "cash" in keyword.lower():
        results.append(models.StockInfo(id=0, code="CASH", name="现金(CNY)"))
        
    # 模糊查询代码或名称
    # 自动尝试格式化 keyword (针对用户只输入数字的情况，如 000002 -> sz000002)
    formatted_keyword = utils.format_stock_code(keyword)
    
    stocks = db.query(models.StockInfo).filter(
        (models.StockInfo.code.like(f"%{keyword}%")) | 
        (models.StockInfo.code.like(f"%{formatted_keyword}%")) |
        (models.StockInfo.name.like(f"%{keyword}%"))
    ).limit(10).all()
    
    # 去重 (如果 keyword 已经是带前缀的，两个 filter 可能匹配到相同记录)
    seen_ids = set()
    unique_stocks = []
    for s in stocks:
        if s.id not in seen_ids:
            unique_stocks.append(s)
            seen_ids.add(s.id)
            
    return results + unique_stocks

@app.post("/api/stocks/sync")
def sync_stocks(db: Session = Depends(get_db)):
    success = utils.sync_stock_info(db)
    if not success:
        raise HTTPException(status_code=500, detail="Sync failed")
    return {"message": "Sync successful"}

@app.get("/api/market/stats")
def get_market_stats(year: int, month: int = 0, stock_type: str = "all", weighted: bool = True, db: Session = Depends(get_db)):
    return utils.get_market_yearly_stats(db, year, month, stock_type, weighted)

@app.get("/api/benchmarks")
def get_benchmarks():
    return [
        {
            "code": code,
            "name": config["name"],
            "type": "cash" if code == "cash" else "price_index",
        }
        for code, config in utils.BENCHMARKS.items()
    ]

@app.post("/api/compare")
def compare_portfolios(request: schemas.CompareRequest, db: Session = Depends(get_db)):
    portfolios_data = []
    
    for pid in request.portfolio_ids:
        portfolio = db.query(models.Portfolio).filter(models.Portfolio.id == pid).first()
        if not portfolio:
            continue
            
        p_dict = {
            "name": portfolio.name,
            "items": [
                {
                    "stock_code": item.stock_code,
                    "shares": item.shares,
                    "start_price": item.start_price
                } for item in portfolio.items
            ]
        }
        portfolios_data.append(p_dict)
        
    if not portfolios_data:
        raise HTTPException(status_code=404, detail="Portfolios not found")
        
    return utils.calculate_portfolio_values(
        db,
        portfolios_data,
        request.start_date,
        request.end_date,
        request.benchmark_codes,
    )

if __name__ == "__main__":
    import uvicorn
    # 启动时自动同步基础股票名单（代码和名称）
    # with database.SessionLocal() as db:
    #    utils.sync_stock_info(db)
    uvicorn.run(app, host="0.0.0.0", port=8000)
