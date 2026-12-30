'use client';

import { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ClipboardList, Cpu, Lightbulb, MapPin, MessagesSquare, Stethoscope } from 'lucide-react';
import { fetchJSON, fetchStore, saveStore, streamChat } from '../lib/api';
import { DEMO_PROFILE } from '../lib/demo';
import { applySeed } from '../lib/seed';
import { EMPTY_PROFILE, loadConversations, loadProfile, newId, saveConversations, saveProfile, storeId } from '../lib/store';
import { findPage, RECORD_PAGES, STORE_IDS, WORK_PAGES } from '../lib/pages';
import { extraTools, findTool } from '../lib/tools';
import { pageLabel, segmentOf, titleFor } from '../lib/segments';
import AppsGallery from './apps/AppsGallery';
import Pending from './apps/Pending';
import ToolChat from './apps/ToolChat';
import CenterCheck from './CenterCheck';
import UpdateNotice from './UpdateNotice';
import ConnectionGate from './ConnectionGate';
import Composer from './Composer';
import Home from './Home';
import HistoryPage from './HistoryPage';
import TaskTray from './TaskTray';
import MobileNav from './MobileNav';
import { recordHistory, snapshot } from './apps/ToolHistory';
import { listJobs, seeJob } from '../lib/jobs';
import { estimateOf } from '../lib/estimate';
import Message from './Message';
import Onboarding from './Onboarding';
import PageIcon from './PageIcon';
import Scrollable from './Scrollable';
import Settings from './Settings';
import Sidebar from './Sidebar';
import { PAGE_VIEWS } from './pages';
import Mascot from './Mascot';

const PAGES = ['home', 'chat', 'history', 'apps', 'settings', 'onboarding', 'shop', ...WORK_PAGES.map((p) => p.id), ...RECORD_PAGES.map((p) => p.id)];
const TOOL_ID = /^[a-z]\d+_[a-z0-9_]+$/;   // 화면 정의가 없는 팀 추가 툴도 주소(#/e1_…)로 바로 열 수 있게
const ALIAS = { store: 'settings' };   // 예전 주소(#/store)는 설정으로

// 채팅 예시 질문: 가게 정보는 채팅에 자동으로 붙으므로 짧게 묻고, 지금 쓸 수 있는 툴(점포관리 · 상품개발)에 맞춘다.
function suggestions(p, daily = []) {
  // 업종에 맞춘 첫 질문 4개 (lib/segments.js 의 갈래)
  const shop = p.name ? `「${p.name}」` : '우리 가게';
  const town = p.bjd || '우리 동네';
  const seg = segmentOf(p.biz);
  const BY = {
    cafe: [[Stethoscope, `${shop} 매출이 ${town} 카페들 대비 어느 수준인지 알려 줘`], [Lightbulb, `요즘 뜨는 음료 · 디저트로 신메뉴 3가지 추천해 줘`],
      [ClipboardList, '평일 오전 손님을 늘릴 방법 알려 줘'], [MapPin, `${town} 근처 어느 가게와 제휴하면 좋을지 찾아 줘`]],
    food: [[Stethoscope, `${shop} 매출이 ${town} 같은 업종 식당들 대비 어떤지 알려 줘`], [Lightbulb, '요즘 뜨는 메뉴로 신메뉴 아이디어 3가지 줘'],
      [ClipboardList, '이번 달 단골 만드는 이벤트 짜 줘'], [MapPin, '이번 주 손님 많을 날 알려 주고 재료 준비량 정해 줘']],
    stay: [[MapPin, `이번 주 ${town} 투숙객 수요 어떤지 알려 줘`], [ClipboardList, '비수기 객실 채울 방법 5가지 알려 줘'],
      [Lightbulb, '웰컴 과일이나 조식에 쓸 제철 농산물 추천해 줘'], [Stethoscope, '근처 체험 · 식당과 제휴할 곳 찾아 줘']],
    activity: [[MapPin, `이번 주 ${town} 체험객 수요 어떤지 알려 줘`], [Lightbulb, '새 체험 상품 아이디어 3가지 줘'],
      [ClipboardList, '비 오는 날 대체 프로그램 기획해 줘'], [Stethoscope, '근처 숙소 · 카페와 제휴할 곳 찾아 줘']],
    retail: [[Lightbulb, '요즘 잘 팔리는 상품 찾아 줘'], [ClipboardList, '이달에 팔기 좋은 제철 농산물 알려 줘'],
      [Stethoscope, `${shop} 매출이 동네 같은 업종 대비 어떤지 알려 줘`], [MapPin, '명절 선물 세트 홍보 문구 써 줘']],
    service: [[ClipboardList, '단골 손님 늘리는 재방문 이벤트 짜 줘'], [Stethoscope, `${town} 도민 상권은 어떤지 알려 줘`],
      [MapPin, '근처 가게와 같이 할 이벤트 찾아 줘'], [Lightbulb, '인스타에 올릴 홍보 문구 써 줘']],
  };
  const list = BY[seg] || [[Stethoscope, `${shop} 매출이 ${town} 같은 업종 가게들 대비 어느 수준인지 알려 줘`], [ClipboardList, '매출을 올리려면 이번 달에 무엇부터 할지 알려 줘'],
    [MapPin, `${town}에서 우리 업종 자리가 어떤지 알려 줘`], [Lightbulb, '요즘 뜨는 품목으로 새 상품 아이디어 3가지 줘']];
  if (daily.length >= 2) {                          // 오늘의 브리핑을 만들 때 그날에 맞춰 만든 질문 (매일 바뀜)
    const icons = [Stethoscope, Lightbulb, ClipboardList, MapPin];
    return daily.slice(0, 4).map((text, i) => ({ icon: icons[i % icons.length], text }));
  }
  return list.map(([icon, text]) => ({ icon, text }));
}

