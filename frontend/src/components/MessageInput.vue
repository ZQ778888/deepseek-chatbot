<script setup>
import { nextTick, ref, watch } from 'vue'

const props = defineProps({
  modelValue: {
    type: String,
    default: '',
  },
  disabled: {
    type: Boolean,
    default: false,
  },
  placeholder: {
    type: String,
    default: '输入消息…',
  },
})

const emit = defineEmits(['update:modelValue', 'send'])

const textarea = ref(null)

function resize() {
  const element = textarea.value
  if (!element) return
  element.style.height = 'auto'
  element.style.height = `${Math.min(element.scrollHeight, 164)}px`
}

function onInput(event) {
  emit('update:modelValue', event.target.value)
  resize()
}

function submit() {
  const text = props.modelValue.trim()
  if (!text || props.disabled) return
  emit('send', text)
}

function onKeydown(event) {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return
  event.preventDefault()
  submit()
}

watch(
  () => props.modelValue,
  () => nextTick(resize),
)
</script>

<template>
  <form class="message-input" @submit.prevent="submit">
    <div class="input-row">
      <textarea
        ref="textarea"
        :value="modelValue"
        rows="1"
        :placeholder="placeholder"
        :disabled="disabled"
        aria-label="消息内容"
        @input="onInput"
        @keydown="onKeydown"
      ></textarea>
      <button
        type="submit"
        class="send-button"
        :disabled="disabled || !modelValue.trim()"
        aria-label="发送消息"
      >
        <span>发送</span>
        <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
          <path
            d="M4 10h11M11 5l5 5-5 5"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
      </button>
    </div>
    <p class="input-hint">
      <kbd>Enter</kbd> 发送
      <span aria-hidden="true">·</span>
      <kbd>Shift</kbd> + <kbd>Enter</kbd> 换行
    </p>
  </form>
</template>

<style scoped>
.message-input {
  padding: 10px 12px 8px;
  border: 1px solid #dfe5f2;
  border-radius: 19px;
  background: #fff;
  box-shadow: 0 8px 24px rgba(27, 42, 79, 0.06);
  transition: border-color 160ms ease, box-shadow 160ms ease;
}

.message-input:focus-within {
  border-color: #b7c8f5;
  box-shadow: 0 9px 30px rgba(49, 86, 217, 0.11);
}

.input-row {
  display: flex;
  align-items: flex-end;
  gap: 10px;
}

textarea {
  flex: 1;
  min-height: 42px;
  max-height: 164px;
  padding: 10px 9px;
  border: 0;
  outline: 0;
  resize: none;
  color: var(--ink);
  line-height: 1.55;
  background: transparent;
  scrollbar-width: thin;
}

textarea::placeholder {
  color: #9ba6ba;
}

.send-button {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 10px 16px;
  border: 0;
  border-radius: 13px;
  color: #fff;
  font-size: 13px;
  font-weight: 700;
  background: linear-gradient(135deg, #4a72ed, #2d4dca);
  box-shadow: 0 7px 16px rgba(49, 86, 217, 0.22);
  cursor: pointer;
  transition: transform 150ms ease, box-shadow 150ms ease, opacity 150ms ease;
}

.send-button:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 10px 21px rgba(49, 86, 217, 0.28);
}

.send-button svg {
  width: 17px;
  height: 17px;
}

.input-hint {
  margin: 3px 5px 0;
  color: #9aa5b9;
  font-size: 10.5px;
}

.input-hint kbd {
  display: inline-block;
  padding: 1px 5px;
  border: 1px solid #e4e9f2;
  border-radius: 5px;
  color: #7d8aa1;
  font-family: ui-monospace, 'Cascadia Code', Consolas, monospace;
  font-size: 9px;
  background: #f8faff;
}

@media (max-width: 520px) {
  .send-button span {
    display: none;
  }

  .send-button {
    padding: 10px 12px;
  }

  .input-hint {
    display: none;
  }
}
</style>
