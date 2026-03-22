from sqlalchemy import Column, Integer, String, Float, ForeignKey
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
    # SQLAlchemy 复合唯一索引可以通过 UniqueConstraint 定义，
    # 或者简单地在字段上通过 index=True，在应用层或数据库层保证。
    # 这里 we 添加一个复合索引。
from sqlalchemy import UniqueConstraint
StockPrice.__table__.append_constraint(UniqueConstraint('stock_code', 'date', name='_stock_date_uc'))

class StockInfo(Base):
    __tablename__ = "stock_info"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True)
    name = Column(String, index=True)
    
    # 扩展字段
    total_shares = Column(Float)    # 总股本
    float_shares = Column(Float)    # 流通股
    listing_date = Column(String)   # 发行日期 (YYYY-MM-DD)
