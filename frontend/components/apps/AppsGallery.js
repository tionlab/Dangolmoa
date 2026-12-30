'use client';

import { useEffect, useState } from 'react';
import { Hourglass, Pin, Wrench } from 'lucide-react';
import { AREAS } from '../../lib/tools';
import { SEGMENTS, fits, segmentOf, titleFor } from '../../lib/segments';
import { loadPins, togglePin } from '../../lib/pins';
import PageIcon from '../PageIcon';

// 앱스: 우리 업종에 맞는 툴만 보인다 (맞지 않는 툴은 숨김). 위쪽 분류 탭(전체 · 매출 · 메뉴 · 홍보 · 상권 · 관리)으로 걸러 보고,
// 자주 쓰는 툴은 핀으로 맨 위(와 왼쪽 메뉴)에 둔다. 누르면 툴 화면이 열리고 바로 시작한다.
// 분류: 아래 CAT 에 없으면 툴 이름 앞 글자(a 관리 · b 매출 · c 메뉴 · d 홍보)로 정한다.
const CAT = {
  b1_sales_diagnosis: 'sales', b2_improvement_plan: 'sales', d2_visitor_forecast: 'sales', e2_loyalty_event: 'sales',
  c1_trend_items: 'menu', c3_product_concepts: 'menu', e3_seasonal_produce: 'menu',
  d1: 'promo', d2: 'promo', d3: 'promo', d4: 'promo',
  b3_location_score: 'area', c2_industry_ranking: 'area', e1_local_index: 'area', e4_partnership: 'area', a1: 'area',
};
const BY_PREFIX = { a: 'admin', b: 'sales', c: 'menu', d: 'promo', e: 'area' };
const catOf = (i) => CAT[i.id] || CAT[i.open] || BY_PREFIX[String(i.id)[0]] || 'admin';
const TABS = [['all', '전체'], ['sales', '매출'], ['menu', '메뉴'], ['promo', '홍보'], ['area', '상권'], ['admin', '관리']];
const MENU_WORD = { cafe: '메뉴', food: '메뉴', service: '메뉴' };
export function appItems(extras, seg) {
  return [
    ...AREAS.flatMap((a) => a.tools.map((t) => {
      const key = t.live || t.id;
      return { id: t.id, open: t.live || t.auto || t.id, title: titleFor(key, t.title, seg), sub: t.output, icon: t.icon,
        hold: a.pending && !t.live && !t.auto, fit: fits(key, seg) };
    })),
    ...(extras || []).filter((t) => !t.hidden).map((t) => ({ id: t.id, open: t.id, title: titleFor(t.id, t.title, seg), sub: t.output || '',
      icon: Wrench, hold: false, fit: fits(t.id, seg) })),
  ].filter((i) => i.fit);
}

export default function AppsGallery({ onOpen, extras = [], profile = {}, dev = false }) {
  const [pins, setPins] = useState([]);
  useEffect(() => {
    setPins(loadPins());
    const on = (e) => setPins(e.detail || loadPins());
    window.addEventListener('jeju-pins', on);
    return () => window.removeEventListener('jeju-pins', on);
  }, []);
  const seg = segmentOf(profile.biz);
  const items = dev ? appItems(extras, 'general') : appItems(extras, seg);   // /dev: 모든 툴
  const [tab, setTab] = useState('all');
  const tabs = TABS.filter(([k]) => k === 'all' || items.some((i) => catOf(i) === k));   // 툴이 없는 분류는 숨김
  const shown = tab === 'all' ? items : items.filter((i) => catOf(i) === tab);
  const pinned = tab === 'all' ? pins.map((p) => items.find((i) => i.id === p.id)).filter(Boolean) : [];
  const rest = shown.filter((i) => !pinned.some((p) => p.id === i.id));

  const tile = (i, on) => (
    <div key={i.id} className={`gal-tile${i.hold ? ' hold' : ''}`}>
      <button type="button" className="gal-open" onClick={() => onOpen(i.open)} title={i.sub}>
        <span className="gal-thumb"><PageIcon id={i.id} icon={i.icon} size={30} /></span>
        <span className="gal-name">{i.title}</span>
        {i.hold && <span className="gal-badge"><Hourglass size={10} /> 준비 중</span>}
      </button>
      <button type="button" className={`gal-pin${on ? ' on' : ''}`} title={on ? '즐겨찾기 빼기' : '즐겨찾기 (맨 위와 메뉴에 고정)'}
        onClick={() => setPins(togglePin(i))}><Pin size={13} fill={on ? 'currentColor' : 'none'} /></button>
    </div>
  );

  return (
    <div className="page apps appgal">
      <div className="gcal-bar">
        <h2>앱스</h2>
        <span className="plist-count">{seg === 'general' ? `${items.length}가지` : `${SEGMENTS[seg].label} 가게에 맞는 ${items.length}가지`}</span>
      </div>
      <div className="chips-pick gal-tabs" role="tablist">
        {tabs.map(([k, label]) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>
            {k === 'menu' ? (MENU_WORD[seg] || '상품') : label}
          </button>
        ))}
      </div>
      {pinned.length > 0 && (
        <section className="gal-group">
          <div className="gal-head"><Pin size={14} /><b>즐겨찾기</b></div>
          <div className="gal-grid">{pinned.map((i) => tile(i, true))}</div>
        </section>
      )}
      <section className="gal-group">
        {pinned.length > 0 && <div className="gal-head"><b>전체</b></div>}
        <div className="gal-grid">{rest.map((i) => tile(i, pins.some((p) => p.id === i.id)))}</div>
      </section>
    </div>
  );
}
