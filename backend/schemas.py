from pydantic import BaseModel
from typing import List, Optional

class StockItemBase(BaseModel):
    stock_code: str
    shares: int
    start_price: float

class StockItemCreate(StockItemBase):
    pass

class StockItem(StockItemBase):
    id: int
    portfolio_id: int

    class Config:
        from_attributes = True

class PortfolioBase(BaseModel):
    name: str

class PortfolioCreate(PortfolioBase):
    items: List[StockItemCreate]

class Portfolio(PortfolioBase):
    id: int
    items: List[StockItem]

    class Config:
        from_attributes = True

class CompareRequest(BaseModel):
    portfolio_ids: List[int]
    start_date: str  # YYYYMMDD

class StockInfoBase(BaseModel):
    code: str
    name: str

class StockInfo(StockInfoBase):
    id: int

    class Config:
        from_attributes = True

class StockSearchRequest(BaseModel):
    keyword: str
