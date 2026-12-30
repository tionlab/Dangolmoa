-- 가게 정보 (SQLite) · MariaDB 의 schema.sql 과 같은 컬럼. Electron 설치형 앱(센터 PC)에서 DB 서버 없이 쓰는 용도.
-- JSON 컬럼은 TEXT 에 JSON 문자열로 넣는다. backend/server/store_db.py 가 처음 연결할 때 같은 문장으로 만든다.
CREATE TABLE IF NOT EXISTS store_profile (
  store_id       TEXT    NOT NULL PRIMARY KEY,   -- 가게 키 (32자리 16진수)
  name           TEXT,
  biz            TEXT,
  bjd            TEXT,
  concept        TEXT,
  address        TEXT,
  open_year      INTEGER,
  open_days      TEXT,                           -- JSON 배열
  hours          TEXT,
  seats          INTEGER,
  staff          INTEGER,
  service        TEXT,                           -- JSON 배열
  rent           INTEGER,
  monthly_sales  INTEGER,
  monthly_cnt    INTEGER,
  time_shares    TEXT,                           -- JSON 객체
  weekend_share  REAL,
  tourist_share  REAL,
  peak_months    TEXT,                           -- JSON 배열
  signature      TEXT,
  menus          TEXT,
  price          INTEGER,
  customers      TEXT,                           -- JSON 배열
  channels       TEXT,                           -- JSON 배열
  strengths      TEXT,
  worries        TEXT,
  goal           TEXT,
  extra          TEXT,                           -- JSON 객체 (업종별 추가 항목 등)
  onboarded      INTEGER NOT NULL DEFAULT 0,
  created_at     TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
  updated_at     TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_store_biz_bjd ON store_profile (biz, bjd);
