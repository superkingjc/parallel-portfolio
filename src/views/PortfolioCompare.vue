<template>
  <div class="container">
    <header class="page-header">
      <div>
        <h1>平行时空投资组合对比</h1>
        <p>用总财富而不只是股票市值，衡量每一个投资选择。</p>
      </div>
    </header>

    <main class="content">
      <div class="config-row">
        <section class="config-panel">
          <div class="card">
            <h3>{{ editingId ? '编辑投资组合' : '新增投资组合' }}</h3>
            <div class="form-group">
              <label>组合名称</label>
              <input v-model="newPortfolio.name" placeholder="例如：稳健型组合" />
            </div>

            <div class="stock-list">
              <div v-for="(item, index) in newPortfolio.items" :key="index" class="stock-item-form-container">
                <div class="stock-item-form">
                  <div class="autocomplete-wrapper">
                    <div class="stock-code-name-row">
                      <span v-if="item.stock_name" class="stock-name-label">{{ item.stock_name }}</span>
                      <input
                        v-model="item.stock_code"
                        @input="onStockInput(index)"
                        @focus="onStockFocus(index)"
                        @blur="onStockBlur(index)"
                        placeholder="代码/名称"
                      />
                    </div>
                    <div v-if="item.showSuggestions && item.suggestions.length" class="suggestions-list">
                      <div
                        v-for="suggestion in item.suggestions"
                        :key="suggestion.code"
                        class="suggestion-item"
                        @mousedown="selectSuggestion(index, suggestion)"
                      >
                        <span class="s-code">{{ suggestion.code }}</span>
                        <span class="s-name">{{ suggestion.name }}</span>
                      </div>
                    </div>
                  </div>
                  <input v-model.number="item.shares" type="number" min="0" placeholder="起始股数" />
                  <input v-model.number="item.start_price" type="number" min="0" step="0.01" placeholder="初始价(可选)" />
                  <button @click="removeStock(index)" class="btn-remove" aria-label="删除资产">×</button>
                </div>
              </div>
            </div>
            <p class="form-help">初始价留空时使用区间首个交易日的不复权收盘价；现金请搜索 CASH。</p>
            <button @click="addStock" class="btn-secondary">添加资产</button>
            <div class="form-actions">
              <button @click="savePortfolio" class="btn-primary" :disabled="loading">
                {{ editingId ? '保存修改' : '保存组合' }}
              </button>
              <button v-if="editingId" @click="resetForm" class="btn-text">取消</button>
            </div>
          </div>
        </section>

        <section class="config-panel">
          <div class="card portfolio-list-card">
            <h3>选择待对比组合</h3>
            <div class="portfolio-items-container">
              <div v-for="portfolio in portfolios" :key="portfolio.id" class="portfolio-item-row">
                <label class="portfolio-checkbox">
                  <input type="checkbox" :value="portfolio.id" v-model="selectedIds" />
                  <span>{{ portfolio.name }} · {{ portfolio.items.length }} 项资产</span>
                </label>
                <div class="portfolio-actions">
                  <button @click="editPortfolio(portfolio)" class="btn-icon" title="编辑">✏️</button>
                  <button @click="deletePortfolio(portfolio.id)" class="btn-icon btn-icon-danger" title="删除">🗑️</button>
                </div>
              </div>
              <div v-if="!portfolios.length" class="empty-state">请先在左侧创建一个组合</div>
            </div>

            <div class="benchmark-group">
              <label class="control-label">一键基准（按首个组合的期初资金缩放）</label>
              <div class="benchmark-options">
                <label v-for="benchmark in benchmarks" :key="benchmark.code" class="benchmark-option">
                  <input type="checkbox" :value="benchmark.code" v-model="selectedBenchmarkCodes" />
                  <span>{{ benchmark.name }}</span>
                </label>
              </div>
              <p class="form-help">股票指数为价格指数，不含成分股现金分红；现金基准收益率为 0。</p>
            </div>

            <div class="compare-controls">
              <div class="date-range">
                <div class="date-input-group">
                  <label>起始日期</label>
                  <input type="date" v-model="startDate" />
                </div>
                <div class="date-input-group">
                  <label>结束日期</label>
                  <input type="date" v-model="endDate" />
                </div>
              </div>
              <button
                @click="fetchComparison"
                class="btn-primary compare-btn"
                :disabled="loading || selectedIds.length === 0"
              >
                {{ loading ? '正在计算…' : '开始对比' }}
              </button>
            </div>
          </div>
        </section>
      </div>

      <template v-if="comparisonData">
        <div v-if="comparisonData.warnings?.length" class="warning-panel">
          <strong>数据提示</strong>
          <span>{{ comparisonData.warnings.join('；') }}</span>
        </div>

        <section class="metrics-section">
          <div class="section-heading">
            <div>
              <h2>核心指标</h2>
              <p>分红按税前金额进入现金，不自动再投资。</p>
            </div>
          </div>
          <div class="metrics-grid">
            <article v-for="series in comparisonData.series" :key="series.name" class="metric-card">
              <div class="metric-card-header">
                <h3>{{ series.name }}</h3>
                <span :class="['kind-tag', series.kind]">{{ series.kind === 'benchmark' ? '基准' : '组合' }}</span>
              </div>
              <div class="metric-values">
                <div>
                  <span>总收益</span>
                  <strong :class="returnClass(series.metrics.total_return)">
                    {{ formatPercent(series.metrics.total_return) }}
                  </strong>
                </div>
                <div>
                  <span>年化收益</span>
                  <strong :class="returnClass(series.metrics.annualized_return)">
                    {{ formatPercent(series.metrics.annualized_return) }}
                  </strong>
                </div>
                <div>
                  <span>最大回撤</span>
                  <strong class="down">{{ formatPercent(series.metrics.max_drawdown) }}</strong>
                </div>
                <div>
                  <span>年化波动</span>
                  <strong>{{ formatPercent(series.metrics.annualized_volatility, false) }}</strong>
                </div>
              </div>
              <div v-if="series.kind === 'portfolio'" class="metric-footer">
                累计税前分红 {{ formatMoney(series.metrics.dividend_income) }} · 期末现金
                {{ formatMoney(series.metrics.ending_cash) }}
              </div>
            </article>
          </div>
        </section>

        <section class="chart-panel">
          <div class="card chart-card">
            <div class="chart-toolbar">
              <div>
                <h2>财富走势</h2>
                <p>{{ displayMode === 'nav' ? '统一以首日净值 100 起步' : '展示证券市值与累计现金之和' }}</p>
              </div>
              <div class="segmented-control">
                <button :class="{ active: displayMode === 'nav' }" @click="displayMode = 'nav'">归一化净值</button>
                <button :class="{ active: displayMode === 'value' }" @click="displayMode = 'value'">绝对总财富</button>
              </div>
            </div>
            <div ref="chartRef" class="main-chart"></div>
          </div>
        </section>

        <section class="chart-panel">
          <div class="card chart-card">
            <div class="chart-toolbar">
              <div>
                <h2>回撤</h2>
                <p>相对各自历史净值峰值的跌幅。</p>
              </div>
            </div>
            <div ref="drawdownChartRef" class="drawdown-chart"></div>
          </div>
        </section>
      </template>
    </main>
  </div>
