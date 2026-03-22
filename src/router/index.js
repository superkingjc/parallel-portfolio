import { createRouter, createWebHistory } from 'vue-router';
import PortfolioCompare from '../views/PortfolioCompare.vue';
import MarketStats from '../views/MarketStats.vue';

const routes = [
  {
    path: '/',
    name: 'PortfolioCompare',
    component: PortfolioCompare
  },
  {
    path: '/market-stats',
    name: 'MarketStats',
    component: MarketStats
  }
];

const router = createRouter({
  history: createWebHistory(),
  routes
});

export default router;
