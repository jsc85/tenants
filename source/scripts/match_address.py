"""
Match a free-text Jersey City address to a block-lot using jc_address_lookup.csv.

    from match_address import Matcher
    m = Matcher("jc_address_lookup.csv")
    m.match("2321 John F Kennedy Blvd, Jersey City, NJ")
    -> {"lot_id": "19302-39", "method": "exact", "confidence": "high", "street": "KENNEDY BLVD", ...}

Methods, best first:
  exact        house number inside a lot's number range on the same street      (high)
  near         same street, nearest lot on the same side within 6 numbers       (medium)
  fuzzy        street name misspelled (close match), then exact/near            (medium/low)
  none         no candidate; geocode the address and place it by coordinates instead
"""
import csv, difflib, re, collections
from jc_address import parse_street


class Matcher:
    def __init__(self, lookup_csv, street_names_csv="jc_street_names.csv"):
        # variant -> canonical street names from the lookup build (e.g. "BRAMHALL ST" -> "BRAMHALL AVE")
        self.canon = {}
        try:
            for r in csv.DictReader(open(street_names_csv, encoding="utf-8")):
                if r["change"]:
                    self.canon[r["street_as_standardized"]] = r["canonical_street"]
        except FileNotFoundError:
            pass
        self.by_street = collections.defaultdict(list)
        for r in csv.DictReader(open(lookup_csv, encoding="utf-8")):
            if r["number_low"]:
                # also keep whether the lot's own number is a half (366.5) or lettered (252A, 483-B)
                lettered = bool(re.match(r"^\s*\d+\s*-?[A-Z]\b", (r.get("raw") or "").upper()))
                self.by_street[r["street"]].append((int(r["number_low"]), int(r["number_high"]), r["lot_id"],
                                                    r.get("half") == "1", lettered))
        self.streets = list(self.by_street)
        # bare street names (no suffix) for "BERGEN" vs "BERGEN AVE"
        self.bare = collections.defaultdict(set)
        for s in self.streets:
            self.bare[re.sub(r"\s+(AVE|ST|BLVD|PL|DR|RD|TER|CT|LN|PKWY|WAY|PLZ|SQ|E|W|N|S)$", "", s)].add(s)

    def _on_street(self, street, n, half=False, lettered=False):
        rows = self.by_street.get(street, [])
        # A range whose ends share parity covers one side of the street only (327-351 is the odd side)
        hits = [(lo, hi, lot, h, l) for lo, hi, lot, h, l in rows
                if lo <= n <= hi and (lo == hi or lo % 2 != hi % 2 or n % 2 == lo % 2)]
        if hits:
            # best first: same half/letter as written, then the narrowest range (exact number over a long span)
            rank = {}
            for lo, hi, lot, h, l in hits:
                k = (h != half, l != lettered, hi - lo)
                rank[lot] = min(rank.get(lot, k), k)
            ordered = sorted(rank, key=lambda lot: (rank[lot], lot))
            top = [lot for lot in ordered if rank[lot] == rank[ordered[0]]]
            return top + [lot for lot in ordered if lot not in top], "exact" if len(top) == 1 else "exact (tie)"
        same_side = [(min(abs(n - lo), abs(n - hi)), lot) for lo, hi, lot, h, l in rows if lo % 2 == n % 2]
        same_side = [x for x in same_side if x[0] <= 6]
        if same_side:
            return [min(same_side)[1]], "near"
        return [], None

    def match(self, address):
        a = re.split(r",", address or "")[0]
        # Free text often runs the city on without a comma: "100 Warren St Jersey City NJ 07302"
        a = re.sub(r"(?i)\s+(jersey\s+city|j\.?\s?c\.?)\b.*$", "", a)
        a = re.sub(r"(?i)\s+(n\.?\s?j\.?|new jersey|usa|united states)\b.*$", "", a)
        a = re.sub(r"\s+\d{5}(-\d{4})?\s*$", "", a)
        # street type written twice: "189 Phillip Street St", "306 Bergen Ave Ave" (city permit system, Nov 14)
        for _full, _ab in (("STREET", "ST"), ("AVENUE", "AVE"), ("DRIVE", "DR")):           # same type twice only
            a = re.sub(rf"(?i)\b({_full}|{_ab})\.?\s+({_full}|{_ab})\.?\s*$", _ab, a)
        p = parse_street(a, jc=True)
        p["street"] = self.canon.get(p["street"], p["street"])
        out = dict(input=address, street=p["street"], number=p["number_low"], lot_id="", method="none",
                   confidence="", candidates="")
        if p["number_low"] is None or not p["street"]:
            out["method"] = "no house number" if p["street"] else "unparsed"
            return out
        p["street"] = self.canon.get(p["street"], p["street"])
        cands = [p["street"]] if p["street"] in self.by_street else sorted(self.bare.get(p["street"], ()))
        fuzzy = typed = False
        if not cands:
            cands = difflib.get_close_matches(p["street"], self.streets, n=2, cutoff=0.85)
            fuzzy = bool(cands)
        if not cands:                         # wrong street type ("Johnston St" for Johnston Ave), only when no close
            core = re.sub(r" (ST|AVE|PL|DR|BLVD|CT|RD|TER|PKWY|LN|WAY|PLZ|SQ)$", "", p["street"])  # spelling exists and
            same = sorted(self.bare.get(core, ())) if core != p["street"] else []                 # exactly one street
            if len(same) == 1:                                                                    # has that name
                cands, typed = same, True
        # A street with branches (MORTON PL N / MORTON PL S): if the plain name has no lot at this number, try them
        branches = [p["street"] + d for d in (" N", " S", " E", " W") if p["street"] + d in self.by_street]
        # and the reverse: "45 River Dr S" may be listed under plain River Dr
        base = re.sub(r" [NSEW]$", "", p["street"])
        if base != p["street"] and base in self.by_street:
            branches.append(base)
        # exact hits on the street or its branches first, then the nearest lot on the street itself
        lettered = bool(re.match(r"^\s*\d+\s*-?[A-Z]\b", a.upper()))
        tries = [(s, self._on_street(s, p["number_low"], p["half"], lettered)) for s in cands + branches]
        tries = [t for t in tries if (t[1][1] or "").startswith("exact")] + \
                [t for t in tries if t[1][1] == "near" and t[0] not in branches]
        for s, (lots, how) in tries:
            if lots:
                out.update(street=s, lot_id=lots[0], method=("fuzzy " if fuzzy else "type corrected " if typed else "") + how,
                           candidates=";".join(lots) if len(lots) > 1 else "",
                           confidence="high" if how == "exact" and not fuzzy and not typed else
                                      "medium" if not fuzzy or how.startswith("exact") else "low")
                return out
        return out