</template>

<script setup>
import { nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import * as echarts from 'echarts';
import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_BASE;
const toLocalISODate = (date) => {
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 10);
};
const today = new Date();

const chartRef = ref(null);
const drawdownChartRef = ref(null);
let wealthChart = null;
let drawdownChart = null;
const loading = ref(false);
const portfolios = ref([]);
const benchmarks = ref([]);
const selectedIds = ref([]);
const selectedBenchmarkCodes = ref([]);
const startDate = ref('2026-03-11');
const endDate = ref(toLocalISODate(today));
const editingId = ref(null);
const comparisonData = ref(null);
const displayMode = ref('nav');

const emptyItem = () => ({
  stock_code: '',
  stock_name: '',
  shares: 100,
  start_price: 0,
  suggestions: [],
  showSuggestions: false,
});
const newPortfolio = reactive({ name: '', items: [emptyItem()] });

const addStock = () => newPortfolio.items.push(emptyItem());
const removeStock = (index) => {
  if (newPortfolio.items.length === 1) {
    newPortfolio.items[0] = emptyItem();
    return;
  }
  newPortfolio.items.splice(index, 1);
};

const onStockInput = async (index) => {
  const item = newPortfolio.items[index];
  item.stock_name = '';
  if (!item.stock_code || item.stock_code.length < 2) {
    item.suggestions = [];
    return;
  }
  try {
    const response = await axios.get(`${API_BASE}/stocks/search`, { params: { keyword: item.stock_code } });
    item.suggestions = response.data;
    item.showSuggestions = true;
  } catch (error) {
    console.error('搜索失败', error);
  }
};
const onStockFocus = (index) => {
  if (newPortfolio.items[index].suggestions.length) newPortfolio.items[index].showSuggestions = true;
};
const onStockBlur = (index) => {
  setTimeout(() => {
    if (newPortfolio.items[index]) newPortfolio.items[index].showSuggestions = false;
  }, 200);
};
const selectSuggestion = (index, suggestion) => {
  const item = newPortfolio.items[index];
  item.stock_name = suggestion.name;
  item.stock_code = suggestion.code;
  if (suggestion.code === 'CASH') item.start_price = 1;
  item.showSuggestions = false;
};

