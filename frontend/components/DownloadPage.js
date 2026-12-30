'use client';

import { useEffect, useState } from 'react';
import { Download, Store } from 'lucide-react';
import { API_BASE } from '../lib/api';
import { detectOS, fetchLatest, fmtDate, fmtSize } from '../lib/desktop';
import PageIcon from './PageIcon';
import Mascot from './Mascot';

const LIST = [
  ['win-x64', 'Windows (64비트)'],
  ['win-ia32', 'Windows (32비트)'],
  ['mac-arm64', 'Mac (Apple 실리콘)'],
  ['mac-x64', 'Mac (Intel)'],
  ['linux-x64-appimage', 'Linux AppImage'],
  ['linux-x64-deb', 'Linux deb'],
];
const NOTES = {
  win: ['Windows', '파란 경고 창이 뜨면 「추가 정보」를 누른 뒤 「실행」을 눌러 주세요.'],
  mac: ['Mac', '처음 한 번은 앱을 마우스 오른쪽 버튼으로 눌러 「열기」를 골라 주세요.'],
  linux: ['Linux AppImage', '파일의 실행 허용을 켜고 열어 주세요.'],
};

const href = (u) => `${API_BASE}/releases/${u}`;

export default function DownloadPage() {
  const [rel, setRel] = useState(undefined);     // undefined 불러오는 중 · null 없음
  const [os, setOs] = useState('');
  useEffect(() => { setOs(detectOS()); fetchLatest().then(setRel); }, []);
  const ins = rel?.installers || {};
  const pick = os === 'win-x64' ? 'win-x64' : os === 'win-ia32' ? (ins['win-ia32'] ? 'win-ia32' : 'win-x64') : os === 'mac' ? (ins['mac-arm64'] ? 'mac-arm64' : 'mac-x64') : os === 'linux' ? (ins['linux-x64-appimage'] ? 'linux-x64-appimage' : 'linux-x64-deb') : '';
  const rec = ins[pick];
  const noteKeys = os === 'win-x64' || os === 'win-ia32' ? ['win'] : os === 'mac' ? ['mac'] : os === 'linux' ? ['linux'] : ['win', 'mac', 'linux'];
  return (
    <div className="dl-page">
      <div className="dl-wrap">
        <div className="dl-brand">
          <span className="logo-dot"><PageIcon id="logo" icon={Store} size={15} /></span>
          <span>단골모아(JEJU)</span>
        </div>
        {rel === undefined && <p className="dl-wait">불러오는 중이에요</p>}
        {rel === null && <p className="card dl-wait">아직 준비 중이에요</p>}
        {rel && (
          <>
            <p className="dl-meta">버전 {rel.version}{rel.date ? ` · ${fmtDate(rel.date)}` : ''}</p>
            <section className="card dl-hero">
              <Mascot kind="body" size={120} className="dl-mascot" />
              {rec ? (
                <>
                  <h1>내 컴퓨터에 맞는 앱</h1>
                  <a className="btn primary dl-big" href={href(rec.url)}><Download size={20} /> {LIST.find(([k]) => k === pick)?.[1]} 내려받기</a>
                  <small>{fmtSize(rec.size)}</small>
                </>
              ) : (
                <h1>{os === 'mobile' ? '앱은 컴퓨터에서 내려받아 주세요' : '내 컴퓨터에 맞는 것을 아래에서 골라 주세요'}</h1>
              )}
            </section>
            <div className="dl-list">
              {LIST.map(([k, name]) => (ins[k]
                ? <a key={k} className="dl-item" href={href(ins[k].url)}><b>{name}</b><span>{fmtSize(ins[k].size)}</span></a>
                : <div key={k} className="dl-item off"><b>{name}</b><span>준비 중</span></div>))}
            </div>
            <section className="card dl-notes">
              <b>처음 열 때</b>
              {noteKeys.map((k) => <p key={k}><b>{NOTES[k][0]}</b> {NOTES[k][1]}</p>)}
            </section>
          </>
        )}
        <p className="dl-web"><a href="/">웹에서 바로 쓰기</a></p>
      </div>
    </div>
  );
}
