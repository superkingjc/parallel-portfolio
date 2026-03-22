<template>
  <div class="container">
    <header>
      <h1>平行时空投资组合对比</h1>
    </header>

    <main class="content">
      <!-- 上部：配置区（左右排列） -->
      <div class="config-row">
        <!-- 左侧：新增/编辑投资组合 -->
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
                        placeholder="代码/名称 (如 000001)" 
                      />
                    </div>
                    <div v-if="item.showSuggestions && item.suggestions.length" class="suggestions-list">
                      <div 
                        v-for="s in item.suggestions" 
                        :key="s.code" 
                        @mousedown="selectSuggestion(index, s)"
                        class="suggestion-item"
                      >
                        <span class="s-code">{{ s.code }}</span>
                        <span class="s-name">{{ s.name }}</span>
                      </div>
                    </div>
                  </div>
                  <input v-model.number="item.shares" type="number" placeholder="股数" />
                  <input v-model.number="item.start_price" type="number" step="0.01" placeholder="初始价格" />
                  <button @click="removeStock(index)" class="btn-remove">×</button>
                </div>
              </div>
            </div>
            <button @click="addStock" class="btn-secondary">添加股票</button>
            <div class="form-actions">
              <button @click="savePortfolio" class="btn-primary" :disabled="loading">
                {{ editingId ? '保存修改' : '保存组合' }}
              </button>
              <button v-if="editingId" @click="resetForm" class="btn-text">取消</button>
            </div>
          </div>
        </section>

        <!-- 右侧：现有组合列表 -->
        <section class="config-panel">
          <div class="card portfolio-list-card">
            <h3>现有组合 (勾选对比)</h3>
            <div class="portfolio-items-container">
              <div v-for="p in portfolios" :key="p.id" class="portfolio-item-row">
                <div class="portfolio-checkbox">
                  <input type="checkbox" :id="'p-' + p.id" :value="p.id" v-model="selectedIds" />
                  <label :for="'p-' + p.id">{{ p.name }} ({{ p.items.length }}只股票)</label>
                </div>
                <div class="portfolio-actions">
                  <button @click="editPortfolio(p)" class="btn-icon" title="编辑">✏️</button>
                  <button @click="deletePortfolio(p.id)" class="btn-icon btn-icon-danger" title="删除">🗑️</button>
                </div>
              </div>
            </div>
            <div class="compare-controls">
              <div class="date-input-group">
                <label>起始日期</label>
                <input type="date" v-model="startDate" />
              </div>
              <button @click="fetchComparison" class="btn-primary compare-btn" :disabled="loading || selectedIds.length === 0">
                开始对比
              </button>
            </div>
          </div>
        </section>
      </div>

      <!-- 下部：图表展示区（独占一行） -->
      <section class="chart-panel">
        <div class="card chart-container">
          <div v-if="loading" class="loading-overlay">加载中...</div>
          <div ref="chartRef" class="echarts-dom"></div>
        </div>
      </section>
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted, reactive } from 'vue';
import * as echarts from 'echarts';
import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_BASE;

const chartRef = ref(null);
let myChart = null;
const loading = ref(false);
const portfolios = ref([]);
const selectedIds = ref([]);
const startDate = ref('2026-03-11');
const editingId = ref(null);

const newPortfolio = reactive({
  name: '',
  items: [{ stock_code: '', stock_name: '', shares: 100, start_price: 0, suggestions: [], showSuggestions: false }]
});

const addStock = () => {
  newPortfolio.items.push({ stock_code: '', stock_name: '', shares: 100, start_price: 0, suggestions: [], showSuggestions: false });
};

const onStockInput = async (index) => {
  const item = newPortfolio.items[index];
  const val = item.stock_code;
  if (!val || val.length < 2) {
    item.suggestions = [];
    return;
  }
  try {
    const res = await axios.get(`${API_BASE}/stocks/search`, { params: { keyword: val } });
    item.suggestions = res.data;
    item.showSuggestions = true;
  } catch (err) {
    console.error('搜索失败', err);
  }
};

const onStockFocus = (index) => {
  const item = newPortfolio.items[index];
  if (item.suggestions.length) {
    item.showSuggestions = true;
  }
};

const onStockBlur = (index) => {
  // 延迟隐藏，以便点击建议项时能触发 mousedown
  setTimeout(() => {
    newPortfolio.items[index].showSuggestions = false;
  }, 200);
};

const selectSuggestion = (index, s) => {
  const item = newPortfolio.items[index];
  item.stock_name = s.name;
  
  if (s.code === 'CASH') {
    item.stock_code = 'CASH';
    item.start_price = 1.0;
  } else {
    // 数据库返回的 s.code 现在已经统一带有 sh/sz 前缀，直接使用即可
    item.stock_code = s.code;
  }
  item.showSuggestions = false;
};

const removeStock = (index) => {
  newPortfolio.items.splice(index, 1);
};

const fetchPortfolios = async () => {
  try {
    const res = await axios.get(`${API_BASE}/portfolios`);
    portfolios.value = res.data;
  } catch (err) {
    alert('获取列表失败');
  }
};

