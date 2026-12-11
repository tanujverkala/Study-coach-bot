-- Migration: 002_timetable_nudges
-- Description: Add class_slots, timetable_settings, no_class_days, and timetable_nudges tables.

DROP TABLE IF EXISTS timetable_nudges CASCADE;
DROP TABLE IF EXISTS no_class_days CASCADE;
DROP TABLE IF EXISTS class_slots CASCADE;
DROP TABLE IF EXISTS timetable_settings CASCADE;

-- Table: class_slots
CREATE TABLE class_slots (
  id bigserial primary key,
  chat_id bigint not null,
  day_of_week smallint not null, -- 0 = Mon, 1 = Tue ... 6 = Sun
  start_time time not null,      -- IST time
  end_time time not null,        -- IST time
  name text not null,
  created_at timestamptz not null default now()
);

-- Table: timetable_settings
CREATE TABLE timetable_settings (
  chat_id bigint primary key,
  uploaded_at timestamptz not null default now()
);

-- Table: no_class_days
CREATE TABLE no_class_days (
  id bigserial primary key,
  chat_id bigint not null,
  date date not null,
  created_at timestamptz not null default now()
);

-- Table: timetable_nudges
CREATE TABLE timetable_nudges (
  id bigserial primary key,
  chat_id bigint not null,
  date date not null,
  fire_at timestamptz not null,  -- UTC
  kind text not null check (kind in ('after_last_class', 'gap')),
  status text not null default 'pending' check (status in ('pending', 'sent', 'skipped', 'cancelled')),
  sent_at timestamptz null,
  created_at timestamptz not null default now()
);

-- Indexes
CREATE INDEX idx_class_slots_chat_day ON class_slots(chat_id, day_of_week);
CREATE INDEX idx_no_class_days_chat_date ON no_class_days(chat_id, date);
CREATE INDEX idx_timetable_nudges_fire_at_status ON timetable_nudges(fire_at, status);
CREATE INDEX idx_timetable_nudges_chat_date ON timetable_nudges(chat_id, date);

-- Grants for Supabase service_role & postgres roles
GRANT ALL ON TABLE public.class_slots TO service_role, postgres, anon, authenticated;
GRANT ALL ON TABLE public.timetable_settings TO service_role, postgres, anon, authenticated;
GRANT ALL ON TABLE public.no_class_days TO service_role, postgres, anon, authenticated;
GRANT ALL ON TABLE public.timetable_nudges TO service_role, postgres, anon, authenticated;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role, postgres, anon, authenticated;
