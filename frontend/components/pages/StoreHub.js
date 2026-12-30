'use client';

import { Store } from 'lucide-react';
import { storeTabsFor, findPage } from '../../lib/pages';
import { pageLabel, segmentOf } from '../../lib/segments';
import PageIcon from '../PageIcon';
import ProductsPage from './ProductsPage';
import RecordsPage from './RecordsPage';

// 「가게 정보」 한 탭: 위쪽 전환 버튼으로 메뉴(판매 품목) · 업종 특화 탭(재료 · 발주 / 단골 손님 / 객실 · 예약 …)을 오간다.
// 전환하면 주소(#inventory 등)도 바뀌어서 에이전트 · 홈 바로가기가 하위 탭을 바로 열 수 있다.
export default function StoreHub({ tab, dev = false, ...props }) {
  const seg = segmentOf(props.profile.biz);
  const tabs = storeTabsFor(seg, dev);
  const cur = tabs.includes(tab) ? tab : tabs[0];
  return (
    <div className="settings-wrap store-hub">
      <div className="settings-bar">
        <span className="sb-ico"><PageIcon id="store" icon={Store} size={18} /></span>
        <b>가게 정보</b>
        <div className="seg hub-seg" role="tablist">
          {tabs.map((id) => {
            const p = findPage(id);
            const Icon = p.icon;
            return (
              <button key={id} type="button" role="tab" aria-selected={cur === id} className={cur === id ? 'on' : ''} onClick={() => props.onOpen(id)}>
                <Icon size={14} /> {pageLabel(id, p.label, seg)}
              </button>
            );
          })}
        </div>
      </div>
      {cur === 'products' ? <ProductsPage {...props} /> : <RecordsPage kind={cur} {...props} />}
    </div>
  );
}
