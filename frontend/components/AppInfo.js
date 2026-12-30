'use client';

import { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { fetchJSON } from '../lib/api';
import { bridge, fmtDate, PARTIAL_HINT, pickCenterFolder, postCenterMode, scanCenter } from '../lib/desktop';

const STATUS = {
  idle: '아직 확인하지 않았어요',
  checking: '새 버전이 있는지 확인하고 있어요',
  latest: '최신 버전이에요',
  error: '지금은 확인하지 못했어요. 잠시 뒤에 다시 해 보세요',
  installer: '새 버전이 나왔어요. 내려받아 설치해 주세요',
};

function statusLine(s) {
  if (!s) return '';
  if (s.state === 'downloading') return `새 버전을 받는 중이에요${typeof s.progress === 'number' ? ` (${Math.round(s.progress * 100)}%)` : ''}`;
  if (s.state === 'ready') return `새 버전을 받았어요 (${s.latest?.version || ''})`;
  return STATUS[s.state] || '';
}

// 업데이트 카드 (설치형 앱에서만)
function UpdateCard() {
  const [s, setS] = useState(null);
  useEffect(() => {
    const u = bridge()?.update;
    if (!u) return undefined;
    u.status().then(setS).catch(() => {});
    return u.onChange(setS);
  }, []);
  const u = bridge()?.update;
  if (!u || !s) return null;
  const auto = s.auto !== false;
  return (
    <section className="card app-update">
      <div className="au-row">
        <label className="au-toggle">
          <input type="checkbox" checked={auto} onChange={(e) => u.setAuto(e.target.checked).then(setS).catch(() => {})} />
          <span>업데이트 자동 확인 (30분마다)</span>
        </label>
        <button type="button" className="btn" disabled={s.state === 'checking' || s.state === 'downloading'} onClick={() => u.check().then(setS).catch(() => {})}>
          <RefreshCw size={14} /> 지금 확인
        </button>
      </div>
      <p className={`au-status ${s.state}`}>{statusLine(s)}</p>
      {s.state === 'downloading' && <div className="au-bar"><i style={{ width: `${Math.round((s.progress || 0) * 100)}%` }} /></div>}
      {s.lastCheck && s.state !== 'checking' && <p className="au-sub">마지막 확인 {fmtDate(s.lastCheck)}</p>}
      {s.state === 'ready' && <button type="button" className="btn primary" onClick={() => u.apply()}>새 버전으로 바꾸기</button>}
      {s.state === 'installer' && (
        <a className="btn primary" href={s.downloadPage || '/download'} target="_blank" rel="noreferrer">내려받는 곳 열기</a>
      )}
    </section>
  );
}

// 센터 PC 여부 (설치형 앱에서만)
function CenterRow() {
  const [mode, setMode] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  useEffect(() => { fetchJSON('/api/center/mode').then((j) => setMode(j.mode || '')).catch(() => {}); }, []);
  const show = (r) => setNote(r.found ? `센터 자료 ${r.count}개를 찾았어요.` : r.partial?.length ? PARTIAL_HINT : '센터 자료를 찾지 못했어요.');
  const recheck = async () => {
    setBusy(true);
    const r = await scanCenter();
    const m = r.found ? 'on' : 'off';
    await postCenterMode(m);              // 자동 판별: 「아니요」여도 나중에 자료가 생기면 다시 찾는다
    setMode(m);
    show(r);
    setBusy(false);
  };
  const pick = async () => {
    setBusy(true);
    const r = await pickCenterFolder();
    if (r && r.ok !== false) { show(r); if (r.found) setMode('on'); } else if (r) setNote('그 폴더를 열 수 없어요.');
    setBusy(false);
  };
  return (
    <div className="au-center">
      <span>센터 PC: <b>{mode === 'on' ? '예' : '아니요'}</b></span>
      <button type="button" className="btn" disabled={busy} onClick={recheck}>{busy ? '확인하는 중' : '다시 확인'}</button>
      {bridge()?.pickFolder && <button type="button" className="btn" disabled={busy} onClick={pick}>센터 자료 폴더 고르기</button>}
      {note && <p className="au-note">{note}</p>}
    </div>
  );
}

// 설정 › 앱 정보
export default function AppInfo({ options, sync, health }) {
  const [desktop, setDesktop] = useState(false);
  const [ver, setVer] = useState(null);
  useEffect(() => { setDesktop(Boolean(bridge())); fetchJSON('/api/version').then(setVer).catch(() => {}); }, []);
  return (
    <div className="page">
      <section className="card about">
        <dl className="facts wide">
          <div><dt>이름</dt><dd>단골모아(JEJU) · 제주 소상공인 AI 도우미</dd></div>
          {ver?.version && <div><dt>버전</dt><dd>{ver.version}</dd></div>}
          {ver?.date && <div><dt>배포일</dt><dd>{fmtDate(ver.date)}</dd></div>}
          <div><dt>분석에 쓰는 자료</dt><dd>{options?.center ? '제주빅데이터센터 자료' : '제주데이터허브 · 제주관광공사 공개 자료'}</dd></div>
          <div><dt>가게 정보 저장</dt><dd>{sync?.storage === 'file' ? '이 기기' : '안전하게 저장됨'}</dd></div>
          <div><dt>AI 도우미</dt><dd>{health?.ok ? '사용 가능' : '연결 확인 중'}</dd></div>
        </dl>
        {desktop && <CenterRow />}
      </section>
      {desktop && <UpdateCard />}
    </div>
  );
}
