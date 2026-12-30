'use client';

// 업무 페이지 머리 — 아이콘 · 제목 · 한 줄 설명 · 오른쪽 버튼
export default function PageHead({ page, eyebrow, children }) {
  const Icon = page.icon;
  return (
    <section className={`ws-head work-head tone-${page.tone}`}>
      <span className="ws-ico"><Icon size={22} /></span>
      <div className="ws-title">
        <div className="eyebrow">{eyebrow || ''}</div>
        <h1>{page.label}</h1>
        <p>{page.summary}</p>
      </div>
      <div className="work-actions">{children}</div>
    </section>
  );
}
