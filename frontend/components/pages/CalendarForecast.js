'use client';

import { useEffect, useState } from 'react';
import { CircleAlert, LoaderCircle, TrendingDown, TrendingUp, Minus } from 'lucide-react';
import { runTool } from '../../lib/api';
import { WeatherLine, weatherBasis } from './CalendarWeather';

// 캘린더용 손님 예보 — D2 방문객 예측(d2_visitor_forecast)을 오늘부터 4주 실행해 날짜별로 붙인다. 날씨는 CalendarWeather.js
// '손님' 은 가게 매출이 아니라 동네(읍면동) 방문 인구 기준이며, 그 근거를 날짜마다 그대로 보여 준다.
const TOOL = 'd2_visitor_forecast';
const DAYS = 28;

export function useVisitorForecast(bjd, emd) {
  const [state, setState] = useState({ status: 'loading' });
  useEffect(() => {
    let alive = true;
    setState({ status: 'loading' });
    const args = { days: DAYS, ...(emd ? { emd } : {}), ...(bjd ? { bjd } : {}) };
    runTool(TOOL, args)
      .then((r) => {
        if (!alive) return;
        const ui = r.ui || {};
        const byDate = Object.fromEntries((ui.days || []).map((d) => [d.date, d]));
        setState({ status: 'done', byDate, meta: ui.meta || {}, caveats: r.caveats || [] });
      })
      .catch((e) => alive && setState({ status: 'error', error: e.message }));
    return () => { alive = false; };
  }, [bjd, emd]);
  return state;
}

// 달력 칸 안의 작은 표시. 평소와 비슷한 날은 비워 둔다.
export function ForecastChip({ day }) {
  if (!day || day.outlook === 'same') return null;
  const up = day.outlook === 'more';
  const strong = day.strong ?? day.headline.endsWith('높음');   // 예전 저장분은 strong 이 없음
  return (
    <span className={`cal-fc ${up ? 'up' : 'down'}${strong ? ' strong' : ''}`} title={day.headline}>
      {up ? '▲' : '▼'} 손님 {up ? '많음' : '적음'}
    </span>
  );
}

const pct = (x) => `${Math.round(x * 100)}%`;
const BASE = { 평일: '평일(월~금)', 토: '토요일', '일·공휴일': '일요일 · 공휴일' };

export function Basis({ day, meta }) {
  const conds = day.conds.join(' · ');
  return (
    <div className="fc-basis">
      <b>근거</b>
      <p>
        {meta.period} 동안 {meta.emd}에서 「{conds}」이었던 날 <b>{day.n}일</b>을 살펴보니,
        {' '}<b>{day.n_more}일({day.p_more}%)</b>은 「평소」보다 방문 인구가 5% 넘게 많았고,
        {' '}<b>{day.n_less}일({day.p_less}%)</b>은 5% 넘게 적었습니다.
        {' '}가운데 값은 평소의 {pct(day.index)}입니다 (절반이 {pct(day.low)} ~ {pct(day.high)} 사이).
      </p>
      <ul>
        <li>방문 인구: {meta.dataset} · {meta.emd} · {meta.period} ({meta.n_days}일)</li>
        <li>지난 날씨: {meta.weather_dataset} · {meta.station} 관측소</li>
        <li>{weatherBasis(day.weather, meta)}</li>
        {day.holiday && <li>공휴일: {day.holiday}</li>}
        {day.relaxed.length > 0 && <li>닮은 날이 적어 「{day.relaxed.join(' · ')}」 조건은 빼고 찾았습니다.</li>}
        {day.weak && <li className="warn">닮은 날이 5일 미만이라 근거가 부족합니다.</li>}
        {day.similar_dates.length > 0 && <li>참고한 최근 닮은 날: {day.similar_dates.join(', ')}</li>}
      </ul>
      <p className="card-sub">「평소」는 그날 앞뒤 4주 {BASE[day.daytype] || day.daytype} 방문 인구의 평균입니다. {meta.basis}</p>
    </div>
  );
}

// 오른쪽 카드 안: 고른 날짜의 손님 예보 + 근거 + 지역 선택
export function ForecastPanel({ fc, picked, emd, setEmd }) {
  if (fc.status === 'loading') return <div className="fc-box center"><LoaderCircle size={16} className="spin" /> 손님 예보 계산 중…</div>;
  if (fc.status === 'error') return <div className="fc-box"><div className="error"><CircleAlert size={15} /> 손님 예보를 불러오지 못했습니다: {fc.error}</div></div>;
  const { meta } = fc;
  const select = (
    <select value={emd || meta.emd || ''} onChange={(e) => setEmd(e.target.value)} aria-label="예보 지역">
      {!meta.emd && <option value="">지역 고르기</option>}
      {(meta.supported || []).map((x) => <option key={x} value={x}>{x}</option>)}
    </select>
  );
  if (!meta.emd) {
    return (
      <div className="fc-box">
        <div className="notice warn"><span>가게 위치({meta.unsupported})는 아직 손님 예보를 지원하지 않습니다. 가까운 읍면동을 골라 보세요.</span></div>
        <div className="fc-head">{select}</div>
      </div>
    );
  }
  const day = fc.byDate[picked];
  const Icon = day?.outlook === 'more' ? TrendingUp : day?.outlook === 'less' ? TrendingDown : Minus;
  return (
    <div className="fc-box">
      <div className="fc-head"><span className="f-label">손님 예보</span>{meta.generated_at && <span className="card-sub">{meta.generated_at.slice(5, 10).replace('-', '/')} {meta.generated_at.slice(11, 16)} 기준</span>}{select}</div>
      {!day && <p className="card-sub">손님 예보는 오늘부터 4주 뒤까지 볼 수 있습니다.</p>}
      {day && (
        <>
          <div className={`fc-head-line ${day.outlook}`}><Icon size={18} /> <b>{day.headline}</b></div>
          <WeatherLine w={day.weather} />
          <p className="fc-prep">준비량: <b>{day.prep}</b>{day.expected && ` · 예상 손님 ${day.expected}`}{day.factors.length > 0 && ` · ${day.factors.join(' · ')}`}</p>
          <Basis day={day} meta={meta} />
          {meta.dummy && <div className="notice warn"><span>가상(더미) 데이터로 계산한 결과입니다.</span></div>}
        </>
      )}
    </div>
  );
}
