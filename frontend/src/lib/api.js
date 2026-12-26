let translateApiError = value => value
export function setApiErrorTranslator(fn) { translateApiError = fn }

export async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, options)
  const type = response.headers.get('content-type') || ''
  const data = type.includes('application/json') ? await response.json() : await response.text()
  if (!response.ok) {
    const detail = data?.detail || data || response.statusText || `HTTP ${response.status}`
    throw new Error(typeof detail === 'string' ? translateApiError(detail) : JSON.stringify(detail))
  }
  return data
}
export const json = (method, body) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
export const upload = (path, file, field = 'file') => { const fd = new FormData(); fd.append(field, file); return api(path, { method: 'POST', body: fd }) }
export const localDate = (date = new Date()) => `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`
export const formatSize = n => { n=Number(n||0); return n>=1073741824?(n/1073741824).toFixed(2)+' GB':n>=1048576?(n/1048576).toFixed(1)+' MB':n>=1024?(n/1024).toFixed(0)+' KB':n+' B' }
export const formatDuration = n => { if(n==null||!Number.isFinite(Number(n)))return '—'; n=Math.max(0,Math.floor(Number(n))); const h=Math.floor(n/3600),m=Math.floor(n%3600/60),s=n%60; return h?`${h}小时${m}分`:m?`${m}分${s}秒`:`${s}秒` }
export const formatTime = value => value ? new Date(value).toLocaleString() : '—'
export const statusText = s => ({recording:'录制中',stopping:'停止中',completed:'已完成',stopped:'已停止',error:'错误',interrupted:'异常中断',partial:'录制不完整'})[s] || s || '未知'
