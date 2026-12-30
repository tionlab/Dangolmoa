'use client';

import { useEffect, useState } from 'react';
import { ArrowLeft, ArrowRight, Check, CircleAlert, LoaderCircle, Sparkles, Store } from 'lucide-react';
import { fetchJSON } from '../lib/api';
import { applySeed, startDemo } from '../lib/seed';
import { derive, sectionsFor, completeness } from '../lib/profile';
import PageIcon from './PageIcon';
import ProfileField from './ProfileField';
import Scrollable from './Scrollable';
import OnboardChat from './OnboardChat';

// 온보딩 — 가게 정보를 다섯 단계로 나눠 받는다. 입력 즉시 저장되고, 건너뛴 칸은 "내 가게"에서 언제든 채울 수 있다.
// 맨 앞: 둘러보기(데모 데이터)로 시작할지, 내 가게로 시작할지
function Choose({ onDemo, onMine, busy, err }) {
  return (
    <div className="tchat">
      <div className="tchat-card onb-start">
        <span className="onb-ico"><PageIcon id="onboarding" icon={Store} size={34} /></span>
        <h1>어떻게 시작할까요?</h1>
        <p>심사 · 둘러보기 목적이라면 데모 데이터로 시작해 주세요.</p>
        <div className="onb-pick">
          <button type="button" className="onb-opt demo" disabled={busy} onClick={onDemo}>
            <b>{busy ? <LoaderCircle size={16} className="spin" /> : null} 데모 데이터로 둘러보기</b>
            <em>제주 애월의 예시 카페가 미리 채워져 있어요. 「다음」만 눌러 모든 기능을 볼 수 있어요.</em>
          </button>
          <button type="button" className="onb-opt" disabled={busy} onClick={onMine}>
            <b>내 가게로 시작하기</b>
            <em>사업자등록번호를 넣으면 아는 정보를 채워 드려요.</em>
          </button>
        </div>
        {err && <p className="onb-msg bad"><CircleAlert size={15} /> {err}</p>}
      </div>
    </div>
  );
}

// 첫 화면: 사업자등록번호 하나만. 찾으면 「이 가게가 맞나요?」 확인 → 나머지 단계는 이미 채워진 채로 넘어간다.
function BrnStart({ onFound, onSkip }) {
  const [v, setV] = useState('');
  const [st, setSt] = useState(null);                 // {state: loading|found|nf|bad, r}
  const digits = v.replace(/\D/g, '');
  useEffect(() => {
    if (digits.length !== 10) { setSt(null); return undefined; }
    let alive = true;
    setSt({ state: 'loading' });
    fetchJSON(`/api/biz/lookup?brn=${digits}`).then((r) => {
      if (!alive) return;
      setSt(!r.ok ? { state: 'bad', msg: r.error } : r.found ? { state: 'found', r } : { state: 'nf', r });
    }).catch(() => alive && setSt({ state: 'bad', msg: '지금은 확인할 수 없어요. 잠시 뒤 다시 넣어 주세요.' }));
    return () => { alive = false; };
  }, [digits]);
  const p = st?.r?.profile || {};
  return (
    <div className="tchat">
      <div className="tchat-card onb-start">
        <span className="onb-ico"><PageIcon id="onboarding" icon={Store} size={34} /></span>
        <h1>가게를 등록할게요</h1>
        <p>사업자등록번호를 넣으면 아는 정보를 모두 채워 드려요.</p>
        <input autoFocus inputMode="numeric" className="onb-brn" value={v} placeholder="000-00-00000" onChange={(e) => setV(e.target.value)} />
        {st?.state === 'loading' && <p className="onb-msg"><LoaderCircle size={15} className="spin" /> 확인하는 중…</p>}
        {st?.state === 'bad' && <p className="onb-msg bad"><CircleAlert size={15} /> {st.msg}</p>}
        {st?.state === 'found' && (
          <div className="onb-found">
            <b>이 가게가 맞나요?</b>
            <dl>
              <div><dt>가게 이름</dt><dd>{p.name}</dd></div>
              <div><dt>업종</dt><dd>{p.biz}</dd></div>
              <div><dt>주소</dt><dd>{p.address}</dd></div>
            </dl>
            <div className="onb-row">
              <button type="button" className="btn" onClick={() => { setV(''); setSt(null); }}>아니에요</button>
              <button type="button" className="btn primary" onClick={() => { applySeed(st.r.seed); onFound({ ...p, brn: st.r.brn }); }}><Check size={15} /> 맞아요, 다음</button>
            </div>
          </div>
        )}
        {st?.state === 'nf' && (
          <div className="onb-found">
            <b>번호는 확인됐어요 ({st.r.kind})</b>
            <p>가게 이름 · 주소는 직접 넣어 주세요.</p>
            <div className="onb-row"><button type="button" className="btn primary" onClick={() => onFound({ brn: st.r.brn })}>이어서 입력하기 <ArrowRight size={15} /></button></div>
          </div>
        )}
        <button type="button" className="btn link" onClick={onSkip}>번호 없이 직접 입력할게요</button>
      </div>
    </div>
  );
}

