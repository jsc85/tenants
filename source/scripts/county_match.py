"""Match county index rows to the entity actually searched (the index search is a prefix search)."""
import re
DROP = set("LLC L L C INC CORP CORPORATION CO COMPANY LP L P LLP LTD THE ASSOC ASSOCS ASSOCIATES ASSOCIATION PARTNERSHIP LIMITED LIABILITY "
           "ASSO ASSOCITATES ASSOCIATS ASSOCAITES ASSN".split())
# Spelling variants and typos seen in the tax list and the county index
FIX = {"AVEENUE": "AVE", "AVENUE": "AVE", "AVNUE": "AVE", "AVENEU": "AVE", "AV": "AVE", "STREET": "ST", "STR": "ST", "SQUARE": "SQ",
       "PLACE": "PL", "DRIVE": "DR", "BOULEVARD": "BLVD", "BLVRD": "BLVD", "RLTY": "REALTY", "REALITY": "REALTY", "RLTY.": "REALTY",
       "PROPERTY": "PROPERTIES", "PROP": "PROPERTIES", "PROPS": "PROPERTIES", "MGMT": "MANAGEMENT", "MGT": "MANAGEMENT", "MNGT": "MANAGEMENT",
       "APTS": "APARTMENTS", "APT": "APARTMENTS", "HLDGS": "HOLDINGS", "HLDG": "HOLDINGS", "DEV": "DEVELOPMENT", "DEVEL": "DEVELOPMENT",
       "INVEST": "INVESTMENTS", "INV": "INVESTMENTS", "ENTERPRISE": "ENTERPRISES", "INTL": "INTERNATIONAL"}
SUFFIX = set("TR TRS TRUSTEE TRUSTEES TRSTE ETAL ET AL R O UR JR SR".split())   # may trail a county name without changing who it is


def key(n):
    s = re.sub(r"[.,'()\-/#]", " ", (n or "").upper())   # hyphens, slashes, # dropped like other punctuation (Dec 1 audit)
    s = re.sub(r"\bURBAN\s+RENEWAL\b|\bURBAN\s+REN\b|\bU\s+R\b", "UR", s)
    s = s.replace("&", " ")
    return " ".join(FIX.get(t, t) for t in s.split() if t not in DROP and t != "AND")   # "A & B", "A AND B", "A B" match (search names drop "&")


_OWNERS = None
def _owner_keys():
    global _OWNERS
    if _OWNERS is None:
        import csv, os
        _OWNERS = set()
        if os.path.exists("jc_lot_portfolios.csv"):
            for r in csv.DictReader(open("jc_lot_portfolios.csv", encoding="utf-8")):
                for c in ("owner", "owner_raw"):
                    _OWNERS.add(key((r.get(c) or "").split("%")[0]))
    return _OWNERS


_LEADS = None
def _one_word_leads():
    """One-word names put on a search list on purpose (TERTZAL, SBJC), not split off 'A & B'."""
    global _LEADS
    if _LEADS is None:
        import csv, glob
        _LEADS = set()
        for f in glob.glob("county_targets_*.csv"):
            for t in csv.DictReader(open(f, encoding="utf-8")):
                for n in re.split(r"\s*[;|]\s*", t.get("search_names") or ""):
                    if n and "&" not in n and len(key(n).split()) == 1: _LEADS.add(key(n))
        _LEADS -= {"ENTERPRISES", "HOLDING", "SONS", "JEANNE", "MARYAN", "MARYANN", "GOLD", "KEY", "JOB", "JUD", "LINDSAY", "HOLLAND"}   # first names / generic words
    return _LEADS


def usable(search):
    """A one-word search with no digits is usually a co-owner's first name split off 'SMITH JOHN & MARY' (ROSA, LISA,
    ALBERT): it pulls in strangers, so its rows only count when the record's name is itself a tax-list owner."""
    b = key(search)
    return not (len(b.split()) == 1 and not re.search(r"\d", b)) or b in _one_word_leads()


def same(name, search):
    a, b = key(name), key(search)
    if not usable(search):
        return a == b and a in _owner_keys() and bool(re.search(r"\b(LLC|INC|CORP|CORPORATION|LP|CO)\b", (name or "").upper()))
    if a == b: return True
    # Same name except trailing trustee / "urban renewal" words, or a middle initial written out ("ANNA D" = "ANNA DORA",
    # "ALBERT S A" = "ALBERT SAMPLE A"). Search names are prefixes in the county index, so other extra words still mean another entity.
    ta, tb = a.split(), b.split()
    while ta and ta[-1] in SUFFIX and len(ta) > len(tb): ta.pop()
    while tb and tb[-1] in SUFFIX and len(tb) > len(ta): tb.pop()
    if len(ta) != len(tb) or len(ta) < 2: return False
    ROMAN = {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"}
    if any((x in ROMAN or y in ROMAN) and x != y for x, y in zip(ta, tb)): return False      # ESTATES I is not ESTATES III
    return all(x == y or (len(y) == 1 and x.startswith(y)) or (len(x) == 1 and y.startswith(x)) for x, y in zip(ta, tb)) and sum(x == y for x, y in zip(ta, tb)) >= 2   # 'SMITH N' alone stays too broad
