// 서버에서 오래 도는 작업(발표 영상 등)을 화면과 상관없이 지켜본다: 등록하면 5초마다 상태를 묻고 'jeju-jobs' 이벤트로 알린다.
import { API_BASE } from './api';

const KEY = 'jeju-agent-jobs-v1';
let jobs = [];
let timer = null;
try { jobs = JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (_) { jobs = []; }

const emit = () => {
  try { localStorage.setItem(KEY, JSON.stringify(jobs.slice(-10))); } catch (_) { /* 저장 못 해도 이번엔 씀 */ }
  window.dispatchEvent(new CustomEvent('jeju-jobs', { detail: jobs }));
};

async function poll() {
  const live = jobs.filter((j) => j.status === 'running');
  if (!live.length) { clearInterval(timer); timer = null; return; }
  await Promise.all(live.map(async (j) => {
    try {
      const s = await (await fetch(`${API_BASE}${j.status_url}`, { cache: 'no-store' })).json();
      if (s.status === 'done') Object.assign(j, { status: 'done' });
      else if (s.status === 'failed') Object.assign(j, { status: 'error' });
      else if (Date.now() - j.startedAt > 30 * 60 * 1000) Object.assign(j, { status: 'error' });
    } catch (_) { /* 잠깐 끊겨도 다음에 다시 */ }
  }));
  emit();
}

export function trackJob(job) {
  if (typeof window === 'undefined' || jobs.some((j) => j.id === job.id)) return;
  jobs.push({ status: 'running', startedAt: Date.now(), seen: false, ...job });
  emit();
  if (!timer) timer = setInterval(poll, 5000);
}

export function listJobs() {
  if (typeof window !== 'undefined' && !timer && jobs.some((j) => j.status === 'running')) timer = setInterval(poll, 5000);
  return jobs;
}

export function seeJob(id) { jobs = jobs.map((j) => (j.id === id ? { ...j, seen: true } : j)); emit(); }
