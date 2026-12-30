'use client';

import { Cloud, CloudRain, CloudSnow, CloudSun, History, Sun } from 'lucide-react';

// 캘린더 날씨 표시 — d2_visitor_forecast 의 ui.days[].weather 를 그린다.
//  source 단기예보(~5일) · 중기예보(~10일): 기상청 예보. 비 예보인 날만 손님 예측에 반영(used=true)
//  source 과거: 예보가 나오기 전 날짜. 지난 몇 해 같은 무렵 ASOS 기록 (참고용, 예측에는 안 씀)

const deg = (x) => (x == null ? '' : `${Math.round(x)}°`);

export function SkyIcon({ w, size }) {
  const s = w.sky || '';
  if (s.includes('눈')) return <CloudSnow size={size} />;
  if (w.rain || s.includes('비') || s.includes('소나기')) return <CloudRain size={size} />;
  if (s.includes('흐림')) return <Cloud size={size} />;
  if (s.includes('구름')) return <CloudSun size={size} />;
  return <Sun size={size} />;
}

// 달력 칸 안: 아이콘 + 최고기온 (+ 강수확률 30% 이상). 지난 기록은 흐리게 평균기온만.
export function WeatherMark({ w }) {
  if (!w) return null;
  if (w.source === '과거') {
    return <span className="cal-wx past" title={`예보 전 · 지난 ${w.years}년 이맘때 평균 ${w.tavg}°C, 비 온 날 ${w.rain_share}%`}><History size={11} /> {deg(w.tavg)}</span>;
  }
  const temp = w.tmax != null ? deg(w.tmax) : deg(w.tavg);
  return (
    <span className={`cal-wx${w.rain ? ' rain' : ''}`} title={`${w.source}: ${w.sky || ''} ${w.pop != null ? `강수확률 ${w.pop}%` : ''}`}>
      <SkyIcon w={w} size={11} /> {temp}{w.pop != null && w.pop >= 30 ? ` ${w.pop}%` : ''}
    </span>
  );
}

// 오른쪽 카드: 고른 날짜의 날씨 한 줄 + 예측에 썼는지
export function WeatherLine({ w }) {
  if (!w) return <p className="fc-wx muted">날씨 정보가 없습니다.</p>;
  if (w.source === '과거') {
    return (
      <p className="fc-wx past">
        <History size={14} /> 아직 기상청 예보가 나오지 않은 날입니다 (예보는 약 10일 뒤까지).
        {' '}참고: 지난 {w.years}년 이맘때 평균 {w.tavg}°C, 비 온 날 {w.rain_share}%. 손님 예측에는 쓰지 않았습니다.
      </p>
    );
  }
  const temps = w.tmin != null && w.tmax != null ? `${deg(w.tmin)} ~ ${deg(w.tmax)}` : deg(w.tavg);
  return (
    <p className={`fc-wx${w.rain ? ' rain' : ''}`}>
      <SkyIcon w={w} size={15} /> <b>{w.sky || (w.rain ? '비' : '비 소식 없음')}</b>
      {w.pop != null && ` · 강수확률 ${w.pop}%`}{temps && ` · ${temps}`}
      <span className="src"> (기상청 {w.source}{w.used ? ' · 손님 예측에 반영: 비 온 날끼리 비교' : ' · 비 예보가 없어 요일만으로 비교'})</span>
    </p>
  );
}

// 근거 목록의 날씨 줄
export function weatherBasis(w, meta) {
  const pop = w?.pop != null ? ` · 강수확률 ${w.pop}%` : '';
  if (w && w.source !== '과거' && w.used) return `날씨 예보: 기상청 ${w.source} 비 예보${pop} → 과거 비 온 날끼리 비교`;
  if (w && w.source !== '과거') return `날씨 예보: 기상청 ${w.source} 비 소식 없음${pop} → 날씨 조건 없이 요일로 비교 (맑은 날은 날씨를 넣으면 오히려 덜 맞아서)`;
  if (meta.forecast) return '날씨 예보: 미반영 (기상청 예보는 약 10일 뒤까지만 나옵니다)';
  return '날씨 예보: 미반영 (기상청 예보를 불러오지 못했습니다)';
}
