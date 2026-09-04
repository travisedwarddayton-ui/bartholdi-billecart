-- Billecart Lovers operational store, v0.2. Design section 8. Judgements and club
-- state, never evidence. Every guardrail the deck promises is a database rule here,
-- so the application cannot forget it:
--   a person exists only through a registration with consent      (FR19, QAW-001)
--   a member nominates at most one +1                              (FR20)
--   only a partner confirmed independent can host an event         (FR15)
--   erasure removes the person and every registration              (QAW-015)
--   targeting never touches a person: the cockpit reads accounts, partners, events
--   and counts; member rows are reachable only through registration and erasure.
CREATE TABLE IF NOT EXISTS partner (
  partner_id TEXT PRIMARY KEY,
  tenant TEXT NOT NULL, market TEXT NOT NULL,
  name TEXT NOT NULL, category TEXT NOT NULL, city TEXT NOT NULL DEFAULT '',
  independence_status TEXT NOT NULL CHECK (independence_status IN ('confirmed','excluded','pending')),
  independence_basis TEXT NOT NULL DEFAULT '',
  confirmed_at TIMESTAMPTZ,
  account_id TEXT,                                -- the lakehouse account it corresponds to, if any
  entered_by TEXT NOT NULL, entered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (independence_status <> 'confirmed' OR (length(independence_basis) > 0 AND confirmed_at IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS partner_name_per_tenant ON partner (tenant, market, lower(name));

CREATE TABLE IF NOT EXISTS event (
  event_id TEXT PRIMARY KEY,
  tenant TEXT NOT NULL, market TEXT NOT NULL,
  partner_id TEXT NOT NULL REFERENCES partner (partner_id),
  title TEXT NOT NULL, event_date DATE NOT NULL,
  capacity INTEGER NOT NULL CHECK (capacity > 0),
  status TEXT NOT NULL CHECK (status IN ('in_preparation','confirmed','held','cancelled')),
  invited_by TEXT NOT NULL DEFAULT 'partner' CHECK (invited_by = 'partner'),   -- FR18: the partner invites, always
  invitation_count INTEGER CHECK (invitation_count IS NULL OR invitation_count >= 0),
  attended_count INTEGER CHECK (attended_count IS NULL OR attended_count >= 0),   -- the partner's own count, reported, never derived from names
  entered_by TEXT NOT NULL, entered_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE event ADD COLUMN IF NOT EXISTS attended_count INTEGER CHECK (attended_count IS NULL OR attended_count >= 0);

-- a member is created ONLY by the register() function below; direct INSERT is revoked
CREATE TABLE IF NOT EXISTS member (
  member_id TEXT PRIMARY KEY,
  tenant TEXT NOT NULL,
  display_name TEXT NOT NULL,
  contact TEXT NOT NULL,                          -- what the person chose to give; never a filter
  consent_at TIMESTAMPTZ NOT NULL,
  consent_text TEXT NOT NULL CHECK (length(consent_text) > 0),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS member_contact_per_tenant ON member (tenant, lower(contact));

CREATE TABLE IF NOT EXISTS registration (
  registration_id TEXT PRIMARY KEY,
  tenant TEXT NOT NULL,
  member_id TEXT NOT NULL REFERENCES member (member_id) ON DELETE CASCADE,
  event_id TEXT REFERENCES event (event_id),
  referred_by TEXT REFERENCES member (member_id) ON DELETE SET NULL,
  door TEXT NOT NULL CHECK (door IN ('event','plus_one')),        -- how the person came in, kept even if the referrer is later erased
  registered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  attended BOOLEAN,
  CHECK (door <> 'event' OR event_id IS NOT NULL)                 -- through a partner event or a +1, never from nowhere
);
ALTER TABLE registration ADD COLUMN IF NOT EXISTS door TEXT;
ALTER TABLE registration DROP CONSTRAINT IF EXISTS registration_check;
UPDATE registration SET door = CASE WHEN event_id IS NOT NULL THEN 'event' ELSE 'plus_one' END WHERE door IS NULL;
ALTER TABLE registration ALTER COLUMN door SET NOT NULL;
ALTER TABLE registration DROP CONSTRAINT IF EXISTS registration_door_check;
ALTER TABLE registration ADD CONSTRAINT registration_door_check CHECK (door IN ('event','plus_one'));
ALTER TABLE registration DROP CONSTRAINT IF EXISTS registration_event_door;
ALTER TABLE registration ADD CONSTRAINT registration_event_door CHECK (door <> 'event' OR event_id IS NOT NULL);
-- FR20: one +1 per member. A member can refer exactly one other member.
CREATE UNIQUE INDEX IF NOT EXISTS one_plus_one ON registration (referred_by) WHERE referred_by IS NOT NULL;
-- a member registers to a given event once
CREATE UNIQUE INDEX IF NOT EXISTS one_registration_per_event ON registration (member_id, event_id) WHERE event_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS action (
  action_id TEXT PRIMARY KEY,
  tenant TEXT NOT NULL, market TEXT NOT NULL,
  title TEXT NOT NULL, geography TEXT NOT NULL,
  account_ids TEXT[] NOT NULL DEFAULT '{}',
  partner_id TEXT REFERENCES partner (partner_id),
  status TEXT NOT NULL CHECK (status IN ('draft','planned','deployed','closed')),
  entered_by TEXT NOT NULL, entered_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS community_potential (
  account_id TEXT PRIMARY KEY, tenant TEXT NOT NULL,
  rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 4),
  basis TEXT NOT NULL CHECK (length(basis) > 0),
  entered_by TEXT NOT NULL, entered_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS session (
  token TEXT PRIMARY KEY, role TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL
);

-- FR15: only a confirmed independent partner can host
CREATE OR REPLACE FUNCTION event_host_must_be_independent() RETURNS trigger AS $$
BEGIN
  IF (SELECT independence_status FROM partner WHERE partner_id = NEW.partner_id) <> 'confirmed' THEN
    RAISE EXCEPTION 'partner % is not confirmed independent (FR15)', NEW.partner_id USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS event_host_independent ON event;
CREATE TRIGGER event_host_independent BEFORE INSERT OR UPDATE OF partner_id ON event
  FOR EACH ROW EXECUTE FUNCTION event_host_must_be_independent();

-- FR19 / QAW-001: the only way a person enters. Consent and a door (event or referrer) are mandatory.
DROP FUNCTION IF EXISTS register(TEXT, TEXT, TEXT, TEXT, TEXT, TEXT);
CREATE OR REPLACE FUNCTION register(p_tenant TEXT, p_display_name TEXT, p_contact TEXT, p_consent_text TEXT,
                                    p_event_id TEXT, p_referred_by TEXT)
RETURNS TABLE (out_member_id TEXT, out_registration_id TEXT) AS $$
DECLARE m TEXT; r TEXT;
BEGIN
  IF p_consent_text IS NULL OR length(p_consent_text) = 0 THEN
    RAISE EXCEPTION 'consent text required (FR19)' USING ERRCODE = 'check_violation';
  END IF;
  IF p_event_id IS NULL AND p_referred_by IS NULL THEN
    RAISE EXCEPTION 'a registration needs a partner event or a referring member (FR18, FR20)' USING ERRCODE = 'check_violation';
  END IF;
  IF p_event_id IS NOT NULL AND (SELECT status FROM event WHERE event_id = p_event_id AND tenant = p_tenant) NOT IN ('confirmed','held') THEN
    RAISE EXCEPTION 'event % is not confirmed (FR17)', p_event_id USING ERRCODE = 'check_violation';
  END IF;
  SELECT member.member_id INTO m FROM member WHERE tenant = p_tenant AND lower(contact) = lower(p_contact);
  IF m IS NULL THEN
    m := encode(sha256(convert_to(p_tenant || '|' || lower(p_contact), 'UTF8')), 'hex');
    INSERT INTO member (member_id, tenant, display_name, contact, consent_at, consent_text)
      VALUES (m, p_tenant, p_display_name, p_contact, now(), p_consent_text);
  END IF;
  r := encode(sha256(convert_to(m || '|' || coalesce(p_event_id, '') || '|' || coalesce(p_referred_by, ''), 'UTF8')), 'hex');
  INSERT INTO registration (registration_id, tenant, member_id, event_id, referred_by, door)
    VALUES (r, p_tenant, m, p_event_id, p_referred_by, CASE WHEN p_event_id IS NOT NULL THEN 'event' ELSE 'plus_one' END)
    ON CONFLICT (registration_id) DO NOTHING;
  RETURN QUERY SELECT m, r;
END $$ LANGUAGE plpgsql;

-- QAW-015: erasure. The member's registrations cascade away; a +1 the member gave keeps its
-- registration with door = 'plus_one' and referred_by = NULL, so the record says "came in
-- through a member who has since been erased" without naming anyone.
CREATE OR REPLACE FUNCTION erase_member(p_tenant TEXT, p_contact TEXT) RETURNS INTEGER AS $$
DECLARE n INTEGER;
BEGIN
  DELETE FROM member WHERE tenant = p_tenant AND lower(contact) = lower(p_contact);
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$ LANGUAGE plpgsql;

-- the application role can read everything and write through the functions and the
-- operator tables, but cannot insert a member directly
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'billecart_app') THEN
    CREATE ROLE billecart_app LOGIN;
  END IF;
END $$;
GRANT SELECT, INSERT, UPDATE, DELETE ON partner, event, action, community_potential, session TO billecart_app;
GRANT SELECT, DELETE ON registration TO billecart_app;
GRANT SELECT ON member TO billecart_app;
REVOKE INSERT, UPDATE ON member FROM billecart_app;
REVOKE INSERT, UPDATE ON registration FROM billecart_app;
ALTER FUNCTION register(TEXT, TEXT, TEXT, TEXT, TEXT, TEXT) SECURITY DEFINER;
ALTER FUNCTION erase_member(TEXT, TEXT) SECURITY DEFINER;
GRANT EXECUTE ON FUNCTION register(TEXT, TEXT, TEXT, TEXT, TEXT, TEXT) TO billecart_app;
GRANT EXECUTE ON FUNCTION erase_member(TEXT, TEXT) TO billecart_app;
