"""Create the schema and load BTS flights + OurAirports airports into PostgreSQL.

Raw CSV columns are first copied as text into temporary staging tables, then
cast to proper types with SQL. This keeps parsing (Python) and typing (SQL) separate.
"""
import csv
import sys
from pathlib import Path

import psycopg

from flights.config import ROOT, load_config

RAW = ROOT / "data" / "raw"

# Hand-written lookup: the 14 carriers present in the January 2025 data.
AIRLINES = [
    ("AA", "American Airlines"), ("AS", "Alaska Airlines"), ("B6", "JetBlue Airways"),
    ("DL", "Delta Air Lines"), ("F9", "Frontier Airlines"), ("G4", "Allegiant Air"),
    ("HA", "Hawaiian Airlines"), ("MQ", "Envoy Air"), ("NK", "Spirit Airlines"),
    ("OH", "PSA Airlines"), ("OO", "SkyWest Airlines"), ("UA", "United Airlines"),
    ("WN", "Southwest Airlines"), ("YX", "Republic Airways"),
]

# OurAirports has since re-coded this airport (KPBI now carries a different IATA code),
# but the 2025 BTS flights still use the historical one.
IATA_OVERRIDES = {"KPBI": "PBI"}

# BTS column -> staging column
FLIGHT_COLS = {
    "FlightDate": "flight_date", "Reporting_Airline": "airline_code",
    "Flight_Number_Reporting_Airline": "flight_number", "Tail_Number": "tail_number",
    "Origin": "origin", "OriginCityName": "origin_city", "OriginState": "origin_state",
    "Dest": "dest", "DestCityName": "dest_city", "DestState": "dest_state",
    "Distance": "distance_miles",
    "CRSDepTime": "scheduled_dep_time", "DepTime": "actual_dep_time", "DepDelay": "dep_delay_minutes",
    "CRSArrTime": "scheduled_arr_time", "ArrTime": "actual_arr_time", "ArrDelay": "arr_delay_minutes",
    "Cancelled": "cancelled", "CancellationCode": "cancellation_code", "Diverted": "diverted",
    "CarrierDelay": "carrier_delay", "WeatherDelay": "weather_delay", "NASDelay": "nas_delay",
    "SecurityDelay": "security_delay", "LateAircraftDelay": "late_aircraft_delay",
}


def hhmm(col: str) -> str:
    """BTS writes times as 'hhmm' text; '2400' means midnight."""
    return (f"CASE WHEN NULLIF({col}, '') IS NULL THEN NULL "
            f"ELSE make_time(({col}::int / 100) % 24, {col}::int % 100, 0) END")


def num(col: str) -> str:
    """BTS writes integers as '12.00'; empty string means missing."""
    return f"ROUND(NULLIF({col}, '')::numeric)::int"


def load_airports(cur) -> None:
    cur.execute("""CREATE TEMP TABLE stg_airports
                   (iata_code text, name text, city text, country text, latitude text, longitude text)""")
    with cur.copy("COPY stg_airports FROM STDIN") as copy, open(RAW / "airports.csv", newline="") as f:
        for r in csv.DictReader(f):
            iata = IATA_OVERRIDES.get(r["ident"], r["iata_code"])
            if iata and r["type"] in ("large_airport", "medium_airport", "small_airport"):
                copy.write_row([iata, r["name"], r["municipality"] or None,
                                r["iso_country"], r["latitude_deg"], r["longitude_deg"]])
    cur.execute("""INSERT INTO airports
                   SELECT DISTINCT ON (iata_code) iata_code, name, city, country,
                          latitude::float8, longitude::float8
                   FROM stg_airports ORDER BY iata_code, name
                   """)


def load_flights(cur) -> None:
    csv_path = next(RAW.glob("On_Time_Reporting_Carrier*.csv"))
    cols = list(FLIGHT_COLS.values())
    cur.execute(f"CREATE TEMP TABLE stg_flights ({', '.join(c + ' text' for c in cols)})")
    with cur.copy(f"COPY stg_flights ({', '.join(cols)}) FROM STDIN") as copy, open(csv_path, newline="") as f:
        for r in csv.DictReader(f):
            copy.write_row([r[c] for c in FLIGHT_COLS])
    cur.execute(f"""
        INSERT INTO flights (flight_date, airline_code, flight_number, tail_number,
            origin, origin_city, origin_state, dest, dest_city, dest_state, distance_miles,
            scheduled_dep_time, actual_dep_time, dep_delay_minutes,
            scheduled_arr_time, actual_arr_time, arr_delay_minutes,
            cancelled, cancellation_code, diverted,
            carrier_delay, weather_delay, nas_delay, security_delay, late_aircraft_delay)
        SELECT flight_date::date, airline_code, {num('flight_number')}, NULLIF(tail_number, ''),
            origin, origin_city, origin_state, dest, dest_city, dest_state, {num('distance_miles')},
            {hhmm('scheduled_dep_time')}, {hhmm('actual_dep_time')}, {num('dep_delay_minutes')},
            {hhmm('scheduled_arr_time')}, {hhmm('actual_arr_time')}, {num('arr_delay_minutes')},
            cancelled::numeric = 1, NULLIF(cancellation_code, ''), diverted::numeric = 1,
            {num('carrier_delay')}, {num('weather_delay')}, {num('nas_delay')},
            {num('security_delay')}, {num('late_aircraft_delay')}
        FROM stg_flights""")


def main() -> None:
    with psycopg.connect(load_config().database.admin_dsn) as conn, conn.cursor() as cur:
        cur.execute((ROOT / "db" / "schema.sql").read_text())
        cur.executemany("INSERT INTO airlines VALUES (%s, %s)", AIRLINES)
        load_airports(cur)
        load_flights(cur)
        cur.execute((ROOT / "db" / "entities.sql").read_text())
        cur.execute((ROOT / "db" / "roles.sql").read_text())
        for table in ("airlines", "airports", "flights", "entities"):
            cur.execute(f"SELECT count(*) FROM {table}")
            print(table, cur.fetchone()[0])


if __name__ == "__main__":
    main()
