<template>
  <el-popover v-model:visible="open" placement="bottom-start" :width="180" trigger="click">
    <template #reference>
      <el-input v-model="text" class="loop-time-input" :disabled="disabled" :size="size" placeholder="HH:mm"
        @wheel.prevent="wheelInput" @change="commit" @keydown.enter="commit"/>
    </template>
    <div class="clock-wheel">
      <div v-for="part in ['hour','minute']" :key="part" class="clock-column" @wheel.prevent="wheel($event,part)">
        <button v-for="offset in [-2,-1,0,1,2]" :key="offset" type="button" :class="{chosen:offset===0}"
          @click="set(part,offset)">{{pad(value(part,offset))}}</button>
      </div>
    </div>
  </el-popover>
</template>
<script setup>
import { ref, watch } from 'vue'
const props=defineProps({modelValue:{type:String,default:'00:00'},size:{type:String,default:'default'},disabled:Boolean})
const emit=defineEmits(['update:modelValue'])
const open=ref(false),text=ref(props.modelValue||'00:00')
const pad=n=>String(n).padStart(2,'0')
watch(()=>props.modelValue,v=>text.value=v||'00:00')
function parts(){return /^([01]?\d|2[0-3]):([0-5]?\d)$/.test(text.value)?text.value.split(':').map(Number):(props.modelValue||'00:00').split(':').map(Number)}
function value(part,offset=0){const p=parts(),i=part==='hour'?0:1,limit=i===0?24:60;return ((p[i]+offset)%limit+limit)%limit}
function set(part,offset){const p=parts(),i=part==='hour'?0:1;p[i]=value(part,offset);text.value=p.map(pad).join(':');emit('update:modelValue',text.value)}
let wheelPart='', accumulated=0, lastWheel=0
function wheel(e,part){
  if(!e.deltaY || props.disabled)return
  const now=performance.now()
  if(part!==wheelPart || now-lastWheel>180){accumulated=0;wheelPart=part}
  lastWheel=now
  const unit=e.deltaMode===1?16:e.deltaMode===2?120:1
  accumulated+=e.deltaY*unit
  const steps=Math.trunc(accumulated/24)
  if(steps){set(part,steps);accumulated-=steps*24}
}
function wheelInput(e){if(!props.disabled)wheel(e,(e.target.selectionStart??0)>2?'minute':'hour')}
function commit(){text.value=parts().map(pad).join(':');emit('update:modelValue',text.value)}
</script>
