'use client';

import { useState } from 'react';
import { ArrowRight, Check, CircleAlert, LoaderCircle, RotateCcw, Sparkles, X } from 'lucide-react';
import { assistProfile } from '../lib/api';
import { derive, sectionsFor, completeness, fieldOf, isFilled, showValue } from '../lib/profile';
import AvatarPicker from './AvatarPicker';
import Modal from './Modal';
import { removeSeed } from '../lib/seed';
import { EMPTY_PROFILE } from '../lib/store';
import ProfileField from './ProfileField';
import Scrollable from './Scrollable';

const EXAMPLES = ['월매출을 1,300만원으로 바꾸고 강점에 "주차 편함"을 추가해 줘', '매주 화요일은 쉬고 10시부터 20시까지 영업해', '주 고객은 30대 커플과 내국인 관광객이야'];

// 내 가게 — 가게 정보를 직접 고치거나(오른쪽), 말로 적어 AI 에게 고치게 한다(왼쪽). AI 변경안은 확인한 뒤에만 적용된다.
const SYNC_TEXT = {
  loading: '가게 정보를 불러오는 중', saving: '저장하는 중…', error: '저장하지 못했어요. 인터넷 연결을 확인해 주세요',
};

export default function StorePage({ profile, setProfile, options, onOpen, sync }) {
  const SECTIONS = sectionsFor(profile);
  const [tab, setTab] = useState(SECTIONS[0].id);
  const [text, setText] = useState('');
  const [talk, setTalk] = useState(false);              // 말로 고치기 창
  const [ai, setAi] = useState({ status: 'idle' });
  const sec = SECTIONS.find((s) => s.id === tab) || SECTIONS[0];
  const total = completeness(profile);

  const askAi = async () => {
    if (!text.trim() || ai.status === 'loading') return;
    setAi({ status: 'loading' });
    try {
      const r = await assistProfile(profile, text);
      setAi({ status: 'proposed', changes: r.changes || {}, message: r.message || '' });
    } catch (e) {
      setAi({ status: 'error', error: e.message });
    }
  };
  const apply = () => { setProfile({ ...profile, ...ai.changes }); setAi({ status: 'applied', count: Object.keys(ai.changes).length }); setText(''); };
  const changed = ai.status === 'proposed' ? Object.entries(ai.changes) : [];

  return (
    <div className="page ws store">
      <section className="ws-head tone-sea">
        <AvatarPicker profile={profile} setProfile={setProfile} />
        <div className="ws-title">
          <div className="eyebrow">
            <span className={`sync ${sync?.state || ''} ${sync?.storage || ''}`}>
              {SYNC_TEXT[sync?.state] || (sync?.storage === 'file' ? '이 기기에만 저장됨' : '저장됨')}
            </span>
          </div>
          <h1>{profile.name || '이름 없는 가게'}</h1>
          <p>{[profile.biz, profile.bjd, profile.concept].filter(isFilled).join(' · ') || '업종과 동네를 입력해 주세요.'}</p>
        </div>
        <div className="meter-box">
          <div className="meter-top"><b>{total.pct}%</b><span>{total.done} / {total.total} 항목 입력</span></div>
          <div className="meter"><i style={{ width: `${total.pct}%` }} /></div>
          <div className="store-acts"><button type="button" className="btn primary" disabled={Boolean(profile.demo)} onClick={() => setTalk(true)}><Sparkles size={14} /> 말로 고치기</button>
          <button type="button" className="btn link" onClick={() => onOpen('onboarding')}><RotateCcw size={13} /> 처음부터 차근차근</button></div>
        </div>
      </section>

      {profile.demo && (
        <div className="demo-note row">
          <span>지금은 둘러보기용 예시 가게예요. 실제 가게 정보를 넣으려면 둘러보기를 끝내 주세요 (예시 일정 · 재료 · 단골 자료도 함께 지워져요).</span>
          <button type="button" className="btn primary" onClick={async () => {
            if (!window.confirm('둘러보기를 끝내고 실제 가게 등록을 시작할까요?')) return;
            await removeSeed();
            setProfile({ ...EMPTY_PROFILE });
            onOpen('onboarding');
          }}>둘러보기 종료</button>
        </div>
      )}
      <div className="store-main">

        <section className="card result">
          <div className="tabs" role="tablist">
            {SECTIONS.map((s) => {
              const c = completeness(profile, s.fields);
              return (
                <button key={s.id} type="button" role="tab" aria-selected={tab === s.id} className={tab === s.id ? 'on' : ''} onClick={() => setTab(s.id)}>
                  {s.label}<i>{c.done}/{c.total}</i>
                </button>
              );
            })}
          </div>
          <Scrollable className="result-body" key={tab} label="입력 칸이 더 있어요">
            <fieldset className="pgrid" disabled={Boolean(profile.demo)}>
              {sec.fields.map((f) => (
                <ProfileField key={f.id} def={f} value={profile[f.id]} options={options} onChange={(v) => setProfile(derive(profile, { ...profile, [f.id]: v }))}
                  onPatch={(patch) => setProfile(derive(profile, { ...profile, ...patch }))} />
              ))}
            </fieldset>
          </Scrollable>
        </section>
      </div>
      {talk && (
        <Modal wide title="말로 고치기" onClose={() => { setTalk(false); if (ai.status !== 'loading') setAi({ status: 'idle' }); }}>
          <p className="card-sub">바꿀 내용을 말로 적으면 바뀔 내용을 먼저 보여 드려요. 「적용」을 눌러야 바뀝니다.</p>
          <textarea value={text} rows={3} placeholder="예: 월매출을 1,300만원으로 바꾸고 화요일은 쉬는 날로 해 줘" onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) askAi(); }} />
          <div className="form-actions flat">
            <button type="button" className="btn primary" disabled={!text.trim() || ai.status === 'loading'} onClick={askAi}>
              {ai.status === 'loading' ? <LoaderCircle size={14} className="spin" /> : <Sparkles size={14} />} 변경안 만들기
            </button>
          </div>
          <div className="ai-body">
            {ai.status === 'idle' && (
              <div className="ai-examples">
                {EXAMPLES.map((e) => <button key={e} type="button" onClick={() => setText(e)}>{e}</button>)}
              </div>
            )}
            {ai.status === 'error' && <div className="error"><CircleAlert size={15} /> {ai.error}</div>}
            {ai.status === 'applied' && <div className="notice info"><Check size={15} /> <span>{ai.count}개 항목을 바꿨습니다.</span></div>}
            {ai.status === 'proposed' && (
              <div className="proposal">
                {ai.message && <p className="ai-msg">{ai.message}</p>}
                {changed.length === 0 && <div className="notice warn"><CircleAlert size={15} /> <span>바꿀 항목을 찾지 못했습니다. 조금 더 구체적으로 적어 주세요.</span></div>}
                {changed.map(([k, v]) => {
                  const def = fieldOf(k);
                  return (
                    <div key={k} className="diff">
                      <b>{def?.label || k}</b>
                      <span className="old">{showValue(def, profile[k])}</span>
                      <ArrowRight size={13} />
                      <span className="new">{showValue(def, v)}</span>
                    </div>
                  );
                })}
                {changed.length > 0 && (
                  <div className="form-actions flat">
                    <button type="button" className="btn primary" onClick={apply}><Check size={14} /> 적용</button>
                    <button type="button" className="btn" onClick={() => setAi({ status: 'idle' })}><X size={14} /> 취소</button>
                  </div>
                )}
              </div>
            )}
          </div>
        </Modal>
      )}
    </div>
  );
}
