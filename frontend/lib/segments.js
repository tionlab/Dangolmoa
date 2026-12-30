// 업종 갈래 — 가게 업종(biz)으로 갈래를 정하고, 갈래마다 보여 줄 툴 · 맞춤 메뉴 · 업무 페이지 이름 · 추가 입력 칸을 바꾼다.
// 갈래를 모르면(general) 모든 툴을 보여 준다. 툴 id 는 앱스의 id(lib/tools.js AREAS) 또는 백엔드 툴 이름(팀 추가 툴).

export const SEGMENTS = {
  cafe: { label: '카페 · 디저트', words: /카페|커피|디저트|베이커리|빵|제과|케이크|케익|빙수|아이스크림|찻집|티룸|젤라또|도넛|마카롱/ },
  food: { label: '음식점 · 주점', words: /음식|식당|한식|중식|일식|양식|분식|횟집|회센터|고기|흑돼지|국수|해장|국밥|치킨|주점|술집|호프|포차|이자카야|뷔페|부페|버거|피자|레스토랑|밥집|김밥|돈가스|초밥|해산물|갈치|전복/ },
  stay: { label: '숙박', words: /숙박|펜션|호텔|게스트|민박|리조트|스테이|모텔|캠핑|글램핑|독채/ },
  activity: { label: '체험 · 관광 · 레저', words: /체험|공방|투어|레저|서핑|승마|낚시|요트|스쿠버|다이빙|클래스|관광|전시|박물관|미술관|공연|렌터카|자전거|카트|테마파크|오름|농장/ },
  service: { label: '생활 서비스', words: /미용|헤어|네일|피부|에스테틱|세탁|수리|사진|스튜디오|학원|교습|부동산|여행사|대행|서비스|반려|애견/ },
  retail: { label: '소매 · 특산품', words: /소매|기념품|소품|선물|특산|농산|수산물|감귤|귤|한라봉|마트|편의점|잡화|옷|의류|꽃|정육|반찬|판매|상점|쇼핑|굿즈|과일/ },
  general: { label: '업종 미정', words: null },
};

const ORDER = ['cafe', 'food', 'stay', 'activity', 'service', 'retail'];

export function segmentOf(biz) {
  const s = String(biz || '').replace(/\s/g, '');
  if (!s) return 'general';
  return ORDER.find((k) => SEGMENTS[k].words.test(s)) || 'general';
}

// 툴별로 맞는 갈래 (없으면 모든 갈래)
const TOOL_FIT = {
  c1_trend_items: ['cafe', 'food', 'retail'],
  c3_product_concepts: ['cafe', 'food', 'retail', 'activity'],
  e2_loyalty_event: ['cafe', 'food', 'retail', 'service', 'activity'],
  e3_seasonal_produce: ['cafe', 'food', 'retail', 'stay'],
};

export function fits(toolId, seg) {
  if (seg === 'general') return true;
  const fit = TOOL_FIT[toolId];
  return !fit || fit.includes(seg);
}

// 갈래마다 다르게 부르는 툴 이름 (같은 툴이라도 숙박은 '웰컴 과일 고르기' 처럼)
const RENAME = {
  stay: { e3_seasonal_produce: '웰컴 과일 · 조식용 제철 농산물 고르기', d2_visitor_forecast: '날짜별 투숙객 수요 예보' },
  activity: { c3_product_concepts: '새 체험 상품 아이디어', d2_visitor_forecast: '날짜별 체험객 수요 예보' },
  retail: { c1_trend_items: '요즘 뜨는 상품 찾기', c3_product_concepts: '새 상품 · 선물 세트 아이디어', e3_seasonal_produce: '이달 팔기 좋은 제철 농산물' },
  service: { e2_loyalty_event: '단골 만드는 재방문 이벤트' },
  cafe: { c3_product_concepts: '신메뉴 · 디저트 아이디어' },
};

