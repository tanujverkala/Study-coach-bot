-- Migration: 001_deadline_reminders
-- Description: Replace old reminders schema with new deadline reminders and reminder_alerts tables.

DROP TABLE IF EXISTS reminder_alerts CASCADE;
DROP TABLE IF EXISTS reminders CASCADE;

-- Table: reminders (replaces old reminders table)
CREATE TABLE reminders (
  id bigserial primary key,
  chat_id bigint not null,
  title text not null,
  due_at timestamptz not null,
  status text not null default 'active' check (status in ('active', 'done', 'cancelled')),
  created_at timestamptz not null default now()
);

-- Table: reminder_alerts
CREATE TABLE reminder_alerts (
  id bigserial primary key,
  reminder_id bigint not null references reminders(id) on delete cascade,
  offset_label text not null check (offset_label in ('2d', '1d', '6h')),
  fire_at timestamptz not null,
  status text not null default 'pending' check (status in ('pending', 'sent', 'skipped', 'cancelled')),
  sent_at timestamptz
);

-- Indexes for performance
CREATE INDEX idx_reminders_chat_id ON reminders(chat_id);
CREATE INDEX idx_reminders_status ON reminders(status);
CREATE INDEX idx_reminder_alerts_reminder_id ON reminder_alerts(reminder_id);
CREATE INDEX idx_reminder_alerts_fire_at_status ON reminder_alerts(fire_at, status);

-- Grant privileges to service_role, postgres, anon, authenticated
GRANT ALL ON TABLE public.reminders TO service_role, postgres, anon, authenticated;
GRANT ALL ON TABLE public.reminder_alerts TO service_role, postgres, anon, authenticated;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role, postgres, anon, authenticated;

