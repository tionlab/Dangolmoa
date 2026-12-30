'use client';

import { CircleAlert, LoaderCircle } from 'lucide-react';
import ResultTabs from '../ResultTabs';

// useToolRun 의 상태를 그대로 그린다: 대기 안내 / 계산 중 / 오류 / 결과 탭
export default function ToolRunPanel({ run, toolId, idle }) {
  if (!run) return <div className="card idle"><p className="card-sub">{idle}</p></div>;
  if (run.status === 'running') return <div className="card idle center"><LoaderCircle size={22} className="spin" /> 계산하는 중…</div>;
  if (run.status === 'error') return <div className="card idle"><div className="error"><CircleAlert size={15} /> {run.error}</div></div>;
  return <div className="work-result"><ResultTabs r={run.result} toolId={toolId} /></div>;
}
