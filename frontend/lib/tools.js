// 작업 영역 구성 — 기획서 PART 4 의 담당 툴 14종.
// 점포관리(B) · 상품개발(C) 은 작업 화면이 있고, 마케팅(D) · 공통 기반(A) 은 추후 구현(보류)이다. (A2 는 백엔드 툴 연결됨)
// 여기에 없는 도메인 툴은 맨 아래 extraTools() 가 /api/tools 목록에서 찾아 앱스에 자동으로 올린다.
import { profileExtras } from './profile';
import {
  CalendarDays, Clapperboard, ClipboardList, Database, FileText, Images, Lightbulb, MapPin, PenLine, ShieldCheck,
  Stethoscope, Store, TrendingUp, Trophy,
} from 'lucide-react';

const STORE_FIELDS = ['biz', 'bjd', 'monthly_sales', 'monthly_cnt', 'time_shares', 'weekend_share', 'tourist_share'];

export const storeArgs = (p) => ({
  biz: p.biz, bjd: p.bjd, monthly_sales: num(p.monthly_sales), monthly_cnt: num(p.monthly_cnt),
  time_shares: hasShares(p.time_shares) ? mapNum(p.time_shares) : undefined,
  weekend_share: num(p.weekend_share) || undefined,
  tourist_share: p.tourist_share === '' || p.tourist_share == null ? undefined : num(p.tourist_share),
});

const storeLine = (p) => {
  const parts = [`업종은 ${p.biz || '미정'}`, p.bjd ? `위치는 ${p.bjd}` : '위치는 제주'];
  if (num(p.monthly_sales)) parts.push(`월평균 매출 ${num(p.monthly_sales).toLocaleString()}만원`);
  if (num(p.monthly_cnt)) parts.push(`월 결제 ${num(p.monthly_cnt).toLocaleString()}건`);
  if (hasShares(p.time_shares)) parts.push(`시간대 비중 ${TIMES.map((t) => `${t} ${num(p.time_shares[t])}%`).join(' · ')}`);
  if (num(p.weekend_share)) parts.push(`주말 비중 ${num(p.weekend_share)}%`);
  if (p.tourist_share !== '' && p.tourist_share != null) parts.push(`관광객 비중 ${num(p.tourist_share)}%`);
  return `우리 가게 ${p.name ? `「${p.name}」` : ''}: ${parts.join(', ')}.${profileExtras(p)}`;
};

export const TIMES = ['오전', '점심', '오후', '저녁', '밤'];

