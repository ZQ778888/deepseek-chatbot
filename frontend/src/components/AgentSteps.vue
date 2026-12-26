<script setup>
import { computed } from 'vue'

const props = defineProps({
  steps: {
    type: Array,
    default: () => [],
  },
  sources: {
    type: Array,
    default: () => [],
  },
})

function isSafeUrl(value) {
  return typeof value === 'string' && /^https?:\/\//i.test(value)
}

const safeSources = computed(() =>
  props.sources.filter((source) => source && isSafeUrl(source.url)),
)

function hostOf(value) {
  try {
    return new URL(value).hostname.replace(/^www\./, '')
  } catch {
    return value
  }
}
</script>

<template>
  <section class="agent-steps" aria-label="Agent 搜索步骤与来源">
    <header class="agent-heading">
      <div class="agent-title">
        <span class="spark" aria-hidden="true">✦</span>
        <div>
          <p class="eyebrow">Research trail</p>
          <h3>Agent 研究轨迹</h3>
        </div>
      </div>
      <div class="agent-counts" aria-label="Agent 统计">
        <span>{{ steps.length }} 次搜索</span>
        <span>{{ safeSources.length }} 个来源</span>
      </div>
    </header>

    <ol v-if="steps.length" class="step-list">
      <li v-for="(step, index) in steps" :key="`${index}-${step.query}`">
        <span class="step-number">{{ String(index + 1).padStart(2, '0') }}</span>
        <div class="step-copy">
          <strong>{{ step.query }}</strong>
          <small>search_web · 返回 {{ step.count }} 条结果</small>
        </div>
      </li>
    </ol>

    <div v-if="safeSources.length" class="source-list">
      <a
        v-for="(source, index) in safeSources"
        :key="`${index}-${source.url}`"
        :href="source.url"
        target="_blank"
        rel="noopener noreferrer"
        class="source-card"
      >
        <span class="source-index">{{ index + 1 }}</span>
        <span class="source-copy">
          <strong>{{ source.title || hostOf(source.url) }}</strong>
          <small>{{ hostOf(source.url) }} ↗</small>
        </span>
      </a>
    </div>
    <p v-else class="no-sources">本轮没有可展示的来源链接。</p>
  </section>
</template>

<style scoped>
.agent-steps {
  flex: 0 0 auto;
  max-height: 228px;
  overflow-y: auto;
  margin: 0 22px 10px;
  padding: 15px 17px;
  border: 1px solid #dce5fb;
  border-radius: 18px;
  background:
    radial-gradient(circle at 100% 0%, rgba(109, 142, 255, 0.13), transparent 14rem),
    #f7f9ff;
  box-shadow: 0 6px 20px rgba(49, 86, 217, 0.055);
  animation: fade-up 220ms ease both;
  scrollbar-width: thin;
}

.agent-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 11px;
}

.agent-title {
  display: flex;
  align-items: center;
  gap: 10px;
}

.spark {
  width: 31px;
  height: 31px;
  display: grid;
  place-items: center;
  border-radius: 10px;
  color: #fff;
  font-size: 15px;
  background: linear-gradient(145deg, #6d8fff, #3857cf);
  box-shadow: 0 5px 12px rgba(49, 86, 217, 0.21);
}

.eyebrow {
  margin: 0 0 1px;
  color: #8c9abb;
  font-size: 9px;
  font-weight: 750;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}

h3 {
  margin: 0;
  color: var(--ink-soft);
  font-family: var(--font-display);
  font-size: 15px;
}

.agent-counts {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 5px;
}

.agent-counts span {
  padding: 3px 8px;
  border: 1px solid #dce4f7;
  border-radius: 999px;
  color: #65779f;
  font-size: 10px;
  background: rgba(255, 255, 255, 0.72);
}

.step-list {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin: 0 0 10px;
  padding: 0;
  list-style: none;
}

.step-list li {
  min-width: 180px;
  flex: 1 1 220px;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 7px 10px;
  border: 1px solid #dfe6f7;
  border-radius: 11px;
  background: rgba(255, 255, 255, 0.72);
}

.step-number {
  color: #9caac8;
  font-family: ui-monospace, 'Cascadia Code', Consolas, monospace;
  font-size: 10px;
}

.step-copy {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.step-copy strong {
  overflow: hidden;
  color: #435477;
  font-size: 11.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.step-copy small {
  color: #8a98b4;
  font-size: 10px;
}

.source-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
  gap: 7px;
}

.source-card {
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 9px;
  border: 1px solid #dce4f6;
  border-radius: 11px;
  color: inherit;
  text-decoration: none;
  background: rgba(255, 255, 255, 0.76);
  transition: border-color 150ms ease, transform 150ms ease, box-shadow 150ms ease;
}

.source-card:hover {
  transform: translateY(-1px);
  border-color: #b9c9f4;
  box-shadow: 0 5px 14px rgba(49, 86, 217, 0.08);
}

.source-index {
  width: 21px;
  height: 21px;
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  border-radius: 7px;
  color: var(--accent-strong);
  font-family: ui-monospace, 'Cascadia Code', Consolas, monospace;
  font-size: 10px;
  font-weight: 700;
  background: #eaf0ff;
}

.source-copy {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.source-copy strong {
  overflow: hidden;
  color: #405176;
  font-size: 11px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.source-copy small {
  overflow: hidden;
  color: #91a0be;
  font-size: 9.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.no-sources {
  margin: 0;
  color: #8a98b4;
  font-size: 11px;
}

@media (max-width: 620px) {
  .agent-steps {
    margin: 0 12px 8px;
    max-height: 190px;
    padding: 12px;
  }

  .agent-heading {
    align-items: flex-start;
  }
}
</style>
