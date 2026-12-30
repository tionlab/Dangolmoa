'use client';

import { useEffect, useState } from 'react';
import { CalendarDays, Download, Home, LayoutGrid, Menu, MessagesSquare, Settings } from 'lucide-react';
import { pagesFor } from '../lib/pages';
import { pageLabel, segmentOf } from '../lib/segments';
import Modal from './Modal';

// 휴대폰 화면 아래 탭바 (왼쪽 메뉴가 숨는 좁은 화면에서만 보인다): 홈 · 채팅 · 캘린더 · 앱스 · 더보기
export default function MobileNav({ dev = false, view, onOpen, onNewChat, profile, convs = [], onSelectConv }) {
  const [more, setMore] = useState(false);
  const [desktop, setDesktop] = useState(false);
  useEffect(() => setDesktop(Boolean(window.jejuDesktop)), []);
  const seg = segmentOf(profile.biz);
  const tabs = [['home', '홈', Home], ['chat', '채팅', MessagesSquare], ['calendar', '캘린더', CalendarDays], ['apps', '앱스', LayoutGrid]];
  const go = (id) => { setMore(false); if (id === 'chat') onNewChat(); else onOpen(id); };
  return (
    <>
      <nav className="mnav">
        {tabs.map(([id, label, Icon]) => (
          <button key={id} type="button" className={view === id ? 'on' : ''} onClick={() => go(id)}><Icon size={21} /><span>{label}</span></button>
        ))}
        <button type="button" className={more ? 'on' : ''} onClick={() => setMore(true)}><Menu size={21} /><span>더보기</span></button>
      </nav>
      {more && (
        <Modal title="메뉴" onClose={() => setMore(false)}>
          <div className="mnav-grid">
            {pagesFor(seg, dev).filter((p) => p.id !== 'calendar').map(({ id, label, icon: Icon }) => (
              <button key={id} type="button" onClick={() => go(id)}><Icon size={20} /><span>{pageLabel(id, label, seg)}</span></button>
            ))}
            <button type="button" onClick={() => go('history')}><MessagesSquare size={20} /><span>대화 기록</span></button>
            {!desktop && <button type="button" onClick={() => { window.location.href = '/download'; }}><Download size={20} /><span>앱 내려받기</span></button>}
            <button type="button" onClick={() => go('settings')}><Settings size={20} /><span>설정</span></button>
          </div>
          {convs.length > 0 && (
            <div className="mfield">최근 대화
              {convs.slice(0, 4).map((c) => <button key={c.id} type="button" className="mnav-conv" onClick={() => { setMore(false); onSelectConv(c.id); }}>{c.title || '새 대화'}</button>)}
            </div>
          )}
        </Modal>
      )}
    </>
  );
}
