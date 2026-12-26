<template><el-icon class="menu-glyph"><component :is="icons[name]||DisplayPlay"/></el-icon></template>
<script setup>
import { InfoFilled, CopyDocument, Setting } from '@element-plus/icons-vue'
defineProps({name:String})
import { h } from 'vue'
const DisplayPlay={render:()=>h('svg',{viewBox:'0 0 24 24',width:'1em',height:'1em',fill:'none',stroke:'currentColor','stroke-width':1.8,'stroke-linejoin':'round'},[h('rect',{x:3,y:4,width:18,height:13,rx:2}),h('path',{d:'M8 21h8m-4-4v4 M10 8l6 3-6 3z'})])}
const icons={info:InfoFilled,copy:CopyDocument,custom:Setting}
</script>