export const AREAS = [
  {
    id: 'store', label: '점포관리', tone: 'sea', summary: '진단하고, 처방하고, 입지를 본다',
    tools: [
      {
        id: 'b1_sales_diagnosis', title: '매출 진단', icon: Stethoscope,
        question: '우리 매출은 동네 · 동종 대비 어느 수준이고, 왜 적을까?',
        output: '진단 카드 · 원인 Top3',
        steps: ['상권 · 업종 거르기', '점포당 평균 · 추정 위치', '객수 × 객단가 · 시간대 · 요일 · 고객층 차이', '원인 Top3'],
        data: ['카드 이용(읍면동 · 요일 · 시간대)', '업종별 매장 수', '외식업 POS', '경기동향(BSI)'],
        fields: STORE_FIELDS, required: ['biz', 'monthly_sales'], toArgs: storeArgs,
        ask: (p) => `${storeLine(p)} 우리 매출이 동네 · 동종 대비 어느 수준인지, 왜 차이가 나는지 진단해 줘.`,
      },
      {
        id: 'b2_improvement_plan', title: '개선 처방', icon: ClipboardList,
        question: '매출을 올리려면 무엇부터 해야 할까?',
        output: '실행 과제 5선 · 기대효과',
        steps: ['매출 진단 다시 계산', '원인별 처방 규칙 맞추기', '실행 과제 5선', '차이를 되찾았을 때 예상 증가액'],
        data: ['매출 진단 결과', '프랜차이즈 업종 통계(비용 구조)', '물가 · 서비스요금'],
        fields: STORE_FIELDS, required: ['biz', 'monthly_sales'], toArgs: storeArgs,
        ask: (p) => `${storeLine(p)} 매출을 올리려면 무엇부터 해야 할지 실행 과제와 기대효과를 우리 가게에 맞게 정리해 줘.`,
      },
      {
        id: 'b3_location_score', title: '입지 평가', icon: MapPin,
        question: '우리 가게 입지는 지금 어느 정도일까?',
        output: '입지 레이더 · 점수 · 순위',
        steps: ['수요 · 상권 매출 · 경쟁 여유', '생존율 · 관광 접근성 · 성장성', '6지표 → 100점 환산', '제주 법정동 중 순위'],
        data: ['유동인구', '카드 500m격자', '상가(상권) 정보', '음식점 인허가', '관광지 유입', '버스 이용'],
        fields: ['bjd', 'biz', 'focus'], required: [],
        toArgs: (p, l) => ({ bjd: p.bjd, biz: p.biz, focus: l.focus || '균형' }),
        ask: (p) => `${p.bjd || '우리 동네'}에서 ${p.biz || '가게'}를 하기에 입지가 어느 정도인지 6지표로 평가하고 강점과 약점을 설명해 줘.`,
      },
    ],
  },
  {
    id: 'product', label: '상품개발', tone: 'plum', summary: '뜨는 품목을 읽고 새 상품을 정한다',
    tools: [
      {
        id: 'c1_trend_items', title: '트렌드 품목 탐지', icon: TrendingUp,
        question: '요즘 매출이 많이 나오는 품목은?',
        output: '뜨는 품목 Top10 · 가격대',
        steps: ['메뉴 · 상품 매출 시계열', '전년 대비 + 최근 3개월 상승', '검색 트렌드 교차 확인', '적정 판매단가 범위'],
        data: ['POS 메뉴 매출(대~세분류)', 'POS 메뉴(읍면동 · 500m)', '온라인 카드(제주기업)', '검색어 트렌드'],
        fields: ['biz', 'bjd', 'category'], required: [],
        toArgs: (p, l) => ({ biz: p.biz, bjd: p.bjd, category: l.category || '', top_n: 10 }),
        ask: (p) => `${p.bjd || '제주'} ${p.biz || ''} 기준으로 요즘 뜨는 품목과 식는 품목을 찾아 주고, 어떤 가격대로 팔면 좋을지 알려 줘.`,
      },
      {
        id: 'c2_industry_ranking', title: '업종 인기 순위', icon: Trophy,
        question: '같은 업종의 현재 인기 순위는?',
        output: '업종 순위표',
        steps: ['업종별 매출 · 성장률 · 객단가 순위', '개 · 폐업 흐름', '뜨는 업종 · 지는 업종 구분', '우리 업종 위치 표시'],
        data: ['카드 이용(읍면동)', '업종별 매장 수', '외식업 POS', '사업체 생멸 통계'],
        fields: ['bjd', 'biz', 'customer', 'months'], required: [],
        toArgs: (p, l) => ({ bjd: p.bjd, my_biz: p.biz, customer: l.customer || '전체', months: num(l.months) || 12, top_n: 10 }),
        ask: (p) => `${p.bjd || '제주'}의 업종 인기 순위와 뜨는 업종 · 지는 업종을 알려 주고, 우리 업종(${p.biz || '미정'})이 어디쯤인지 짚어 줘.`,
      },
      {
        id: 'c3_product_concepts', title: '신메뉴 · 상품 방향', icon: Lightbulb,
        question: '무엇을 새로 팔면 좋을까?',
        output: '상품 기획 카드 3안',
        steps: ['뜨는 품목 · 우리 업종 위치', '타깃 고객층', '우리 강점 × 리뷰 키워드', '가격 · 출시 시기 · 근거 → 3안'],
        data: ['트렌드 품목 · 업종 인기 순위 결과', '메뉴코드표', '리뷰 분석', '향토 · 착한가격업소'],
        fields: ['biz', 'bjd', 'strengths', 'menus', 'target', 'price'], required: ['biz'],
        toArgs: (p, l) => ({ biz: p.biz, bjd: p.bjd, strengths: p.strengths || '', menus: p.menus || '', target: l.target || '자동', price: num(p.price) || 0 }),
        ask: (p) => `${storeLine(p)}${p.strengths ? ` 강점은 ${p.strengths}.` : ''}${p.menus ? ` 지금 메뉴는 ${p.menus}.` : ''} 새로 팔 만한 상품 콘셉트 3안을 이름과 소개 문장까지 지어 줘.`,
      },
    ],
  },
  {
    id: 'marketing', label: '마케팅', tone: 'leaf', pending: true, summary: '시즌을 읽고 홍보물을 만든다',
    tools: [
      { id: 'd1', title: '시즌 캘린더', icon: CalendarDays, question: '관광객은 언제 몰릴까?', output: '12개월 시즌 캘린더', live: 'd1_season_calendar' },
      { id: 'd2', title: '홍보 문구', icon: PenLine, question: '요즘 트렌드로 우리 제품 홍보글을 써 줘', output: '인스타 · 블로그 · 플레이스 문구', live: 'd2_promo_copy' },
      { id: 'd3', title: '카드뉴스', icon: Images, question: '그 글로 카드뉴스를 만들어 줘', output: '카드뉴스 PNG 세트', live: 'd3_card_news' },
      { id: 'd4', title: '발표형 홍보 영상', icon: Clapperboard, question: '그 글로 발표형 홍보 영상을 만들어 줘', output: 'MP4 (16:9 · 9:16) · 같은 목소리 내레이션 · 자막', live: 'd5_promo_video' },
    ],
  },
  {
    id: 'common', label: '공통 기반', tone: 'sky', pending: true, summary: '가게 등록 · 데이터 · 가드 · 리포트',
    tools: [
      { id: 'a1', title: '점포 프로필', icon: Store, question: '주소 · 업종 · 메뉴를 코드로 자동 연결', output: '점포 프로필', live: 'a1_store_profile' },
      // live: 백엔드에 실제 툴이 있으면 그 이름. 누르면 자동 생성 화면으로 열린다.
      { id: 'a2', title: '데이터 준비', icon: Database, question: '필요한 센터 CSV · 기간 안내와 자동 인식', output: '받을 CSV 목록 · 파일 점검', live: 'a2_center_data_guide' },
      // auto: 따로 실행하는 툴이 아니라 모든 툴에 자동으로 걸림. 누르면 설정(퇴실 정리)을 연다.
      { id: 'a3', title: '검증 · 데이터 가드', icon: ShieldCheck, question: '센터 자료가 있으면 결과의 수치 · 10 미만 칸을 자동으로 가리고, 퇴실할 때 지움', output: '자동 적용 · 설정 › 퇴실 정리', auto: 'settings' },
      { id: 'a4', title: '리포트', icon: FileText, question: '전체 결과를 「우리 가게 처방전」 PDF 로', output: 'PDF 리포트', live: 'a4_report' },
    ],
  },
];

