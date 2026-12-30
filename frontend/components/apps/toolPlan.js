// 툴 하나를 「묻고 → 실행」 순서로 바꾸는 계획표. 앱스의 모든 툴(점포관리 · 상품개발 화면 정의 툴 · 백엔드 자동 툴)을 같은 모양으로 다룬다.
// 저장된 가게 정보로 채울 수 있는 칸은 묻지 않고 채우고, 꼭 필요한데 비어 있는 칸만 하나씩 묻는다.
// 선택 칸은 처음에 「~맞춤화하시겠어요?」로 한 번 묻고, 「예」일 때만 하나씩 묻는다.
import { FIELDS, PARAM_LABELS, PROFILE_ALIASES, TIMES } from '../../lib/tools';
import { industryOf } from '../../lib/segments';

// 문답으로 묻지 않는 입력 (에이전트 대화 전용 · 내부 값)
const SKIP = new Set(['top_n', 'max_results', 'candidate_limit', 'latitude', 'longitude', 'report_id', 'report_status', 'use_llm', 'slides', 'items', 'export', 'columns', 'scope', 'tool',
  'bg_prompt', 'image_prompt', 'points', 'closing', 'draft']);

// 질문 글 (없으면 「○○을(를) 알려 주세요」)
const Q = {
  biz: '어떤 업종의 가게인가요?', my_biz: '어떤 업종의 가게인가요?', bjd: '가게가 있는 동네를 골라 주세요.', emd: '가게가 있는 읍면동을 골라 주세요.',
  monthly_sales: '한 달 평균 매출은 얼마쯤인가요?', monthly_cnt: '한 달 결제 건수는 몇 건쯤인가요?',
  time_shares: '시간대별 매출 비중을 대략 적어 주세요.', weekend_share: '주말(토 · 일) 매출은 전체의 몇 %쯤인가요?',
  tourist_share: '관광객 매출은 전체의 몇 %쯤인가요?', strengths: '우리 가게의 강점을 적어 주세요.', menus: '지금 파는 주요 메뉴 · 상품을 적어 주세요.',
  price: '주력 상품 가격은 얼마인가요?', focus: '주로 어떤 손님을 받으시나요?', category: '어떤 품목을 볼까요?', top_n: '몇 개까지 보여 드릴까요?',
  customer: '어떤 손님 기준으로 볼까요?', months: '어느 기간을 볼까요?', target: '어떤 손님을 노리시나요?', product: '알리고 싶은 상품은 무엇인가요?',
  store_name: '가게 이름을 알려 주세요.', goal: '이번에 이루고 싶은 목표가 있나요?', radius_km: '몇 km 안에서 찾을까요?',
  partner_categories: '어떤 업종과 함께하고 싶으세요? (여러 개 고를 수 있어요)', redemption_days: '쿠폰은 며칠 안에 쓰게 할까요?',
  max_results: '몇 곳을 추천받을까요?', month: '몇 월 기준으로 볼까요?', start_date: '언제부터 볼까요? (예: 2026-12-01)', days: '며칠을 볼까요?',
  base_customers: '평소 하루 손님은 몇 명쯤인가요?', ratio: '영상은 어떤 화면으로 만들까요?', background: '배경은 어떻게 할까요?',
  voice: '어떤 목소리로 읽을까요?', color: '포인트 색을 골라 주세요.', script: '대본을 직접 적어 주세요. 빈 줄로 장을 나눠요.',
  title: '제목을 정해 주세요.', industry: '업종 분류를 골라 주세요.', address: '가게 주소를 알려 주세요.', hours: '영업 시간을 알려 주세요.',
  ai_image: 'AI 로 배경 그림을 그릴까요?', menu: '어떤 메뉴로 볼까요?',
};

// 선택 문답을 열기 전에 묻는 글 (없으면 「결과를 더 맞춤화하시겠어요?」)
const CUSTOM = {
  b1_sales_diagnosis: '시간대 · 주말 · 관광객 비중을 넣어 진단을 더 맞춤화하시겠어요?',
  b2_improvement_plan: '시간대 · 주말 · 관광객 비중을 넣어 처방을 더 맞춤화하시겠어요?',
  b3_location_score: '주로 받는 손님 기준으로 입지 점수를 맞춤화하시겠어요?',
  c1_trend_items: '외식 메뉴 대신 온라인 상품(기념품 · 특산품)으로 보시겠어요?',
  c2_industry_ranking: '손님 구분이나 기간을 바꿔 보시겠어요?',
  c3_product_concepts: '노리는 손님 · 강점 · 가격을 넣어 아이디어를 맞춤화하시겠어요?',
  d2_promo_copy: '홍보 대상과 강조할 점을 맞춤화하시겠어요?',
  d3_card_news: '카드뉴스 제목과 색을 직접 정하시겠어요?',
  d5_promo_video: '영상 화면 · 배경 · 목소리를 바꾸시겠어요?',
  e4_partnership: '제휴 목표 · 거리 · 상대 업종을 정해 맞춤화하시겠어요?',
  d2_visitor_forecast: '시작 날짜 · 기간 · 평소 손님 수를 넣어 맞춤화하시겠어요?',
};

