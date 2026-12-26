<template>
  <div class="list-pager">
    <el-pagination :current-page="page" :page-size="size" :page-sizes="[10,20,50,100]"
      :total="total" layout="total, sizes, prev, pager, next, jumper" background
      @update:current-page="$emit('update:page',$event)" @update:page-size="$emit('update:size',$event)"/>
  </div>
</template>
<script setup>
defineProps({page:Number,size:Number,total:Number})
defineEmits(['update:page','update:size'])
</script>