export default function Onboarding({ profile, setProfile, options, onDone }) {
  const [stage, setStage] = useState(!profile.brn && !profile.onboarded ? 'choose' : 'steps');   // choose → brn → steps
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const demo = Boolean(profile.demo);
  const [step, setStep] = useState(0);
  const [chat, setChat] = useState(false);          // AI와 대화로 채우기
  const SECTIONS = sectionsFor(profile);
  const sec = SECTIONS[Math.min(step, SECTIONS.length - 1)];
  const last = step === SECTIONS.length - 1;
  const blocked = sec.fields.filter((f) => f.must && !String(profile[f.id] ?? '').trim());
  const total = completeness(profile);
  const finish = () => { setProfile({ ...profile, onboarded: true }); onDone(); };
  if (stage === 'choose') {
    const goDemo = async () => {
      setBusy(true); setErr('');
      try { const p = await startDemo(fetchJSON); setProfile(derive(profile, { ...profile, ...p })); setStage('steps'); }
      catch (e) { setErr(e.message); }
      setBusy(false);
    };
    return <div className="page tchat-page"><Choose busy={busy} err={err} onDemo={goDemo} onMine={() => setStage('brn')} /></div>;
  }
  if (stage === 'brn') {
    return (
      <div className="page tchat-page">
        <BrnStart onSkip={() => setStage('steps')} onFound={(patch) => { setProfile(derive(profile, { ...profile, ...patch })); setStage('steps'); }} />
      </div>
    );
  }
  if (chat) return <OnboardChat profile={profile} setProfile={setProfile} options={options} onClose={() => setChat(false)} onFinish={finish} />;
  return (
    <div className="page ws onb">
      <section className="ws-head tone-sea">
        <span className="ws-ico"><PageIcon id="onboarding" icon={sec.icon} size={22} /></span>
        <div className="ws-title">
          <div className="eyebrow">가게 등록 · {step + 1} / {SECTIONS.length} 단계 · 전체 {total.pct}% 입력</div>
          <h1>{sec.title}</h1>
          <p>{sec.lead}</p>
        </div>
        <ol className="stepper">
          {SECTIONS.map((s, i) => {
            const Icon = s.icon;
            return (
              <li key={s.id} className={i === step ? 'on' : i < step ? 'done' : ''}>
                <button type="button" onClick={() => setStep(i)} title={s.label}>
                  {i < step ? <Check size={14} /> : <Icon size={14} />}<span>{s.label}</span>
                </button>
              </li>
            );
          })}
        </ol>
      </section>

      <section className="card onb-card">
        {demo && <div className="demo-note">보다 간편한 둘러보기 사용을 위해 미리 데이터를 넣어 두었어요! 「다음」을 눌러 계속 둘러보세요. 실제 가게로 쓰시려면 「설정 › 내 가게」에서 「둘러보기 종료」를 누르면 돼요.</div>}
        {!demo && (
          <div className="onb-ai">
            <span>적기 어려우면 AI가 물어보는 대로 답만 하세요.</span>
            <button type="button" className="btn" onClick={() => setChat(true)}><Sparkles size={14} /> AI와 대화로 채우기</button>
          </div>
        )}
        <Scrollable className="onb-scroll" label="입력 칸이 더 있어요">
          <fieldset className="pgrid" disabled={demo}>
            {sec.fields.map((f) => (
              <ProfileField key={f.id} def={f} value={profile[f.id]} options={options} onChange={(v) => setProfile(derive(profile, { ...profile, [f.id]: v }))}
                  onPatch={(patch) => setProfile(derive(profile, { ...profile, ...patch }))} />
            ))}
          </fieldset>
        </Scrollable>
        <div className="onb-foot">
          <button type="button" className="btn" disabled={step === 0} onClick={() => setStep(step - 1)}><ArrowLeft size={14} /> 이전</button>
          <span className="f-hint">{blocked.length ? `${blocked.map((f) => f.label).join(' · ')} 은(는) 꼭 필요합니다.` : '적은 내용은 바로 저장되고 모든 분석에 쓰여요. 모르는 칸은 비워도 괜찮아요.'}</span>
          <button type="button" className="btn link" onClick={finish}>나중에 하기</button>
          {last
            ? <button type="button" className="btn primary" disabled={blocked.length > 0} onClick={finish}><Check size={14} /> 등록 마치기</button>
            : <button type="button" className="btn primary" disabled={blocked.length > 0} onClick={() => setStep(step + 1)}>다음 <ArrowRight size={14} /></button>}
        </div>
      </section>
    </div>
  );
}
