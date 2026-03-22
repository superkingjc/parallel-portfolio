# Parallel Portfolio (平行时空投资组合对比)

这是一个用于投资组合回测对比和 A 股全市场行情分析的工具。它可以帮助你对比不同资产配置在“平行时空”下的历史表现，并提供全市场股票的年度收益统计（支持按市值加权和档位筛选）。

## 功能特性

- **投资组合对比**：自定义多个投资组合（包含股票、现金），对比其历史净值走势。
- **市场统计**：统计全 A 股年度涨跌分布、平均收益率、中位数收益率。
- **市值分类**：支持按全市场、大盘 (TOP 300)、中盘 (300-800)、小盘 (800-2000)、微盘 (2000+) 进行筛选统计。
- **加权计算**：支持按统计年份前一年的年末市值进行加权平均和加权中位数计算。

## 技术栈

- **前端**: Vue 3, Vite, ECharts, Tailwind CSS (或类似样式库), Axios
- **后端**: FastAPI (Python), SQLAlchemy, AkShare (数据源), Pandas
- **数据库**: SQLite (轻量级本地数据库)

## 安装指南

### 1. 克隆项目
```bash
git clone https://github.com/superkingjc/parallel-portfolio.git
cd parallel-portfolio
```

### 2. 后端配置
建议使用 Python 3.10+ 环境。

```bash
cd backend
# 创建虚拟环境
python -m venv venv
# 激活虚拟环境 (Windows)
# venv\Scripts\activate
# 激活虚拟环境 (macOS/Linux)
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 3. 前端配置
需要 Node.js 环境。

```bash
# 在项目根目录
npm install
```

## 数据准备 (核心步骤)

本项目使用 SQLite 存储数据，初次使用需要运行以下脚本同步 A 股行情数据。

### 1. 同步股票基本信息
该脚本会先抓取全 A 股名单，然后从雪球等接口同步每只股票的**总股本、流通股、上市日期**等关键信息（用于市值统计）。

```bash
source venv/bin/activate
cd backend
python sync_info_details.py
```

### 2. 同步历史价格
抓取全 A 股自 2010 年以来的日线数据。由于股票数量较多（5000+），初次同步可能需要较长时间。

```bash
source venv/bin/activate
cd backend
python sync_prices.py
```

*注意：同步过程支持断点续传，如果中断可重新运行。*

## 运行项目

### 1. 启动后端 API
```bash
cd backend
python main.py
```
API 将运行在 `http://localhost:8000`。

### 2. 启动前端界面
```bash
# 在项目根目录
npm run dev
```
访问 `http://localhost:5173` 即可使用。

## 数据库说明
- 数据库文件位于 `backend/parallel_portfolio.db`（运行同步脚本后自动生成）。
- 为了保证数据的实时性和准确性，建议定期运行同步脚本。
- **本项目不提供预填充的数据库文件**，请按上述步骤自行同步。

## 免责声明
本工具仅供学习交流和技术研究使用，不构成任何投资建议。数据来源于 AkShare 开源社区，对数据的准确性和完整性不作担保。
