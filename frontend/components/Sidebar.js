'use client';

import { useEffect, useState } from 'react';
import { Download, Home, LayoutGrid, MessageSquare, MessagesSquare, Pin, Plus, Settings, Store, Trash2 } from 'lucide-react';
import { loadPins, syncPins } from '../lib/pins';
import { pagesFor, STORE_IDS } from '../lib/pages';
import { pageLabel, segmentOf } from '../lib/segments';
import PageIcon from './PageIcon';
import { Avatar } from './AvatarPicker';
import Scrollable from './Scrollable';
import Mascot from './Mascot';

// 메뉴는 한 줄로: 홈 · 채팅 · 업무 페이지(캘린더 · 매출 분석 · 지도 · 뉴스룸 · 판매 품목, 업종에 맞춰 이름이 바뀜) · 앱스. 툴은 앱스 안에, 가게 정보는 아래 설정에서 연다.
export default function Sidebar({ dev = false, view, onOpen, convs, activeId, onSelectConv, onNewChat, onDeleteConv, health, tools, profile, streaming }) {
  const state = streaming ? 'busy' : health === null ? '' : health?.ok ? 'ok' : 'bad';
  const title = streaming ? 'AI 도우미가 일하는 중' : health === null ? '준비하는 중' : health?.ok ? 'AI 도우미 준비됨' : '연결이 끊겼어요';
  const inApps = view === 'apps' || /^[a-z]\d+(_|$)/.test(view);   // 앱스 또는 그 안의 툴 화면
  const inSettings = view === 'settings' || view === 'onboarding';
  const seg = segmentOf(profile.biz);
  const [desktop, setDesktop] = useState(false);          // 설치형 앱(Electron)이면 DEV 배지를 숨긴다
  useEffect(() => setDesktop(Boolean(window.jejuDesktop)), []);
  const [pins, setPins] = useState([]);                  // 앱스에서 핀으로 고정한 툴 → 앱스 아래에 바로가기
  useEffect(() => {
    setPins(loadPins());
    syncPins();                                           // 서버 값으로 맞춤
    const on = (e) => setPins(e.detail || loadPins());
    const changed = (e) => { if ((e.detail || []).includes('pins')) syncPins(); };   // 에이전트가 바꾸면 다시 읽기
    window.addEventListener('jeju-pins', on);
    window.addEventListener('jeju-store-changed', changed);
    return () => { window.removeEventListener('jeju-pins', on); window.removeEventListener('jeju-store-changed', changed); };
  }, []);
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="logo-dot"><PageIcon id="logo" icon={Store} size={15} /></span>
        <span className="brand-name">단골모아(JEJU)</span>{dev && <span className="dev">모든 업종</span>}
      </div>
      <div className={`side-status has-face ${state}`}>
        <span className="ms-face"><Mascot size={36} /><i className="led" /></span>
        <div><b>{title}</b><span>{health?.ok === false ? '잠시 뒤 다시 열어 주세요' : '무엇이든 물어보세요'}</span></div>
      </div>
      <Scrollable className="nav-wrap" label="메뉴가 더 있어요" hintBottom={6}>
        <nav className="nav">
          <button type="button" className={`nav-item${view === 'home' ? ' active' : ''}`} onClick={() => onOpen('home')}>
            <Home size={17} /> <span className="t">홈</span>
          </button>
          <button type="button" className={`nav-item${view === 'chat' && !activeId ? ' active' : ''}`} onClick={onNewChat}>
            <MessagesSquare size={17} /> <span className="t">채팅</span>
            <Plus size={15} />
          </button>
          {pagesFor(seg, dev).map(({ id, label, icon: Icon }) => (
            <button key={id} type="button" className={`nav-item${view === id || (id === 'shop' && STORE_IDS.includes(view)) ? ' active' : ''}`} onClick={() => onOpen(id)}>
              <Icon size={17} /> <span className="t">{pageLabel(id, label, seg)}</span>
            </button>
          ))}
          <button type="button" className={`nav-item${inApps && !pins.some((p) => p.open === view) ? ' active' : ''}`} onClick={() => onOpen('apps')}>
            <LayoutGrid size={17} /> <span className="t">앱스</span>
          </button>
          {pins.map((p) => (
            <button key={p.id} type="button" className={`nav-item pinned${view === p.open ? ' active' : ''}`} onClick={() => onOpen(p.open)} title={p.title}>
              <Pin size={13} fill="currentColor" /> <span className="t">{p.title}</span>
            </button>
          ))}
          <div className="nav-label">최근 대화{convs.length > 0 && <button type="button" className="nav-all" onClick={() => onOpen('history')}>모두 보기</button>}</div>
          {convs.slice(0, 8).map((c) => (
            <div key={c.id} role="button" tabIndex={0} className={`nav-item${view === 'chat' && c.id === activeId ? ' active' : ''}`}
              onClick={() => onSelectConv(c.id)} onKeyDown={(e) => e.key === 'Enter' && onSelectConv(c.id)}>
              <MessageSquare size={15} /> <span className="t">{c.title || '새 대화'}</span>
              <button type="button" className="conv-del" title="삭제" onClick={(e) => { e.stopPropagation(); onDeleteConv(c.id); }}><Trash2 size={13} /></button>
            </div>
          ))}
          {!convs.length && <div className="nav-item muted"><span className="t">아직 대화가 없습니다</span></div>}
        </nav>
      </Scrollable>
      {!desktop && (
        <button type="button" className="nav-item get-app" onClick={() => { window.location.href = '/download'; }}>
          <Download size={16} /> <span className="t">앱 내려받기</span>
        </button>
      )}
      <button type="button" className={`side-user${inSettings ? ' active' : ''}`} onClick={() => onOpen('settings')} title="설정 · 내 가게">
        <Avatar profile={profile} />
        <div><b>{profile.name || '사장님'}</b><span>{[profile.biz, profile.bjd].filter(Boolean).join(' · ') || '가게 정보를 입력해 주세요'}</span></div>
        <Settings size={16} className="side-gear" />
      </button>
    </aside>
  );
}
