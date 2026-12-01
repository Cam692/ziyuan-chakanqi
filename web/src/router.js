import { createRouter, createWebHistory } from 'vue-router'
import Overview from './views/Overview.vue'
import HostDetail from './views/HostDetail.vue'
import Connectivity from './views/Connectivity.vue'
import Services from './views/Services.vue'
import Alerts from './views/Alerts.vue'
import Hosts from './views/Hosts.vue'
import Report from './views/Report.vue'
import Settings from './views/Settings.vue'
import Wall from './views/Wall.vue'
import Login from './views/Login.vue'
import { loadSession, session } from './session'

const router = createRouter({
  // 跟随构建时的 base，支持部署在 /sysmon/ 这类子路径
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/login', name: 'login', component: Login, meta: { public: true, title: '登录' } },
    { path: '/', name: 'overview', component: Overview, meta: { title: '总览' } },
    { path: '/host', name: 'host', component: HostDetail, meta: { title: '主机详情' } },
    { path: '/connectivity', name: 'connectivity', component: Connectivity, meta: { title: '网络连通性' } },
    { path: '/services', name: 'services', component: Services, meta: { title: '服务可用性' } },
    { path: '/alerts', name: 'alerts', component: Alerts, meta: { title: '告警' } },
    { path: '/hosts', name: 'hosts', component: Hosts, meta: { title: '主机管理' } },
    { path: '/report', name: 'report', component: Report, meta: { title: '报表' } },
    { path: '/settings', name: 'settings', component: Settings, meta: { title: '设置', admin: true } },
    { path: '/wall', name: 'wall', component: Wall, meta: { title: '监控大屏', bare: true } },
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ]
})

router.beforeEach(async (to) => {
  if (to.meta.public) return true
  if (!session.checked) await loadSession()
  if (!session.user) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (to.meta.admin && session.user.role !== 'admin') {
    return { path: '/' }
  }
  return true
})

export default router
