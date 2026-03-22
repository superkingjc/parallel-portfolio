# Parallel Portfolio (平行时空投资组合对比)

这是一个用于投资组合回测对比和 A 股全市场行情分析的工具。它可以帮助你对比不同资产配置在“平行时空”下的历史表现，并提供全市场股票的年度收益统计。

---

## 1. 投资组合对比 (Portfolio Compare)

此模块用于对比多个自定义投资组合在指定时间段内的净值走势。

- **自定义组合**：可添加多只股票，并设置初始持仓股数。
- **支持现金**：支持输入 `CASH` 或 `现金` 作为资产项。
- **股价录入可选**：创建组合时，起始股价为可选输入。如果不输入，系统将自动尝试获取该日期的历史收盘价。
- **自动增量同步**：系统会自动抓取所需的行情数据。如果本地数据库缺少某段日期的价格，系统会在计算时自动实时同步，因此**同步全量历史价格非必须**。

![投资组合对比截图](src/assets/screenshot1.png)

---

## 2. 全市场年度统计 (Market Statistics)

此模块用于宏观分析 A 股全市场的年度表现，提供深入的统计维度。

- **收益统计**：统计指定年份的涨跌分布、平均收益率及中位数收益率。
- **市值分类**：支持按全市场、大盘 (TOP 300)、中盘 (300-800)、小盘 (800-2000)、微盘 (2000+) 进行筛选。
- **加权计算**：支持按统计年份前一年的年末市值进行加权平均和加权中位数计算，更真实地反映市场重心变化。
- **数据要求**：**必须**预先同步股本信息和历史价格数据（详见下文数据准备）。

![市场统计截图](src/assets/screenshot2.png)

---

## 技术栈

- **前端**: Vue 3, Vite, ECharts, Axios
- **后端**: FastAPI (Python), SQLAlchemy, AkShare (数据源), Pandas
- **数据库**: SQLite (本地轻量级数据库)

## 安装与运行

### 1. 环境准备
- Node.js (建议 v16+)
- Python (建议 v3.10+)

### 2. 安装步骤
```bash
# 克隆项目
git clone https://github.com/superkingjc/parallel-portfolio.git
cd parallel-portfolio

# 安装前端依赖
npm install

# 安装后端依赖
cd backend
python -m venv venv
source venv/bin/activate  # Windows 使用 venv\Scripts\activate
pip install -r requirements.txt
```

### 3. 启动项目
**启动后端：**
```bash
cd backend
python main.py
```
*首次启动后端时，系统会自动同步最新的全 A 股代码及名称名单。*

**启动前端：**
```bash
# 在根目录下
npm run dev
```

---

## 数据准备 (仅针对全市场统计功能)

如果你需要使用“全市场年度统计”功能，请在后端虚拟环境下运行以下脚本同步必要的数据：

### 第一步：同步股本及详细信息
抓取全 A 股的总股本、流通股、上市日期等，用于市值计算和上市不满一年股票的剔除。
```bash
python sync_info_details.py
```

### 第二步：同步历史行情
抓取全 A 股的历史日线数据。由于数据量庞大（5000+ 股票），初次同步可能耗时较久。
```bash
python sync_prices.py
```

---

## 免责声明
本工具仅供学习交流和技术研究使用，不构成任何投资建议。数据来源于 AkShare 开源社区，对数据的准确性和完整性不作担保。