const fetchPortfolios = async () => {
  try {
    portfolios.value = (await axios.get(`${API_BASE}/portfolios`)).data;
  } catch {
    alert('获取组合列表失败');
  }
};
const fetchBenchmarks = async () => {
  try {
    benchmarks.value = (await axios.get(`${API_BASE}/benchmarks`)).data;
  } catch {
    benchmarks.value = [
      { code: 'csi300', name: '沪深300' },
      { code: 'sse50', name: '上证50' },
      { code: 'csi500', name: '中证500' },
      { code: 'cash', name: '现金基准' },
    ];
  }
};

const savePortfolio = async () => {
  if (!newPortfolio.name.trim() || !newPortfolio.items.length || newPortfolio.items.some((item) => !item.stock_code)) {
    alert('请填写组合名称和资产代码');
    return;
  }
  if (newPortfolio.items.some((item) => !Number.isFinite(item.shares) || item.shares < 0)) {
    alert('股数必须是非负数字');
    return;
  }
  const wasEditing = Boolean(editingId.value);
  loading.value = true;
  try {
    if (editingId.value) {
      await axios.put(`${API_BASE}/portfolios/${editingId.value}`, newPortfolio);
    } else {
      await axios.post(`${API_BASE}/portfolios`, newPortfolio);
    }
    resetForm();
    await fetchPortfolios();
    alert(wasEditing ? '修改成功' : '保存成功');
  } catch (error) {
    alert(error.response?.data?.detail || '保存失败');
  } finally {
    loading.value = false;
  }
};
const editPortfolio = (portfolio) => {
  editingId.value = portfolio.id;
  newPortfolio.name = portfolio.name;
  newPortfolio.items = portfolio.items.map((savedItem) => {
    const item = reactive({
      ...emptyItem(),
      stock_code: savedItem.stock_code,
      shares: savedItem.shares,
      start_price: savedItem.start_price,
    });
    axios.get(`${API_BASE}/stocks/search`, { params: { keyword: savedItem.stock_code } }).then((response) => {
      const found = response.data.find((stock) => stock.code === savedItem.stock_code);
      if (found) item.stock_name = found.name;
    });
    return item;
  });
};
const deletePortfolio = async (id) => {
  if (!confirm('确定要删除这个组合吗？')) return;
  loading.value = true;
  try {
    await axios.delete(`${API_BASE}/portfolios/${id}`);
    if (editingId.value === id) resetForm();
    selectedIds.value = selectedIds.value.filter((selectedId) => selectedId !== id);
    await fetchPortfolios();
  } catch {
    alert('删除失败');
  } finally {
    loading.value = false;
  }
};
const resetForm = () => {
  editingId.value = null;
  newPortfolio.name = '';
  newPortfolio.items = [emptyItem()];
};

