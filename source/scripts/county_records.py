"""Reads the one county file (county_records.csv) in the two shapes the older scripts expect."""
import csv
FILE = "out/source_data_2026-11-25/county_register/county_records.csv"


def rows():
    csv.field_size_limit(10**9)
    return csv.DictReader(open(FILE, encoding="utf-8-sig"))


def index_rows():
    """One row per searched name and side, like a name search result."""
    for r in rows():
        for s in filter(None, r["names_searched"].split(" | ")):
            for p, a, b in (("From", r["from_name"], r["to_name"]), ("To", r["to_name"], r["from_name"])):
                yield dict(r, search_name=s, party=p, name=a, cross_party=b)


def price_rows(*which):
    """Rows found by a price search ("price 100k+", "price search", "price bands"), with the county site's column names."""
    for r in rows():
        if set(which) & set(r["other_searches"].split(" | ")):
            y, m, d = r["record_date"].split("-")
            yield dict(r, InstrumentNumber=r["instrument"], RecordDate=f"{int(m)}/{int(d)}/{y}", DirectName=r["from_name"], IndirectName=r["to_name"],
                       DocTypeDescription=r["doc_type"], BookPage=r["book_page"], DocLegalDescription=r["legal"])
