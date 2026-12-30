// 가게 정보 항목 — 온보딩(단계별 입력)과 내 가게(편집) 화면이 함께 쓴다.
// 서버의 backend/agent/profile_assist.py 와 항목 이름이 같아야 AI 편집이 맞물린다.
import { Clock, HeartHandshake, Sparkles, Store, UtensilsCrossed, Wallet } from 'lucide-react';
import { INDUSTRIES, SEGMENTS, SEGMENT_FIELDS, industryOf, segmentOf } from './segments';

const DAYS = ['월', '화', '수', '목', '금', '토', '일'];
const MONTHS = Array.from({ length: 12 }, (_, i) => `${i + 1}월`);

export const SECTIONS = [
  {
    id: 'basic', label: '기본', icon: Store, title: '어떤 가게인가요?', lead: '업종과 동네는 모든 분석의 기준이 됩니다.',
    fields: [
      { id: 'brn', label: '사업자등록번호', type: 'brn', wide: true, placeholder: '예: 616-12-34012 (넣으면 아는 정보를 모두 채워 드려요)' },
      { id: 'name', label: '가게 이름', type: 'text', placeholder: '예: 애월 바당카페' },
      { id: 'biz', label: '업종', type: 'combo', options: 'biz', placeholder: '예: 카페', must: true },
      { id: 'industry', label: '업종 분류', type: 'select', choices: INDUSTRIES, blank: '업종에서 저절로 정함' },
      { id: 'bjd', label: '동네 (읍 · 면 · 동)', type: 'select', options: 'bjd', blank: '선택 안 함 (제주 전체)' },
      { id: 'open_year', label: '개업 연도', type: 'number', unit: '년', placeholder: '예: 2021' },
      { id: 'concept', label: '가게 콘셉트 한 줄', type: 'text', wide: true, placeholder: '예: 바다를 보며 쉬어 가는 로스터리 카페' },
      { id: 'address', label: '상세 주소', type: 'text', wide: true, placeholder: '예: 애월읍 애월해안로 000' },
    ],
  },
  {
    id: 'ops', label: '운영', icon: Clock, title: '어떻게 운영하고 있나요?', lead: '영업 요일 · 시간과 규모를 알면 처방이 현실에 맞아집니다.',
    fields: [
      { id: 'open_days', label: '영업 요일', type: 'multi', choices: DAYS, wide: true },
      { id: 'hours', label: '영업 시간', type: 'text', placeholder: '예: 10:00~20:00' },
      { id: 'rent', label: '월 임차료', type: 'number', unit: '만원' },
      { id: 'seats', label: '좌석 수', type: 'number', unit: '석' },
      { id: 'staff', label: '일하는 사람 수', type: 'number', unit: '명', placeholder: '사장님 포함' },
      { id: 'service', label: '판매 방식', type: 'multi', choices: ['매장', '포장', '배달', '예약', '온라인 판매'], wide: true },
    ],
  },
  {
    id: 'sales', label: '매출', icon: Wallet, title: '매출은 어떤 모습인가요?', lead: '월매출만 있어도 진단이 되고, 나머지를 채울수록 원인이 정확해집니다.',
    fields: [
      { id: 'monthly_sales', label: '월평균 매출', type: 'number', unit: '만원', placeholder: '예: 1100', must: true },
      { id: 'monthly_cnt', label: '월 결제 건수', type: 'number', unit: '건', placeholder: '모르면 비움' },
      { id: 'weekend_share', label: '주말(토 · 일) 매출 비중', type: 'number', unit: '%' },
      { id: 'tourist_share', label: '관광객 매출 비중', type: 'number', unit: '%' },
      { id: 'time_shares', label: '시간대별 매출 비중 (%)', type: 'shares', wide: true },
      { id: 'peak_months', label: '장사가 잘되는 달', type: 'multi', choices: MONTHS, wide: true },
    ],
  },
  {
    id: 'product', label: '상품', icon: UtensilsCrossed, title: '무엇을 팔고 있나요?', lead: '지금 파는 것을 알아야 새 상품 후보에서 겹치는 것을 뺄 수 있습니다.',
    fields: [
      { id: 'signature', label: '대표 메뉴 · 상품', type: 'text', placeholder: '예: 우도땅콩라떼' },
      { id: 'price', label: '주력 상품 가격', type: 'number', unit: '원', placeholder: '예: 6000' },
      { id: 'menus', label: '주요 메뉴 · 상품', type: 'textarea', wide: true, placeholder: '쉼표로 구분 (예: 아메리카노, 카페라떼, 당근케이크)' },
    ],
  },
  {
    id: 'people', label: '고객 · 강점', icon: HeartHandshake, title: '누가 오고, 무엇이 강점인가요?', lead: '강점과 고민을 적어 두면 에이전트가 가게 사정에 맞춰 답합니다.',
    fields: [
      { id: 'customers', label: '주 고객층', type: 'multi', wide: true,
        choices: ['20대', '30대', '40대', '50대 이상', '가족', '커플', '단체', '도민 단골', '내국인 관광객', '외국인 관광객'] },
      { id: 'channels', label: '홍보 채널', type: 'multi', wide: true,
        choices: ['인스타그램', '네이버 플레이스', '블로그', '카카오맵', '배달앱', '현수막/전단', '없음'] },
      { id: 'strengths', label: '우리 가게 강점', type: 'textarea', placeholder: '쉼표로 구분 (예: 바다 전망, 직접 로스팅)' },
      { id: 'worries', label: '요즘 고민', type: 'textarea', placeholder: '예: 평일 오전에 손님이 없다' },
      { id: 'goal', label: '이루고 싶은 목표', type: 'textarea', wide: true, placeholder: '예: 올해 안에 월매출 1,500만원' },
    ],
  },
];

