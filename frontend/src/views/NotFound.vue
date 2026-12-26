<script setup>
import { useRoute } from 'vue-router'
import { RouterLink } from 'vue-router'

const route = useRoute()
</script>

<template>
  <section class="not-found">
    <p class="error-code" aria-hidden="true">404</p>
    <p class="eyebrow">Page not found</p>
    <h1>这个页面走丢了</h1>
    <p class="description">
      没有找到路径
      <code>{{ route.fullPath }}</code>
      对应的页面，它可能已经移动或从未存在。
    </p>
    <div class="actions">
      <RouterLink to="/chat" class="primary-button">回到对话</RouterLink>
      <RouterLink to="/sessions" class="ghost-button">查看会话</RouterLink>
    </div>
  </section>
</template>

<style scoped>
.not-found {
  min-height: calc(100vh - var(--header-height) - 80px);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 44px 20px 70px;
  text-align: center;
}

.error-code {
  margin: 0 0 -10px;
  color: rgba(49, 86, 217, 0.12);
  font-family: var(--font-display);
  font-size: clamp(120px, 24vw, 230px);
  font-weight: 700;
  line-height: 0.9;
  letter-spacing: -0.08em;
  user-select: none;
}

.eyebrow {
  margin: 0 0 8px;
  color: #7d8aa5;
  font-size: 10px;
  font-weight: 750;
  letter-spacing: 0.18em;
  text-transform: uppercase;
}

h1 {
  margin: 0;
  font-family: var(--font-display);
  font-size: clamp(30px, 5vw, 46px);
  letter-spacing: -0.03em;
}

.description {
  max-width: 520px;
  margin: 14px 0 0;
  color: var(--ink-muted);
  font-size: 13px;
  line-height: 1.85;
}

code {
  padding: 2px 7px;
  border: 1px solid #dfe5f1;
  border-radius: 6px;
  color: var(--ink-soft);
  font-family: ui-monospace, 'Cascadia Code', Consolas, monospace;
  font-size: 11.5px;
  background: rgba(255, 255, 255, 0.7);
  overflow-wrap: anywhere;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  margin-top: 24px;
}

.actions a {
  text-decoration: none;
}
</style>