const fetchComparison = async () => {
  if (startDate.value > endDate.value) {
    alert('结束日期不能早于起始日期');
    return;
  }
  loading.value = true;
  try {
    const response = await axios.post(`${API_BASE}/compare`, {
      portfolio_ids: selectedIds.value,
      start_date: startDate.value.replaceAll('-', ''),
      end_date: endDate.value.replaceAll('-', ''),
      benchmark_codes: selectedBenchmarkCodes.value,
    });
    comparisonData.value = response.data;
    if (!response.data.series?.length) {
      alert(response.data.warnings?.join('；') || '所选区间没有可用数据');
      return;
    }
    await nextTick();
    renderCharts();
  } catch (error) {
    alert(error.response?.data?.detail || '获取对比数据失败');
  } finally {
    loading.value = false;
  }
};

const formatPercent = (value, showSign = true) => {
  const number = Number(value || 0) * 100;
  return `${showSign && number > 0 ? '+' : ''}${number.toFixed(2)}%`;
};
const formatMoney = (value) => `¥${Number(value || 0).toLocaleString('zh-CN', { maximumFractionDigits: 2 })}`;
const returnClass = (value) => (Number(value) >= 0 ? 'up' : 'down');

const renderCharts = () => {
  if (!comparisonData.value || !chartRef.value || !drawdownChartRef.value) return;
  if (!wealthChart) wealthChart = echarts.init(chartRef.value);
  if (!drawdownChart) drawdownChart = echarts.init(drawdownChartRef.value);
  const data = comparisonData.value;
  const isNav = displayMode.value === 'nav';
  const colors = ['#2563eb', '#dc2626', '#059669', '#7c3aed', '#ea580c', '#0891b2', '#64748b'];

  wealthChart.setOption({
    color: colors,
    animationDuration: 400,
    tooltip: {
      trigger: 'axis',
      formatter: (params) => {
        const lines = [`<strong>${params[0]?.axisValue || ''}</strong>`];
        params.forEach((item) => {
          const formatted = isNav ? Number(item.value).toFixed(2) : formatMoney(item.value);
          lines.push(`${item.marker}${item.seriesName}: ${formatted}`);
        });
        return lines.join('<br/>');
      },
    },
    legend: { bottom: 0, type: 'scroll' },
    grid: { left: 24, right: 24, top: 24, bottom: 52, containLabel: true },
    xAxis: { type: 'category', boundaryGap: false, data: data.xAxis },
    yAxis: {
      type: 'value',
      name: isNav ? '净值' : '总财富（元）',
      scale: true,
      axisLabel: {
        formatter: (value) => (isNav ? Number(value).toFixed(0) : Number(value).toLocaleString('zh-CN')),
      },
    },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 24 }],
    series: data.series.map((series) => ({
      name: series.name,
      type: 'line',
      showSymbol: false,
      smooth: false,
      lineStyle: { width: series.kind === 'benchmark' ? 2 : 3, type: series.kind === 'benchmark' ? 'dashed' : 'solid' },
      data: isNav ? series.nav : series.values,
    })),
  }, true);

  drawdownChart.setOption({
    color: colors,
    tooltip: {
      trigger: 'axis',
      valueFormatter: (value) => `${Number(value).toFixed(2)}%`,
    },
    legend: { bottom: 0, type: 'scroll' },
    grid: { left: 24, right: 24, top: 16, bottom: 42, containLabel: true },
    xAxis: { type: 'category', boundaryGap: false, data: data.xAxis },
    yAxis: { type: 'value', max: 0, axisLabel: { formatter: '{value}%' } },
    series: data.series.map((series) => ({
      name: series.name,
      type: 'line',
      showSymbol: false,
      lineStyle: { width: 2 },
      areaStyle: { opacity: 0.08 },
      data: series.drawdown,
    })),
  }, true);
};

