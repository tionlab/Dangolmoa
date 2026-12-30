-- 가게 정보 (MariaDB) — 가게 한 곳 = 한 줄. 화면의 "내 가게" 한곳에서만 쓰고, 모든 툴 · 채팅이 여기서 읽는다.
-- 서버가 처음 뜰 때 backend/server/store_db.py 가 같은 문장으로 테이블을 만든다 (CREATE TABLE IF NOT EXISTS).
CREATE TABLE IF NOT EXISTS store_profile (
  store_id       CHAR(32)      NOT NULL COMMENT '가게 키 (로그인이 없어 브라우저에 발급한 값)',
  name           VARCHAR(100)  NULL COMMENT '가게 이름',
  biz            VARCHAR(60)   NULL COMMENT '업종',
  bjd            VARCHAR(40)   NULL COMMENT '법정동',
  concept        VARCHAR(255)  NULL COMMENT '가게 콘셉트 한 줄',
  address        VARCHAR(255)  NULL COMMENT '상세 주소',
  open_year      SMALLINT      NULL COMMENT '개업 연도',
  open_days      JSON          NULL COMMENT '영업 요일 ["월","화",...]',
  hours          VARCHAR(60)   NULL COMMENT '영업 시간',
  seats          INT           NULL COMMENT '좌석 수',
  staff          INT           NULL COMMENT '일하는 사람 수',
  service        JSON          NULL COMMENT '판매 방식 ["매장","포장",...]',
  rent           INT           NULL COMMENT '월 임차료 (만원)',
  monthly_sales  INT           NULL COMMENT '월평균 매출 (만원)',
  monthly_cnt    INT           NULL COMMENT '월 결제 건수',
  time_shares    JSON          NULL COMMENT '시간대별 매출 비중 {"오전":10,...} (%)',
  weekend_share  DECIMAL(5,2)  NULL COMMENT '주말 매출 비중 (%)',
  tourist_share  DECIMAL(5,2)  NULL COMMENT '관광객 매출 비중 (%)',
  peak_months    JSON          NULL COMMENT '장사가 잘되는 달 ["7월","8월"]',
  signature      VARCHAR(120)  NULL COMMENT '대표 메뉴 · 상품',
  menus          TEXT          NULL COMMENT '주요 메뉴 · 상품 (쉼표 구분)',
  price          INT           NULL COMMENT '주력 상품 가격 (원)',
  customers      JSON          NULL COMMENT '주 고객층',
  channels       JSON          NULL COMMENT '홍보 채널',
  strengths      TEXT          NULL COMMENT '강점 (쉼표 구분)',
  worries        TEXT          NULL COMMENT '요즘 고민',
  goal           TEXT          NULL COMMENT '목표',
  extra          LONGTEXT      NULL COMMENT '추가 항목 JSON (업종별 입력 · 사업자등록번호)',
  onboarded      TINYINT(1)    NOT NULL DEFAULT 0 COMMENT '가게 등록(온보딩)을 마쳤는지',
  created_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (store_id),
  KEY idx_store_biz_bjd (biz, bjd)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='가게 정보';

-- 업무 페이지 자료 (store_data): 테이블 정의는 backend/server/page_db.py 의 SCHEMA 에 있다 (서버가 처음 쓸 때 만든다).
