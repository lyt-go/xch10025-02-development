import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import CrossLinks from '@/views/CrossLinks.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import EvidenceBooklet from '@/views/EvidenceBooklet.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/cross-links', name: 'crossLinks', component: CrossLinks },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
    { path: '/research_output/:id/evidence', name: 'evidenceBooklet', component: EvidenceBooklet },
  ],
})

export default router