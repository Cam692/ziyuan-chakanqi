<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { login } from '../session'

const route = useRoute()
const router = useRouter()
const form = reactive({ username: '', password: '' })
const error = ref('')
const submitting = ref(false)

async function submit() {
  error.value = ''
  if (!form.username.trim() || !form.password) {
    error.value = '请输入用户名与密码'
    return
  }
  submitting.value = true
  try {
    await login(form.username.trim(), form.password)
    const target = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    router.replace(target)
  } catch (err) {
    error.value = err.message || '登录失败'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="login-page">
    <section class="login-card card">
      <div class="brand">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <rect x="2.5" y="3.5" width="19" height="13" rx="2" />
          <path d="M8.5 20.5h7M12 16.5v4" />
        </svg>
        <span>系统资源查看器</span>
      </div>
      <p class="desc">登录后查看服务器资源、连通性与告警</p>

      <form class="form" @submit.prevent="submit">
        <label class="field">
          <span class="label">用户名</span>
          <input v-model="form.username" class="input" autocomplete="username" placeholder="admin" />
        </label>
        <label class="field">
          <span class="label">密码</span>
          <input v-model="form.password" class="input" type="password" autocomplete="current-password" placeholder="请输入密码" />
        </label>
        <p v-if="error" class="error">{{ error }}</p>
        <button class="btn btn-primary submit" type="submit" :disabled="submitting">
          {{ submitting ? '登录中…' : '登录' }}
        </button>
      </form>

      <p class="hint faint">首次部署默认账号 admin / admin123，登录后请立即修改密码。</p>
    </section>
  </main>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--sp-6);
  background: var(--bg);
}

.login-card {
  width: 100%;
  max-width: 380px;
  padding: var(--sp-8);
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--fs-xl);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.brand svg {
  width: 22px;
  height: 22px;
  color: var(--accent);
}

.desc {
  margin-top: var(--sp-2);
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.form {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  margin-top: var(--sp-6);
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.label {
  font-size: var(--fs-sm);
  color: var(--text-2);
}

.input {
  width: 100%;
}

.submit {
  height: 40px;
  margin-top: var(--sp-1);
}

.error {
  font-size: var(--fs-sm);
  color: #c9241b;
}

.hint {
  margin-top: var(--sp-5);
  font-size: var(--fs-xs);
  line-height: 1.6;
}
</style>