const handleResize = () => {
  wealthChart?.resize();
  drawdownChart?.resize();
};
watch(displayMode, () => nextTick(renderCharts));
onMounted(() => {
  fetchPortfolios();
  fetchBenchmarks();
  window.addEventListener('resize', handleResize);
});
onUnmounted(() => {
  window.removeEventListener('resize', handleResize);
  wealthChart?.dispose();
  drawdownChart?.dispose();
});
</script>

<style scoped>
.container {
  max-width: 1500px;
  margin: 0 auto;
  padding: 28px 24px 64px;
}

.page-header {
  margin-bottom: 24px;
}

.page-header h1 {
  margin: 0 0 6px;
  font-size: 32px;
  font-weight: 700;
  letter-spacing: -0.03em;
}

.page-header p,
.section-heading p,
.chart-toolbar p {
  color: #64748b;
  margin: 0;
}

.content {
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.config-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 20px;
}

.card {
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 14px;
  padding: 22px;
  box-shadow: 0 8px 28px rgba(15, 23, 42, 0.06);
  box-sizing: border-box;
}

.config-panel .card {
  height: 100%;
}

h2,
h3 {
  margin-top: 0;
}

.form-group,
.date-input-group {
  margin-bottom: 14px;
}

.form-group label,
.date-input-group label,
.control-label {
  display: block;
  margin-bottom: 6px;
  font-weight: 600;
  color: #334155;
}

input {
  width: 100%;
  padding: 9px 10px;
  border: 1px solid #d7dce3;
  border-radius: 7px;
  box-sizing: border-box;
  background: #fff;
  color: #0f172a;
}

input:focus {
  border-color: #3b82f6;
  outline: 3px solid rgba(59, 130, 246, 0.12);
}

.stock-item-form-container {
  margin-bottom: 10px;
}

.stock-item-form {
  display: grid;
  grid-template-columns: 2fr 1fr 1fr auto;
  gap: 8px;
  align-items: center;
}

.autocomplete-wrapper {
  position: relative;
}

.stock-code-name-row {
  display: flex;
  align-items: center;
  gap: 5px;
  border: 1px solid #d7dce3;
  border-radius: 7px;
  padding-left: 8px;
}

.stock-code-name-row input {
  border: 0;
}

.stock-code-name-row input:focus {
  outline: 0;
}

.stock-name-label {
  padding: 2px 6px;
  border-radius: 4px;
  background: #eff6ff;
  color: #2563eb;
  font-size: 12px;
  white-space: nowrap;
}

.suggestions-list {
  position: absolute;
  inset: calc(100% + 2px) 0 auto;
  z-index: 20;
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid #d7dce3;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 12px 25px rgba(15, 23, 42, 0.14);
}

.suggestion-item {
  display: flex;
  justify-content: space-between;
  padding: 9px 11px;
  cursor: pointer;
}

.suggestion-item:hover {
  background: #f8fafc;
}

.s-code {
  color: #2563eb;
  font-weight: 600;
}

.s-name {
  color: #64748b;
}

.form-help {
  margin: 7px 0 12px;
  color: #64748b;
  font-size: 12px;
  line-height: 1.55;
}

button {
  font: inherit;
}

.btn-primary,
.btn-secondary {
  border-radius: 8px;
  padding: 9px 16px;
  cursor: pointer;
  font-weight: 600;
}

.btn-primary {
  border: 1px solid #2563eb;
  background: #2563eb;
  color: #fff;
}

