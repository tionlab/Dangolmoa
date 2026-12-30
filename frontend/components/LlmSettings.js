'use client';

import { useEffect, useState } from 'react';
import { Check, CircleAlert, KeyRound, LoaderCircle, PlugZap } from 'lucide-react';
import { API_BASE } from '../lib/api';

// 설정 › AI 연결 — 심사용 엔드포인트(키 없음)와 내 Gemini 키(센터 운영) 중 고른다.
// 바꾸기는 설치형 앱에서만 된다 (공용 개발 서버는 보기만). 키는 화면 · 서버 응답에 다시 나오지 않는다.
async function call(path, method = 'GET', body) {
  const r = await fetch(`${API_BASE}${path}`, {
    method, headers: body ? { 'Content-Type': 'application/json' } : undefined, body: body ? JSON.stringify(body) : undefined,
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.ok === false) throw new Error(j.error || `HTTP ${r.status}`);
  return j;
}

const MODE_TEXT = { endpoint: '심사용 엔드포인트 (키 없이 사용)', direct: 'Gemini 직접 호출' };
const SOURCE_TEXT = { user: '이 PC 에 저장한 내 키', env: '서버 설정 파일 (.env)', '': '없음' };

export default function LlmSettings() {
  const [info, setInfo] = useState(null);
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState('');
  const [msg, setMsg] = useState(null);

  useEffect(() => { call('/api/settings/llm').then(setInfo).catch((e) => setMsg({ bad: true, text: e.message })); }, []);

  const run = async (label, fn) => {
    setBusy(label); setMsg(null);
    try { await fn(); } catch (e) { setMsg({ bad: true, text: e.message }); } finally { setBusy(''); }
  };
  const save = (body, done) => run('save', async () => { setInfo(await call('/api/settings/llm', 'PUT', body)); setKey(''); setMsg({ text: done }); });
  const test = () => run('test', async () => {
    const r = await call('/api/settings/llm/test', 'POST');
    setMsg({ text: `연결됨 · ${MODE_TEXT[r.mode] || r.mode}` });
  });

  if (!info) return <div className="page"><section className="card about">{msg ? <p className="f-hint warn">{msg.text}</p> : <LoaderCircle size={18} className="spin" />}</section></div>;
  const lock = !info.editable;
  return (
    <div className="page"><section className="card about">
      <dl className="facts wide">
        <div><dt>연결 방식</dt><dd>{MODE_TEXT[info.mode] || info.mode}</dd></div>
        {info.mode === 'endpoint' && <div><dt>엔드포인트</dt><dd>{info.base_url || '설정 안 됨'}</dd></div>}
        <div><dt>Gemini 키</dt><dd>{SOURCE_TEXT[info.key_source] ?? '없음'}</dd></div>
        <div><dt>모델</dt><dd>{info.model}</dd></div>
      </dl>
      {lock && <p className="f-hint">공용 개발 서버에서는 보기만 할 수 있습니다. 설치형 앱의 설정에서 바꿀 수 있어요.</p>}
      {!lock && (
        <div className="form" style={{ marginTop: 14 }}>
          <div className="field wide"><span className="f-label">연결 방식</span>
            <div className="seg">
              <button type="button" className={info.mode === 'endpoint' ? 'on' : ''} disabled={!!busy}
                onClick={() => save({ mode: 'endpoint' }, '심사용 엔드포인트로 바꿨습니다.')}><PlugZap size={14} /> 심사용 엔드포인트</button>
              <button type="button" className={info.mode === 'direct' ? 'on' : ''} disabled={!!busy || !info.has_key}
                onClick={() => save({ mode: 'direct' }, '저장한 키로 직접 호출합니다.')}><KeyRound size={14} /> 내 Gemini 키</button>
            </div>
            <span className="f-hint">센터 운영 단계에서는 센터가 받은 Gemini 키를 넣어 직접 호출합니다 (비용은 키 주인 부담).</span>
          </div>
          <label className="field wide"><span className="f-label">Gemini 키 {info.key_source === 'user' && <em>저장됨</em>}</span>
            <input type="password" autoComplete="off" placeholder="Google AI Studio 에서 받은 키 붙여 넣기" value={key} onChange={(e) => setKey(e.target.value)} />
            <span className="f-hint">이 PC 의 사용자 폴더에만 저장되고 화면에 다시 보이지 않습니다.</span>
          </label>
          <div className="form-actions">
            <button type="button" className="btn primary" disabled={!key.trim() || !!busy} onClick={() => save({ api_key: key.trim() }, '키를 저장했습니다. 이 키로 직접 호출합니다.')}>
              {busy === 'save' ? <LoaderCircle size={14} className="spin" /> : <Check size={14} />} 키 저장
            </button>
            {info.key_source === 'user' && (
              <button type="button" className="btn" disabled={!!busy} onClick={() => save({ api_key: '', mode: 'endpoint' }, '저장한 키를 지웠습니다.')}>키 지우기</button>
            )}
            <button type="button" className="btn" disabled={!!busy} onClick={test}>
              {busy === 'test' ? <LoaderCircle size={14} className="spin" /> : <PlugZap size={14} />} 연결 확인
            </button>
          </div>
        </div>
      )}
      {msg && <p className={`f-hint${msg.bad ? ' warn' : ''}`} style={{ marginTop: 10 }}>{msg.bad && <CircleAlert size={13} />} {msg.text}</p>}
    </section></div>
  );
}
