-- Optional cloud-history table. Local SQLite works without Supabase.
create table if not exists public.analyses (
  record_id text primary key,
  created_at timestamptz not null,
  batch_id text,
  study_title text,
  sample_id text,
  location text,
  latitude double precision,
  longitude double precision,
  image_count integer,
  particle_count integer,
  metadata_json jsonb,
  results_json jsonb,
  literature_json jsonb,
  research_summary text,
  report_path text
);
