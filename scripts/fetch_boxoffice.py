from __future__ import annotations

import argparse
import json
import os
import re
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
HISTORY_PATH = ROOT / "data" / "history" / "boxoffice_history.json"
LATEST_DIR = ROOT / "data" / "latest"

MARKETS = {
    # Principali / Europa occidentale
    "IT": {"name": "Italy", "currency": "EUR", "slug": "Italy"},
    "FR": {"name": "France", "currency": "EUR", "slug": "France"},
    "DE": {"name": "Germany", "currency": "EUR", "slug": "Germany"},
    "ES": {"name": "Spain", "currency": "EUR", "slug": "Spain"},
    "PT": {"name": "Portugal", "currency": "EUR", "slug": "Portugal"},
    "NL": {"name": "Netherlands", "currency": "EUR", "slug": "Netherlands"},
    "BE": {"name": "Belgium", "currency": "EUR", "slug": "Belgium"},
    "AT": {"name": "Austria", "currency": "EUR", "slug": "Austria"},
    "CH": {"name": "Switzerland", "currency": "CHF", "slug": "Switzerland"},
    "IE": {"name": "Ireland", "currency": "EUR", "slug": "Ireland"},
    "UK": {"name": "United Kingdom", "currency": "GBP", "slug": "United-Kingdom"},

    # Nordics
    "SE": {"name": "Sweden", "currency": "SEK", "slug": "Sweden"},
    "NO": {"name": "Norway", "currency": "NOK", "slug": "Norway"},
    "DK": {"name": "Denmark", "currency": "DKK", "slug": "Denmark"},
    "FI": {"name": "Finland", "currency": "EUR", "slug": "Finland"},

    # Europa centrale e orientale / Mediterraneo
    "PL": {"name": "Poland", "currency": "PLN", "slug": "Poland"},
    "CZ": {"name": "Czech Republic", "currency": "CZK", "slug": "Czech-Republic"},
    "HU": {"name": "Hungary", "currency": "HUF", "slug": "Hungary"},
    "RO": {"name": "Romania", "currency": "RON", "slug": "Romania"},
    "GR": {"name": "Greece", "currency": "EUR", "slug": "Greece"},
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,it;q=0.8",
}


@dataclass
class BoxOfficeRecord:
    date: str
    market: str
    market_name: str
    currency: str
    source: str
    rank: int
    title: str
    release_date: str | None
    day_since_release: int | None
    daily_gross: float | None
    cum_gross: float | None
    theaters: int | None


def parse_money(raw: str | None) -> float | None:
    if not raw:
        return None
    cleaned = re.sub(r"[^\d.]", "", raw.replace(",", ""))
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_int(raw: str | None) -> int | None:
    if not raw:
        return None
    cleaned = re.sub(r"[^\d]", "", raw)
    return int(cleaned) if cleaned else None


def compute_days_since(report_date: str, release_date: str | None) -> int | None:
    if not release_date:
        return None
    try:
        d_rep = datetime.strptime(report_date, "%Y-%m-%d").date()
        d_rel = datetime.strptime(release_date, "%Y-%m-%d").date()
        return max(0, (d_rep - d_rel).days)
    except ValueError:
        return None


def fetch_html(url: str, retries: int = 3) -> str:
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            return resp.text
        except Exception as exc:  # pragma: no cover
            last_err = exc
            time.sleep(2 * attempt)
    raise RuntimeError(f"Fetch fallito per {url}: {last_err}")


def fetch_market_the_numbers(market_code: str, report_date: str) -> list[BoxOfficeRecord]:
    """
    Esempio di parser da adattare all'URL/struttura effettiva della pagina target.
    Se il sito blocca (403/429/CAPTCHA), solleva eccezione per far scattare il fallback.
    """
    meta = MARKETS[market_code]
    # Calcola il venerdì del weekend più recente rispetto a report_date
    dt = datetime.strptime(report_date, "%Y-%m-%d").date()
    # In Python lunedì=0, ..., venerdì=4, domenica=6
    days_since_friday = (dt.weekday() - 4) % 7
    # Se oggi è venerdì/sabato/domenica, The Numbers pubblica di solito il weekend precedente
    friday = dt.fromordinal(dt.toordinal() - days_since_friday - (7 if days_since_friday < 3 else 0))
    url = f"https://www.the-numbers.com/box-office-chart/weekend/{friday.strftime('%Y/%m/%d')}/{meta['slug']}"
    html = fetch_html(url)
    soup = BeautifulSoup(html, "html.parser")

    table = soup.find("table")
    if not table:
        raise ValueError(f"Tabella non trovata per {market_code}")

    records: list[BoxOfficeRecord] = []
    rows = table.find_all("tr")[1:]
    for idx, tr in enumerate(rows, start=1):
        cols = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
        if len(cols) < 4:
            continue
        title = cols[1] if len(cols) > 1 else cols[0]
        daily_gross = parse_money(cols[2]) if len(cols) > 2 else None
        cum_gross = parse_money(cols[3]) if len(cols) > 3 else None
        theaters = parse_int(cols[4]) if len(cols) > 4 else None

        if not title or daily_gross is None:
            continue

        records.append(
            BoxOfficeRecord(
                date=report_date,
                market=market_code,
                market_name=meta["name"],
                currency=meta["currency"],
                source="the-numbers",
                rank=parse_int(cols[0]) or idx,
                title=title,
                release_date=None,
                day_since_release=None,
                daily_gross=daily_gross,
                cum_gross=cum_gross,
                theaters=theaters,
            )
        )
    return records