export const ALL_TOOLS = AREAS.flatMap((a) => a.tools.map((t) => ({ ...t, area: a })));
export const findTool = (id) => ALL_TOOLS.find((t) => t.id === id) || null;

// 입력 칸 정의. profile: true 인 칸은 가게 정보(브라우저 저장)와 묶인다.
export const FIELDS = {
  biz: { label: '업종', type: 'combo', profile: true, placeholder: '예: 카페', options: 'biz' },
  bjd: { label: '동네', type: 'select', profile: true, options: 'bjd', blank: '제주 전체' },
  monthly_sales: { label: '월평균 매출', type: 'number', unit: '만원', profile: true, placeholder: '예: 1100' },
  monthly_cnt: { label: '월 결제 건수', type: 'number', unit: '건', profile: true, placeholder: '모르면 비움', optional: true },
  time_shares: { label: '시간대별 매출 비중', type: 'shares', profile: true, optional: true },
  weekend_share: { label: '주말(토 · 일) 매출 비중', type: 'number', unit: '%', profile: true, optional: true },
  tourist_share: { label: '관광객 매출 비중', type: 'number', unit: '%', profile: true, optional: true },
  strengths: { label: '우리 가게 강점', type: 'text', profile: true, placeholder: '예: 바다 전망, 직접 로스팅', optional: true },
  menus: { label: '지금 파는 주요 메뉴', type: 'text', profile: true, placeholder: '예: 아메리카노, 당근케이크', optional: true },
  price: { label: '주력 상품 가격', type: 'number', unit: '원', profile: true, optional: true },
  focus: { label: '주로 받는 손님', type: 'seg', choices: ['균형', '관광객 중심', '도민 중심'], default: '균형' },
  category: { label: '품목 종류', type: 'seg', choices: [['', '자동'], ['외식 메뉴', '외식 메뉴'], ['온라인 상품', '온라인 상품']], default: '' },
  top_n: { label: '보여줄 품목 수', type: 'number', unit: '개', default: 10 },
  customer: { label: '고객 구분', type: 'seg', choices: ['전체', '관광객', '도민'], default: '전체' },
  months: { label: '기간', type: 'seg', choices: [[12, '최근 12개월'], [6, '6개월'], [3, '3개월']], default: 12 },
  target: { label: '노리는 손님', type: 'seg', choices: ['자동', '관광객', '도민'], default: '자동' },
};

