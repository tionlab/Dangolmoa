'use client';

import { useState } from 'react';
import { MessageSquare, Search, Trash2 } from 'lucide-react';

const DAY = 86400000;
function groupOf(t) {
  const now = new Date();
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  if (t >= start) return '오늘';
  if (t >= start - DAY) return '어제';
  if (t >= start - 6 * DAY) return '지난 7일';
  if (t >= start - 29 * DAY) return '지난 30일';
  return '그 전';
}
const ORDER = ['오늘', '어제', '지난 7일', '지난 30일', '그 전'];
const lastText = (c) => {
  const m = [...(c.messages || [])].reverse().find((x) => x.role === 'assistant');
  return (m?.blocks || []).filter((b) => b.type === 'text').map((b) => b.text).join(' ').replace(/```[\s\S]*?```|\[\[ui:[^\]]*\]\]|[*#>`]/g, '').trim().slice(0, 90);
};

// 대화 모두 보기 — 찾기 · 날짜별 묶음 · 지우기. 누르면 그 대화로 이어 간다.
export default function HistoryPage({ convs, onSelect, onDelete, onNew }) {
  const [q, setQ] = useState('');
  const list = convs.filter((c) => !q.trim() || `${c.title} ${lastText(c)}`.includes(q.trim()))
    .sort((a, b) => (b.updatedAt || b.createdAt || 0) - (a.updatedAt || a.createdAt || 0));
  const groups = ORDER.map((g) => [g, list.filter((c) => groupOf(c.updatedAt || c.createdAt || 0) === g)]).filter(([, l]) => l.length);
  return (
    <div className="page hist">
      <div className="hist-bar">
        <h2>대화 기록</h2>
        <span className="gcal-sp" />
        <button type="button" className="btn primary" onClick={onNew}>새 대화</button>
      </div>
      <label className="hist-search"><Search size={17} /><input value={q} placeholder="대화 찾기" onChange={(e) => setQ(e.target.value)} /></label>
      {!list.length && <p className="hist-none">{q ? '찾는 대화가 없어요.' : '아직 대화가 없어요. 궁금한 것을 물어보세요.'}</p>}
      {groups.map(([g, l]) => (
        <section key={g} className="hist-group">
          <h3>{g}</h3>
          <ul>
            {l.map((c) => (
              <li key={c.id}>
                <button type="button" className="hist-item" onClick={() => onSelect(c.id)}>
                  <MessageSquare size={16} />
                  <span><b>{c.title || '새 대화'}</b>{lastText(c) && <em>{lastText(c)}</em>}</span>
                </button>
                <button type="button" className="icon-btn" title="지우기" onClick={() => { if (window.confirm('이 대화를 지울까요?')) onDelete(c.id); }}><Trash2 size={15} /></button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
