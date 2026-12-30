'use client';

import { useEffect, useState } from 'react';
import { bridge } from '../lib/desktop';
import Mascot from './Mascot';

// 새 버전을 받아 두었을 때만 아래쪽에 뜨는 작은 알림 (설치형 앱 전용)
export default function UpdateNotice() {
  const [s, setS] = useState(null);
  const [later, setLater] = useState('');
  useEffect(() => {
    const u = bridge()?.update;
    if (!u) return undefined;
    u.status().then(setS).catch(() => {});
    return u.onChange(setS);
  }, []);
  if (!s || s.state !== 'ready' || later === s.latest?.version) return null;
  return (
    <div className="update-notice" role="status">
      <span className="ao-update"><Mascot size={32} />새 버전을 받았어요 ({s.latest?.version})</span>
      <button type="button" className="btn primary" onClick={() => bridge().update.apply()}>지금 바꾸기</button>
      <button type="button" className="btn link" onClick={() => setLater(s.latest?.version || 'x')}>나중에</button>
    </div>
  );
}
