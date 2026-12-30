/** 정적 빌드(out/) → 백엔드(FastAPI)가 같은 포트에서 서빙, Electron 도 같은 빌드를 사용 */
const nextConfig = {
  output: 'export',
  images: { unoptimized: true },
  reactStrictMode: true,
};
export default nextConfig;
