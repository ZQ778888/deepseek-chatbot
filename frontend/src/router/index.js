import { createRouter, createWebHistory } from 'vue-router'

import ChatView from '../views/ChatView.vue'
import NotFound from '../views/NotFound.vue'
import SessionsView from '../views/SessionsView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', redirect: '/chat' },
    {
      path: '/chat/:sessionId?',
      name: 'chat',
      component: ChatView,
    },
    {
      path: '/sessions',
      name: 'sessions',
      component: SessionsView,
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      component: NotFound,
    },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

export default router
