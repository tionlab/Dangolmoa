'use client';

import { CalendarDays } from 'lucide-react';
import usePageData from './pages/usePageData';
import { loadProfile } from '../lib/store';
import { openTool } from '../lib/plain';

const DOW = ['일', '월', '화', '수', '목', '금', '토'];
const pad = (n) => String(n).padStart(2, '0');
const norm = (t) => String(t || '').replace(/\s/g, '');

// 답변 · 툴 결과 안의 작은 달력: 캘린더 화면과 같은 자료(저장된 일정 · 쉬는 날)를 보여 주고,
// 에이전트가 강조한 날(highlight)은 저장된 일정과 겹치면 한 번만 보인다 (겹치면 그 일정을 굵게).
// ui: {"kind":"calendar","title":"","month":"2026-11","highlight":[{"date":"2026-11-28","label":"감귤 축제"}]}
export default function CalendarBlock({ ui }) {
  const [events] = usePageData('calendar', []);
  const openDays = loadProfile().open_days || [];
  const now = new Date();
  const [y, m] = /^\d{4}-\d{2}$/.test(ui.month || '') ? ui.month.split('-').map(Number) : [now.getFullYear(), now.getMonth() + 1];
  const first = new Date(y, m - 1, 1).getDay();
  const days = new Date(y, m, 0).getDate();
  const marks = {};
  const seen = new Set();
  (events || []).forEach((e) => {
    const k = `${e.date}|${norm(e.title)}`;
    if (seen.has(k)) return;                                 // 같은 날 같은 일정은 한 번만
    seen.add(k);
    (marks[e.date] = marks[e.date] || []).push({ label: e.title, kind: e.kind });
  });
  (ui.highlight || []).forEach((h) => {
    if (!h?.date) return;
    const list = (marks[h.date] = marks[h.date] || []);
    const same = list.find((x) => norm(x.label).includes(norm(h.label)) || norm(h.label).includes(norm(x.label)));
    if (same) same.hot = true; else list.push({ label: h.label || '', hot: true, extra: true });
  });
  const today = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  const cells = [...Array(first).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];
  return (
    <div className="blk calblk">
      <div className="calblk-head">
        <div className="blk-title">{ui.title || `${y}년 ${m}월`}</div>
        <button type="button" className="btn link" onClick={() => openTool('calendar')}><CalendarDays size={14} /> 캘린더에서 보기</button>
      </div>
      <div className="calblk-grid">
        {DOW.map((d) => <b key={d}>{d}</b>)}
        {cells.map((d, i) => {
          if (!d) return <span key={`e${i}`} />;
          const key = `${y}-${pad(m)}-${pad(d)}`;
          const list = marks[key] || [];
          const off = openDays.length > 0 && !openDays.includes(DOW[new Date(y, m - 1, d).getDay()]);
          return (
            <span key={key} className={`${key === today ? 'today' : ''}${list.some((x) => x.hot) ? ' hot' : ''}${off ? ' off' : ''}`}>
              <i>{d}</i>
              {off && <small>쉬는 날</small>}
              {list.slice(0, 2).map((x, j) => <em key={j} className={`${x.kind === '휴무' ? 'closed' : ''}${x.hot ? ' strong' : ''}${x.extra ? ' extra' : ''}`}>{x.label}</em>)}
              {list.length > 2 && <small>외 {list.length - 2}개</small>}
            </span>
          );
        })}
      </div>
      {(ui.highlight || []).some((h) => !(events || []).some((e) => e.date === h.date && (norm(e.title).includes(norm(h.label)) || norm(h.label).includes(norm(e.title))))) && (
        <p className="calblk-note">점선 테두리는 아직 캘린더에 넣지 않은 날이에요. 넣고 싶으면 「캘린더에 넣어 줘」라고 말씀해 주세요.</p>
      )}
    </div>
  );
}
