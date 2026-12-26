import { ref } from 'vue'
import { api, json } from './api'
export const updateState = ref({})
export async function loadUpdate() { updateState.value = await api('/updates'); return updateState.value }
export async function updateAction(path, method = 'POST', body = {}) {
  updateState.value = await api('/updates/' + path, json(method, body))
  return updateState.value
}
