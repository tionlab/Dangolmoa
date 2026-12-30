'use client';

import { useState } from 'react';
import { Clapperboard, FileText, Images, PenLine, RefreshCw, Trash2 } from 'lucide-react';
import { API_BASE, fetchPageData, savePageData } from '../../lib/api';
import { storeId } from '../../lib/store';
import usePageData from '../pages/usePageData';
import Modal from '../Modal';
import ResultView from '../ResultView';

// 만드는 툴(홍보 영상 · 카드뉴스 · 홍보 문구 · 처방전)의 「이전에 만든 것」. 가게 자료 저장소(tool_history)에 툴별 최근 20개를 둔다.
export const MAKERS = { d5_promo_video: Clapperboard, d3_card_news: Images, d2_promo_copy: PenLine, a4_report: FileText };

// 결과 화면에서 다시 볼 만한 것만 떼어 둔다 (영상 · 그림 · 파일 링크 · 카드)
export function snapshot(result) {
  const blocks = result?.ui?.kind === 'report' ? result.ui.blocks || [] : [result?.ui].filter(Boolean);
  const keep = blocks.filter((b) => ['video', 'images', 'link', 'cards'].includes(b.kind)).slice(0, 4);
  return { title: result?.ui?.title || '', blocks: keep };
}

// 서버에 바로 쓴다 (오래 걸리는 작업 중 화면을 떠나도 빠지지 않게). 채팅에서 에이전트가 만든 것도 여기로 (ChatApp).
async function change(fn) {
  const sid = storeId();
  if (!sid) return;
  const cur = (await fetchPageData(sid, 'tool_history').catch(() => ({ value: {} }))).value || {};
  const next = fn(cur);
  await savePageData(sid, 'tool_history', next).catch(() => {});
  window.dispatchEvent(new CustomEvent('jeju-store-changed', { detail: ['tool_history'] }));
}
export const recordHistory = (toolId, item) => MAKERS[toolId] && change((cur) => ({ ...cur, [toolId]: [{ id: `${Date.now()}`, at: Date.now(), ...item }, ...(cur[toolId] || [])].slice(0, 20) }));

export function useToolHistory(toolId) {
  const [all] = usePageData('tool_history', {});
  const list = (all && all[toolId]) || [];
  const add = (item) => recordHistory(toolId, item);
  const remove = (id) => change((cur) => ({ ...cur, [toolId]: (cur[toolId] || []).filter((x) => x.id !== id) }));
  return [list, add, remove];
}

function Thumb({ item }) {
  const img = item.blocks.find((b) => b.kind === 'images')?.items?.[0]?.src;
  const vid = item.blocks.find((b) => b.kind === 'video');
  // eslint-disable-next-line @next/next/no-img-element
  if (img) return <img src={`${API_BASE}${img}`} alt="" />;
  if (vid) return <span className="th-ico"><Clapperboard size={22} /></span>;
  return <span className="th-ico"><FileText size={22} /></span>;
}

export default function ToolHistory({ toolId, list, remove, onRemake }) {
  const [open, setOpen] = useState(null);
  if (!list.length) return null;
  return (
    <section className="hist-strip">
      <h3>이전에 만든 것 <span className="plist-count">{list.length}</span></h3>
      <div className="hist-row">
        {list.map((it) => (
          <button key={it.id} type="button" className="hist-card" onClick={() => setOpen(it)}>
            <Thumb item={it} />
            <b>{it.title || '만든 것'}</b>
            <em>{new Date(it.at).toLocaleString('ko-KR', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })}</em>
          </button>
        ))}
      </div>
      {open && (
        <Modal wide title={open.title || '이전에 만든 것'} onClose={() => setOpen(null)}
          actions={<>
            <button type="button" className="btn danger-link" onClick={() => { remove(open.id); setOpen(null); }}><Trash2 size={14} /> 목록에서 빼기</button>
            <span className="gcal-sp" />
            <button type="button" className="btn primary" onClick={() => { setOpen(null); onRemake(open.values || {}); }}><RefreshCw size={14} /> 이 내용으로 다시 만들기</button>
          </>}>
          {open.blocks.map((b, i) => <ResultView key={i} ui={b} />)}
        </Modal>
      )}
    </section>
  );
}
