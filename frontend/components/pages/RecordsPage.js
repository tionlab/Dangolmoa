'use client';

import { useState } from 'react';
import { CalendarPlus, Plus, Search, Sparkles, Trash2 } from 'lucide-react';
import { RECORDS } from '../../lib/records';
import Modal from '../Modal';
import usePageData from './usePageData';
import Mascot from '../Mascot';

// 업종 특화 업무 탭 한 개 (재료 · 발주 / 객실 · 예약 / 체험 예약 / 택배 주문 / 예약 손님 / 단골 손님).
// 위에 한 줄(제목 · 찾기 · 추가), 요약 숫자, 날짜별 목록. 누르면 작은 창에서 고치고 지운다. 에이전트도 같은 자료를 고친다 (store_records).
export default function RecordsPage({ kind, profile, onFill }) {
  const cfg = RECORDS[kind];
  const [list, update] = usePageData(cfg.key, []);
  const [calendar, updateCalendar] = usePageData('calendar', []);
  const [q, setQ] = useState('');
  const [edit, setEdit] = useState(null);
  const [done, setDone] = useState('');
  const items = (Array.isArray(list) ? list : []).filter((r) => !q.trim() || JSON.stringify(r).includes(q.trim()));
  const sorted = cfg.date ? [...items].sort((a, b) => String(b[cfg.date] || '').localeCompare(String(a[cfg.date] || ''))) : items;
  const blank = () => Object.fromEntries(cfg.fields.map((f) => [f.id, f.def ? f.def() : '']));
  const save = () => {
    const miss = cfg.fields.filter((f) => f.must && !String(edit[f.id] ?? '').trim());
    if (miss.length) return;
    const row = Object.fromEntries(cfg.fields.map((f) => [f.id, f.type === 'number' && edit[f.id] !== '' ? Number(edit[f.id]) : edit[f.id]]).filter(([, v]) => v !== '' && v !== undefined));
    update(edit.id ? list.map((r) => (r.id === edit.id ? { id: r.id, ...row } : r)) : [{ id: `${Date.now()}`, ...row }, ...(list || [])]);
    setEdit(null);
  };
  const remove = () => { update(list.filter((r) => r.id !== edit.id)); setEdit(null); };
  const low = kind === 'inventory' ? (list || []).filter((r) => cfg.alert(r)) : [];
  const orderDay = () => {                                     // 주문할 재료를 내일 캘린더에 「발주」로
    const d = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
    updateCalendar([...(calendar || []), { id: `${Date.now()}`, date: d, title: '재료 주문', kind: '발주', memo: low.map((r) => `${r.name}${r.supplier ? ` (${r.supplier})` : ''}`).join(', ') }]);
    setDone(`내일(${d.slice(5).replace('-', '/')}) 캘린더에 「재료 주문」을 넣었어요.`);
  };
  const Icon = cfg.icon;
  return (
    <div className="page plist">
      <div className="gcal-bar">
        <h2>{cfg.label}</h2>
        <span className="plist-count">{(list || []).length}</span>
        <span className="gcal-sp" />
        <label className="rec-search"><Search size={15} /><input value={q} placeholder="찾기" onChange={(e) => setQ(e.target.value)} /></label>
        <button type="button" className="btn primary" onClick={() => setEdit(blank())}><Plus size={16} /> {cfg.noun} 추가</button>
      </div>

      <div className="stats">
        {cfg.stats(list || [], profile).map(([label, value]) => <div key={label} className="stat"><div className="stat-label">{label}</div><div className="stat-value"><b>{value}</b></div></div>)}
      </div>
      {low.length > 0 && (
        <div className="notice warn rec-low"><span>주문할 재료: {low.map((r) => r.name).join(', ')}</span>
          <button type="button" className="btn" onClick={orderDay}><CalendarPlus size={14} /> 내일 주문 일정 넣기</button></div>
      )}
      {done && <div className="notice info"><span>{done}</span></div>}

      {!sorted.length ? (
        <section className="card idle center-col">
          <Mascot kind="body" size={96} className="mascot-empty" />
          <p>{q ? '찾는 것이 없어요.' : `아직 적어 둔 ${cfg.noun}이 없어요. 「${cfg.noun} 추가」를 누르거나 아래 입력창에 말로 적어 보세요.`}</p>
          {!q && <p className="rec-example">예: {cfg.example}</p>}
          {!q && <button type="button" className="btn" onClick={() => onFill(cfg.say)}><Sparkles size={14} /> 말로 넣기</button>}
        </section>
      ) : (
        <section className="card nlist">
          {sorted.map((r) => {
            const warn = cfg.alert?.(r);
            const badge = cfg.badge?.(r);
            return (
              <button key={r.id} type="button" className={`nrow rec-row${badge === '취소' ? ' off' : ''}`} onClick={() => setEdit({ ...blank(), ...r })}>
                <span className="nbody">
                  <b>{cfg.title(r)}</b>
                  <em>{cfg.line(r)}</em>
                  {r.memo && <small>{r.memo}</small>}
                </span>
                {warn && <span className="rec-badge warn">{warn}</span>}
                {badge && <span className={`rec-badge s-${badge}`}>{badge}</span>}
              </button>
            );
          })}
        </section>
      )}

      {edit && (
        <Modal title={edit.id ? `${cfg.noun} 고치기` : `${cfg.noun} 추가`} onClose={() => setEdit(null)}
          actions={<>
            {edit.id && <button type="button" className="btn danger-link" onClick={remove}><Trash2 size={14} /> 지우기</button>}
            <span className="gcal-sp" />
            <button type="button" className="btn" onClick={() => setEdit(null)}>취소</button>
            <button type="button" className="btn primary" disabled={cfg.fields.some((f) => f.must && !String(edit[f.id] ?? '').trim())} onClick={save}>저장</button>
          </>}>
          {cfg.fields.map((f) => (
            f.type === 'choice' ? (
              <div key={f.id} className="mfield">{f.label}
                <div className="chips-pick">{f.choices.map((c) => <button key={c} type="button" className={edit[f.id] === c ? 'on' : ''} onClick={() => setEdit({ ...edit, [f.id]: c })}>{c}</button>)}</div>
              </div>
            ) : (
              <label key={f.id}>{f.label}{f.must ? '' : ' (선택)'}
                {f.type === 'textarea'
                  ? <textarea rows={2} value={edit[f.id] ?? ''} onChange={(e) => setEdit({ ...edit, [f.id]: e.target.value })} />
                  : <input type={f.type === 'number' ? 'number' : f.type === 'date' ? 'date' : 'text'} value={edit[f.id] ?? ''} placeholder={f.placeholder || ''}
                    onChange={(e) => setEdit({ ...edit, [f.id]: e.target.value })} />}
              </label>
            )
          ))}
        </Modal>
      )}
    </div>
  );
}
