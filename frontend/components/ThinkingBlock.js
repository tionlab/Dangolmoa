'use client';

import { useEffect, useState } from 'react';
import { Brain, ChevronDown, ChevronRight, LoaderCircle } from 'lucide-react';
import Markdown from './Markdown';

// 사고(생각) 요약 — 생각하는 동안 펼쳐 보이고, 끝나면 접어서 "생각 과정 · n초"
export default function ThinkingBlock({ block, live }) {
  const [open, setOpen] = useState(live);
  useEffect(() => { setOpen(live); }, [live]);
  const secs = block.endedAt && block.startedAt ? Math.max(1, Math.round((block.endedAt - block.startedAt) / 1000)) : null;
  return (
    <div className={`thinking${live ? ' live' : ''}`}>
      <button type="button" className="thinking-head" onClick={() => setOpen((o) => !o)}>
        {live ? <LoaderCircle size={15} className="spin" /> : <Brain size={15} />}
        <span>{live ? '생각하는 중…' : `생각 과정${secs ? ` · ${secs}초` : ''}`}</span>
        {open ? <ChevronDown size={15} className="push" /> : <ChevronRight size={15} className="push" />}
      </button>
      {open && <div className="thinking-body"><Markdown text={block.text} /></div>}
    </div>
  );
}
