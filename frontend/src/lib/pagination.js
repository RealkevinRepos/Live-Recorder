import { computed, nextTick, ref, watch } from 'vue'

export function usePagination(items, key) {
  let saved=20
  try { const n=Number(localStorage.getItem('live-recorder.pageSize.'+key)); if([10,20,50,100].includes(n))saved=n } catch {}
  const page=ref(1),size=ref(saved)
  const pages=computed(()=>Math.max(1,Math.ceil(items.value.length/size.value)))
  const paged=computed(()=>items.value.slice((page.value-1)*size.value,page.value*size.value))
  watch(pages,n=>{if(page.value>n)page.value=n})
  watch(size,n=>{page.value=1;try{localStorage.setItem('live-recorder.pageSize.'+key,String(n))}catch{}})
  return {page,size,paged}
}

export function usePageSelection(paged, all, key, table) {
  const ids=ref([]), syncing=ref(false)
  const selected=computed(()=>{const set=new Set(ids.value);return all.value.filter(r=>set.has(r[key]))})
  function change(rows) {
    if(syncing.value)return
    const visible=new Set(paged.value.map(r=>r[key]))
    ids.value=[...ids.value.filter(id=>!visible.has(id)),...rows.map(r=>r[key])]
  }
  let generation=0
  watch([paged,all],async()=>{
    const gen=++generation
    syncing.value=true
    const valid=new Set(all.value.map(r=>r[key]))
    ids.value=ids.value.filter(id=>valid.has(id))
    await nextTick()
    if(gen!==generation)return
    const set=new Set(ids.value)
    table.value?.clearSelection()
    for(const row of paged.value)if(set.has(row[key]))table.value?.toggleRowSelection(row,true)
    await nextTick()
    if(gen===generation)syncing.value=false
  },{flush:'sync'})
  function clear(){ids.value=[];table.value?.clearSelection()}
  return {ids,selected,change,clear}
}