.btn-primary:disabled {
  border-color: #94a3b8;
  background: #94a3b8;
  cursor: not-allowed;
}

.btn-secondary {
  width: 100%;
  border: 1px solid #d7dce3;
  background: #f8fafc;
  color: #334155;
}

.btn-remove {
  width: 30px;
  height: 30px;
  border: 0;
  border-radius: 50%;
  background: #fee2e2;
  color: #dc2626;
  cursor: pointer;
}

.form-actions {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 12px;
}

.btn-text,
.btn-icon {
  border: 0;
  background: transparent;
  cursor: pointer;
}

.btn-text {
  color: #64748b;
}

.portfolio-list-card {
  display: flex;
  flex-direction: column;
}

.portfolio-items-container {
  min-height: 110px;
  max-height: 190px;
  overflow-y: auto;
  padding-right: 4px;
}

.portfolio-item-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px;
  border-radius: 8px;
}

.portfolio-item-row:hover {
  background: #f8fafc;
}

.portfolio-checkbox,
.benchmark-option {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}

.portfolio-checkbox input,
.benchmark-option input {
  width: auto;
}

.portfolio-actions {
  display: flex;
}

.btn-icon {
  padding: 4px;
}

.empty-state {
  padding: 26px 8px;
  color: #94a3b8;
  text-align: center;
}

.benchmark-group,
.compare-controls {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid #e5e7eb;
}

.benchmark-options {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
}

.benchmark-option {
  font-size: 14px;
  color: #334155;
}

.date-range {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.compare-btn {
  width: 100%;
}

.warning-panel {
  display: flex;
  gap: 10px;
  padding: 13px 16px;
  border: 1px solid #fde68a;
  border-radius: 10px;
  background: #fffbeb;
  color: #92400e;
  font-size: 14px;
}

.section-heading {
  display: flex;
  justify-content: space-between;
  margin-bottom: 12px;
}

.section-heading h2,
.chart-toolbar h2 {
  margin-bottom: 4px;
  font-size: 21px;
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 14px;
}

.metric-card {
  padding: 18px;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  background: #fff;
}

.metric-card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.metric-card-header h3 {
  margin: 0;
}

.kind-tag {
  padding: 3px 7px;
  border-radius: 999px;
  font-size: 12px;
}

.kind-tag.portfolio {
  background: #dbeafe;
  color: #1d4ed8;
}

.kind-tag.benchmark {
  background: #f1f5f9;
  color: #475569;
}

.metric-values {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 15px;
}

.metric-values div {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.metric-values span {
  color: #64748b;
  font-size: 12px;
}

.metric-values strong {
  font-size: 19px;
}

.up {
  color: #dc2626;
}

.down {
  color: #059669;
}

.metric-footer {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid #eef2f7;
  color: #64748b;
  font-size: 12px;
}

.chart-card {
  height: auto;
}

.chart-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.segmented-control {
  display: flex;
  padding: 3px;
  border-radius: 9px;
  background: #f1f5f9;
}

.segmented-control button {
  padding: 7px 11px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: #64748b;
  cursor: pointer;
}

.segmented-control button.active {
  background: #fff;
  color: #0f172a;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.12);
}

.main-chart {
  width: 100%;
  height: 480px;
}

.drawdown-chart {
  width: 100%;
  height: 300px;
}

@media (max-width: 900px) {
  .config-row {
    grid-template-columns: 1fr;
  }

  .stock-item-form {
    grid-template-columns: 1fr 1fr;
  }

  .stock-item-form .autocomplete-wrapper {
    grid-column: 1 / -1;
  }

  .chart-toolbar {
    align-items: flex-start;
    flex-direction: column;
  }
}

@media (max-width: 560px) {
  .container {
    padding: 20px 12px 40px;
  }

  .date-range,
  .metric-values {
    grid-template-columns: 1fr;
  }
}
</style>
