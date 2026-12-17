-- 팟캐스트 지식그래프 표 구조
drop schema if exists kg cascade;
create schema kg;

create type kg.kind as enum ('channel', 'episode', 'person', 'book', 'company');

-- 점: 채널, 에피소드, 사람, 책, 회사
create table kg.entity (
  id        bigint generated always as identity primary key,
  kind      kg.kind not null,
  name      text not null check (trim(name) <> ''),
  source_id bigint,                        -- 채널 번호, 에피소드 번호. 사람, 책, 회사는 비움
  attrs     jsonb not null default '{}',   -- 장르와 검색어는 점이 아니라 채널의 속성으로만 둔다
  unique (kind, id),
  unique (kind, source_id)
);

-- 온톨로지: 어떤 종류끼리 어떤 관계를 맺을 수 있나
create table kg.allowed (
  rel       text,
  from_kind kg.kind,
  to_kind   kg.kind,
  primary key (rel, from_kind, to_kind)
);
insert into kg.allowed values
  ('part_of',   'episode', 'channel'),
  ('hosts',     'person',  'channel'),
  ('guest_in',  'person',  'episode'),
  ('discusses', 'episode', 'book'),
  ('discusses', 'episode', 'company'),
  ('wrote',     'person',  'book');

-- 선: 누가 무엇과 어떤 관계인가. 위 표에 없는 관계는 외래 키가 막는다
create table kg.fact (
  id               bigint generated always as identity primary key,
  from_kind        kg.kind not null,
  from_id          bigint  not null,
  rel              text    not null,
  to_kind          kg.kind not null,
  to_id            bigint  not null,
  evidence_episode bigint,                 -- 어느 에피소드의 글에서 나왔나
  evidence_text    text,                   -- 근거 문장
  status           text not null check (status in ('확인', '자동')),   -- 확인: 근거 문장을 읽고 판정. 자동: 규칙이 뽑은 그대로
  foreign key (from_kind, from_id) references kg.entity (kind, id),
  foreign key (to_kind, to_id)     references kg.entity (kind, id),
  foreign key (rel, from_kind, to_kind) references kg.allowed,
  check (rel = 'part_of' or evidence_text is not null),
  check (rel <> 'guest_in' or evidence_episode is not null),
  unique (from_id, rel, to_id)
);

-- 이름이 같아서 같은 사람인지 따져 본 쌍. 자동으로 합치지 않고 판정을 남긴다
create table kg.maybe_same (
  a        bigint references kg.entity,
  b        bigint references kg.entity,
  reason   text not null,
  decision text check (decision in ('same', 'different')),
  primary key (a, b),
  check (a < b)
);

-- 사람이 어느 채널에 나왔나 (손님으로 나온 것과 진행하는 것 모두)
create view kg.appearance as
  select g.from_id as person, p.to_id as channel, g.status, g.evidence_text
  from kg.fact g join kg.fact p on p.from_id = g.to_id and p.rel = 'part_of'
  where g.rel = 'guest_in'
  union all
  select from_id, to_id, status, evidence_text from kg.fact where rel = 'hosts';
