<script setup>
import { RouterLink, RouterView } from 'vue-router'
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="header-inner">
        <RouterLink to="/chat" class="brand" aria-label="DeepSeek 聊天机器人首页">
          <span class="brand-mark" aria-hidden="true">D</span>
          <span class="brand-copy">
            <strong>DeepSeek</strong>
            <small>聊天机器人</small>
          </span>
        </RouterLink>

        <nav class="main-nav" aria-label="主要导航">
          <RouterLink to="/chat" class="nav-link">对话</RouterLink>
          <RouterLink to="/sessions" class="nav-link">会话管理</RouterLink>
        </nav>
      </div>
    </header>

    <main class="app-main">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
}

.app-header {
  position: sticky;
  top: 0;
  z-index: 20;
  height: var(--header-height);
  border-bottom: 1px solid rgba(23, 34, 59, 0.08);
  background: rgba(250, 249, 246, 0.88);
  backdrop-filter: blur(18px);
}

.header-inner {
  width: min(1420px, 100%);
  height: 100%;
  margin: 0 auto;
  padding: 0 28px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: 11px;
  color: var(--ink);
  text-decoration: none;
}

.brand-mark {
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  border-radius: 12px;
  color: #fff;
  font-family: Georgia, 'Times New Roman', serif;
  font-size: 22px;
  font-weight: 700;
  background: linear-gradient(145deg, #5f86ff 0%, #2d4ed8 55%, #1b2a68 100%);
  box-shadow: 0 8px 18px rgba(49, 86, 217, 0.28);
}

.brand-copy {
  display: flex;
  flex-direction: column;
  line-height: 1.05;
}

.brand-copy strong {
  font-family: Georgia, 'Times New Roman', serif;
  font-size: 18px;
  letter-spacing: -0.02em;
}

.brand-copy small {
  margin-top: 4px;
  color: var(--ink-muted);
  font-size: 11px;
  letter-spacing: 0.16em;
}

.main-nav {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px;
  border-radius: 999px;
  background: rgba(23, 34, 59, 0.05);
}

.nav-link {
  padding: 8px 17px;
  border-radius: 999px;
  color: var(--ink-muted);
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
  transition: color 160ms ease, background 160ms ease, box-shadow 160ms ease;
}

.nav-link:hover {
  color: var(--ink);
}

.nav-link.router-link-active {
  color: var(--ink);
  background: #fff;
  box-shadow: 0 3px 12px rgba(23, 34, 59, 0.08);
}

.app-main {
  width: min(1420px, 100%);
  margin: 0 auto;
  padding: 22px 28px 20px;
}

@media (max-width: 720px) {
  .header-inner {
    padding: 0 16px;
  }

  .brand-copy small {
    display: none;
  }

  .nav-link {
    padding: 7px 12px;
  }

  .app-main {
    padding: 14px 12px 16px;
  }
}
</style>
