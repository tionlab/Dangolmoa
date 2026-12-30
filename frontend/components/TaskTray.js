'use client';

import { useEffect, useState } from 'react';
import { CircleAlert, CircleCheck, LoaderCircle, X } from 'lucide-react';
import { human } from '../lib/estimate';

// 오른쪽 아래 작업 목록: 다른 화면으로 나가도 뒤에서 계속되는 작업(툴 실행 · 답변 작성 · 영상 만들기)과 끝난 작업을 보여 준다.
// items: [{id, title, status: running|done|error, startedAt, estimate(초), onOpen, onDismiss}]
export default function TaskTray({ items }) {
  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick((x) => x + 1), 1000); return () => clearInterval(t); }, []);
  if (!items.length) return null;
  return (
    <div className="tray" aria-live="polite">
      <div className="tray-head">작업 {items.filter((i) => i.status === 'running').length ? `${items.filter((i) => i.status === 'running').length}개 진행 중` : '완료'}</div>
      {items.map((i) => {
        const sec = Math.round((Date.now() - (i.startedAt || Date.now())) / 1000);
        const left = i.estimate ? Math.max(0, i.estimate - sec) : null;
        return (
          <div key={i.id} className={`tray-item ${i.status}`}>
            <button type="button" className="tray-open" onClick={i.onOpen}>
              {i.status === 'running' ? <LoaderCircle size={16} className="spin" /> : i.status === 'done' ? <CircleCheck size={16} /> : <CircleAlert size={16} />}
              <span><b>{i.title}</b>
                <em>{i.status === 'running' ? (left ? `남은 시간 ${human(left)}` : '거의 다 됐어요') : i.status === 'done' ? '끝났어요 · 눌러서 보기' : '잘 안 됐어요 · 눌러서 보기'}</em>
              </span>
            </button>
            {i.status !== 'running' && i.onDismiss && <button type="button" className="icon-btn" title="닫기" onClick={i.onDismiss}><X size={14} /></button>}
          </div>
        );
      })}
    </div>
  );
}
