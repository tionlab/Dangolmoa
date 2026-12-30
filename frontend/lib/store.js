// 대화 목록은 브라우저(localStorage)에 저장한다.
// 가게 정보의 원본은 서버 DB(MariaDB store_profile)이고, 브라우저에는 가게 키와 화면을 빨리 띄우기 위한 사본만 둔다.
const KEY = 'jeju-agent-conversations-v1';
const PROFILE_KEY = 'jeju-agent-store-profile-v1';

export const EMPTY_PROFILE = {
  brn: '', name: '', biz: '', industry: '', bjd: '', monthly_sales: '', monthly_cnt: '', time_shares: {}, weekend_share: '', tourist_share: '',
  strengths: '', menus: '', price: '',
  // 온보딩 · 내 가게에서 받는 상세 항목 (lib/profile.js)
  concept: '', address: '', open_year: '', open_days: [], hours: '', seats: '', staff: '', service: [], rent: '',
  peak_months: [], signature: '', customers: [], worries: '', goal: '', channels: [], onboarded: false,
};

export function loadConversations() {
  try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (_) { return []; }
}

export function saveConversations(list) {
  try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, 50))); } catch (_) { /* quota */ }
}

export function loadProfile() {
  try { return { ...EMPTY_PROFILE, ...JSON.parse(localStorage.getItem(PROFILE_KEY) || '{}') }; } catch (_) { return { ...EMPTY_PROFILE }; }
}

export function saveProfile(profile) {
  try { localStorage.setItem(PROFILE_KEY, JSON.stringify(profile)); } catch (_) { /* quota */ }
}

// 가게 키 — 로그인이 없어서 브라우저마다 한 번 발급해 DB 의 store_id 로 쓴다.
export function storeId() {
  try {
    let id = localStorage.getItem('jeju-agent-store-id');
    if (!/^[0-9a-f]{32}$/.test(id || '')) {
      const bytes = new Uint8Array(16);
      crypto.getRandomValues(bytes);
      id = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
      localStorage.setItem('jeju-agent-store-id', id);
    }
    return id;
  } catch (_) { return ''; }
}

export function newId() {
  return `c_${Math.random().toString(36).slice(2, 10)}${Date.now().toString(36)}`;
}
