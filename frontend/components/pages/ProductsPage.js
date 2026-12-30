'use client';

import { useState } from 'react';
import { Lightbulb, Plus, Star, Trash2, TrendingUp } from 'lucide-react';
import { findPage, splitMenus } from '../../lib/pages';
import { pageLabel, segmentOf } from '../../lib/segments';
import Modal from '../Modal';

// 메뉴 (판매 품목) — 위에 「메뉴 추가」, 아래 카드. 카드를 누르면 이름 · 가격 · 대표 지정 · 지우기를 작은 창에서 한다.
// 원본은 가게 정보의 「주요 메뉴 · 상품」(menus) · 대표(signature) · 가격(price) 이라 모든 분석이 같은 목록을 쓴다.
export default function ProductsPage({ profile, setProfile, onOpen }) {
  const [edit, setEdit] = useState(null);           // {name, orig, price, star} · orig 가 없으면 새로 추가
  const items = splitMenus(profile.menus);
  const title = pageLabel('products', findPage('products')?.label || '메뉴', segmentOf(profile.biz));
  const save = () => {
    const name = edit.name.trim();
    if (!name) return;
    const list = edit.orig ? items.map((n) => (n === edit.orig ? name : n)) : items.includes(name) ? items : [...items, name];
    const next = { ...profile, menus: list.join(', ') };
    if (edit.star) { next.signature = name; next.price = edit.price === '' ? '' : Number(edit.price) || ''; }
    else if (profile.signature === edit.orig) next.signature = '';
    setProfile(next);
    setEdit(null);
  };
  const remove = () => {
    const next = { ...profile, menus: items.filter((n) => n !== edit.orig).join(', ') };
    if (profile.signature === edit.orig) next.signature = '';
    setProfile(next);
    setEdit(null);
  };
  const open = (name) => setEdit({ name, orig: name, star: profile.signature === name, price: profile.signature === name ? (profile.price ?? '') : '' });

  return (
    <div className="page plist">
      <div className="gcal-bar">
        <h2>{title} <span className="plist-count">{items.length}</span></h2>
        <span className="gcal-sp" />
        <button type="button" className="btn" onClick={() => onOpen('c1_trend_items')}><TrendingUp size={15} /> 요즘 뜨는 것 보기</button>
        <button type="button" className="btn" onClick={() => onOpen('c3_product_concepts')}><Lightbulb size={15} /> 새 메뉴 아이디어</button>
        <button type="button" className="btn primary" onClick={() => setEdit({ name: '', orig: '', star: false, price: '' })}><Plus size={16} /> 추가</button>
      </div>
      {!items.length ? (
        <section className="card idle center-col">
          <p>아직 등록한 {title}가 없어요.</p>
          <button type="button" className="btn primary" onClick={() => setEdit({ name: '', orig: '', star: false, price: '' })}><Plus size={15} /> 첫 번째 추가하기</button>
        </section>
      ) : (
        <div className="plist-grid">
          {items.map((name) => {
            const star = profile.signature === name;
            return (
              <button key={name} type="button" className={`plist-card${star ? ' star' : ''}`} onClick={() => open(name)}>
                {star && <span className="plist-badge"><Star size={12} fill="currentColor" /> 대표</span>}
                <b>{name}</b>
                {star && profile.price ? <span className="plist-price">{Number(profile.price).toLocaleString()}원</span> : null}
              </button>
            );
          })}
        </div>
      )}

      {edit && (
        <Modal title={edit.orig ? '고치기' : `${title} 추가`} onClose={() => setEdit(null)}
          actions={<>
            {edit.orig && <button type="button" className="btn danger-link" onClick={remove}><Trash2 size={14} /> 지우기</button>}
            <span className="gcal-sp" />
            <button type="button" className="btn" onClick={() => setEdit(null)}>취소</button>
            <button type="button" className="btn primary" disabled={!edit.name.trim()} onClick={save}>저장</button>
          </>}>
          <label>이름
            <input autoFocus value={edit.name} placeholder="예: 한라봉 에이드" onChange={(e) => setEdit({ ...edit, name: e.target.value })}
              onKeyDown={(e) => e.key === 'Enter' && save()} />
          </label>
          <label className="check-row">
            <input type="checkbox" checked={edit.star} onChange={(e) => setEdit({ ...edit, star: e.target.checked })} />
            우리 가게 대표로 정하기
          </label>
          {edit.star && (
            <label>가격 (원)
              <input type="number" inputMode="numeric" value={edit.price} placeholder="예: 6800" onChange={(e) => setEdit({ ...edit, price: e.target.value })} />
            </label>
          )}
        </Modal>
      )}
    </div>
  );
}