const savePortfolio = async () => {
  if (!newPortfolio.name || newPortfolio.items.some(i => !i.stock_code)) {
    alert('请填写完整信息');
    return;
  }
  loading.value = true;
  try {
    if (editingId.value) {
      await axios.put(`${API_BASE}/portfolios/${editingId.value}`, newPortfolio);
    } else {
      await axios.post(`${API_BASE}/portfolios`, newPortfolio);
    }
    resetForm();
    await fetchPortfolios();
    alert(editingId.value ? '修改成功' : '保存成功');
  } catch (err) {
    alert('保存失败');
  } finally {
    loading.value = false;
  }
};

const editPortfolio = (p) => {
  editingId.value = p.id;
  newPortfolio.name = p.name;
  newPortfolio.items = p.items.map(i => {
    // 准备响应式对象
    const item = reactive({
      stock_code: i.stock_code,
      stock_name: '',
      shares: i.shares,
      start_price: i.start_price,
      suggestions: [],
      showSuggestions: false
    });
    // 根据已有代码反查名称
    const searchCode = i.stock_code; // 直接使用带前缀的完整代码
    if (searchCode) {
      axios.get(`${API_BASE}/stocks/search`, { params: { keyword: searchCode } }).then(res => {
        // 后端 search 现在已经针对带前缀的代码进行了优化，这里直接匹配
        const found = res.data.find(s => s.code === searchCode);
        if (found) item.stock_name = found.name;
      });
    }
    return item;
  });
};

const deletePortfolio = async (id) => {
  if (!confirm('确定要删除这个组合吗？')) return;
  loading.value = true;
  try {
    await axios.delete(`${API_BASE}/portfolios/${id}`);
    if (editingId.value === id) resetForm();
    await fetchPortfolios();
    alert('删除成功');
  } catch (err) {
    alert('删除失败');
  } finally {
    loading.value = false;
  }
};

const resetForm = () => {
  editingId.value = null;
  newPortfolio.name = '';
  newPortfolio.items = [{ stock_code: '', stock_name: '', shares: 100, start_price: 0, suggestions: [], showSuggestions: false }];
};

const fetchComparison = async () => {
  if (selectedIds.value.length === 0) return;
  loading.value = true;
  try {
    const dateFormatted = startDate.value.replace(/-/g, '');
    const res = await axios.post(`${API_BASE}/compare`, {
      portfolio_ids: selectedIds.value,
      start_date: dateFormatted
    });
    renderChart(res.data);
  } catch (err) {
    alert('获取对比数据失败');
  } finally {
    loading.value = false;
  }
};

const renderChart = (data) => {
  if (!myChart) {
    myChart = echarts.init(chartRef.value);
  }
  const option = {
    title: { text: '投资组合市值走势对比', left: 'center' },
    tooltip: {
      trigger: 'axis',
      formatter: function (params) {
        let res = `<b>${params[0].name}</b><br/>`;
        params.forEach(item => {
          // 找到该系列的起始值（基准数据是起始日期）
          const seriesObj = data.series.find(s => s.name === item.seriesName);
          const startVal = seriesObj ? seriesObj.data[0] : null;
          let growthText = '';
          if (startVal && startVal !== 0) {
            const growthRate = ((item.value - startVal) / startVal * 100).toFixed(2);
            growthText = ` (${growthRate > 0 ? '+' : ''}${growthRate}%)`;
          }
          res += `${item.marker} ${item.seriesName}: ¥${item.value.toLocaleString()}${growthText}<br/>`;
        });
        
        if (params.length > 1) {
          // 差额用 2-1
          const diff = params[1].value - params[0].value;
          // 计算差额相对于基准（第一个组合的起始值）的百分比
          const baseSeriesObj = data.series.find(s => s.name === params[0].seriesName);
          const baseStartVal = baseSeriesObj ? baseSeriesObj.data[0] : null;
          let diffPercentText = '';
          if (baseStartVal && baseStartVal !== 0) {
            const diffPercent = (diff / baseStartVal * 100).toFixed(2);
            diffPercentText = ` (${diffPercent > 0 ? '+' : ''}${diffPercent}%)`;
          }
          res += `<hr/>差额 (2-1): ¥${diff.toLocaleString()}${diffPercentText}`;
        }
        return res;
      }
    },
    legend: { data: data.series.map(s => s.name), bottom: 0 },
    grid: { left: '3%', right: '4%', bottom: '10%', containLabel: true },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: data.xAxis
    },
    yAxis: {
      type: 'value',
      name: '总市值 (元)',
      axisLabel: { formatter: (v) => v.toLocaleString() }
    },
    series: data.series.map(s => ({
      name: s.name,
      type: 'line',
      smooth: true,
      showSymbol: false,
      data: s.data
    }))
  };
  myChart.setOption(option, true); // true 表示不合并，完全替换旧数据
};

onMounted(() => {
  fetchPortfolios();
  window.addEventListener('resize', () => myChart?.resize());
});
</script>

<style scoped>
.container {
  max-width: 1600px; /* 增加页面宽度 */
  margin: 0 auto;
  padding: 20px;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}

