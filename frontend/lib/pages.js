// 업무 페이지 — 사장님이 디지털로 하는 일을 앱 안에서 처리하는 화면 (11/16 회의 결정).
// 페이지를 추가하려면: ① 여기에 한 줄 ② components/pages/<이름>Page.js 작성 ③ components/pages/index.js 의 PAGE_VIEWS 에 연결.
import { CalendarDays, ChartColumn, MapPinned, Newspaper, ShoppingBasket, Store } from 'lucide-react';
import { RECORDS, SEGMENT_TABS } from './records';

export const WORK_PAGES = [
  { id: 'calendar', label: '캘린더', icon: CalendarDays, tone: 'sea', summary: '가게 일정표 · 휴무일 · 행사' },
  { id: 'sales', label: '매출 분석', icon: ChartColumn, tone: 'plum', summary: '우리 매출을 빠르게 그림으로' },
  { id: 'map', label: '지도', icon: MapPinned, tone: 'leaf', summary: '우리 가게 상권 분석' },
  { id: 'newsroom', label: '뉴스룸', icon: Newspaper, tone: 'sky', summary: 'AI 가 만든 뉴스 · 업무 요약 모아 보기' },
  { id: 'products', label: '판매 품목', icon: ShoppingBasket, tone: 'sea', summary: '우리 가게가 파는 품목' },
];

// 업종 특화 탭 (lib/records.js): 재료 · 발주, 객실 · 예약, 체험 예약, 택배 주문, 예약 손님, 단골 손님
export const RECORD_PAGES = Object.values(RECORDS).map((r) => ({ id: r.key, label: r.label, icon: r.icon, tone: 'leaf', summary: '' }));
// 「가게 정보」 한 탭에 묶는 것: 메뉴(판매 품목) + 우리 업종 특화 탭. 위쪽 전환 버튼으로 오간다 (components/pages/StoreHub.js)
// all=true(/dev): 업종과 상관없이 모든 특화 탭
export const STORE_PAGE = { id: 'shop', label: '가게 정보', icon: Store, tone: 'sea', summary: '메뉴 · 업종 기록 한곳에서' };
export const storeTabsFor = (seg, all = false) => ['products', ...(all ? RECORD_PAGES.map((p) => p.id) : (SEGMENT_TABS[seg] || SEGMENT_TABS.general))];
export const STORE_IDS = ['shop', 'products', ...RECORD_PAGES.map((p) => p.id)];
// 왼쪽 메뉴에 보일 페이지: 캘린더 · 매출 분석 · 지도 · 뉴스룸 + 가게 정보
export const pagesFor = () => [...WORK_PAGES.filter((p) => p.id !== 'products'), STORE_PAGE];
export const findPage = (id) => (id === 'shop' ? STORE_PAGE : null) || WORK_PAGES.find((p) => p.id === id) || RECORD_PAGES.find((p) => p.id === id) || null;

// 브라우저 사본 (화면을 빨리 띄우는 용도). 원본은 서버 DB 이고 components/pages/usePageData.js 가 둘을 맞춘다.
export function loadLocal(key, fallback) {
  try { const v = JSON.parse(localStorage.getItem(`jeju-agent-${key}`) || 'null'); return v ?? fallback; } catch (_) { return fallback; }
}

export function saveLocal(key, value) {
  try { localStorage.setItem(`jeju-agent-${key}`, JSON.stringify(value)); } catch (_) { /* quota */ }
}

// 메뉴 글자("아메리카노, 당근케이크") ↔ 목록
export function splitMenus(text) {
  const out = [];
  let buf = '';
  let depth = 0;
  for (const ch of String(text || '')) {             // 괄호 안 쉼표(「케이크(A는 당근, B는 더 당근)」)는 나누지 않는다
    if (ch === '(' || ch === '[') depth += 1;
    if ((ch === ')' || ch === ']') && depth > 0) depth -= 1;
    if ((ch === ',' || ch === '\n') && depth === 0) { out.push(buf); buf = ''; } else buf += ch;
  }
  out.push(buf);
  return out.map((s) => s.trim()).filter(Boolean);
}
