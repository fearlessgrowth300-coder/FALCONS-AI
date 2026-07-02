-- ============================================================================
-- FalconForge — the platform's OWN database (users, projects, generations).
-- Run this in your Supabase project's SQL editor once.
-- (This is separate from the per-generated-app schemas the Step-3 agent creates.)
-- ============================================================================

-- Users of FalconForge (lightweight; pair with Supabase Auth later if desired).
create table if not exists ff_users (
  id          uuid primary key default gen_random_uuid(),
  email       text unique not null,
  name        text,
  created_at  timestamptz not null default now()
);

-- One row per app a user is building.
create table if not exists ff_projects (
  id          uuid primary key default gen_random_uuid(),
  project_id  text unique not null,            -- the workspace id used by the engine
  user_id     uuid references ff_users(id) on delete cascade,
  name        text,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

-- One row per prompt/generation (every checkpoint in the app's history).
create table if not exists ff_generations (
  id           uuid primary key default gen_random_uuid(),
  project_id   text not null references ff_projects(project_id) on delete cascade,
  prompt       text not null,
  summary      text,
  app_name     text,
  status       text not null default 'success', -- success | build_failed | error
  commit_hash  text,
  preview_url  text,
  deploy_url   text,
  created_at   timestamptz not null default now()
);

create index if not exists idx_ff_projects_user on ff_projects(user_id);
create index if not exists idx_ff_generations_project on ff_generations(project_id);

-- Row-Level Security. The engine talks to Supabase with the SERVICE key (which
-- bypasses RLS), so these policies protect any client using the ANON key.
alter table ff_users       enable row level security;
alter table ff_projects    enable row level security;
alter table ff_generations enable row level security;

-- Demo-friendly policies: allow read to anon; writes go through the service key.
drop policy if exists ff_users_read on ff_users;
create policy ff_users_read on ff_users for select using (true);

drop policy if exists ff_projects_read on ff_projects;
create policy ff_projects_read on ff_projects for select using (true);

drop policy if exists ff_generations_read on ff_generations;
create policy ff_generations_read on ff_generations for select using (true);
