import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../api/client'
import type { LoginResponse, User } from '../types'

export const useAuthStore = defineStore('auth', () => {
  const saved = localStorage.getItem('inspection_user')
  const user = ref<User | null>(saved ? JSON.parse(saved) : null)
  const token = ref(localStorage.getItem('inspection_token'))
  const isAuthenticated = computed(() => Boolean(token.value))
  const canOperate = computed(() => user.value?.role === 'admin' || user.value?.role === 'operator')
  const isAdmin = computed(() => user.value?.role === 'admin')

  async function login(username: string, password: string) {
    const { data } = await api.post<LoginResponse>('/auth/login', { username, password })
    token.value = data.access_token
    user.value = data.user
    localStorage.setItem('inspection_token', data.access_token)
    localStorage.setItem('inspection_user', JSON.stringify(data.user))
  }

  async function refreshMe() {
    const { data } = await api.get<User>('/auth/me')
    user.value = data
    localStorage.setItem('inspection_user', JSON.stringify(data))
  }

  function logout() {
    token.value = null
    user.value = null
    localStorage.removeItem('inspection_token')
    localStorage.removeItem('inspection_user')
  }

  return { user, token, isAuthenticated, canOperate, isAdmin, login, refreshMe, logout }
})