const filled = (v) => v !== undefined && v !== null && v !== '' && !(Array.isArray(v) && !v.length)
  && !(typeof v === 'object' && !Array.isArray(v) && !Object.values(v).some((x) => parseFloat(x) > 0));

const pairs = (choices) => (choices || []).map((c) => (Array.isArray(c) ? { value: c[0], label: c[1] } : { value: c, label: String(c) }));

function kindOfParam(k, def) {
  if (k === 'bjd' || k === 'emd') return 'select';
  if (k === 'biz' || k === 'my_biz') return 'combo';
  if (def.type === 'array' && def.items?.enum) return 'multi';
  if (Array.isArray(def.enum)) return 'choice';
  if (def.type === 'boolean') return 'yesno';
  if (def.type === 'integer' || def.type === 'number') return 'number';
  if (['script', 'menus', 'strengths'].includes(k)) return 'textarea';
  return 'text';
}

function kindOfField(def) {
  return { seg: 'choice', select: 'select', combo: 'combo', number: 'number', shares: 'shares', text: 'text', textarea: 'textarea' }[def.type] || 'text';
}

// 툴 → { fields, ask(필수 빈칸), optional(선택 빈칸), custom(맞춤화 질문), toArgs(values) }
export function planFor(tool, rawProfile) {
  const profile = { ...rawProfile, industry: rawProfile?.industry || industryOf(rawProfile?.biz) };   // 업종 분류는 업종에서 저절로
  const fields = tool.generic
    ? Object.entries(tool.params || {}).filter(([k, def]) => !SKIP.has(k) && !(def.type === 'array' && def.items?.type === 'object')).map(([k, def]) => {
      const profKey = PROFILE_ALIASES[k] || null;
      const kind = kindOfParam(k, def);
      return { key: k, label: PARAM_LABELS[k] || k, q: Q[k] || `${PARAM_LABELS[k] || k}을(를) 알려 주세요.`, kind, profKey,
        choices: kind === 'multi' ? pairs(def.items.enum) : kind === 'yesno' ? pairs([[true, '예'], [false, '아니요']]) : pairs(def.enum),
        required: (tool.required || []).includes(k), auto: profKey && filled(profile[profKey]) ? profile[profKey] : undefined, type: def.type };
    })
    : (tool.fields || []).map((k) => {
      const def = FIELDS[k];
      const profKey = def.profile ? k : null;
      return { key: k, label: def.label, q: Q[k] || `${def.label}을(를) 알려 주세요.`, kind: kindOfField(def), profKey, unit: def.unit,
        choices: pairs(def.choices), required: (tool.required || []).includes(k), def: def.default,
        auto: profKey && filled(profile[profKey]) ? profile[profKey] : undefined };
    });
  const id = tool.generic ? tool.id : tool.id;
  return {
    fields,
    ask: fields.filter((f) => f.required && f.auto === undefined),
    optional: fields.filter((f) => !f.required && f.auto === undefined),
    custom: CUSTOM[id] || '결과를 더 맞춤화하시겠어요?',
    toArgs(values, prof) {
      if (!tool.generic) {
        const local = Object.fromEntries(fields.filter((f) => !f.profKey).map((f) => [f.key, values[f.key] ?? f.def]));
        const merged = { ...prof, ...Object.fromEntries(fields.filter((f) => f.profKey && filled(values[f.key])).map((f) => [f.key, values[f.key]])) };
        return Object.fromEntries(Object.entries(tool.toArgs(merged, local)).filter(([, v]) => v !== undefined && v !== ''));
      }
      const out = {};
      fields.forEach((f) => {
        const v = filled(values[f.key]) ? values[f.key] : f.auto;
        if (!filled(v)) return;
        if (f.kind === 'number') { const n = Number(v); if (Number.isFinite(n)) out[f.key] = n; return; }
        out[f.key] = Array.isArray(v) && f.type === 'string' ? v.join(', ') : v;
      });
      return out;
    },
  };
}

// 화면에 보일 값 글자
export function showValue(f, v) {
  if (!filled(v)) return '';
  if (Array.isArray(v)) return v.join(' · ');
  if (typeof v === 'object') return TIMES.filter((t) => parseFloat(v[t]) > 0).map((t) => `${t} ${v[t]}%`).join(' · ');
  const c = (f.choices || []).find((x) => x.value === v);
  if (c) return c.label;
  return `${typeof v === 'number' ? v.toLocaleString() : v}${f.unit && f.unit !== '년' ? f.unit : ''}`;
}

export { filled };
