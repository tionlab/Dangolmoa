// 결과 블록을 사장님 눈높이로: 계산식 · 자료 출처 같은 설명(메타 문구)은 화면 본문에서 빼서 「자세한 설명」으로 모은다.
// 툴(백엔드)이 무엇을 보내든 화면에서 한 번 더 걸러 준다. notes 배열에 뺀 설명을 넣는다.
const META = /÷|×|=|가정|추정|표본|자료|데이터|허브|센터|카드 |기준|API|격자|지수|중앙값|분위|\d{6}|가중|환산|정리본|명세/;

// 어려운 이름 → 쉬운 이름 (숫자 타일 · 그래프 이름)
const WORDS = [[/매출 지수/g, '동네 평균 대비'], [/상권 점포당 평균/g, '동네 같은 업종 평균'], [/추정 위치/g, '우리 가게 순위'], [/객단가/g, '손님 1명당 결제'],
  [/객수/g, '손님 수'], [/외국인 입도/g, '외국인 관광객'], [/법정동/g, '동네'], [/입도객/g, '관광객'], [/유동인구/g, '오가는 사람'], [/상권/g, '동네 가게들']];
// 내부 툴 이름(b1_sales_diagnosis 등)이 글에 섞여 나오면 화면 이름으로 바꾼다 (안전망)
const TOOL_NAMES = { b1_sales_diagnosis: '동네 대비 매출 진단', b2_improvement_plan: '매출 올릴 실행 과제', b3_location_score: '입지 점수',
  c1_trend_items: '뜨는 메뉴 · 상품 찾기', c2_industry_ranking: '동네 업종 인기 순위', c3_product_concepts: '신메뉴 · 새 상품 아이디어',
  d1_season_calendar: '시즌 달력', d2_promo_copy: '홍보 문구', d3_card_news: '카드뉴스', d5_promo_video: '홍보 영상', d2_visitor_forecast: '손님 예보',
  a1_store_profile: '가게 위치 · 주변 경쟁', a2_center_data_guide: '필요한 데이터 안내', a4_report: '가게 처방전', e1_local_index: '도민 상권 진단',
  e2_loyalty_event: '재방문 이벤트', e3_seasonal_produce: '제철 농산물', e4_partnership: '제휴 추천' };
export const easy = (t) => WORDS.reduce((x, [a, b]) => x.replace(a, b), String(t ?? ''))
  .replace(/\b([a-e]\d_[a-z_]+)\b(\s*(로|으로|을|를|에서)?)/g, (m, id) => (TOOL_NAMES[id] ? `「${TOOL_NAMES[id]}」` : '') + (m.slice(id.length)))
  .replace(/\b[A-E][1-9]\b(?=\s|·|,|\)|$)/g, '').replace(/\(\s*\)/g, '');
export const isMeta = (t) => META.test(String(t || ''));

export function plainBlock(b, notes = []) {
  if (!b || typeof b !== 'object') return b;
  let out = { ...b };
  if (out.note) { notes.push(out.note); delete out.note; }
  if (out.kind === 'report') out.blocks = (out.blocks || []).map((x) => plainBlock(x, notes)).filter(Boolean);
  if (out.kind === 'stats') {
    out.items = (out.items || []).map((s) => {
      let x = { ...s, label: easy(s.label), sub: s.sub === '입력값' ? '가게 정보' : s.sub };
      if (/매출 지수/.test(s.label) && Number.isFinite(Number(s.value))) x = { ...x, value: (Number(s.value) / 100).toFixed(1), unit: '배' };
      if (x.sub && META.test(x.sub)) { notes.push(`${x.label}: ${x.sub}`); x.sub = ''; }
      return x;
    });
  }
  if (out.kind === 'notice' && out.tone !== 'warn') { notes.push(out.text); return null; }
  if (out.kind === 'lines') out.series = (out.series || []).map((s) => ({ ...s, label: easy(String(s.label || '').replace(/\s*\(\d{6}~\d{6}\)/, '')) }));
  if (out.kind === 'bars' || out.kind === 'compare') out.items = (out.items || []).map((i) => ({ ...i, label: easy(i.label) }));
  if (out.kind === 'cards') out.items = (out.items || []).map((c) => ({ ...c, title: easy(c.title), lines: (c.lines || []).map(easy) }));
  if (out.kind === 'table') { out.columns = (out.columns || []).map(easy); out.rows = (out.rows || []).map((r) => r.map((c) => (typeof c === 'string' ? easy(c) : c))); }
  if (out.kind === 'notice') out.text = easy(out.text);
  if (out.kind === 'stats') out.items = (out.items || []).map((x) => ({ ...x, sub: easy(x.sub) }));
  if (out.summary && META.test(out.summary)) { notes.push(out.summary); out.summary = ''; }
  if (out.title) out = { ...out, title: easy(out.title).replace(/\s*\((최근 \d+개월[^)]*|\d{4}[^)]*)\)$/, '') };
  return out;
}

export function plainBlocks(blocks) {
  const notes = [];
  const list = (blocks || []).map((b) => plainBlock(b, notes)).filter(Boolean);
  return { list, notes: [...new Set(notes.filter(Boolean))] };
}

// 글 속 「툴 이름」 → [{text} | {tool, label}] 조각 (ResultView 가 누를 수 있는 링크로 그린다)
const BY_NAME = Object.fromEntries(Object.entries(TOOL_NAMES).map(([id, name]) => [name, id]));
export function linkParts(text) {
  const out = [];
  let last = 0;
  const t = String(text ?? '');
  for (const m of t.matchAll(/「([^」]+)」/g)) {
    const id = BY_NAME[m[1]];
    if (!id) continue;
    if (m.index > last) out.push({ text: t.slice(last, m.index) });
    out.push({ tool: id, label: m[1] });
    last = m.index + m[0].length;
  }
  if (last < t.length) out.push({ text: t.slice(last) });
  return out;
}
export const openTool = (id) => window.dispatchEvent(new CustomEvent('jeju-open', { detail: id }));
