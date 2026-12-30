'use client';

import { useEffect, useState } from 'react';
import { ArrowRight, LoaderCircle, Pencil, Sparkles } from 'lucide-react';
import Modal from '../Modal';
import ResultTabs from '../ResultTabs';
import { plainBlock } from '../../lib/plain';
import { TIMES, storeArgs } from '../../lib/tools';
import ResultView from '../ResultView';
import useToolRun from './useToolRun';

const num = (v) => { const x = parseFloat(v); return Number.isFinite(x) ? x : 0; };

// 가게 정보에 적힌 값만으로 그리는 빠른 그림 (계산은 화면에서, LLM 없음)
function quickBlocks(p) {
  const sales = num(p.monthly_sales), cnt = num(p.monthly_cnt), weekend = num(p.weekend_share), tour = num(p.tourist_share);
  const stats = [
    { label: '월평균 매출', value: sales ? sales.toLocaleString() : '-', unit: sales ? '만원' : '' },
    { label: '월 결제 건수', value: cnt ? cnt.toLocaleString() : '-', unit: cnt ? '건' : '' },
    { label: '손님 1명당 결제', value: sales && cnt ? Math.round((sales * 10000) / cnt).toLocaleString() : '-', unit: sales && cnt ? '원' : '' },
    { label: '하루 평균 매출', value: sales ? Math.round(sales / 30).toLocaleString() : '-', unit: sales ? '만원' : '', sub: '한 달 30일로 나눔' },
  ];
  const blocks = [{ kind: 'stats', items: stats }];
  const shares = TIMES.map((t) => ({ label: t, value: num(p.time_shares?.[t]) })).filter((x) => x.value > 0);
  const total = shares.reduce((a, x) => a + x.value, 0);
  if (shares.length) {
    blocks.push({ kind: 'bars', title: '시간대별 매출 비중', items: shares.map((x) => ({ ...x, display: `${Math.round((x.value / total) * 100)}%${sales ? ` · ${Math.round((sales * x.value) / total).toLocaleString()}만원` : ''}` })) });
  }
  const mix = [];
  if (weekend) mix.push({ label: '주말 (토 · 일)', value: weekend, display: `${weekend}%` }, { label: '평일', value: 100 - weekend, display: `${100 - weekend}%` });
  if (p.tourist_share !== '' && p.tourist_share != null) mix.push({ label: '관광객', value: tour, display: `${tour}%` }, { label: '도민', value: 100 - tour, display: `${100 - tour}%` });
  if (mix.length) blocks.push({ kind: 'bars', title: '매출 구성', items: mix });
  return blocks;
}

