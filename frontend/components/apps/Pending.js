'use client';

import { Hourglass } from 'lucide-react';
import PageIcon from '../PageIcon';

// 보류 중인 툴 — 기획만 보여 주고 실행은 막아 둔다.
export default function Pending({ tool, onOpen }) {
  return (
    <div className="page">
      <section className={`ws-head tone-${tool.area.tone}`}>
        <span className="ws-ico"><PageIcon id={tool.id} icon={tool.icon} size={22} /></span>
        <div className="ws-title">
          <div className="eyebrow">{tool.area.label} · 결과물: {tool.output}</div>
          <h1>{tool.title}</h1>
          <p>{tool.question}</p>
        </div>
      </section>
      <section className="card idle">
        <div className="notice warn"><Hourglass size={15} /> <span>이 기능은 준비 중이에요. 채팅으로 물어보시면 AI 도우미가 대신 도와드려요.</span></div>
        <div className="hero-actions" style={{ marginTop: 14 }}>
          <button type="button" className="btn primary" onClick={() => onOpen('apps')}>앱스로</button>
          <button type="button" className="btn" onClick={() => onOpen('b1_sales_diagnosis')}>매출 진단 열기</button>
        </div>
      </section>
    </div>
  );
}