// 업종에 맞춘 추가 칸 (숙박: 객실 수 · 1박 요금 …). 업종이 정해지면 마지막 단계로 붙는다.
export function sectionsFor(profile) {
  const seg = segmentOf(profile?.biz);
  const extra = SEGMENT_FIELDS[seg] || [];
  return extra.length ? [...SECTIONS, { id: 'segment', label: '업종 맞춤', icon: Sparkles, title: `${SEGMENTS[seg].label} 가게라면`, lead: '업종에 맞는 정보를 넣으면 분석과 제안이 우리 가게에 더 맞춰집니다.', fields: extra }] : SECTIONS;
}

// 업종을 바꾸면 업종 분류도 따라 정한다 (사장님이 직접 고른 값은 그대로)
export function derive(prev, next) {
  if (next.biz !== prev.biz && (!next.industry || next.industry === industryOf(prev.biz))) return { ...next, industry: industryOf(next.biz) };
  return next;
}

export const ALL_FIELDS = SECTIONS.flatMap((s) => s.fields);
export const fieldOf = (id) => ALL_FIELDS.find((f) => f.id === id);

export function isFilled(v) {
  if (v == null) return false;
  if (Array.isArray(v)) return v.length > 0;
  if (typeof v === 'object') return Object.values(v).some((x) => parseFloat(x) > 0);
  return String(v).trim() !== '';
}

export function completeness(profile, fields = ALL_FIELDS) {
  const done = fields.filter((f) => isFilled(profile[f.id])).length;
  return { done, total: fields.length, pct: Math.round((done / fields.length) * 100) };
}

// 화면에 보여 줄 글자 (변경안 비교 · 요약)
export function showValue(def, v) {
  if (!isFilled(v)) return '비어 있음';
  if (Array.isArray(v)) return v.join(' · ');
  if (typeof v === 'object') return Object.entries(v).filter(([, x]) => parseFloat(x) > 0).map(([k, x]) => `${k} ${x}%`).join(' · ');
  return `${typeof v === 'number' || def?.type === 'number' ? (def?.unit === '년' ? String(v) : Number(v).toLocaleString()) : v}${def?.unit && def.unit !== '년' ? def.unit : def?.unit === '년' ? '년' : ''}`;
}

// 에이전트에게 넘길 때 덧붙이는 가게 설명 (툴 입력에 없는 항목)
export function profileExtras(p) {
  const out = [];
  if (isFilled(p.concept)) out.push(`콘셉트는 "${p.concept}"`);
  if (isFilled(p.signature)) out.push(`대표 메뉴는 ${p.signature}`);
  if (isFilled(p.customers)) out.push(`주 고객층은 ${p.customers.join(' · ')}`);
  if (isFilled(p.hours)) out.push(`영업 시간 ${p.hours}`);
  if (isFilled(p.seats)) out.push(`좌석 ${p.seats}석`);
  if (isFilled(p.worries)) out.push(`요즘 고민은 "${p.worries}"`);
  if (isFilled(p.goal)) out.push(`목표는 "${p.goal}"`);
  return out.length ? ` 참고로 ${out.join(', ')}.` : '';
}
