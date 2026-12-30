CREATE INDEX IF NOT EXISTS slots_time_idx ON slots(starts_at, id);
CREATE INDEX IF NOT EXISTS slots_specialist_time_idx ON slots(specialist_id, starts_at);
CREATE INDEX IF NOT EXISTS appointments_booked_slot_idx ON appointments(slot_id) WHERE status='booked';
ANALYZE;
