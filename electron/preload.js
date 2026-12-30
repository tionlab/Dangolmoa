// 렌더러에 노출하는 최소 정보 (화면이 "설치형 앱에서 도는지" 알 수 있게) + 업데이트 조작. 노드 API 는 열지 않는다.
// 화면 쪽: frontend/components/AppInfo.js · UpdateNotice.js · CenterCheck.js
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('jejuDesktop', {
  desktop: true,
  platform: process.platform,
  pickFolder: () => ipcRenderer.invoke('dialog:folder'),        // 센터 자료 폴더 고르기 (경로 또는 null)
  update: {
    status: () => ipcRenderer.invoke('update:status'),
    check: () => ipcRenderer.invoke('update:check'),
    setAuto: (on) => ipcRenderer.invoke('update:auto', Boolean(on)),
    apply: () => ipcRenderer.invoke('update:apply'),
    onChange: (cb) => {
      const f = (_e, s) => cb(s);
      ipcRenderer.on('update:changed', f);
      return () => ipcRenderer.removeListener('update:changed', f);
    },
  },
});
