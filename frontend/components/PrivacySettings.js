'use client';

import { useEffect, useState } from 'react';
import { CircleAlert, LoaderCircle, ShieldCheck, Trash2 } from 'lucide-react';
import { API_BASE } from '../lib/api';

// 설정 › AI 연결 아래 「퇴실 정리」 — 센터 PC 처럼 여럿이 쓰는 PC 에서 결과 · 대화 · 가게 정보를 지운다 (A3 결과 삭제 ON/OFF).
// 서버 쪽 파일 · 표는 /api/settings/purge, 브라우저 사본(localStorage)은 여기서 지운다. 설치형 앱에서만 바꿀 수 있다.
async function call(path, method = 'GET', body) {
  const r = await fetch(`${API_BASE}${path}`, {
    method, headers: body ? { 'Content-Type': 'application/json' } : undefined, body: body ? JSON.stringify(body) : undefined,
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.ok === false) throw new Error(j.error || `HTTP ${r.status}`);
  return j;
}

function clearBrowserCopies() {
  try {
    Object.keys(localStorage).filter((k) => k.startsWith('jeju-agent-')).forEach((k) => localStorage.removeItem(k));
  } catch (_) { /* 저장소 없음 */ }
}

export default function PrivacySettings() {
  const [info, setInfo] = useState(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);

  useEffect(() => { call('/api/settings/privacy').then(setInfo).catch(() => setInfo({ editable: false, purge_on_exit: false })); }, []);
  if (!info) return null;

  const toggle = async (on) => {
    setBusy(true); setMsg(null);
    try { setInfo(await call('/api/settings/privacy', 'PUT', { purge_on_exit: on })); setMsg({ text: on ? '앱을 끌 때마다 지웁니다.' : '끌 때 지우지 않습니다.' }); }
    catch (e) { setMsg({ bad: true, text: e.message }); } finally { setBusy(false); }
  };
  const purgeNow = async () => {
    if (!window.confirm('분석 결과 파일 · 대화 · 가게 정보 · 업무 페이지 자료를 모두 지웁니다. 되돌릴 수 없습니다. 지울까요?')) return;
    setBusy(true); setMsg(null);
    try {
      const r = await call('/api/settings/purge', 'POST');
      clearBrowserCopies();
      setMsg({ text: `지웠습니다 · 파일 ${r.files}개 · 저장 자료 ${r.rows}건 · 대화 ${r.sessions}개. 잠시 뒤 처음 화면으로 돌아갑니다.` });
      setTimeout(() => window.location.reload(), 1500);
    } catch (e) { setMsg({ bad: true, text: e.message }); } finally { setBusy(false); }
  };

  return (
    <div className="page"><section className="card about">
      <div className="card-head"><h3><ShieldCheck size={16} /> 퇴실 정리 (결과 삭제)</h3></div>
      <p className="card-sub">센터 PC 처럼 여러 사람이 쓰는 PC 에서는 끌 때 분석 결과 · 대화 · 가게 정보를 지워 두세요. 센터 원본 CSV 는 건드리지 않습니다.</p>
      {!info.editable && <p className="f-hint">공용 개발 서버에서는 쓸 수 없습니다. 설치형 앱의 설정에서 켜고 끌 수 있어요.</p>}
      {info.editable && (
        <div className="form" style={{ marginTop: 10 }}>
          <div className="field wide"><span className="f-label">앱을 끌 때 지우기</span>
            <div className="seg">
              {[[false, '끄기'], [true, '켜기 (센터 PC 권장)']].map(([v, t]) => (
                <button key={t} type="button" disabled={busy} className={Boolean(info.purge_on_exit) === v ? 'on' : ''} onClick={() => toggle(v)}>{t}</button>
              ))}
            </div>
          </div>
          <div className="form-actions">
            <button type="button" className="btn" disabled={busy} onClick={purgeNow}>
              {busy ? <LoaderCircle size={14} className="spin" /> : <Trash2 size={14} />} 지금 모두 지우기
            </button>
          </div>
        </div>
      )}
      {msg && <p className={`f-hint${msg.bad ? ' warn' : ''}`} style={{ marginTop: 10 }}>{msg.bad && <CircleAlert size={13} />} {msg.text}</p>}
    </section></div>
  );
}
