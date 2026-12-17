-- 수집 서버의 표 중에서 그래프를 만들 때 읽는 칸만 (연습용)
create table if not exists shows (
  trackid    bigint primary key,
  title      text not null check (trim(title) <> ''),
  host       text,
  genre      text,
  searchterm text not null
);
create table if not exists episodes (
  episode_id       bigint primary key,
  show_trackid     bigint not null references shows,
  title            text not null check (trim(title) <> ''),
  release_at       timestamptz,
  description_text text
);
