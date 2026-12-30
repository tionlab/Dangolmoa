// 백엔드 주소. 비워 두면 화면을 내려준 같은 서버(기본 127.0.0.1:23453)를 사용.
// `npm run dev` 로 화면만 따로 띄울 땐 NEXT_PUBLIC_API_BASE=http://127.0.0.1:23453
export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE || '').replace(/\/$/, '');

export async function fetchJSON(path, init) {
  const r = await fetch(`${API_BASE}${path}`, init);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

// /api/chat 의 SSE 스트림을 읽어 이벤트마다 onEvent 호출
export async function streamChat({ conversationId, message, history, storeId, mode, signal, onEvent }) {
  const res = await fetch(`${API_BASE}/api/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ conversation_id: conversationId, message, history, store_id: storeId || null, mode: mode || null }),
    signal,
  });
  if (!res.ok || !res.body) {
    let msg = `서버 오류 (${res.status})`;
    try { const j = await res.json(); if (j.error) msg = j.error; } catch (_) { /* ignore */ }
    onEvent({ type: 'error', message: msg });
    return;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf('\n\n')) !== -1) {
      const chunk = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      for (const line of chunk.split('\n')) {
        if (!line.startsWith('data: ')) continue;
        try { onEvent(JSON.parse(line.slice(6))); } catch (_) { /* ignore broken line */ }
      }
    }
  }
}

// 작업 화면에서 도메인 툴을 바로 실행 (LLM 을 거치지 않음)
export async function runTool(name, args) {
  const res = await fetch(`${API_BASE}/api/tools/${name}/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ args }),
  });
  let body = null;
  try { body = await res.json(); } catch (_) { /* ignore */ }
  if (!res.ok || !body?.ok) throw new Error(body?.error || `서버 오류 (${res.status})`);
  return body;
}

// 가게 정보 AI 편집: 말로 적은 요청 → 변경안 {changes, message}
export async function assistProfile(profile, instruction) {
  const res = await fetch(`${API_BASE}/api/profile/assist`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ profile, instruction }),
  });
  let body = null;
  try { body = await res.json(); } catch (_) { /* ignore */ }
  if (!res.ok || !body?.ok) throw new Error(body?.error || `서버 오류 (${res.status})`);
  return body;
}

// 가게 정보 읽기 · 저장 (서버 DB). storage 는 'mariadb' 또는 'file'(DB 미연결 시 임시 파일)
export async function fetchStore(id) {
  return fetchJSON(`/api/store/${id}`);
}

// 업무 페이지 자료 (캘린더 · 뉴스룸 …) 읽기 · 저장 — 서버 DB 의 store_data 테이블
export async function fetchPageData(id, key) {
  return fetchJSON(`/api/store/${id}/data/${key}`);
}

export async function savePageData(id, key, value) {
  return fetchJSON(`/api/store/${id}/data/${key}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ value }),
  });
}

export async function saveStore(id, profile) {
  return fetchJSON(`/api/store/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ profile }),
  });
}

// 가게 등록 문답: 사장님 답 → 채울 값 + 다음 질문 {filled, ask, choices, missing, optional, target, done}
export async function onboardChat({ profile, answer = '', target = null, skipped = [], more = false }) {
  const res = await fetch(`${API_BASE}/api/profile/onboard-chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ profile, answer, target, skipped, more }),
  });
  let body = null;
  try { body = await res.json(); } catch (_) { /* ignore */ }
  if (!res.ok || !body?.ok) throw new Error(body?.error || `서버 오류 (${res.status})`);
  return body;
}
