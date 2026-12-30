'use client';

import { useEffect, useState } from 'react';
import { KeyRound } from 'lucide-react';
import { fetchJSON } from '../lib/api';
import Modal from './Modal';
import Mascot from './Mascot';

// 설치형 앱 전용: 팀 서버가 닫혔으면(연결 불가 · 이용 기간 끝남) 이용 권한 열쇠(API 키)를 넣는 창을 띄운다.
// 서버가 살아 있으면(심사 기간이 늘어난 경우 포함) 아무것도 묻지 않고 계속 팀 서버를 쓴다. 30분마다 다시 확인한다.
const FIELDS = [
  { id: 'gemini', label: 'AI 답변 열쇠 (Gemini)', hint: 'Google AI Studio 에서 받은 키. AI 도우미 답변에 꼭 필요해요.', must: true },
  { id: 'openai', label: '그림 · 음성 열쇠 (OpenAI)', hint: '카드뉴스 배경 그림과 영상 내레이션에 써요. 없으면 색 배경과 자막만 나와요.' },
  { id: 'naver_id', label: '네이버 검색 아이디', hint: '뉴스룸 · 웹 검색 (네이버 클라우드 API HUB)' },
  { id: 'naver_secret', label: '네이버 검색 비밀번호', hint: '' },
  { id: 'kakao_rest', label: '카카오 지도 열쇠 (REST)', hint: '주소로 위치 · 주변 가게 찾기' },
  { id: 'kakao_js', label: '카카오 지도 열쇠 (JavaScript)', hint: '지도 화면' },
  { id: 'kma', label: '기상청 예보 열쇠', hint: '공공데이터포털에서 받은 키 (날씨)' },
  { id: 'data_go', label: '국세청 사업자 조회 열쇠', hint: '공공데이터포털에서 받은 키 (가게 등록)' },
];

export default function ConnectionGate() {
  const [st, setSt] = useState(null);
  const [open, setOpen] = useState(false);
  const [vals, setVals] = useState({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [later, setLater] = useState(false);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.jejuDesktop) return undefined;
    let alive = true;
    const check = () => fetchJSON('/api/connection/status').then((s) => { if (alive) { setSt(s); if (s.dead && !later) setOpen(true); } }).catch(() => {});
    check();
    const t = setInterval(check, 30 * 60 * 1000);
    return () => { alive = false; clearInterval(t); };
  }, [later]);

  if (!open || !st?.dead) return null;
  const save = async () => {
    setBusy(true); setMsg('');
    try {
      const r = await fetchJSON('/api/connection/keys', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(vals) });
      if (r.ok) { setOpen(false); window.location.reload(); } else setMsg(r.error || '저장하지 못했어요.');
    } catch (e) { setMsg('저장하지 못했어요. 잠시 뒤 다시 해 주세요.'); }
    setBusy(false);
  };
  return (
    <Modal title="열쇠를 넣어 주세요" onClose={() => { setOpen(false); setLater(true); }} wide
      actions={<>
        <button type="button" className="btn" onClick={() => { setOpen(false); setLater(true); }}>나중에</button>
        <button type="button" className="btn primary" disabled={busy || !(vals.gemini || '').trim()} onClick={save}>{busy ? '저장 중' : '저장하고 시작'}</button>
      </>}>
      <div className="cg-head">
        <Mascot kind="face" size={44} />
        <p><b>{st.reason}.</b> 계속 쓰려면 아래 열쇠를 넣어 주세요. 열쇠는 이 컴퓨터에만 저장되고 밖으로 보내지 않아요. AI 답변 열쇠만 넣어도 시작할 수 있고, 나머지는 비워 두면 그 기능만 빠져요.</p>
      </div>
      <div className="cg-fields">
        {FIELDS.map((f) => (
          <label key={f.id}><span><KeyRound size={13} /> {f.label}{f.must ? ' (꼭 필요)' : ' (선택)'}</span>
            <input type="password" autoComplete="off" value={vals[f.id] || ''} placeholder="붙여 넣기" onChange={(e) => setVals({ ...vals, [f.id]: e.target.value })} />
            {f.hint && <em>{f.hint}</em>}
          </label>
        ))}
      </div>
      {msg && <p className="f-hint warn">{msg}</p>}
    </Modal>
  );
}
