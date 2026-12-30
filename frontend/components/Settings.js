'use client';

import { useEffect, useState } from 'react';
import { Bot, Info, Settings as Gear, Store } from 'lucide-react';
import AppInfo from './AppInfo';
import LlmSettings from './LlmSettings';
import PrivacySettings from './PrivacySettings';
import PageIcon from './PageIcon';
import StorePage from './StorePage';

const TABS = [
  { id: 'store', label: '내 가게', icon: Store },
  { id: 'llm', label: '관리자 설정', icon: Bot, desktop: true },   // AI 연결 · 퇴실 정리: 설치형 앱(센터 PC)에서만
  { id: 'about', label: '앱 정보', icon: Info },
];

// 설정 — 내 가게(가게 정보 원본) · AI 연결(심사용 엔드포인트 / 내 Gemini 키) · 앱 정보.
export default function Settings({ profile, setProfile, options, onOpen, sync, health, tools }) {
  const [tab, setTab] = useState('store');
  const [desktop, setDesktop] = useState(false);
  useEffect(() => setDesktop(Boolean(window.jejuDesktop)), []);
  return (
    <div className="settings-wrap">
      <div className="settings-bar">
        <span className="sb-ico"><PageIcon id="settings" icon={Gear} size={18} /></span>
        <b>설정</b>
        <div className="seg">
          {TABS.filter((t) => !t.desktop || desktop).map(({ id, label, icon: Icon }) => (
            <button key={id} type="button" className={tab === id ? 'on' : ''} onClick={() => setTab(id)}><Icon size={14} /> {label}</button>
          ))}
        </div>
      </div>
      {tab === 'store' && <StorePage profile={profile} setProfile={setProfile} options={options} onOpen={onOpen} sync={sync} />}
      {tab === 'llm' && <div className="settings-stack"><LlmSettings /><PrivacySettings /></div>}
      {tab === 'about' && <AppInfo options={options} sync={sync} health={health} />}
    </div>
  );
}
