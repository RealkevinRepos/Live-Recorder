<template>
  <el-tooltip :content="t(label)" placement="top" :show-after="400">
    <span class="icon-action-wrap">
      <el-button v-bind="$attrs" class="icon-action" :class="tone" :loading="loading" :aria-label="t(label)" :title="t(label)">
        <el-icon v-if="!loading"><component :is="icon || icons[label] || MoreFilled" /></el-icon>
      </el-button>
    </span>
  </el-tooltip>
</template>
<script setup>
import { computed, inject } from 'vue'
import { VideoCamera, VideoPause, VideoPlay, CircleClose, Delete, EditPen, Download, MoreFilled, Refresh, Check, Close, Plus, Upload, CopyDocument, FolderOpened, InfoFilled, Search, Clock, Collection, Sort, Select, Remove, Document, Switch, Operation, ArrowUp, ArrowDown } from '@element-plus/icons-vue'
defineOptions({ inheritAttrs: false })
const props=defineProps({label:{type:String,required:true},icon:{type:[Object,Function],default:null},danger:Boolean,success:Boolean,loading:Boolean})
const t=inject('t',x=>x)
import { h } from 'vue'
const DisplayPlay={render:()=>h('svg',{viewBox:'0 0 24 24',width:'1em',height:'1em',fill:'none',stroke:'currentColor','stroke-width':1.8,'stroke-linejoin':'round'},[h('rect',{x:3,y:4,width:18,height:13,rx:2}),h('path',{d:'M8 21h8m-4-4v4 M10 8l6 3-6 3z'})])}
const icons={
 '录制':VideoCamera,'开始录制':VideoCamera,'停止':CircleClose,'暂停':VideoPause,'继续':VideoPlay,'恢复':VideoPlay,
 '删除':Delete,'批量删除':Delete,'删除记录和日志':Delete,'删除记录、日志和文件':Delete,
 '编辑':EditPen,'修改结束时间':Clock,'保存':Check,'取消':Close,'重置':Refresh,'清空':Remove,
 '下载':Download,'导出所选':Download,'导出全部':Download,'导入 M3U':Upload,'导入台标 ZIP':Upload,
 '外部播放器':DisplayPlay,'播放':DisplayPlay,'文件信息':InfoFilled,'查看日志':Document,'刷新':Refresh,
 '添加频道':Plus,'创建任务':Plus,'保存设置':Check,'立即更新':Refresh,'查询':Search,
 '选择 XMLTV 文件':FolderOpened,'开始导入':Upload,'复制':CopyDocument,'全选当前结果':Select,
 '取消选择':Close,'批量启用':Check,'批量禁用':Remove,'批量分组':Collection,
 '更早日志':Document,'更新日志':Refresh,'下载监控日志':Download,'紧凑':Operation,'标准':Sort,'宽松':Switch,
 '关闭':Close,'我已复制':Check,'展开':ArrowDown,'收起':ArrowUp
}
const tone=computed(()=>props.danger||['停止','删除','批量删除','删除记录和日志','删除记录、日志和文件'].includes(props.label)?'danger-icon':props.success||['录制','开始录制'].includes(props.label)?'success-icon':'')
</script>