def sample_records(report_date: str) -> list[BoxOfficeRecord]:
    seed = [
        ("IT", "Film A", "2026-12-18", 1, 410000, 3400000, 410),
        ("IT", "Film B", "2026-12-26", 2, 265000, 265000, 330),
        ("UK", "Film A", "2026-12-18", 1, 590000, 5120000, 540),
        ("FR", "Film A", "2026-12-18", 1, 480000, 4210000, 490),
        ("DE", "Film A", "2026-12-18", 1, 520000, 4550000, 510),
        ("ES", "Film B", "2026-12-25", 1, 210000, 620000, 310),
        ("NL", "Film A", "2026-12-18", 2, 95000, 840000, 140),
    ]
    out: list[BoxOfficeRecord] = []
    for market, title, rel, rank, daily, cum, theaters in seed:
        meta = MARKETS[market]
        out.append(
            BoxOfficeRecord(
                date=report_date,
                market=market,
                market_name=meta["name"],
                currency=meta["currency"],
                source="sample",
                rank=rank,
                title=title,
                release_date=rel,
                day_since_release=compute_days_since(report_date, rel),
                daily_gross=daily,
                cum_gross=cum,
                theaters=theaters,
            )
        )
    return out


def load_history() -> list[dict]:
    if not HISTORY_PATH.exists():
        return []
    with HISTORY_PATH.open("r", encoding="utf-8") as f:
        payload = json.load(f)
    return payload.get("records", [])


def save_outputs(new_records: Iterable[BoxOfficeRecord]) -> None:
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    LATEST_DIR.mkdir(parents=True, exist_ok=True)

    existing = load_history()
    merged: dict[tuple[str, str, str], dict] = {
        (r["date"], r["market"], r["title"].strip().lower()): r for r in existing
    }

    for rec in new_records:
        d = asdict(rec)
        key = (d["date"], d["market"], d["title"].strip().lower())
        merged[key] = d

    all_records = sorted(
        merged.values(),
        key=lambda r: (r["date"], r["market"], r["rank"]),
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with HISTORY_PATH.open("w", encoding="utf-8") as f:
        json.dump({"updated_at": now_iso, "records": all_records}, f, ensure_ascii=False, indent=2)

    # Aggiornamento snapshot per mercato (ultima data disponibile per ciascun mercato)
    markets_summary = {}
    for code in MARKETS:
        m_rows = [r for r in all_records if r["market"] == code]
        if not m_rows:
            continue
        latest_date = max(r["date"] for r in m_rows)
        day_rows = [r for r in m_rows if r["date"] == latest_date]
        out_file = LATEST_DIR / f"{code}.json"
        with out_file.open("w", encoding="utf-8") as f:
            json.dump(
                {"market": code, "date": latest_date, "updated_at": now_iso, "rows": day_rows},
                f,
                ensure_ascii=False,
                indent=2,
            )
        markets_summary[code] = {"date": latest_date, "count": len(day_rows)}

    with (LATEST_DIR / "index.json").open("w", encoding="utf-8") as f:
        json.dump({"updated_at": now_iso, "markets": markets_summary}, f, ensure_ascii=False, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    parser.add_argument("--markets", nargs="+", default=list(MARKETS.keys()))
    parser.add_argument("--sample", action="store_true", help="Usa dati di prova offline")
    args = parser.parse_args()

    collected: list[BoxOfficeRecord] = []
    if args.sample:
        collected = sample_records(args.date)
    else:
        for code in args.markets:
            if code not in MARKETS:
                continue
            try:
                rows = fetch_market_the_numbers(code, args.date)
                collected.extend(rows)
            except Exception as exc:
                print(f"[WARN] {code} non aggiornato: {exc}")

    if collected:
        save_outputs(collected)
        print(f"[OK] Salvati {len(collected)} record in {HISTORY_PATH}")
    else:
        print("[INFO] Nessun nuovo record raccolto; archivio invariato.")


if __name__ == "__main__":
    # Evita warning in ambienti CI senza proxy
    os.environ.setdefault("NO_PROXY", "*")
    main()
