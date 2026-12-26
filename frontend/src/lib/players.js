import { ElMessage, ElMessageBox } from 'element-plus'
export async function openPlayer(player, address, t) {
  const url=new URL(address,location.href).href

  if(player==='copy'){
    try{await navigator.clipboard.writeText(url);ElMessage.success(t('已复制播放地址'))}catch{await ElMessageBox.prompt(t('复制播放地址'),t('复制播放地址'),{inputValue:url})}
    return
  }
  let target=player==='iina'?'iina://weblink?url='+encodeURIComponent(url):player==='vlc'?'vlc://'+url:player==='potplayer'?'potplayer://'+url:''
  if(player==='custom'){
    try{
      const {value}=await ElMessageBox.prompt(t('输入播放器协议模板，使用 {url} 或 {raw} 表示地址'),t('自定义播放器'),{inputValue:localStorage.getItem('lr-player-template')||'mpv://{raw}'})
      if(!/^[a-z][a-z0-9+.-]*:\/\//i.test(value)||!(/\{url\}|\{raw\}/.test(value)))return ElMessage.warning(t('请输入有效的播放器模板'))
      localStorage.setItem('lr-player-template',value)
      target=value.replaceAll('{url}',encodeURIComponent(url)).replaceAll('{raw}',url)
    }catch{return}
  }
  location.href=target
}
