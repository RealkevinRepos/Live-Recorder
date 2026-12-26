import { createApp } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import 'element-plus/theme-chalk/dark/css-vars.css'
import 'element-plus/es/components/message/style/css'
import 'element-plus/es/components/message-box/style/css'
import App from './App.vue'
import ActionIcon from './components/ActionIcon.vue'
import './style.css'
const app=createApp(App)
app.component('ActionIcon',ActionIcon)
app.config.globalProperties.$message=ElMessage
app.config.globalProperties.$confirm=ElMessageBox.confirm
app.mount('#app')
