<template>
  <div class="app-container">
    <nav class="main-nav">
      <div class="nav-brand">平行时空投资组合</div>
      <div class="nav-links">
        <router-link to="/" class="nav-item">组合对比</router-link>
        <router-link to="/market-stats" class="nav-item">年度统计</router-link>
      </div>
    </nav>

    <main class="main-content">
      <router-view />
    </main>
  </div>
</template>

<script setup>
</script>

<style>
body {
  margin: 0;
  padding: 0;
  background-color: #f5f7fa;
  color: #2c3e50;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}

.app-container {
  min-height: 100vh;
}

.main-nav {
  background: #fff;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 40px;
  height: 64px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.05);
  position: sticky;
  top: 0;
  z-index: 1000;
}

.nav-brand {
  font-size: 20px;
  font-weight: bold;
  color: #409eff;
}

.nav-links {
  display: flex;
  gap: 30px;
}

.nav-item {
  text-decoration: none;
  color: #606266;
  font-size: 16px;
  font-weight: 500;
  padding: 5px 0;
  border-bottom: 2px solid transparent;
  transition: all 0.3s;
}

.nav-item:hover {
  color: #409eff;
}

.router-link-active {
  color: #409eff;
  border-bottom-color: #409eff;
}

.main-content {
  max-width: 1400px;
  margin: 0 auto;
}
</style>
