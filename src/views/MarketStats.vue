<template>
  <div class="market-stats">
    <div class="stats-header">
      <h2>全市场统计 ({{ selectedYear }}{{ selectedMonth > 0 ? `-${selectedMonth.toString().padStart(2, '0')}` : '' }})</h2>
      <div class="filters">
        <div class="filter-item">
          <label>日期</label>
          <select v-model="selectedYear" @change="fetchStats">
            <option v-for="year in years" :key="year" :value="year">{{ year }}</option>
          </select>
          <select v-model="selectedMonth" @change="fetchStats" style="margin-left: 8px;">
            <option :value="0">全年</option>
            <option v-for="m in 12" :key="m" :value="m">{{ m }}月</option>
          </select>
        </div>
        <div class="filter-item">
          <label>类型</label>
          <select v-model="selectedType" @change="fetchStats">
            <option value="all">全部A股</option>
            <option value="large">大盘股 (前300)</option>
            <option value="mid">中盘股 (301-800)</option>
            <option value="small">小盘股 (801-2000)</option>
            <option value="micro">微盘股 (2001+)</option>
          </select>
        </div>
        <div class="filter-item">
          <label>加权</label>
          <select v-model="isWeighted" @change="fetchStats">
            <option :value="true">按市值加权</option>
            <option :value="false">不加权 (等权)</option>
          </select>
        </div>
      </div>
    </div>

    <div v-if="loading" class="loading">加载中...</div>
    <div v-if="!loading && stats" :class="['data-basis', stats.includes_dividends ? 'complete' : 'warning']">
      <strong>{{ stats.includes_dividends ? '含分红总收益口径' : '旧复权行情兼容口径' }}</strong>
      <span v-if="stats.data_warning">{{ stats.data_warning }}</span>
      <span v-else>使用不复权价格，税前现金分红计入现金，送转股同步调整股数。</span>
    </div>
    
    <!-- 使用 v-show 替代 v-if 以保持图表容器 DOM 存在 -->
    <div v-show="!loading && stats" class="stats-container">
      <div class="metrics-grid">
        <div class="metric-card">
          <div class="label">{{ isWeighted ? '加权平均收益率' : '平均收益率 (等权)' }}</div>
          <div class="value" :class="(stats?.avg_return || 0) >= 0 ? 'up' : 'down'">
            {{ ((stats?.avg_return || 0) * 100).toFixed(2) }}%
          </div>
        </div>
        <div class="metric-card">
          <div class="label">{{ isWeighted ? '加权中位数收益率' : '中位数收益率 (等权)' }}</div>
          <div class="value" :class="(stats?.median_return || 0) >= 0 ? 'up' : 'down'">
            {{ ((stats?.median_return || 0) * 100).toFixed(2) }}%
          </div>
        </div>
        <div class="metric-card">
          <div class="label">总统计家数</div>
          <div class="value">{{ stats?.total_count || 0 }}</div>
        </div>
      </div>

      <div class="charts-row">
        <div class="chart-card">
          <h3>涨跌分布 (家)</h3>
          <div ref="pieChartRef" class="chart-dom"></div>
        </div>
        <div class="summary-card">
          <div class="summary-item">
            <span class="label">上涨：</span>
            <span class="value up">{{ stats?.up_count || 0 }} 家</span>
          </div>
          <div class="summary-item">
            <span class="label">下跌：</span>
            <span class="value down">{{ stats?.down_count || 0 }} 家</span>
          </div>
          <div class="summary-item">
            <span class="label">平盘：</span>
            <span class="value">{{ stats?.flat_count || 0 }} 家</span>
          </div>
          <div class="summary-item">
            <span class="label">最小市值：</span>
            <span class="value">{{ ((stats?.min_market_cap || 0) / 100000000).toFixed(2) }} 亿</span>
          </div>
          <div class="summary-item">
            <span class="label">最大市值：</span>
            <span class="value">{{ ((stats?.max_market_cap || 0) / 100000000).toFixed(2) }} 亿</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, nextTick } from 'vue';
import axios from 'axios';
import * as echarts from 'echarts';

const API_BASE = import.meta.env.VITE_API_BASE;
const currentYear = new Date().getFullYear();
const selectedYear = ref(currentYear);
const selectedMonth = ref(0);
const selectedType = ref('all');
const isWeighted = ref(true);

// 1. 动态生成年份列表（从 2010 到今年，倒序排列）
const years = ref([]);
for (let y = currentYear; y >= 2010; y--) {
  years.value.push(y);
}

const loading = ref(false);
const stats = ref(null);
const pieChartRef = ref(null);
let pieChart = null;
let resizeObserver = null;

const fetchStats = async () => {
  loading.value = true;
  try {
    const res = await axios.get(`${API_BASE}/market/stats`, {
      params: { 
        year: selectedYear.value,
        month: selectedMonth.value,
        stock_type: selectedType.value,
        weighted: isWeighted.value
      }
    });
    stats.value = res.data;
  } catch (err) {
    console.error('获取统计数据失败', err);
    alert('获取统计数据失败');
  } finally {
    loading.value = false;
  }
  // 等 loading 关闭、图表容器恢复可见后再初始化 ECharts。
  await nextTick();
  if (stats.value) renderChart();
};

