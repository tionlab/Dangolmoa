'use client';

import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, ExternalLink, LoaderCircle, Plus, Sparkles, Trash2, TrendingDown, TrendingUp } from 'lucide-react';
import { runTool } from '../../lib/api';
import Modal from '../Modal';
import usePageData from './usePageData';
import { Basis, useVisitorForecast } from './CalendarForecast';
import { WeatherLine, WeatherMark } from './CalendarWeather';

const DAYS = ['일', '월', '화', '수', '목', '금', '토'];
const KINDS = ['일정', '행사', '휴무', '발주', '홍보'];
const pad = (n) => String(n).padStart(2, '0');
const keyOf = (y, m, d) => `${y}-${pad(m + 1)}-${pad(d)}`;
const label = (k) => { const [, m, d] = k.split('-').map(Number); return `${m}월 ${d}일 (${DAYS[new Date(k).getDay()]})`; };

// 캘린더 — 구글 캘린더처럼: 위에 달 이동 · 오늘 · 「일정 추가」, 아래 큰 달력. 날짜를 누르면 그날 날씨 · 손님 예상 · 일정이 작은 창으로 뜬다.
// 휴무는 가게 정보의 영업 요일로, 손님 예상 · 날씨는 동네 방문객 예보로 저절로 표시된다.
export default function CalendarPage({ profile, onAsk }) {
  const [cur, setCur] = useState(null);                         // {y, m}
  const [events, update] = usePageData('calendar', []);          // [{id, date, title, kind}]
  const [day, setDay] = useState(null);                         // 열어 본 날짜
  const [adding, setAdding] = useState(null);                   // 추가 창: {date, kind, title}
  const fc = useVisitorForecast(profile.bjd || '', '');
  const [extra, setExtra] = useState({});                       // 예보 범위 밖 날짜: 누르면 그날만 계산 {date: {status, day, meta, error}}

  useEffect(() => { const n = new Date(); setCur({ y: n.getFullYear(), m: n.getMonth() }); }, []);
  if (!cur) return null;

  const now = new Date();
  const todayKey = keyOf(now.getFullYear(), now.getMonth(), now.getDate());
  const move = (step) => { const d = new Date(cur.y, cur.m + step, 1); setCur({ y: d.getFullYear(), m: d.getMonth() }); };
  const first = new Date(cur.y, cur.m, 1).getDay();
  const last = new Date(cur.y, cur.m + 1, 0).getDate();
  const cells = [...Array(first).fill(null), ...Array.from({ length: last }, (_, i) => i + 1)];
  const openDays = profile.open_days || [];
  const closed = (k) => openDays.length > 0 && !openDays.includes(DAYS[new Date(k).getDay()]);
  const save = () => {                                           // 새 일정이면 추가, id 가 있으면 고치기 (메모 · 링크 포함)
    if (!adding?.title.trim() || !adding.date) return;
    const link = /^https?:\/\/\S+$/.test((adding.link || '').trim()) ? adding.link.trim() : '';
    const item = { date: adding.date, title: adding.title.trim(), kind: adding.kind, ...(adding.memo?.trim() ? { memo: adding.memo.trim() } : {}), ...(link ? { link } : {}) };
    update(adding.id ? events.map((e) => (e.id === adding.id ? { id: e.id, ...item } : e)) : [...events, { id: `${Date.now()}`, ...item }]);
    setAdding(null);
  };
  const remove = (id) => update(events.filter((e) => e.id !== id));
  const fcDay = (k) => fc.byDate?.[k] || extra[k]?.day;
  const openDay = (k) => {
    setDay(k);
    if (fc.byDate?.[k] || extra[k] || closed(k)) return;           // 이미 있거나 쉬는 날이면 계산하지 않는다
    setExtra((x) => ({ ...x, [k]: { status: 'loading' } }));
    runTool('d2_visitor_forecast', { bjd: profile.bjd || '', start_date: k, days: 1 })
      .then((r) => setExtra((x) => ({ ...x, [k]: { status: 'done', day: (r.ui?.days || [])[0], meta: r.ui?.meta || {} } })))
      .catch((e) => setExtra((x) => ({ ...x, [k]: { status: 'error', error: e.message } })));
  };

  return (
    <div className="page gcal">
      <div className="gcal-bar">
        <button type="button" className="btn" onClick={() => setCur({ y: now.getFullYear(), m: now.getMonth() })}>오늘</button>
        <button type="button" className="icon-btn" onClick={() => move(-1)} aria-label="이전 달"><ChevronLeft size={20} /></button>
        <button type="button" className="icon-btn" onClick={() => move(1)} aria-label="다음 달"><ChevronRight size={20} /></button>
        <h2>{cur.y}년 {cur.m + 1}월</h2>
        <span className="gcal-sp" />
        <button type="button" className="btn" onClick={() => onAsk(`${cur.y}년 ${cur.m + 1}월 제주 축제 · 행사 · 연휴를 찾아서 우리 가게가 챙길 날을 캘린더에 넣어 줘.`)}><Sparkles size={15} /> 이달 행사 넣어 줘</button>
        <button type="button" className="btn primary" onClick={() => setAdding({ date: day || todayKey, kind: '일정', title: '', memo: '', link: '' })}><Plus size={16} /> 일정 추가</button>
      </div>

      <section className="gcal-month">
        <div className="gcal-head">{DAYS.map((d, i) => <span key={d} className={i === 0 ? 'sun' : i === 6 ? 'sat' : ''}>{d}</span>)}</div>
        <div className="gcal-grid">
          {cells.map((d, i) => {
            if (!d) return <span key={`b${i}`} className="gcal-cell blank" />;
            const k = keyOf(cur.y, cur.m, d);
            const list = events.filter((e) => e.date === k);
            const f = fcDay(k);
            const w = f?.weather;
            return (
              <button key={k} type="button" onClick={() => openDay(k)} className={`gcal-cell${k === todayKey ? ' today' : ''}${closed(k) ? ' closed' : ''}`}>
                <span className="gcal-top">
                  <i>{d}</i>
                  {w && w.source !== '과거' && <WeatherMark w={w} />}
                </span>
                {closed(k) && <span className="gcal-off">쉬는 날</span>}
                {f && !closed(k) && f.outlook !== 'same' && <span className={`gcal-fc ${f.outlook}`} title={f.headline}>{f.outlook === 'more' ? '손님 많을 것 같아요' : '손님 적을 것 같아요'}</span>}
                {list.slice(0, 3).map((e) => <span key={e.id} className={`cal-ev k-${KINDS.indexOf(e.kind)}`}>{e.title}</span>)}
                {list.length > 3 && <span className="cal-more">외 {list.length - 3}개</span>}
              </button>
            );
          })}
        </div>
      </section>

      {day && !adding && (
        <Modal title={label(day)} onClose={() => setDay(null)}
          actions={<button type="button" className="btn primary" onClick={() => setAdding({ date: day, kind: '일정', title: '', memo: '', link: '' })}><Plus size={15} /> 이 날 일정 추가</button>}>
          <DaySummary f={fcDay(day)} closed={closed(day)} meta={fc.byDate?.[day] ? fc.meta : extra[day]?.meta} state={fc.byDate?.[day] ? 'done' : extra[day]?.status} error={extra[day]?.error} />
          <div className="mfield">
            일정
            {events.filter((e) => e.date === day).length === 0
              ? <p className="gcal-none">아직 일정이 없어요.</p>
              : (
                <ul className="gcal-list">
                  {events.filter((e) => e.date === day).map((e) => (
                    <li key={e.id}>
                      <span className={`cal-ev k-${KINDS.indexOf(e.kind)}`}>{e.kind}</span>
                      <button type="button" className="gcal-ev-open" onClick={() => setAdding({ ...e, memo: e.memo || '', link: e.link || '' })} title="눌러서 고치기">
                        <b>{e.title}{e.auto && <small> · 자동</small>}</b>
                        {e.memo && <em>{e.memo}</em>}
                      </button>
                      {e.link && <a className="icon-btn" href={e.link} target="_blank" rel="noreferrer" title="관련 페이지 열기"><ExternalLink size={15} /></a>}
                      <button type="button" className="icon-btn" title="지우기" onClick={() => remove(e.id)}><Trash2 size={15} /></button>
                    </li>
                  ))}
                </ul>
              )}
          </div>
        </Modal>
      )}

      {adding && (
        <Modal title={adding.id ? '일정 고치기' : '일정 추가'} onClose={() => setAdding(null)}
          actions={<>
            <button type="button" className="btn" onClick={() => setAdding(null)}>취소</button>
            <button type="button" className="btn primary" disabled={!adding.title.trim()} onClick={save}>저장</button>
          </>}>
          <label>무슨 일인가요?
            <input autoFocus value={adding.title} placeholder="예: 원두 발주, 인스타 올리기, 정기 휴무" onChange={(e) => setAdding({ ...adding, title: e.target.value })}
              onKeyDown={(e) => e.key === 'Enter' && save()} />
          </label>
          <label>날짜
            <input type="date" value={adding.date} onChange={(e) => setAdding({ ...adding, date: e.target.value })} />
          </label>
          <div className="mfield">종류
            <div className="chips-pick">{KINDS.map((k) => <button key={k} type="button" className={adding.kind === k ? 'on' : ''} onClick={() => setAdding({ ...adding, kind: k })}>{k}</button>)}</div>
          </div>
          <label>메모 (선택)
            <textarea rows={3} value={adding.memo || ''} placeholder="예: 장소 · 시간 · 준비할 것" onChange={(e) => setAdding({ ...adding, memo: e.target.value })} />
          </label>
          <label>관련 링크 (선택)
            <input value={adding.link || ''} placeholder="https://" onChange={(e) => setAdding({ ...adding, link: e.target.value })} />
          </label>
        </Modal>
      )}
    </div>
  );
}

