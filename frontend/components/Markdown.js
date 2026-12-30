'use client';

import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

const SMALL = '⁣';   // 문단 앞에 붙여 "작은 글씨 문단" 표시로 쓴다 (보이지 않는 문자)

// 모델이 가끔 섞어 쓰는 HTML 태그를 마크다운으로 바꾸거나 걷어 낸다 (HTML 은 그대로 그리지 않는다).
function tidy(text) {
  return (text || '')
    .replace(/<br\s*\/?>/gi, '  \n')
    .replace(/^[ \t]*<small>([\s\S]*?)<\/small>[ \t]*$/gim, (_, s) => `\n\n${SMALL}${s.trim()}\n\n`)
    .replace(/<\/?small>/gi, '')
    .replace(/^[ \t]*(근거\s*(데이터)?\s*:.*)$/gm, '')   // 근거는 답변 아래 접힌 상자(Evidence)로 따로 보여 준다
    .replace(/<\/?(b|strong)>/gi, '**')
    .replace(/<\/?(i|em)>/gi, '*')
    .replace(/<\/?(u|span|font|mark|sub|sup|p|div)(\s[^>]*)?>/gi, '');
}

// 한글 바로 앞뒤의 **굵게** 는 CommonMark 규칙(괄호 · 따옴표 뒤 ** 다음에 글자가 오면 닫는 표시로 안 봄) 때문에 별표가 그대로 남는다.
// 파싱 뒤 글자 노드에 남은 **…** · __…__ 를 굵게 노드로 바꿔 준다.
const LEFT = /(\*\*|__)(?=\S)([^*_\n]*?\S)\1/g;
function remarkLooseStrong() {
  const walk = (node) => {
    if (!node.children || node.type === 'code' || node.type === 'inlineCode') return;
    const out = [];
    node.children.forEach((c) => {
      LEFT.lastIndex = 0;
      if (c.type !== 'text' || !LEFT.test(c.value)) { walk(c); out.push(c); return; }
      LEFT.lastIndex = 0;
      let last = 0;
      c.value.replace(LEFT, (m, _d, inner, at) => {
        if (at > last) out.push({ type: 'text', value: c.value.slice(last, at) });
        out.push({ type: 'strong', children: [{ type: 'text', value: inner }] });
        last = at + m.length;
        return m;
      });
      if (last < c.value.length) out.push({ type: 'text', value: c.value.slice(last) });
    });
    node.children = out;
  };
  return (tree) => walk(tree);
}

function Para({ children }) {
  const first = Array.isArray(children) ? children[0] : children;
  if (typeof first === 'string' && first.startsWith(SMALL)) {
    const rest = Array.isArray(children) ? [first.slice(1), ...children.slice(1)] : first.slice(1);
    return <p className="md-small">{rest}</p>;
  }
  return <p>{children}</p>;
}

export default function Markdown({ text }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm, remarkLooseStrong]} components={{ p: Para }}>{tidy(text)}</ReactMarkdown>
    </div>
  );
}