// 매출 분석 — 위에 한 줄(제목 · 「매출 바꾸기」 · 설명 듣기), 그 아래 핵심 숫자 4개(이번 달 매출 · 동네 평균 대비 · 우리 순위 · 손님 1명당 결제),
// 시간대 · 손님 구성 그림, 「왜 그럴까요?」 원인 카드. 전체 진단은 「자세히 보기」 창으로. 매출은 작은 창에서 바로 고친다.
export default function SalesPage({ profile, setProfile, onAsk, onOpen }) {
  const [run, execute] = useToolRun('b1_sales_diagnosis');
  const [edit, setEdit] = useState(null);
  const [full, setFull] = useState(false);
  const ready = profile.biz && num(profile.monthly_sales) > 0;
  useEffect(() => { if (ready) execute(storeArgs(profile)); }, [ready, profile.biz, profile.bjd, profile.monthly_sales, profile.monthly_cnt]);   // eslint-disable-line react-hooks/exhaustive-deps
  const r = run?.status === 'done' ? run.result : null;
  const blocks = r?.ui?.kind === 'report' ? r.ui.blocks.map((b) => plainBlock(b)).filter(Boolean) : [];
  const stat = (word) => blocks.find((b) => b.kind === 'stats')?.items?.find((x) => x.label.includes(word));
  const causes = blocks.find((b) => b.kind === 'cards' && /원인/.test(b.title || ''));
  const sales = num(profile.monthly_sales), cnt = num(profile.monthly_cnt);
  const quick = quickBlocks(profile);
  const tiles = [
    { label: '한 달 매출', value: sales ? sales.toLocaleString() : '-', unit: sales ? '만원' : '', sub: '설정에 적은 값' },
    stat('평균 대비') ? { ...stat('평균 대비'), sub: '같은 업종 동네 가게와 비교' } : { label: '동네 평균 대비', value: run?.status === 'running' ? '…' : '-', unit: '' },
    stat('순위') ? { ...stat('순위'), sub: '동네 같은 업종 중' } : { label: '우리 가게 순위', value: run?.status === 'running' ? '…' : '-', unit: '' },
    { label: '손님 1명당 결제', value: sales && cnt ? Math.round((sales * 10000) / cnt).toLocaleString() : '-', unit: sales && cnt ? '원' : '', sub: cnt ? `한 달 ${cnt.toLocaleString()}건` : '결제 건수를 넣으면 계산돼요' },
  ];
  const saveEdit = () => { setProfile({ ...profile, monthly_sales: edit.sales, monthly_cnt: edit.cnt }); setEdit(null); };
  return (
    <div className="page plist">
      <div className="gcal-bar">
        <h2>매출 분석</h2>
        <span className="gcal-sp" />
        <button type="button" className="btn" disabled={!ready} onClick={() => onAsk('우리 가게 매출을 진단하고, 약한 시간대와 요일을 어떻게 채울지 쉽게 알려 줘.')}><Sparkles size={15} /> 설명 듣기</button>
        <button type="button" className="btn primary" onClick={() => setEdit({ sales: profile.monthly_sales ?? '', cnt: profile.monthly_cnt ?? '' })}><Pencil size={15} /> 매출 바꾸기</button>
      </div>
      {!ready ? (
        <section className="card idle center-col">
          <p>한 달 매출을 넣으면 동네 가게들과 바로 비교해 드려요.</p>
          <button type="button" className="btn primary" onClick={() => setEdit({ sales: '', cnt: '' })}><Pencil size={15} /> 매출 넣기</button>
        </section>
      ) : (
        <>
          <ResultView ui={{ kind: 'stats', items: tiles }} />
          <div className="sales-grid">
            {quick.filter((b) => b.kind === 'bars').map((b, i) => <section key={i} className="card sales-card"><ResultView ui={b} /></section>)}
          </div>
          {causes && (
            <section className="card sales-card">
              <ResultView ui={{ ...causes, title: '왜 그럴까요?' }} />
              <div className="onb-row">
                <button type="button" className="btn" onClick={() => setFull(true)}>자세히 보기</button>
                <button type="button" className="btn primary" onClick={() => onOpen('b2_improvement_plan')}>매출 올릴 방법 보기 <ArrowRight size={14} /></button>
              </div>
            </section>
          )}
          {run?.status === 'running' && <p className="card-sub center-col"><LoaderCircle size={16} className="spin" /> 동네 가게들과 비교하는 중…</p>}
          {run?.status === 'error' && <p className="card-sub">비교하지 못했어요: {run.error}</p>}
        </>
      )}
      {full && r && <Modal wide title="자세한 매출 진단" onClose={() => setFull(false)}><ResultTabs r={r} toolId="b1_sales_diagnosis" /></Modal>}
      {edit && (
        <Modal title="매출 바꾸기" onClose={() => setEdit(null)}
          actions={<><button type="button" className="btn" onClick={() => setEdit(null)}>취소</button><button type="button" className="btn primary" onClick={saveEdit}>저장</button></>}>
          <label>한 달 평균 매출 (만원)<input autoFocus type="number" inputMode="numeric" value={edit.sales} placeholder="예: 1100" onChange={(e) => setEdit({ ...edit, sales: e.target.value })} /></label>
          <label>한 달 결제 건수 (모르면 비워도 돼요)<input type="number" inputMode="numeric" value={edit.cnt} placeholder="예: 1300" onChange={(e) => setEdit({ ...edit, cnt: e.target.value })} /></label>
        </Modal>
      )}
    </div>
  );
}
