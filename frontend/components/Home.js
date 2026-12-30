'use client';

import { useEffect, useRef, useState } from 'react';
import { CalendarDays, ChevronRight, LoaderCircle, MessagesSquare, Sparkles, Store } from 'lucide-react';
import { fetchJSON } from '../lib/api';
import { completeness } from '../lib/profile';
import { MENUS, segmentOf, titleFor } from '../lib/segments';
import { findTool } from '../lib/tools';
import { loadPins } from '../lib/pins';
import { storeId } from '../lib/store';
import PageIcon from './PageIcon';
import ResultView from './ResultView';
import { easy, plainBlock } from '../lib/plain';
import usePageData from './pages/usePageData';
import { SkyIcon } from './pages/CalendarWeather';
import Mascot from './Mascot';

// 홈 — 사장님이 아침에 한 번 보면 되는 것: 에이전트의 오늘의 브리핑, 이번 주 손님 예보, 우리 매출 위치, 시즌 흐름과 행사,
// 요즘 뜨는 품목 · 제철 농산물, 다가오는 일정. 자료는 /api/home (툴 결과에서 골라 옴), 브리핑은 /api/home/…/brief.
// 브리핑은 매일 새벽 5시(그리고 서버 · 앱이 켜진 직후)에 미리 만들어 둔다 (server/home_routes.py _dawn_loop). 그래서 보통은 바로 뜬다.
export default function Home({ profile, sync, onOpen }) {
  const [data, setData] = useState(null);
  const [brief, setBrief] = useState(null);
  const sig = [profile.biz, profile.bjd, profile.monthly_sales, profile.monthly_cnt].join('|');
  const syncState = sync?.state || 'saved';
  const asked = useRef(null);                          // 마지막으로 서버에 물어본 가게 정보

  // 서버는 DB 의 가게 정보로 계산한다 → 가게 정보를 불러오는 중 · 저장 중이면 기다렸다가, 끝나면 바로 묻는다 (고정 대기 없음)
  useEffect(() => {
    const sid = storeId();
    if (!sid || !profile.biz || syncState === 'loading' || syncState === 'saving' || asked.current === sig) return;   // 가게 등록 전에는 묻지 않음 (AI 호출 아끼기)
    asked.current = sig;
    let alive = true;
    setData(null); setBrief(null);
    fetchJSON(`/api/home/${sid}`).then((d) => alive && setData(d)).catch(() => alive && setData({ ok: false }));
    fetchJSON(`/api/home/${sid}/brief`).then((b) => alive && setBrief(b)).catch(() => alive && setBrief({ ok: false }));
    return () => { alive = false; };
  }, [sig, syncState]);

  // 맨 위 한 줄: 오늘 날씨(가볍게 따로 불러옴) + 오늘 일정 (사장님 · 에이전트가 적은 것만, 자동으로 넣은 일정은 뺌)
  const [wx, setWx] = useState(null);
  useEffect(() => {
    const sid = storeId();
    if (!sid || syncState === 'loading') return undefined;
    let alive = true;
    fetchJSON(`/api/home/${sid}/today`).then((d) => alive && setWx(d.weather || null)).catch(() => {});
    return () => { alive = false; };
  }, [profile.bjd, profile.address, syncState === 'loading']);
  const [calendar] = usePageData('calendar', []);
  const now = new Date();
  const todayKey = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const todays = (Array.isArray(calendar) ? calendar : []).filter((e) => e.date === todayKey && !e.auto);

  const done = completeness(profile);
  const ready = profile.biz;
  const seg = segmentOf(profile.biz);
  const [pins, setPins] = useState([]);
  useEffect(() => {
    setPins(loadPins());
    const on = (e) => setPins(e.detail || loadPins());
    window.addEventListener('jeju-pins', on);
    return () => window.removeEventListener('jeju-pins', on);
  }, []);
  // 자주 쓰는 도구: 즐겨찾기 먼저, 그다음 우리 업종에 맞춘 바로가기 (lib/segments.js MENUS)
  const quick = [...pins.map((p) => ({ id: p.open, title: p.title, pin: true })),
    ...(MENUS[seg] || MENUS.general).map((id) => { const t = findTool(id); const key = t?.live || id; return { id: t?.live || t?.auto || id, title: titleFor(key, t?.title || id, seg) }; })]
    .filter((x, i, a) => a.findIndex((y) => y.id === x.id) === i).slice(0, 8);
  return (
    <div className="page home dash">
      <section className="card dash-brief">
        <div className="dash-hello">
          <span className="hero-logo"><Mascot size={64} /></span>
          <div>
            <div className="hero-eyebrow">{new Date().toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', weekday: 'long' })} · {[profile.bjd, profile.biz].filter(Boolean).join(' · ') || '가게 정보 없음'}</div>
            <h1>안녕하세요, {profile.name ? `${profile.name} ` : ''}사장님.</h1>
          </div>
          {ready && <TodayBar wx={wx} events={todays} onOpen={onOpen} />}
        </div>
        {!ready ? (
          <div className="dash-empty">
            <p>가게를 등록하면 손님 예보 · 매출 위치 · 시즌 흐름을 매일 정리해 드립니다.</p>
            <button type="button" className="btn primary" onClick={() => onOpen('onboarding')}><Store size={14} /> 가게 등록하기</button>
          </div>
        ) : !brief ? (
          <div className="dash-loading has-face"><Mascot size={40} bob /> AI 도우미가 오늘 브리핑을 정리하고 있어요…</div>
        ) : brief.ok === false ? (
          <div className="dash-loading">브리핑을 불러오지 못했습니다. 잠시 뒤 다시 열어 주세요.</div>
        ) : (
          <div className="dash-brief-body">
            <div>
              <div className="dash-tag"><Sparkles size={13} /> 오늘의 브리핑</div>
              <h2>{brief.headline}</h2>
              <ul className="dash-lines">{brief.lines.map((l) => <li key={l}>{l}</li>)}</ul>
            </div>
            {brief.todo?.length > 0 && (
              <div className="dash-todo">
                <b>이번 주 할 일</b>
                <ul>{brief.todo.map((l) => <li key={l}>{l}</li>)}</ul>
                <button type="button" className="btn" onClick={() => onOpen('chat')}><MessagesSquare size={14} /> AI 도우미에게 더 묻기</button>
              </div>
            )}
          </div>
        )}
        {ready && done.pct < 70 && (
          <button type="button" className="dash-fill" onClick={() => onOpen('settings')}>가게 정보가 {done.pct}% 채워졌어요. 더 채우면 분석이 정확해집니다 <ChevronRight size={14} /></button>
        )}
      </section>

      {ready && (
        <div className="dash-quick">
          <span>자주 쓰는 도구</span>
          {quick.map((q) => <button key={q.id} type="button" className={q.pin ? 'pin' : ''} onClick={() => onOpen(q.id)}>{q.title}</button>)}
          <button type="button" className="more" onClick={() => onOpen('apps')}>전체 보기</button>
        </div>
      )}

      {ready && (
        <div className="dash-grid">
          <Panel title="이번 주 손님 예보" sub={data?.forecast?.area ? `${data.forecast.area} 방문 인구 · 평소 같은 요일 대비` : ''} more="캘린더" onMore={() => onOpen('calendar')}
            loading={!data} empty={data && !data.forecast?.ok && '이 동네는 아직 손님 예보를 지원하지 않습니다 (애월 · 한림 · 구좌 · 연동 · 중문 · 표선).'}>
            {data?.forecast?.bars?.map((b, i) => <ResultView key={i} ui={plainBlock({ ...b, title: '' })} />)}
          </Panel>
          <Panel title="우리 매출 위치" sub="같은 업종 · 동네 가게 대비" more="자세히" onMore={() => onOpen('b1_sales_diagnosis')}
            loading={!data} empty={data && !data.sales?.ok && '월평균 매출을 넣으면 동네 가게들과 비교해 드립니다.'}>
            {data?.sales?.stats?.map((b, i) => <ResultView key={i} ui={plainBlock(b)} />)}
            {data?.sales?.causes?.[0]?.items?.[0] && <p className="dash-note">가장 큰 원인: <b>{easy(data.sales.causes[0].items[0].title)}</b></p>}
          </Panel>
          <Panel title="시즌 흐름" sub={data?.season?.now ? `지금 ${data.season.month}은 ${data.season.now} · 다음 달 ${data.season.next || '-'}` : ''} more="시즌 달력"
            onMore={() => onOpen('d1_season_calendar')} loading={!data} wide>
            {data?.season?.lines?.map((b, i) => <ResultView key={i} ui={plainBlock({ ...b, title: '' })} />)}
            {(data?.season?.events_now?.length > 0 || data?.season?.events_next?.length > 0) && (
              <div className="dash-chips">
                {data.season.events_now.map((e) => <i key={e} className="now">{data.season.month} · {e}</i>)}
                {data.season.events_next.map((e) => <i key={e}>{data.season.next_month} · {e}</i>)}
              </div>
            )}
          </Panel>
          <Panel title={data?.trend?.rising === false ? '품목 흐름 (모두 작년보다 줄어듦)' : '요즘 뜨는 품목'} sub="외식 · 상품 매출 전년 대비" more="자세히"
            onMore={() => onOpen('c1_trend_items')} loading={!data} empty={data && !data.trend?.items?.length && '우리 업종에 맞는 품목 자료가 없습니다.'}>
            {data?.trend?.bars?.map((b, i) => <ResultView key={i} ui={plainBlock({ ...b, title: '' })} />)}
          </Panel>
          <Panel title="다가오는 일정 · 이달 준비" sub="2주 안 캘린더 · 제철 농산물" more="캘린더" onMore={() => onOpen('calendar')} loading={!data}>
            {data?.calendar?.length > 0
              ? <ul className="dash-cal">{data.calendar.map((e) => <li key={e.id}><CalendarDays size={13} /><time>{e.date.slice(5).replace('-', '/')}</time><span className={`k k-${e.kind}`}>{e.kind}</span>{e.title}</li>)}</ul>
              : data && <p className="dash-note">2주 안에 잡힌 일정이 없습니다. 채팅에서 「다음 주 화요일 휴무 넣어 줘」처럼 말하면 바로 넣어 드려요.</p>}
            {data?.produce?.items?.length > 0 && <p className="dash-note">{data.produce.month} 손님 증정용 제철 농산물: <b>{data.produce.items.map((x) => String(x).split(':')[0]).join(', ')}</b></p>}
          </Panel>
        </div>
      )}
    </div>
  );
}

// 오늘 날씨 · 오늘 일정 (최대 3개, 나머지는 「외 N개」). 누르면 캘린더
function TodayBar({ wx, events, onOpen }) {
  const deg = (x) => (x == null ? '' : `${Math.round(x)}°`);
  return (
    <div className="dash-today">
      {wx && (
        <div className={`dt-wx${wx.rain ? ' rain' : ''}`}>
          <SkyIcon w={wx} size={22} />
          <span><b>{wx.sky || (wx.rain ? '비' : '오늘 날씨')}</b>{wx.tmin != null && wx.tmax != null && (deg(wx.tmin) === deg(wx.tmax) ? ` ${deg(wx.tmax)}` : ` ${deg(wx.tmin)} / ${deg(wx.tmax)}`)}
            <em>{wx.place}{wx.pop != null ? ` · 비 올 확률 ${wx.pop}%` : ''}</em></span>
        </div>
      )}
      <button type="button" className="dt-cal" onClick={() => onOpen('calendar')}>
        <CalendarDays size={15} />
        {events.length ? (
          <span>{events.slice(0, 3).map((e) => <i key={e.id}>{e.kind && <small className={`k k-${e.kind}`}>{e.kind}</small>}{e.title}</i>)}
            {events.length > 3 && <em>외 {events.length - 3}개</em>}</span>
        ) : <span><em>오늘 적어 둔 일정이 없어요</em></span>}
      </button>
    </div>
  );
}

function Panel({ title, sub, more, onMore, loading, empty, wide, children }) {
  return (
    <section className={`card dash-panel${wide ? ' wide' : ''}`}>
      <div className="card-head">
        <h3>{title}</h3>
        {sub && <span className="card-sub">{sub}</span>}
        {more && <button type="button" className="btn link dash-more" onClick={onMore}>{more} <ChevronRight size={14} /></button>}
      </div>
      {loading ? <div className="dash-loading"><LoaderCircle size={15} className="spin" /> 불러오는 중…</div> : empty ? <p className="dash-note">{empty}</p> : children}
    </section>
  );
}
