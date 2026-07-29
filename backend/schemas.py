from pydantic import BaseModel, Field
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
    end_date: Optional[str] = None  # YYYYMMDD
    benchmark_codes: List[str] = Field(default_factory=list)

class StockInfoBase(BaseModel):
    code: str
    name: str

class StockInfo(StockInfoBase):
    id: int

    class Config:
        from_attributes = True

class StockSearchRequest(BaseModel):
    keyword: str