// 제목만 읽어도 무슨 툴인지 알 수 있는 이름 (앱스 · 즐겨찾기 · 메뉴 공용). 갈래별 이름(RENAME)이 먼저다.
const PLAIN = {
  b1_sales_diagnosis: '동네 대비 우리 매출 진단', b2_improvement_plan: '매출 올릴 실행 과제 5가지', b3_location_score: '우리 가게 입지 점수',
  c1_trend_items: '요즘 뜨는 메뉴 · 상품 찾기', c2_industry_ranking: '동네 업종 인기 순위', c3_product_concepts: '신메뉴 · 새 상품 아이디어',
  d1_season_calendar: '관광객 성수기 · 축제 달력', d2_promo_copy: '인스타 · 블로그 홍보 문구 쓰기', d3_card_news: '홍보 카드뉴스 만들기',
  d5_promo_video: '발표형 홍보 영상 만들기', a1_store_profile: '가게 위치 · 주변 경쟁 가게 확인', a2_center_data_guide: '분석에 필요한 데이터 안내',
  a3: '센터 자료 보호 · 퇴실 정리 설정', a4_report: '우리 가게 처방전 PDF 만들기',
  d2_visitor_forecast: '날짜별 방문객 · 손님 예보', e1_local_index: '도민 상권 진단 (로컬 지수)', e2_loyalty_event: '단골 만드는 재방문 이벤트',
  e3_seasonal_produce: '이달 손님께 드릴 제철 농산물', e4_partnership: '근처 가게와 제휴 · 공동 이벤트 추천',
};

export const titleFor = (toolId, title, seg) => RENAME[seg]?.[toolId] || PLAIN[toolId] || title;

// 사이드바 「맞춤 메뉴」: 갈래별로 자주 쓰는 툴 바로가기 (id = 앱스 id 또는 백엔드 툴 이름)
export const MENUS = {
  cafe: ['d1', 'c1_trend_items', 'c3_product_concepts', 'e2_loyalty_event', 'e4_partnership', 'd3'],
  food: ['c1_trend_items', 'c3_product_concepts', 'e2_loyalty_event', 'e3_seasonal_produce', 'd2_visitor_forecast', 'd2'],
  stay: ['d2_visitor_forecast', 'd1', 'e4_partnership', 'e3_seasonal_produce', 'd4', 'b3_location_score'],
  activity: ['d2_visitor_forecast', 'd1', 'e4_partnership', 'c3_product_concepts', 'd4', 'e2_loyalty_event'],
  service: ['e2_loyalty_event', 'e1_local_index', 'b3_location_score', 'e4_partnership', 'd2'],
  retail: ['c1_trend_items', 'e3_seasonal_produce', 'c2_industry_ranking', 'e2_loyalty_event', 'd3', 'e4_partnership'],
  general: ['b1_sales_diagnosis', 'd1', 'e4_partnership', 'd2_visitor_forecast', 'd2'],
};

// 업무 페이지 「판매 품목」 이름을 갈래에 맞게
const PRODUCT_PAGE = { stay: '객실 · 상품', activity: '체험 상품', service: '서비스 메뉴', food: '메뉴', cafe: '메뉴' };
export const pageLabel = (id, label, seg) => (id === 'products' && PRODUCT_PAGE[seg]) || label;

