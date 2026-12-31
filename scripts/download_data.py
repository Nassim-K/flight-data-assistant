"""Download the raw datasets into data/raw/.

Sources:
  - BTS On-Time Performance (US Bureau of Transportation Statistics), one month
  - OurAirports airport list (public domain)
"""
import urllib.request
import zipfile
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
YEAR, MONTH = 2025, 1

BTS_URL = (
    "https://www.transtats.bts.gov/PREZIP/"
    f"On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{YEAR}_{MONTH}.zip"
)
AIRPORTS_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"


def fetch(url: str, dest: Path) -> None:
    if dest.exists():
        print(f"skip {dest.name} (already downloaded)")
        return
    print(f"downloading {url}")
    urllib.request.urlretrieve(url, dest)


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)

    zip_path = RAW / f"bts_ontime_{YEAR}_{MONTH:02d}.zip"
    fetch(BTS_URL, zip_path)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(RAW)
        print("extracted:", z.namelist())

    fetch(AIRPORTS_URL, RAW / "airports.csv")


if __name__ == "__main__":
    main()