const renderChart = () => {
  if (!stats.value || !pieChartRef.value) return;
  
  // 如果实例不存在则初始化
  if (!pieChart) {
    pieChart = echarts.init(pieChartRef.value);
  }

  const option = {
    tooltip: {
      trigger: 'item',
      formatter: '{b}: {c} ({d}%)'
    },
    legend: {
      bottom: '0',
      left: 'center'
    },
    color: ['#ff4d4f', '#52c41a', '#909399'],
    series: [
      {
        name: '涨跌分布',
        type: 'pie',
        radius: ['40%', '65%'],
        avoidLabelOverlap: false,
        itemStyle: {
          borderRadius: 10,
          borderColor: '#fff',
          borderWidth: 2
        },
        label: {
          show: false,
          position: 'center'
        },
        emphasis: {
          label: {
            show: true,
            fontSize: 20,
            fontWeight: 'bold'
          }
        },
        labelLine: {
          show: false
        },
        center: ['50%', '50%'],
        data: [
          { value: stats.value.up_count, name: '上涨' },
          { value: stats.value.down_count, name: '下跌' },
          { value: stats.value.flat_count, name: '平盘' }
        ]
      }
    ]
  };
  pieChart.setOption(option);
  // 强制调用 resize 确保在各种布局下都能正确显示大小
  nextTick(() => {
    if (pieChart) {
      pieChart.resize();
    }
  });
  // 双重保险：在 100ms 后再次触发，解决复杂的 CSS 渲染延迟
  setTimeout(() => {
    if (pieChart) {
      pieChart.resize();
    }
  }, 100);
};

const handleResize = () => {
  pieChart?.resize();
};

onMounted(() => {
  fetchStats();
  window.addEventListener('resize', handleResize);
  
  // 3. 使用 ResizeObserver 监听容器尺寸变化
  if (pieChartRef.value) {
    resizeObserver = new ResizeObserver(() => {
      if (pieChart) {
        pieChart.resize();
      }
    });
    resizeObserver.observe(pieChartRef.value);
  }
});

onUnmounted(() => {
  window.removeEventListener('resize', handleResize);
  if (resizeObserver) {
    resizeObserver.disconnect();
  }
  pieChart?.dispose();
});
</script>

<style scoped>
.market-stats {
  padding: 20px;
}

.data-basis {
  display: flex;
  gap: 10px;
  margin: 14px 0;
  padding: 12px 14px;
  border-radius: 8px;
  font-size: 13px;
}

.data-basis.complete {
  border: 1px solid #a7f3d0;
  background: #ecfdf5;
  color: #065f46;
}

.data-basis.warning {
  border: 1px solid #fde68a;
  background: #fffbeb;
  color: #92400e;
}

.stats-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
}

.filters {
  display: flex;
  gap: 20px;
}

.filter-item {
  display: flex;
  align-items: center;
}

.filter-item label {
  margin-right: 8px;
  font-weight: 500;
}

.filter-item select {
  padding: 8px 12px;
  border-radius: 4px;
  border: 1px solid #ddd;
  font-size: 16px;
  background-color: #fff;
  cursor: pointer;
}

.filter-item select:focus {
  border-color: #409eff;
  outline: none;
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 20px;
  margin-bottom: 30px;
}

.metric-card {
  background: #fff;
  padding: 24px;
  border-radius: 8px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.05);
  text-align: center;
}

.metric-card .label {
  color: #909399;
  font-size: 14px;
  margin-bottom: 8px;
}

.metric-card .value {
  font-size: 32px;
  font-weight: bold;
}

.value.up { color: #ff4d4f; }
.value.down { color: #52c41a; }

.charts-row {
  display: flex;
  flex-direction: row;
  gap: 20px;
  width: 100%;
  min-height: 500px; /* 确保行有足够高度 */
  align-items: stretch;
}

.chart-card {
  flex: 2; /* 占据 2/3 宽度 */
  background: #fff;
  padding: 24px;
  border-radius: 8px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.05);
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.summary-card {
  flex: 1; /* 占据 1/3 宽度 */
  background: #fff;
  padding: 24px;
  border-radius: 8px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.05);
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.chart-card h3 {
  margin-top: 0;
  margin-bottom: 20px;
}

.chart-dom {
  height: 500px; /* 增加固定高度以防塌陷 */
  width: 100%;
  min-width: 300px; /* 确保有最小宽度 */
}

.summary-card {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 20px;
}

.summary-item {
  display: flex;
  justify-content: space-between;
  font-size: 18px;
  padding: 10px 0;
  border-bottom: 1px solid #f0f0f0;
}

.summary-item .value {
  font-weight: bold;
}

.loading {
  text-align: center;
  padding: 50px;
  font-size: 18px;
  color: #909399;
}
</style>