function closeThinking(blocks) {
  for (let i = blocks.length - 1; i >= 0; i -= 1) {
    if (blocks[i].type === 'thinking' && !blocks[i].done) {
      blocks[i] = { ...blocks[i], done: true, endedAt: Date.now() };
    }
  }
}

export default function ChatApp({ dev = false }) {
  const [convs, setConvs] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [streaming, setStreaming] = useState(false);
  const [health, setHealth] = useState(null);
  const [tools, setTools] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const [view, setView] = useState('home');           // 'home' | 'chat' | 툴 id
  const [profile, setProfileState] = useState(EMPTY_PROFILE);
  const [options, setOptions] = useState(null);
  const [runs, setRuns] = useState({});               // 툴 id → 마지막 실행 결과
  const [today, setToday] = useState('');
  const [sync, setSync] = useState({ state: 'loading', storage: '' });   // 가게 정보 저장 상태
  const [jobs, setJobs] = useState([]);                                     // 서버에서 오래 도는 작업 (발표 영상 등)
  const [firstRun, setFirstRun] = useState(false);                       // 설치형 앱 첫 실행: 온보딩이 끝나면 홈으로
  const [centerStep, setCenterStep] = useState(false);                    // 설치형 앱 첫 실행: 센터 PC 확인
  useEffect(() => {
    const force = /[?&]centercheck\b/.test(window.location.search);
    if (!window.jejuDesktop && !force) return;
    fetchJSON('/api/center/mode').then((j) => { if (force || j.mode === 'unset') setCenterStep(true); }).catch(() => {});
  }, []);
  const streamStart = useRef(0);
  const callArgs = useRef({});
  const [mode, setModeState] = useState('');
  const [daily, setDaily] = useState([]);                                   // 오늘의 추천 질문 (브리핑과 함께 매일 새로)
  const setMode = (m) => { setModeState(m); try { localStorage.setItem('jeju-agent-mode', m); } catch (_) { /* 저장 못 해도 이번엔 씀 */ } };
  const sidRef = useRef('');
  const saveTimer = useRef(null);
  const abortRef = useRef(null);
  const scrollRef = useRef(null);
  const stickRef = useRef(true);

  useEffect(() => {
    setConvs(loadConversations());
    const saved = loadProfile();
    setProfileState(saved);
    setLoaded(true);
    setToday(new Date().toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', weekday: 'long' }));
    const raw = window.location.hash.replace(/^#\/?/, '');
    const fromHash = ALIAS[raw] || raw;
    if (PAGES.includes(fromHash) || findTool(fromHash) || TOOL_ID.test(fromHash)) setView(fromHash);
    // 가게 정보의 원본은 서버 DB. 브라우저 사본으로 먼저 그리고, DB 값이 오면 그것으로 바꾼다.
    sidRef.current = storeId();
    // 웹: 가게 정보가 비어 있거나 주소에 ?demo 가 있으면 시연용 가게(lib/demo.js)로 채운다 (심사 · 둘러보기용).
    // 설치형 앱: 비어 있으면 채우지 않고 가게 등록(온보딩)을 먼저 연다. 온보딩 첫 화면에서 「데모 데이터로 둘러보기」를 고를 수 있다.
    const wantDemo = /[?&]demo\b/.test(window.location.search);
    if (wantDemo) window.history.replaceState(null, '', window.location.pathname + window.location.hash);
    const demo = { ...EMPTY_PROFILE, ...DEMO_PROFILE };
    fetchStore(sidRef.current).then((r) => {
      let p = r.profile ? { ...EMPTY_PROFILE, ...r.profile } : saved;
      const empty = !p.onboarded && !p.biz;
      const desk = Boolean(window.jejuDesktop);
      if (wantDemo || (empty && !desk)) { p = demo; fetchJSON('/api/biz/lookup?brn=0000000000').then((x) => x?.seed && applySeed(x.seed)).catch(() => {}); }   // 시연 가게의 단골 · 재고 · 일정도 함께 채운다
      if (empty && desk && !wantDemo) { setFirstRun(true); setView('onboarding'); }
      setProfileState(p); saveProfile(p);
      // 시연 가게 · 예전 브라우저 사본을 DB 에 쓰는 동안은 'saving' (홈이 저장이 끝난 뒤 묻도록)
      const toSave = wantDemo || (empty && !desk) ? p : (!r.profile && (saved.biz || saved.onboarded)) ? saved : null;
      if (!toSave) setSync({ state: 'saved', storage: r.storage });
      else {
        setSync({ state: 'saving', storage: r.storage });
        saveStore(sidRef.current, toSave).then((w) => setSync({ state: 'saved', storage: w.storage }))
          .catch(() => setSync({ state: 'saved', storage: r.storage }));
      }
    }).catch(() => {
      setSync({ state: 'error', storage: '' });
      if (wantDemo || (!saved.onboarded && !saved.biz)) { setProfileState(demo); saveProfile(demo); }
    });
    fetchJSON('/api/options').then(setOptions).catch(() => setOptions({ bjd: [], biz: [] }));
    fetchJSON('/api/health').then((h) => {
      setHealth(h);
      let saved = '';
      try { saved = localStorage.getItem('jeju-agent-mode') || ''; } catch (_) { /* 없음 */ }
      setModeState((h.modes || []).some((m) => m.id === saved) ? saved : h.default_mode || '');
    }).catch(() => setHealth({ ok: false }));
    fetchJSON('/api/tools').then(setTools).catch(() => setTools([]));
    setTimeout(() => {                                   // 오늘의 브리핑(하루 한 번 만들어 저장)에서 추천 질문을 가져온다
      const sid = storeId();
      if (sid) fetchJSON(`/api/home/${sid}/brief`).then((b) => setDaily(Array.isArray(b.ask) ? b.ask : [])).catch(() => {});
    }, 1500);
  }, []);
  useEffect(() => { if (loaded) saveConversations(convs); }, [convs, loaded]);
  useEffect(() => {
    setJobs([...listJobs()]);
    const on = (e) => setJobs([...(e.detail || [])]);
    window.addEventListener('jeju-jobs', on);
    return () => window.removeEventListener('jeju-jobs', on);
  }, []);
  useEffect(() => {                                   // 결과 글 속 「툴 이름」을 누르면 그 툴로 (lib/plain.js openTool)
    const onOpenTool = (e) => setView(e.detail);
    window.addEventListener('jeju-open', onOpenTool);
    return () => window.removeEventListener('jeju-open', onOpenTool);
  }, []);

  const active = convs.find((c) => c.id === activeId) || null;
  const setProfile = (p) => {
    setProfileState(p); saveProfile(p);
    setSync((s) => ({ ...s, state: 'saving' }));
    clearTimeout(saveTimer.current);                 // 입력이 멈추면 한 번만 DB 에 저장
    saveTimer.current = setTimeout(() => {
      saveStore(sidRef.current, p).then((r) => setSync({ state: 'saved', storage: r.storage })).catch(() => setSync((s) => ({ ...s, state: 'error' })));
    }, 600);
  };
  const open = (to) => {
    const v = ALIAS[to] || to;
    setView(v);
    if (typeof window !== 'undefined') window.history.replaceState(null, '', v === 'home' ? '#' : `#/${v}`);
    if (scrollRef.current) scrollRef.current.scrollTop = 0;
  };

  // 맨 아래에 있을 때만 자동 스크롤
  useEffect(() => {
    const el = scrollRef.current;
    if (el && stickRef.current && view === 'chat') el.scrollTop = el.scrollHeight;
  }, [active, view]);
  const onScroll = () => {
    const el = scrollRef.current;
    if (el) stickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 140;
  };

  // 에이전트가 가게 자료를 바꾸면(가게 자료 툴 · MCP) 화면이 다시 읽는다: 가게 정보는 여기서, 페이지 자료는 usePageData 가 이벤트를 듣고.
  const refreshStore = (keys = []) => {
    if (keys.includes('profile')) {
      fetchStore(sidRef.current).then((r) => { if (r.profile) { const p = { ...EMPTY_PROFILE, ...r.profile }; setProfileState(p); saveProfile(p); } }).catch(() => {});
    }
    window.dispatchEvent(new CustomEvent('jeju-store-changed', { detail: keys }));
  };

  const patchConv = (id, fn) => setConvs((prev) => prev.map((c) => (c.id === id ? fn(c) : c)));

  const applyEvent = (convId, ev) => patchConv(convId, (c) => {
    const msgs = [...c.messages];
    if (!msgs.length) return c;
    const last = { ...msgs[msgs.length - 1] };
    if (last.role !== 'assistant') return c;
    const blocks = [...(last.blocks || [])];
    const tail = blocks[blocks.length - 1];
    switch (ev.type) {
      case 'start':
        last.model = ev.model;
        break;
      case 'thinking':
        if (tail && tail.type === 'thinking' && !tail.done) blocks[blocks.length - 1] = { ...tail, text: tail.text + ev.text };
        else blocks.push({ type: 'thinking', text: ev.text, startedAt: Date.now() });
        break;
      case 'text':
        closeThinking(blocks);
        if (tail && tail.type === 'text') blocks[blocks.length - 1] = { ...tail, text: tail.text + ev.text };
        else blocks.push({ type: 'text', text: ev.text });
        break;
      case 'tool_call':
        closeThinking(blocks);
        blocks.push({ type: 'tool', id: ev.id, name: ev.name, title: ev.title, args: ev.args, round: ev.round, status: 'running' });
        break;
      case 'tool_result': {
        const i = blocks.findIndex((b) => b.type === 'tool' && b.id === ev.id);
        if (i >= 0) blocks[i] = { ...blocks[i], status: ev.ok ? 'done' : 'error', result: ev };
        break;
      }
      case 'error':
        closeThinking(blocks);
        blocks.push({ type: 'error', text: ev.message });
        break;
      case 'suggest':
        last.suggest = ev.items;
        break;
      case 'done':
        closeThinking(blocks);
        last.done = true;
        break;
      default:
        break;
    }
    last.blocks = blocks;
    msgs[msgs.length - 1] = last;
    return { ...c, messages: msgs, updatedAt: Date.now() };
  });

  const send = async (text, fresh = false, meta = null) => {
    if (!text.trim() || streaming) return;
    let convId = fresh ? null : activeId;
    let conv = fresh ? null : active;
    if (!conv) {
      convId = newId();
      conv = { id: convId, title: text.slice(0, 40), createdAt: Date.now(), messages: [], ...(meta || {}) };   // meta.room: 뉴스룸에 쌓이는 대화
      setConvs((prev) => [conv, ...prev]);
      setActiveId(convId);
    }
    const history = (conv.messages || []).map((m) => ({
      role: m.role,
      text: m.role === 'user' ? m.text : (m.blocks || []).filter((b) => b.type === 'text').map((b) => b.text).join(''),
    }));
    patchConv(convId, (c) => ({
      ...c,
      messages: [...c.messages, { role: 'user', text }, { role: 'assistant', blocks: [], startedAt: Date.now() }],
    }));
    stickRef.current = true;
    setStreaming(true);
    streamStart.current = Date.now();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      await streamChat({ conversationId: convId, message: text, history, storeId: sidRef.current, mode, signal: ctrl.signal, onEvent: (ev) => {
        if (ev.type === 'tool_call') callArgs.current[ev.id] = ev.args;
        if (ev.type === 'tool_result' && ev.ok && ev.ui) recordHistory(ev.name, { values: callArgs.current[ev.id] || {}, ...snapshot(ev) });   // 채팅에서 만든 영상 · 카드뉴스도 「이전에 만든 것」에
        return ev.type === 'store_changed' ? refreshStore(ev.keys) : applyEvent(convId, ev);
      } });
    } catch (e) {
      applyEvent(convId, { type: 'error', message: e.name === 'AbortError' ? '중지했습니다.' : `연결이 끊겼습니다: ${e.message}` });
    } finally {
      applyEvent(convId, { type: 'done' });
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const stop = () => abortRef.current?.abort();
  // 홈 · 작업 화면에서 에이전트에게 넘기기 → 새 대화로 채팅 화면에서 이어 간다
  const ask = (text, meta) => { if (!streaming) { open('chat'); send(text, true, meta); } };
  const [draft, setDraft] = useState(null);                    // 입력창에 채우기만 (보내지 않음)
  const fill = (text) => setDraft({ text, n: Date.now() });

  const deleteConv = (id) => {
    setConvs((prev) => prev.filter((c) => c.id !== id));
    if (id === activeId) setActiveId(null);
    fetchJSON(`/api/conversations/${id}`, { method: 'DELETE' }).catch(() => {});
  };

  const extras = extraTools(tools);                      // 백엔드에만 있는 도메인 툴 (팀원 툴) → 자동 생성 화면
  const tool = findTool(view) || extras.find((t) => t.id === view) || null;
  const page = findPage(view);
  const PageView = page ? PAGE_VIEWS[page.id] : null;
  const selectConv = (id) => { if (!streaming) { setActiveId(id); open('chat'); } };
  const title = view === 'home' ? '홈' : view === 'chat' ? (active?.title || '새 대화') : view === 'apps' ? '앱스' : view === 'history' ? '대화 기록'
    : view === 'settings' ? '설정' : view === 'onboarding' ? '가게 등록' : page ? (STORE_IDS.includes(page.id) ? '가게 정보' : pageLabel(page.id, page.label, segmentOf(profile.biz))) : tool ? titleFor(tool.live || tool.id, tool.title, segmentOf(profile.biz)) : '홈';
  // 앱 안 · 가게 등록 화면에서는 상단에 돌아가기 버튼
  const back = tool ? { to: 'apps', label: '앱스' } : view === 'onboarding' ? { to: 'settings', label: '설정' } : null;

  const seen = (id) => setRuns((prev) => ({ ...prev, [id]: { ...prev[id], seen: true } }));
  const trayItems = [
    ...(streaming && view !== 'chat' ? [{ id: 'chat', title: 'AI 도우미가 답을 쓰는 중', status: 'running', startedAt: streamStart.current, onOpen: () => open('chat') }] : []),
    ...Object.entries(runs).filter(([id, r]) => r && (r.status === 'running' ? view !== id : (r.status === 'done' || r.status === 'error') && r.seen === false))
      .map(([id, r]) => ({ id, title: r.title || '분석', status: r.status, startedAt: r.startedAt, estimate: estimateOf(id), onOpen: () => open(id), onDismiss: () => seen(id) })),
    ...jobs.filter((j) => j.status === 'running' || !j.seen)
      .map((j) => ({ id: j.id, title: j.title, status: j.status, startedAt: j.startedAt, estimate: j.estimate, onOpen: () => { seeJob(j.id); open(j.where || 'chat'); }, onDismiss: () => seeJob(j.id) })),
  ];

  if (centerStep) return <CenterCheck onDone={() => setCenterStep(false)} />;
  return (
    <div className="app">
      <UpdateNotice />
      <ConnectionGate />
      <TaskTray items={trayItems} />
      <MobileNav dev={dev} view={view} onOpen={open} onNewChat={() => { if (!streaming) { setActiveId(null); open('chat'); } }} profile={profile} convs={convs} onSelectConv={selectConv} />
      <Sidebar
        dev={dev}
        view={view}
        onOpen={open}
        convs={convs}
        activeId={activeId}
        onSelectConv={selectConv}
        onNewChat={() => { if (!streaming) { setActiveId(null); open('chat'); } }}
        onDeleteConv={deleteConv}
        health={health}
        tools={tools}
        profile={profile}
        streaming={streaming}
      />
      <main className="main">
        <header className="topbar">
          {back && (
            <button type="button" className="back-btn" onClick={() => open(back.to)} aria-label={`${back.label}로 돌아가기`}>
              <ChevronLeft size={16} strokeWidth={2.4} /> {back.label}
            </button>
          )}
          <span className="topbar-title">{title}</span>
          <span className="topbar-date">{today}</span>
        </header>
        <Scrollable className="scroll" innerRef={scrollRef} onScroll={onScroll} hintBottom={view === 'chat' ? 12 : 40}
          memoryKey={`main:${view === 'chat' ? `chat:${activeId || 'new'}` : view}`}>
          {view === 'chat' && (!active || active.messages.length === 0 ? (
            <div className="chat-empty">
              <span className="hero-logo"><Mascot kind="body" size={150} /></span>
              <h1>사장님, 무엇을 도와드릴까요?</h1>
              <p>가게 일이라면 무엇이든 물어보세요. 일정 · 메뉴 정리도 말로 시키면 바로 해 드려요.</p>
              <div className="suggests">
                {suggestions(profile, daily).map(({ icon: Icon, text }) => (
                  <button key={text} type="button" onClick={() => send(text)}>
                    <Icon size={16} className="sg-ico" />
                    <span>{text}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="thread">
              {active.messages.map((m, i) => (
                <Message key={i} msg={m} live={streaming && i === active.messages.length - 1} last={!streaming && i === active.messages.length - 1} onChoice={send}
                  prior={active.messages.slice(0, i).flatMap((x) => (x.blocks || []).filter((bl) => bl.type === 'tool'))} />
              ))}
            </div>
          ))}
          {view === 'history' && <HistoryPage convs={convs} onSelect={selectConv} onDelete={deleteConv} onNew={() => { setActiveId(null); open('chat'); }} />}
          {view === 'home' && <Home profile={profile} sync={sync} setProfile={setProfile} options={options} health={health} tools={tools} onOpen={open} />}
          {view === 'apps' && <AppsGallery onOpen={open} extras={extras} profile={profile} dev={dev} />}
          {PageView && <PageView dev={dev} profile={profile} setProfile={setProfile} options={options} convs={convs} onAsk={ask} onFill={fill} onOpen={open} onSelectConv={selectConv} />}
          {view === 'onboarding' && <Onboarding profile={profile} setProfile={setProfile} options={options} onDone={() => { open(firstRun ? 'home' : 'settings'); setFirstRun(false); }} />}
          {view === 'settings' && <Settings profile={profile} setProfile={setProfile} options={options} onOpen={open} sync={sync} health={health} tools={tools} />}
          {tool && (tool.generic || !tool.area.pending) && (
            <ToolChat key={tool.id} tool={tool} profile={profile} setProfile={setProfile} options={options} run={runs[tool.id]}
              setRun={(r) => setRuns((prev) => ({ ...prev, [tool.id]: r }))} onAsk={ask} onOpen={open} ready={sync.state !== 'loading'} />
          )}
          {tool && !tool.generic && tool.area.pending && <Pending tool={tool} onOpen={open} />}
        </Scrollable>
        {view === 'chat'
          ? <Composer onSend={send} onStop={stop} streaming={streaming} modes={health?.modes || []} mode={mode} onMode={setMode} draft={draft} />
          : <Composer floating onSend={ask} streaming={streaming} placeholder="AI 도우미에게 부탁하기…" draft={draft} />}
      </main>
    </div>
  );
}
