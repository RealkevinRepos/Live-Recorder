<template>
  <div class="date-clock">
    <el-date-picker :model-value="date" type="date" value-format="YYYY-MM-DD" :clearable="false" @update:model-value="v=>update(v,time)" />
    <LoopTime :model-value="time" :label="label" @update:model-value="v=>update(date,v)" />
  </div>
</template>
<script setup>
import { computed } from 'vue'
import LoopTime from './LoopTime.vue'
const props=defineProps({modelValue:{type:String,default:''},label:{type:String,default:''}})
const emit=defineEmits(['update:modelValue'])
const date=computed(()=>props.modelValue.split('T')[0]||'')
const time=computed(()=>props.modelValue.split('T')[1]?.slice(0,5)||'00:00')
function update(d,t){if(d)emit('update:modelValue',d+'T'+t)}
</script>
