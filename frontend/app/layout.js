import './globals.css';
import './styles/tools.css';
import './styles/layout.css';
import './styles/pages.css';
import './styles/buzz.css';
import './styles/tone.css';
import './styles/desktop.css';
import './styles/mascot.css';

const SITE = process.env.NEXT_PUBLIC_SITE_URL || 'http://127.0.0.1:23453';
const DESC = '제주 데이터로 우리 가게 매출 진단, 입지 평가, 뜨는 품목, 신메뉴 방향까지 함께 찾는 제주 소상공인 AI 도우미';

export const metadata = {
  metadataBase: new URL(SITE),
  title: { default: '단골모아(JEJU) · 제주 소상공인 AI 도우미', template: '%s · 단골모아(JEJU)' },
  description: DESC,
  applicationName: '단골모아(JEJU)',
  keywords: ['제주', '소상공인', 'AI 에이전트', '매출 진단', '입지 평가', '상품개발', '제주데이터허브', '제주빅데이터센터'],
  authors: [{ name: '단골모아 팀' }],
  icons: {
    icon: [{ url: '/favicon.ico', sizes: 'any' }, { url: '/icon.png', type: 'image/png', sizes: '512x512' }],
    apple: [{ url: '/apple-touch-icon.png', sizes: '180x180' }],
  },
  openGraph: {
    type: 'website', locale: 'ko_KR', siteName: '단골모아(JEJU)', url: SITE,
    title: '단골모아(JEJU) · 제주 소상공인 AI 도우미', description: DESC,
    images: [{ url: '/og.png', width: 1200, height: 630, alt: '단골모아(JEJU)' }],
  },
  twitter: { card: 'summary_large_image', title: '단골모아(JEJU) · 제주 소상공인 AI 도우미', description: DESC, images: ['/og.png'] },
  robots: { index: false, follow: false, nocache: true, googleBot: { index: false, follow: false } },
  formatDetection: { telephone: false, email: false, address: false },
};

export const viewport = {
  width: 'device-width',
  initialScale: 1,
  themeColor: '#0e9ba3',
};

export default function RootLayout({ children }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
