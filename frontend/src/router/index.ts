import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import PlateWorkbench from '@/views/PlateWorkbench.vue'
import RestoreDashboard from '@/views/RestoreDashboard.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/dashboard', name: 'dashboard', component: RestoreDashboard },
    { path: '/plate-workbench', name: 'plate-workbench', component: PlateWorkbench },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
