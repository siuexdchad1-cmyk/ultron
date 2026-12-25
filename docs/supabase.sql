-- Run this once in the Supabase SQL editor. Row level security is on with no public policy, so only
-- the service key used by the laptop can read these tables. Never put that key in the web screen.
create table if not exists facts (id bigint generated always as identity primary key, text text, outside text, created_at timestamptz);
create table if not exists turns (id bigint generated always as identity primary key, session text, role text, text text, created_at timestamptz);
create table if not exists tasks (id bigint generated always as identity primary key, text text, due text, done text, outside text, created_at timestamptz);
create table if not exists habits (id bigint generated always as identity primary key, topic text, hour text, day text, created_at timestamptz);
create table if not exists lessons (id bigint generated always as identity primary key, text text, created_at timestamptz);
alter table facts enable row level security;
alter table turns enable row level security;
alter table tasks enable row level security;
alter table habits enable row level security;
alter table lessons enable row level security;
