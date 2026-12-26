<template>
  <el-dropdown @command="play" trigger="click">
    <span><ActionIcon label="外部播放器"/></span>
    <template #dropdown><el-dropdown-menu>
      <el-dropdown-item command="iina"><MenuGlyph name="iina"/>IINA</el-dropdown-item>
      <el-dropdown-item command="vlc"><MenuGlyph name="vlc"/>VLC</el-dropdown-item>
      <el-dropdown-item command="potplayer"><MenuGlyph name="potplayer"/>PotPlayer</el-dropdown-item>
      <el-dropdown-item command="custom"><MenuGlyph name="custom"/>{{t('自定义播放器')}}</el-dropdown-item>
      <el-dropdown-item command="copy" divided><MenuGlyph name="copy"/>{{t('复制播放地址')}}</el-dropdown-item>
    </el-dropdown-menu></template>
  </el-dropdown>
</template>
<script setup>
import { inject } from 'vue'
import MenuGlyph from './MenuGlyph.vue'
import { openPlayer } from '../lib/players'
const props=defineProps({url:{type:String,required:true}})
const t=inject('t',x=>x)
function play(player){return openPlayer(player,props.url,t)}
</script>