header h1 {
  text-align: center;
  color: #2c3e50;
  margin-bottom: 30px;
}

.content {
  display: flex;
  flex-direction: column; /* 改为纵向布局，包含行配置和图表 */
  gap: 20px;
}

.config-row {
  display: flex; /* 上方卡片横向排列 */
  gap: 20px;
}

.config-panel {
  flex: 1; /* 平分上方空间 */
}

.chart-panel {
  width: 100%; /* 图表独占一行 */
}

.card {
  background: #fff;
  border-radius: 8px;
  padding: 20px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.1);
  height: 100%; /* 卡片等高 */
  box-sizing: border-box;
}

.portfolio-list-card {
  display: flex;
  flex-direction: column;
}

.portfolio-items-container {
  flex: 1;
  overflow-y: auto;
  max-height: 200px; /* 防止过多组合拉长卡片 */
  margin-bottom: 10px;
}

.form-group {
  margin-bottom: 15px;
}

.form-group label {
  display: block;
  margin-bottom: 5px;
  font-weight: bold;
}

input {
  width: 100%;
  padding: 8px;
  border: 1px solid #ddd;
  border-radius: 4px;
  box-sizing: border-box;
}

.stock-item-form-container {
  margin-bottom: 10px;
}

.stock-item-form {
  display: grid;
  grid-template-columns: 2fr 1fr 1fr auto;
  gap: 8px;
}

.autocomplete-wrapper {
  position: relative;
}

.suggestions-list {
  position: absolute;
  top: 100%;
  left: 0;
  right: 0;
  background: white;
  border: 1px solid #ddd;
  border-top: none;
  border-radius: 0 0 4px 4px;
  z-index: 100;
  max-height: 200px;
  overflow-y: auto;
  box-shadow: 0 4px 6px rgba(0,0,0,0.1);
}

.suggestion-item {
  padding: 8px;
  cursor: pointer;
  display: flex;
  justify-content: space-between;
}

.suggestion-item:hover {
  background-color: #f0f7ff;
}

.s-code {
  color: #409eff;
  font-weight: bold;
}

.s-name {
  color: #606266;
}

.stock-code-name-row {
  display: flex;
  align-items: center;
  gap: 5px;
  background: #fff;
  border: 1px solid #ddd;
  border-radius: 4px;
  padding-left: 8px;
  box-sizing: border-box;
}

.stock-code-name-row input {
  border: none;
  flex: 1;
  padding-left: 0;
}

.stock-code-name-row input:focus {
  outline: none;
}

.stock-name-label {
  background: #ecf5ff;
  color: #409eff;
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 12px;
  white-space: nowrap;
  max-width: 80px;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 现金资产的特殊颜色 */
.stock-item-form-container:has(.stock-name-label:contains("现金")) .stock-name-label {
  background: #f0f9eb;
  color: #67c23a;
}

.btn-primary {
  background: #409eff;
  color: white;
  border: none;
  padding: 10px 20px;
  border-radius: 4px;
  cursor: pointer;
  margin-top: 10px;
}

.compare-btn {
  width: 100%;
}

.compare-btn:disabled {
  background-color: #c8c9cc;
  cursor: not-allowed;
  border-color: #c8c9cc;
}

.btn-secondary {
  background: #f4f4f5;
  color: #606266;
  border: 1px solid #dcdfe6;
  padding: 8px 15px;
  border-radius: 4px;
  cursor: pointer;
  width: 100%;
}

.btn-remove {
  background: #ff4d4f;
  color: white;
  border: none;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  cursor: pointer;
}

.portfolio-checkbox {
  margin: 10px 0;
  display: flex;
  align-items: center;
}

.portfolio-checkbox input {
  width: auto;
  margin-right: 10px;
}

.portfolio-item-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin: 5px 0;
  padding: 5px;
  border-radius: 4px;
}

.portfolio-item-row:hover {
  background-color: #f9f9f9;
}

.portfolio-actions {
  display: flex;
  gap: 5px;
}

.btn-icon {
  background: none;
  border: none;
  cursor: pointer;
  padding: 4px;
  font-size: 16px;
  border-radius: 4px;
  transition: background 0.2s;
}

.btn-icon:hover {
  background: #eee;
}

.btn-icon-danger:hover {
  background: #ffeef0;
}

.form-actions {
  display: flex;
  align-items: center;
  gap: 15px;
}

.btn-text {
  background: none;
  border: none;
  color: #909399;
  cursor: pointer;
  padding: 0;
  margin-top: 10px;
}

.btn-text:hover {
  color: #606266;
}

.compare-controls {
  margin-top: auto;
  padding-top: 20px;
  border-top: 1px solid #eee;
}

.date-input-group {
  margin-bottom: 15px;
}

.date-input-group label {
  display: block;
  margin-bottom: 5px;
  font-weight: bold;
}

.chart-container {
  height: 650px;
  position: relative;
}

.echarts-dom {
  width: 100%;
  height: 100%;
}

.loading-overlay {
  position: absolute;
  top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(255,255,255,0.7);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 10;
}
</style>
