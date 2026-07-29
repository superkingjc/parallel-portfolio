from sqlalchemy import Column, Integer, String, Float, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from database import Base

class Portfolio(Base):
    __tablename__ = "portfolios"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)

    items = relationship("StockItem", back_populates="portfolio", cascade="all, delete-orphan")

class StockItem(Base):
    __tablename__ = "stock_items"

    id = Column(Integer, primary_key=True, index=True)
    portfolio_id = Column(Integer, ForeignKey("portfolios.id"))
    stock_code = Column(String, index=True)
    shares = Column(Integer)
    start_price = Column(Float)

    portfolio = relationship("Portfolio", back_populates="items")

class StockPrice(Base):
    __tablename__ = "stock_prices"

    id = Column(Integer, primary_key=True, index=True)
    stock_code = Column(String, index=True)
    date = Column(String, index=True)  # YYYY-MM-DD
    close_price = Column(Float)

    # 确保同一个股票同一天只有一条记录
    __table_args__ = (
        {"sqlite_autoincrement": True},
    )
StockPrice.__table__.append_constraint(UniqueConstraint('stock_code', 'date', name='_stock_date_uc'))

class StockRawPrice(Base):
    """不复权收盘价，用于真实股数、现金分红和送转股的财富计算。"""
    __tablename__ = "stock_raw_prices"

    id = Column(Integer, primary_key=True, index=True)
    stock_code = Column(String, index=True, nullable=False)
    date = Column(String, index=True, nullable=False)
    close_price = Column(Float, nullable=False)

    __table_args__ = (
        UniqueConstraint('stock_code', 'date', name='_stock_raw_date_uc'),
    )

class CorporateAction(Base):
    """已经实施的现金分红及送转股，比例均换算为每股。"""
    __tablename__ = "corporate_actions"

    id = Column(Integer, primary_key=True, index=True)
    stock_code = Column(String, index=True, nullable=False)
    ex_date = Column(String, index=True, nullable=False)
    report_date = Column(String, default="", nullable=False)
    cash_dividend_per_share = Column(Float, default=0.0, nullable=False)
    share_ratio = Column(Float, default=0.0, nullable=False)
    description = Column(String, nullable=True)

    __table_args__ = (
        UniqueConstraint('stock_code', 'ex_date', 'report_date', name='_stock_action_uc'),
    )

class BenchmarkPrice(Base):
    __tablename__ = "benchmark_prices"

    id = Column(Integer, primary_key=True, index=True)
    benchmark_code = Column(String, index=True, nullable=False)
    date = Column(String, index=True, nullable=False)
    close_price = Column(Float, nullable=False)

    __table_args__ = (
        UniqueConstraint('benchmark_code', 'date', name='_benchmark_date_uc'),
    )

class SyncState(Base):
    __tablename__ = "sync_states"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, unique=True, index=True, nullable=False)
    synced_at = Column(String, nullable=False)

class StockInfo(Base):
    __tablename__ = "stock_info"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True)
    name = Column(String, index=True)
    
    # 扩展字段
    total_shares = Column(Float)    # 总股本
    float_shares = Column(Float)    # 流通股
    listing_date = Column(String)   # 发行日期 (YYYY-MM-DD)