function num(v) { const x = parseFloat(v); return Number.isFinite(x) ? x : 0; }
function hasShares(s) { return !!s && TIMES.some((t) => num(s[t]) > 0); }
function mapNum(s) { return Object.fromEntries(TIMES.map((t) => [t, num(s[t])])); }

// ── 백엔드에만 등록된 도메인 툴 (팀원 툴 e1… 등) ──
// 위 AREAS 에 화면 정의가 없어도 /api/tools 목록만으로 앱스에 나타나고, 입력 칸은 툴의 params 로 자동 생성된다(GenericWorkspace).
const EXTRA_AREA = { id: 'extra', label: '더 많은 도움', tone: 'leaf', summary: '' };

// 에이전트 전용: 사람 화면(앱스 · 홈 바로가기)에는 안 보이고, 채팅 · MCP 에서 에이전트만 쓴다. 뉴스룸은 같은 자료를 따로 보여 준다
export const AGENT_ONLY = new Set(['e5_jeju_buzz']);

export function extraTools(apiTools) {
  return (apiTools || [])
    .filter((t) => (t.group || '도메인 툴') === '도메인 툴' && !findTool(t.name) && !AGENT_ONLY.has(t.name))
    .map((t) => ({ t, owner: ALL_TOOLS.find((x) => x.live === t.name) }))   // owner: 영역 카드에 이미 자리가 있는 툴 (A · D)
    .map(({ t, owner }) => ({
      id: t.name, title: owner?.title || t.title || t.name,
      question: t.description, params: t.params || {}, required: t.required || [],
      generic: true, area: owner?.area || EXTRA_AREA, hidden: Boolean(owner),   // hidden: 팀 추가 툴 목록에서는 빼고 제 영역 카드에서 연다
      icon: owner?.icon, iconId: owner?.id, output: owner?.output || '',
      ask: () => `「${t.title || t.name}」로 우리 가게를 살펴보고 결과를 쉽게 풀어서 설명해 줘.`,
    }));
}

// 가게 정보 → 툴 입력 이름이 같거나 뜻이 같은 칸은 미리 채운다.
export const PROFILE_ALIASES = { bjd: 'bjd', emd: 'bjd', dong: 'bjd', region: 'bjd', biz: 'biz', my_biz: 'biz', upjong: 'biz',
  monthly_sales: 'monthly_sales', monthly_cnt: 'monthly_cnt', menus: 'menus', strengths: 'strengths', store_name: 'name', name: 'name',
  address: 'address', product: 'signature', goal: 'goal', hours: 'hours', industry: 'industry' };

// 자동 생성 화면의 입력 칸 이름 (툴의 params 이름 → 사장님이 읽는 말). 없으면 params 이름 그대로 보인다.
export const PARAM_LABELS = {
  bjd: '동네', emd: '동네 (읍면동)', biz: '업종', industry: '업종 분류', month: '월', store_name: '가게 이름', product: '알릴 상품', strengths: '강점',
  target: '알릴 대상', draft: '검수할 문구', title: '표지 제목', points: '본문 (한 장에 한 줄)', closing: '마지막 장 안내', color: '포인트 색',
  image_prompt: '배경 그림 설명 (영어)', ai_image: '배경 그림 생성', address: '주소', menus: '메뉴 · 상품', monthly_sales: '월평균 매출 (만원)',
  monthly_cnt: '월 결제 건수', scope: '담을 범위', export: '반출 신청용', tool: '대상 툴', columns: '컬럼 목록 보기',
  script: '대본 (빈 줄로 장 구분 · 첫 줄 제목 · - 요점 · > 읽을 말)', ratio: '화면 비율', background: '배경', bg_prompt: 'AI 배경 그림 설명 (영어)', voice: '목소리',
  latitude: '위도 (알면)', longitude: '경도 (알면)', goal: '제휴로 이루고 싶은 목표', radius_km: '찾을 반경 (km)',
  partner_categories: '원하는 상대 업종 (카페, 디저트, 식당, 기념품, 체험 · 쉼표로)', redemption_days: '쿠폰 교환 기간 (일)', max_results: '제안 개수 (1~3)',
  use_llm: '제안 글을 AI 가 쓰기', hours: '영업 시간', report_id: '폐업 · 위치 오류 후보 id', report_status: '기록할 상태',
};

export function prefill(params, profile) {
  const out = {};
  Object.keys(params || {}).forEach((k) => {
    const v = profile?.[PROFILE_ALIASES[k]];
    if (v !== undefined && v !== null && v !== '') out[k] = v;
  });
  return out;
}
