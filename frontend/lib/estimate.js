// 툴마다 대충 걸리는 시간(초). 정확하지 않아도 「약 몇 초 · 몇 분」을 보여 주는 데 쓴다.
const SECONDS = {
  a1_store_profile: 8, a2_center_data_guide: 3, a4_report: 30, b1_sales_diagnosis: 4, b2_improvement_plan: 5, b3_location_score: 5,
  c1_trend_items: 5, c2_industry_ranking: 4, c3_product_concepts: 12, d1_season_calendar: 4, d2_promo_copy: 5, d3_card_news: 60,
  d5_promo_video: 25, d2_visitor_forecast: 8, e1_local_index: 4, e2_loyalty_event: 6, e3_seasonal_produce: 6, e4_partnership: 15,
};
export const estimateOf = (id) => SECONDS[id] || 8;
export function human(sec) {
  if (sec < 60) return `약 ${Math.max(5, Math.round(sec / 5) * 5)}초`;
  const m = Math.round(sec / 60);
  return `약 ${m}분`;
}
export const isLong = (id) => estimateOf(id) >= 10;
