// AI 도우미 마스코트. face: 얼굴만 동그랗게(작은 자리), body: 전신(큰 자리). 그림은 public/mascot/ 에 있다.
export default function Mascot({ kind = 'face', size = 32, className = '', bob = false }) {
  const body = kind === 'body';
  const src = body ? (size > 170 ? 'mascot-1024' : 'mascot') : size <= 40 ? 'face-64' : size <= 72 ? 'face-128' : 'face';
  const style = body ? { height: size } : { width: size, height: size };
  return (
    <picture className={`mascot mascot-${kind}${bob ? ' bob' : ''} ${className}`} style={style}>
      <source srcSet={`/mascot/${src}.webp`} type="image/webp" />
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={`/mascot/${src}.png`} alt="AI 도우미" draggable={false} style={style} />
    </picture>
  );
}