// 갈래별 추가 입력 칸 (온보딩 「업종 맞춤」 단계 · 내 가게). 값은 가게 정보의 extra 안에 저장된다.
export const SEGMENT_FIELDS = {
  cafe: [
    { id: 'takeout_share', label: '포장(테이크아웃) 비중', type: 'number', unit: '%' },
    { id: 'roasting', label: '원두 · 디저트', type: 'multi', choices: ['직접 로스팅', '디저트 직접 제조', '디저트 납품받음', '비건 메뉴'], wide: true },
    { id: 'space', label: '공간 특징', type: 'multi', choices: ['바다 전망', '오름 · 숲 전망', '반려동물 동반', '노키즈존', '주차 가능', '콘센트 · 작업 좌석', '루프탑'], wide: true },
  ],
  food: [
    { id: 'tables', label: '테이블 수', type: 'number', unit: '개' },
    { id: 'turnover', label: '하루 손님 팀 수', type: 'number', unit: '팀' },
    { id: 'delivery_share', label: '배달 매출 비중', type: 'number', unit: '%' },
    { id: 'alcohol_share', label: '주류 매출 비중', type: 'number', unit: '%' },
    { id: 'food_style', label: '운영 특징', type: 'multi', choices: ['웨이팅 있음', '예약제', '단체석', '주차 가능', '향토 음식', '로컬 식재료', '외국어 메뉴판'], wide: true },
  ],
  stay: [
    { id: 'rooms', label: '객실 수', type: 'number', unit: '실' },
    { id: 'room_rate', label: '평균 1박 요금', type: 'number', unit: '원' },
    { id: 'occ_peak', label: '성수기 객실 점유율', type: 'number', unit: '%' },
    { id: 'occ_off', label: '비수기 객실 점유율', type: 'number', unit: '%' },
    { id: 'ota_share', label: '예약 앱(OTA) 예약 비중', type: 'number', unit: '%' },
    { id: 'stay_extras', label: '제공 서비스', type: 'multi', choices: ['조식', '웰컴 과일', '바비큐', '수영장', '픽업', '반려동물 동반', '장기 숙박 할인'], wide: true },
  ],
  activity: [
    { id: 'capacity', label: '1회 정원', type: 'number', unit: '명' },
    { id: 'duration', label: '체험 시간', type: 'number', unit: '분' },
    { id: 'ticket', label: '1인 요금', type: 'number', unit: '원' },
    { id: 'rain_ok', label: '날씨 대응', type: 'multi', choices: ['비 와도 진행', '실내 대체 가능', '바람 · 파도에 취소', '계절 한정'], wide: true },
    { id: 'booking', label: '예약 방식', type: 'multi', choices: ['현장 접수', '네이버 예약', '예약 앱', '전화', '단체 · 학교'], wide: true },
  ],
  service: [
    { id: 'svc_kind', label: '주요 서비스', type: 'text', placeholder: '예: 커트, 펌, 염색' },
    { id: 'svc_time', label: '평균 시술 · 처리 시간', type: 'number', unit: '분' },
    { id: 'booking_share', label: '예약 손님 비중', type: 'number', unit: '%' },
    { id: 'regular_share', label: '단골 손님 비중', type: 'number', unit: '%' },
  ],
  retail: [
    { id: 'item_kinds', label: '주요 품목 종류', type: 'multi', choices: ['감귤 · 만감류', '수산물', '가공식품', '기념품 · 소품', '의류 · 잡화', '생활용품'], wide: true },
    { id: 'parcel_share', label: '택배 · 온라인 매출 비중', type: 'number', unit: '%' },
    { id: 'origin', label: '직접 생산 · 산지 직송', type: 'multi', choices: ['직접 재배 · 생산', '산지 직송', '도매 구입', '위탁 판매'], wide: true },
    { id: 'gift_set', label: '선물 세트 판매', type: 'multi', choices: ['명절 선물 세트', '택배 선물', '기업 단체 주문'], wide: true },
  ],
  general: [],
};

// 업종 분류 (팀 툴 · 통계가 쓰는 큰 분류). 사업자등록번호 조회나 업종 글에서 저절로 정해지고, 설정에서 바꿀 수 있다.
export const INDUSTRIES = ['음식점업', '소매업', '숙박업', '예술스포츠여가업', '기타서비스업'];
const INDUSTRY_OF = { cafe: '음식점업', food: '음식점업', retail: '소매업', stay: '숙박업', activity: '예술스포츠여가업', service: '기타서비스업' };
export const industryOf = (biz) => INDUSTRY_OF[segmentOf(biz)] || '';
