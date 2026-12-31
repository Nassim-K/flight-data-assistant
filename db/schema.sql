DROP TABLE IF EXISTS flights;
DROP TABLE IF EXISTS airlines;
DROP TABLE IF EXISTS airports;

CREATE TABLE airlines (
    code TEXT PRIMARY KEY,           -- IATA carrier code, e.g. 'DL'
    name TEXT NOT NULL
);

CREATE TABLE airports (
    iata_code TEXT PRIMARY KEY,      -- e.g. 'JFK'
    name      TEXT NOT NULL,
    city      TEXT,
    country   TEXT,                  -- ISO 3166 alpha-2
    latitude  DOUBLE PRECISION,
    longitude DOUBLE PRECISION
);

CREATE TABLE flights (
    id                 BIGSERIAL PRIMARY KEY,
    flight_date        DATE NOT NULL,
    airline_code       TEXT NOT NULL REFERENCES airlines (code),
    flight_number      INTEGER,
    tail_number        TEXT,
    origin             TEXT NOT NULL,        -- airports.iata_code
    origin_city        TEXT,
    origin_state       TEXT,
    dest               TEXT NOT NULL,        -- airports.iata_code
    dest_city          TEXT,
    dest_state         TEXT,
    distance_miles     INTEGER,
    scheduled_dep_time TIME,
    actual_dep_time    TIME,
    dep_delay_minutes  INTEGER,              -- negative = early
    scheduled_arr_time TIME,
    actual_arr_time    TIME,
    arr_delay_minutes  INTEGER,              -- negative = early
    cancelled          BOOLEAN NOT NULL,
    cancellation_code  TEXT,                 -- A carrier, B weather, C NAS, D security
    diverted           BOOLEAN NOT NULL,
    carrier_delay      INTEGER,              -- minutes; only set when arr_delay >= 15
    weather_delay      INTEGER,
    nas_delay          INTEGER,
    security_delay     INTEGER,
    late_aircraft_delay INTEGER,
    -- derived columns, computed by PostgreSQL, so the model never has to decode numbers or codes
    day_name           TEXT GENERATED ALWAYS AS (
        (ARRAY['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'])[EXTRACT(ISODOW FROM flight_date)::int]
    ) STORED,  -- 'Monday'..'Sunday'
    is_weekend         BOOLEAN GENERATED ALWAYS AS (EXTRACT(ISODOW FROM flight_date) >= 6) STORED,
    dep_hour           INTEGER GENERATED ALWAYS AS (EXTRACT(HOUR FROM scheduled_dep_time)::int) STORED,  -- scheduled hour, 0-23
    cancellation_reason TEXT GENERATED ALWAYS AS (CASE cancellation_code
        WHEN 'A' THEN 'Carrier' WHEN 'B' THEN 'Weather' WHEN 'C' THEN 'National Air System'
        WHEN 'D' THEN 'Security' END) STORED
);

CREATE INDEX ON flights (flight_date);
CREATE INDEX ON flights (airline_code);
CREATE INDEX ON flights (origin);
CREATE INDEX ON flights (dest);
