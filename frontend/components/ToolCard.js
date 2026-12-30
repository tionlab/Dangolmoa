'use client';

import { useState } from 'react';
import { ChevronDown, ChevronRight, CircleAlert, CircleCheck, LoaderCircle } from 'lucide-react';
import { toolIcon } from '../lib/icons';
import ResultView from './ResultView';
import { easy, plainBlock } from '../lib/plain';
import Evidence from './Evidence';

// 대화 속 분석 카드: 처음엔 머리줄(아이콘 · 이름 · 상태)만, 펼치면 결과와 「알아 두실 점」. 입력값 · 내부 요약 같은 개발용 내용은 보이지 않는다.
export default function ToolCard({ block, onChoice }) {
  const [open, setOpen] = useState(false);
  const r = block.result;
  const status = block.status;
  const Icon = toolIcon(block.name);
  return (
    <div className={`tool ${status}`}>
      <button type="button" className="tool-head" onClick={() => setOpen((o) => !o)}>
        <span className="tool-ico"><Icon size={14} /></span>
        <span className="tool-title">{easy(block.title || '분석')}</span>
        {r?.dummy && <span className="badge dummy">예시 자료</span>}
        {status === 'running' && <span className="badge running"><LoaderCircle size={12} className="spin" /> 확인하는 중</span>}
        {status === 'done' && <span className="badge done"><CircleCheck size={12} /> 완료 · 눌러서 보기</span>}
        {status === 'error' && <span className="badge error"><CircleAlert size={12} /> 잘 안 됐어요</span>}
        {open ? <ChevronDown size={15} className="chev" /> : <ChevronRight size={15} className="chev" />}
      </button>
      {open && status === 'done' && r?.ui && <div className="tool-result"><ResultView ui={plainBlock(r.ui)} onChoice={onChoice} /></div>}
      {open && status === 'error' && <div className="tool-error">{r?.error}</div>}
      {open && status === 'done' && <div className="tool-detail"><Evidence items={r?.evidence || []} caveats={r?.caveats || []} /></div>}
    </div>
  );
}
