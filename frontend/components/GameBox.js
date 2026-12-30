'use client';

import { useState } from 'react';
import { Gamepad2 } from 'lucide-react';
import Modal from './Modal';

// 오래 걸리는 작업을 기다리는 동안 하는 게임 (public/games, 라이선스는 public/games/README.md)
const GAMES = [
  { id: '2048', label: '숫자 합치기 (2048)', src: 'games/2048/index.html', how: '방향키로 같은 숫자를 합쳐요' },
  { id: 'dino', label: '공룡 달리기', src: 'games/dino/index.html', how: '스페이스바나 화면을 눌러 뛰어요' },
  { id: 'breakout', label: '벽돌 깨기', src: 'games/breakout/index.html', how: '방향키로 막대를 움직여요' },
];

export function GameButton({ label = '기다리는 동안 게임 한 판' }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="btn game-btn" onClick={() => setOpen(true)}><Gamepad2 size={15} /> {label}</button>
      {open && <GameBox onClose={() => setOpen(false)} />}
    </>
  );
}

export default function GameBox({ onClose }) {
  const [g, setG] = useState(GAMES[0]);
  return (
    <Modal wide title="잠깐 쉬어 가요" onClose={onClose}>
      <div className="chips-pick">{GAMES.map((x) => <button key={x.id} type="button" className={g.id === x.id ? 'on' : ''} onClick={() => setG(x)}>{x.label}</button>)}</div>
      <p className="card-sub">{g.how} · 작업은 뒤에서 계속되고, 끝나면 오른쪽 아래에 알려 드려요.</p>
      <iframe key={g.id} className="game-frame" src={g.src} title={g.label} />
    </Modal>
  );
}
