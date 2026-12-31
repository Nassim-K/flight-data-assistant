-- Searchable aliases for the values users mention in questions (airports, airlines).
-- Only values that actually occur in `flights` are indexed.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

DROP TABLE IF EXISTS entities;
CREATE TABLE entities (
    kind       TEXT NOT NULL,   -- 'airport' | 'airline'
    code       TEXT NOT NULL,   -- airports.iata_code / airlines.code
    label      TEXT NOT NULL,   -- canonical display name
    alias      TEXT NOT NULL,   -- text a user might write
    alias_type TEXT NOT NULL    -- 'code' | 'name' | 'city'
);

INSERT INTO entities
SELECT 'airport', a.iata_code, a.name, v.alias, v.alias_type
FROM airports a
CROSS JOIN LATERAL (VALUES (a.iata_code, 'code'), (a.name, 'name'), (a.city, 'city')) AS v(alias, alias_type)
WHERE a.iata_code IN (SELECT origin FROM flights UNION SELECT dest FROM flights)
  AND v.alias IS NOT NULL;

INSERT INTO entities
SELECT 'airline', l.code, l.name, v.alias, v.alias_type
FROM airlines l
CROSS JOIN LATERAL (VALUES (l.code, 'code'), (l.name, 'name')) AS v(alias, alias_type);

CREATE INDEX entities_alias_trgm ON entities USING gin (alias gin_trgm_ops);
