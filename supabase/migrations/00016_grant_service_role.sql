-- The backend talks to the database as service_role. Earlier migrations relied on
-- Supabase granting table access to it by default, which not every project does.
-- anon and authenticated are deliberately left out: the app never uses them.
GRANT USAGE ON SCHEMA public TO service_role;

GRANT SELECT, INSERT, UPDATE, DELETE
  ON public.profiles, public.brands, public.brand_kits, public.provider_keys, public.generations
  TO service_role;

-- Same for tables added by later migrations.
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO service_role;