// 고른 날의 요약: 날씨 · 손님 예상 · 준비량 한눈에, 그 아래 「자세히 보기」에 근거 · 비슷했던 날 · 날씨 출처까지 (빠짐없이)
// 쉬는 날은 손님 예상을 보여 주지 않는다. 예보 범위 밖 날짜는 열 때 계산한다 (state: loading · done · error).
function DaySummary({ f, closed, meta, state, error }) {
  if (closed) return <p className="gcal-sum">쉬는 날이에요.</p>;
  if (state === 'loading') return <p className="gcal-sum"><span className="gcal-out"><LoaderCircle size={15} className="spin" /> 이 날 손님을 계산하고 있어요…</span></p>;
  if (state === 'error') return <p className="gcal-sum">이 날은 손님 예상을 계산하지 못했어요. {error ? `(${error})` : ''}</p>;
  if (!f) return null;
  const w = f.weather;
  const Icon = f.outlook === 'more' ? TrendingUp : TrendingDown;
  return (
    <div className="gcal-sum">
      {w && w.source !== '과거' && <p>날씨: {w.sky || ''} {w.tmax != null ? `최고 ${w.tmax}°` : ''}{w.pop != null ? ` · 비 올 확률 ${w.pop}%` : ''}</p>}
      <p className={`gcal-out ${f.outlook}`}>{f.outlook !== 'same' && <Icon size={16} />} {f.headline}</p>
      <p>재료 준비: <b>{f.prep}</b>{f.expected ? ` · 예상 손님 ${f.expected}` : ''}{f.factors?.length ? ` · ${f.factors.join(' · ')}` : ''}</p>
      <details>
        <summary>자세히 보기</summary>
        <div className="gcal-detail">
          <WeatherLine w={w} />
          {meta && <Basis day={f} meta={meta} />}
        </div>
      </details>
    </div>
  );
}
