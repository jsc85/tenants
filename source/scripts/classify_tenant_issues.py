#!/usr/bin/env python3
"""
Classify Jersey City SeeClickFix issues into:
  - tenant_landlord: Likely a tenant issue / something a landlord or property
                      management must fix or comply with.
  - non_tenant: Likely a neighbor complaint, homeowner issue, street/sidewalk
                      maintenance, park, or external/public issue.
  - ambiguous: Not enough detail or mixed signals (needs manual review).

Focuses on `request_type`, `summary`, and `description`.

v4 (Dec 1, 2026 review of the 301 reports left out of the Nov 27 file):
  - owner/management and parking-management phrasing count as management
  - residents-of-this-building signals: other residents, in this building, garbage/trash/laundry room,
    everywhere in the building
  - someone shutting off water/heat/power
  - illegal rooming houses / SRO / illegal units / missing C of O count as housing whatever the request
    type (they were forced out under Short-Term Rental)
  - "adjacent to" is a neighbor signal only next to a home or property
  - "tenant's camera" no longer marks a neighbor nuisance
  - an observer who names the landlord of an occupied unsafe home is tenant_landlord (low)
  - a building's own garage reported to its management is ambiguous, not street infrastructure
  - tenants + an in-building condition outweigh construction words (debris inside the building)

v5 (Dec 1, 2026): anticipated variants, added after TENANT_LANDLORD_PATTERNS (each reuses an existing label):
misspellings (lanlord, landlorld, managment, superintendant, appartment...), other titles (leasing / rental / management
office), Spanish (dueño, casero, encargado, apartamento, sin agua, calefacción, cucarachas, ratones, moho, desalojo...),
other ways to say a utility is off (no gas, water shut off, sin luz), rent / deposit / notice / voucher words, eviction /
lockout / harassment / retaliation, leaks and damage inside a home, locks, windows, wiring, gas leaks, lead paint, asbestos,
appliances, intercom / buzzer / mail room / entrance, chairlift / ramp. Weaker phrases neighbors also use about the
building next door (maintenance team, handyman, "owners refuse to fix") get their own label and add to the score without
deciding mixed cases. A landlord or owner writing about their own building ("my tenants", "as a landlord", "I own the
building") is non_tenant. Each label now counts once. Run --self-test to check the examples in SELF_TESTS.
v5 false-positive fixes (kept reports that were not tenant problems): "basement" and "2nd floor" are their own weak
label; a Construction report whose only building word is one of these, with nothing about apartments, units, bedrooms,
egress or residents, is a renovation reported from outside (non_tenant); a homeowner asking for their own boiler or
permit inspection is non_tenant.
Outputs a new CSV with `classification`, `confidence`, and `classification_reason`
columns added.
"""

import argparse
import csv
import re
from collections import Counter
from pathlib import Path

# Request types that are inherently tenant/landlord-related unless contradicted.
TENANT_REQUEST_TYPES = {
    "rent control status request",
    "tenant & landlord rights issue/inquiry",
    "heat complaint",
    "hot water concern",
    "broken elevator",
    "lead-based paint inspection inquiry",
}

# Request types that are inherently external / city-service / non-tenant-repair.
NON_TENANT_REQUEST_TYPES = {
    "short-term rental complaints/issues(airbnb, etc)",
    "trash/recycling placed early",
    "missed trash pick up (regional industries collection service)",
    "missed recycling pick up (regional industries collection service)",
    "poorly collected trash/recycling (regional industries collection service)",
    "city litter basket concern",
    "overflowing city litter basket",
    "city litter basket removal - pilot",
    "e-waste pick up",
    "litter dumping by business contractor",
    "street sweeper concerns",
    "driveways",
    "pothole repair",
    "uneven pavement/resurfacing request",
    "sidewalk defect",
    "broken curb piece",
    "catch basin maintenance",
    "cave-in (sinkhole)",
    "depression in roadway",
    "manhole maintenance",
    "inspection of the main sewer",
    "water main break",
    "dumping in storm drain",
    "traffic signal maintenance",
    "traffic: street signage maintenance",
    "traffic: roadway striping and delineator maintenance",
    "parking enforcement (call 201-547-5538 for immediate assistance)",
    "reserved (handicap) parking issues",
    "pedestrian safety request",
    "speed hump request",
    "abandoned bicycle",
    "bike rack damage",
    "bike rack request",
    "dead animals",
    "animal issues - please call 201-547-4888",
    "food truck concern",
    "business signage concern",
    "window coverage - more than 25% blocked",
    "general park maintenance request",
    "park equipment repair",
    "park surface repair",
    "graffiti",
    "lighting",
    "tall weeds/grass",
    "vacant building/lot",
    "missed holiday tree pick-up",
    "tree branch pick up request",
    "tree pruning request",
    "tree removal request",
    "tree stump removal request",
    "trees - general inquiry",
    "trees damaging property",
    "illegal tree removal",
}

# Summaries under Housing Repair/Maintenance Concern that are almost always
# street, sidewalk, park, tree, or public infrastructure issues (unless text
# explicitly mentions tenant/landlord/apartment/unit/management).
PUBLIC_OR_EXTERIOR_SUMMARIES = {
    "construction on street/sidewalk",
    "sidewalk obstruction",
    "uneven pavement/resurfacing request",
    "general park maintenance request",
    "snow/ice removal on sidewalk",
    "manhole/street drain issue",
    "water main issue",
    "sidewalk defect",
    "tree pruning request",
    "tree removal request",
    "superstorm ida-tree branch down",
    "parks and forestry: trees along city streets",
    "dumping in storm drain",
    "bike rack damage",
    "streets: sidewalks - in need of repair",
    "vacant building/lot",
    "animal issues",
    "fire hydrant concern",
    "delineator issues",
    "tall weeds/grass",
    "graffiti",
    "park surface repair",
}

# Strong signals that the issue is a tenant / landlord-responsibility problem.
TENANT_LANDLORD_PATTERNS = [
    (r"\b(landlords?|(?:my|our)\s+slumlords?|absentee\s+(?:landlord|owner)|property manag(?:er|ement(?!\s+sign))|building manag(?:er|ement)|management of (?:our|the) building|the management(?!\s+at\s+(?:bus|the\s+store|walmart|target|cvs))|superintendent|super(?!\s+(?:appreciate|helpful|loud|annoying|bad|good|great|nice|fast|slow|easy|hard|dirty|clean|dangerous|unsafe|important|frustrating))|(?<!their\s)(?<!waste\s)management company|owner\s*/\s*management|management\s*/\s*owner|parking management|\bmanagement\s+(?:was|has been|never|did|refuses|is))\b", "mentions landlord/management/super"),
    (r"\b(my|our)\s+(apartment|apt|unit|lease)\b", "first-person tenant unit/lease"),
    (r"\b(?:the|this|his|her|their)\s+(apartment|apt|unit|lease|rent)\b|\b(my|our)\s+(rent|building)\b", "mentions tenant unit/apartment/lease/rent"),
    (r"\brent\s+(control|increase|hike|freeze|stabiliz)\b", "rent control/increase"),
    (r"\b(no|without|lack of|not had|no longer have)\s+(heat|hot water|cold water|running water|water(?!\s+(?:being\s+used|to\s+stop))|electricity|power)\b|\bshut off the (?:heat|water|hot water)\b", "lack of essential utility"),
    (r"\b(heat|hot water|water heater|boiler|radiator|thermostat)\b", "heating/hot water issue"),
    (r"\b(mold|mildew|cockroach|roaches|mice|rats|rodent|bed\s*bug|vermin|infestation)\b", "habitability/mold/pest issue"),
    (r"\b(ceiling|bathroom|tub|toilet|sink(?!\s*hole)|kitchen|stove|smoke detectors?|carbon monoxide|fire extinguishers?|exit signs?)\b", "interior unit/building safety fixture"),
    (r"\b(hallways?|stairwells?|common area|lobby|(?<!construction )(?<!construction-)elevator|inside (?:the )?building|(?:hurt|safety|unsafe|doors and windows)[^.]{0,30}in (?:the )?building|\bthe lift\b(?=[^.]{0,60}(?:building|out of order|broken|not working)))\b", "shared building/common-area issue"),
    # v5 FP fix: "basement" or "2nd floor" alone also describes any house under renovation that a neighbor reports
    (r"\b(basement|(?:first|second|third|fourth|fifth|1st|2nd|3rd|4th|5th)\s+floor)\b", "part of a building named (basement / floor)"),
    (r"\b(dca\s+(?:inspection|violation|report|code|notice)|ordinance\s+07-153|housing\s+ordinance|rent\s+control\s+ordinance|254-|218-|covenant|variance\s+conditions|docket\s+9025|(?<!issued\s)violation notice|daily violation report|korean war memorial|uniformed security absence|illegal apartment|basement apartment|illegally\s+(?:turning|converting)[^.]{0,40}into\s+an?\s+apartment)\b", "housing code/tenant compliance"),
    (r"\btenant(s)?\b", "mentions tenant(s)"),
    (r"\b(?:I'?m|I am|we are|we'?re) (?:afraid|scared|worried|concerned)\b[^.]{0,80}\b(?:collapse|building|ceiling|structure)\b", "residents of the building / in-building condition"),
    (r"\b(other|fellow) residents\b|\bresidents (?:of|in) (?:the|this|our|my) building\b|\beveryone (?:in the building )?is forced to evacuate|\bin (?:this|our|my) building\b|\b(?:garbage|trash|compactor|laundry|mail)\s+room\b|\beverywhere in the building\b|\bmy residence\b(?=[^.]{0,120}\b(?:owner|management|landlord)\b)", "residents of the building / in-building condition"),
    (r"\b(?:turn(?:s|ed|ing)?|shut(?:s|ting)?|cut(?:s|ting)?)\s+(?:off\s+)?(?:the\s+|my\s+|our\s+)?(?:water|heat|hot water|gas|electric(?:ity)?|power)\b(?:\s+off)?", "someone shuts off a utility"),
    (r"\b(single room occupancy|\bSRO\b|rooming (?:house|operations?)|boarding house|illegal (?:residential )?units?|unpermitted (?:illegal )?(?:residential )?units?)\b|\b(?:lacks?|without|no valid|missing)\s+(?:a\s+)?(?:valid\s+)?(?:certificate of occupancy|C-of-O|C\.?O\.?)\b", "illegal rooming / units / occupancy"),
]

# v5 (Dec 1): variants that have not come up yet but will. Each reuses an existing label, so the decision logic below
# treats it exactly like the original pattern. Spanish forms are included because many Jersey City reporters write in
# Spanish. Misspellings are the ones seen most often in 311-style text.
TENANT_LANDLORD_PATTERNS += [
    # landlord / management / super: misspellings, other titles, the building's owner refusing repairs
    (r"\b(lan(?:d)?lord?s?|landl(?:oa|ro)rds?|landlady|land lady|managment|mangement|managament|manegement|managemnt|"
     r"superintendant|super intendent|leasing office|rental office|management office|"
     r"due(?:ñ|n)o|casero|administrador(?:a)? del edificio|encargad[oa])\b", "mentions landlord/management/super"),
    # weaker: building staff or an owner refusing repairs - neighbors say this about the building next door too, so it
    # adds to the tenant score but does not decide mixed cases the way landlord/management does
    (r"\b(maintenance (?:man|guy|staff|worker|crew|department|team|request)|handyman|porter|concierge|realty (?:company|office)|"
     r"(?:building|property) owner(?:s)? (?:refuses|won'?t|will not|never|has not|hasn'?t|ignores|is not|did not|didn'?t)|owner of (?:the|my|our|this) building|"
     r"the owners? (?:refuses?|won'?t|will not|never|ignores?) (?:to )?(?:fix|repair|respond|address))\b", "building staff / owner refusing repairs"),
    # the reporter's own home, other words and spellings
    (r"\b(?:my|our)\s+(?:flat|studio|room|bedroom|rental|basement (?:apartment|unit)|appartment|apartmant|apartement|aparment|aptmt)\b|"
     r"\b(?:I|we)\s+(?:rent|am renting|are renting|have been renting)\b|\bwhere (?:I|we) (?:live|rent)\b(?=[^.]{0,80}\b(?:building|apartment|unit|landlord|owner)\b)|"
     r"\b(?:mi|nuestro)\s+(?:apartamento|cuarto|departamento)\b", "first-person tenant unit/lease"),
    # rent, deposits, notices, vouchers
    (r"\b(overcharg\w*|rent (?:registration|leveling|levelling|board|receipts?|ledger)|illegal (?:rent )?increase|security deposit|"
     r"lease renewal|renew(?:al of)? (?:my|our|the) lease|notice to (?:quit|vacate|cease)|eviction notice|\d{2}[- ]day notice|"
     r"section 8|housing (?:choice )?voucher|\bHCV\b|renta|alquiler)\b", "rent control/increase"),
    # eviction, lockout, harassment
    (r"\b(evict(?:ed|ion|ing|s)?|lock(?:ed)? (?:me|us|them|her|him) out|changed (?:the )?locks|lockout|illegal(?:ly)? evict\w*|self[- ]help eviction|"
     r"harass(?:ed|es|ing|ment) (?:by|from) (?:the |my |our )?(?:landlord|owner|super|management)|retaliat\w*|desalojo|desalojar)\b", "housing code/tenant compliance"),
    # utilities: more ways to say it is off
    (r"\b(?:no|without)\s+(?:cooking\s+)?gas\b|\bgas (?:was |has been |is )?(?:shut|turned|cut) off\b|\b(?:water|heat|electricity|power) (?:was |has been |is |keeps getting )?(?:shut|turned|cut) off\b|"
     r"\bno running water\b|\bsin (?:agua|calefacci\w+|gas|luz)\b|\bno hay (?:agua|calefacci\w+|gas|luz)\b", "lack of essential utility"),
    (r"\b(agua caliente|calefacci(?:o|ó)n|caldera)\b", "heating/hot water issue"),
    # pests and mold, other spellings and Spanish
    (r"\b(bed-?bugs?|bedbugs|mould|cockroches|roachs|ratas?|ratones|cucarachas|chinches|moho|hongos)\b", "habitability/mold/pest issue"),
    # inside a home or building: leaks, ceilings, locks, windows, wiring, gas, paint, appliances, fire safety
    (r"\b(leak(?:s|ing)? (?:in|into|from) (?:my|our|the) (?:apartment|apt|unit|ceiling|bathroom|kitchen|bedroom|room)|water damage (?:in|to) (?:my|our|the) (?:apartment|unit|ceiling)|"
     r"(?:ceiling|roof) (?:collapsed|is collapsing|caved in|is leaking into)|(?:broken\s+windows?|(?:broken|no)\s+(?:door lock|front door lock|lock on (?:the|my) door))|"
     r"peeling paint|lead(?:-based)? paint|asbestos|sewage (?:backup|backing up|coming up) (?:in|into) (?:my|our|the) (?:apartment|unit|bathroom|tub)|"
     r"gas leak|smell(?:s)? (?:of )?gas|exposed wir(?:es|ing)|sparks? from|outlets? (?:don'?t|do not|doesn'?t|not) work|"
     r"(?:my|our) fire escape|fire escape (?:is )?(?:blocked|locked|chained)|sprinklers? (?:in|of) (?:the|my|our) (?:building|apartment|unit|hallway)|"
     r"smoke alarms?|refrigerator|fridge|oven|goteras?|filtraci(?:o|ó)n)\b", "interior unit/building safety fixture"),
    # shared parts of a building
    (r"\b(front door of (?:the|my|our) building|building(?:'s)? (?:entrance|front door|main door)|entry door (?:lock|does not lock|doesn'?t lock|is broken)|"
     r"mail ?room|package room|intercom|buzzer|courtyard of (?:the|our|my) building|stair ?lift|chair ?lift|ramp (?:to|into) (?:the|my|our) building)\b", "shared building/common-area issue"),
]

# Strong signals that the reporter is a homeowner, neighbor, or reporting an external/street issue.
NON_TENANT_PATTERNS = [
    (r"\b(homeowner|my house|my home|our houses?|my property|my driveway|my backyard|in the backyard|my yard|my fence|our property|onto (?:his|her|my|our) property)\b", "homeowner/own-property phrasing"),
    (r"\b(?:property owner|owner of [^.,;]+)\s+(?:at [^.,;]+\s+)?(?:is reporting|reports|reported|states|stated|asserts)\b|\baccording to (?:the )?(?:home)?owner of\b", "homeowner reporting issue"),
    (r"\b(?:my|our) (?:tenants?|renters?)\b|\bI own (?:the|this|a) (?:building|house|property)\b|\bI(?:'m| am) the (?:owner|landlord)\b|\bas (?:a|the) (?:landlord|property owner)\b", "reporter is the landlord/owner"),
    (r"\b(?:newly installed|new(?:ly)? (?:installed )?(?:hot water )?boiler|had a new boiler|installed a \"?new boiler)\b[^.]{0,120}\binspect|\b(?:get|have|needs? (?:to have )?)(?: it| my \w+)? inspected by the city\b", "homeowner asking for a permit inspection"),
    (r"\b(neighbor|neighbour|neighbors|neighbours|neighboring|neighbouring|next door|adjoined|adjoining|adjacent to (?:my|our|his|her) (?:house|home|property|yard)|adjacent propert(?:y|ies)|adjacent yard|encroach|originating from|coming from \d+|building behind|shared alleyway|outside my windows?|nearby neighborhood|corner property|surrounding neighborhood|throughout the block|across the (?:street|road)|building across|next to (?:our|my|the) building|near (?:our|my|the) building|neighboring building)\b", "neighbor/adjacent property complaint"),
    (r"\b(side\s*walk|curb|crosswalk|(?:in|on|into|onto|down|along|blocking|middle of|all over) (?:the )?street|\bthe street (?:is|was|has been)\b|street level|street drain|roadway|alley|alleyway|pothole|manhole|storm drain|catch basin|parking garage|sink\s*hole|active driveway|blocking (?:the )?(?:active )?driveway|intersection of|residential streets?|flooded corner|clogged drains?|telephone pole|port?-?a[- ]?potty|water main break)\b", "street/sidewalk/public right-of-way"),
    (r"\b(construction (?:elevator|hoist|lift)|(?:material|personnel) hoist|dumpster|scaffolding|port-a-john|plywood|blocking (?:the )?(?:sidewalk|walkway|driveway|street))\b", "construction/obstruction on street or sidewalk"),
    (r"\b(stop[-\s]*(?:work|construction)(?:\s+order)?|without (?:a |any )?permits?|no permits?|no visible permits?|no posted permits?|including sunday|\bdeveloper\b|permits were not visible|not with them on site|permit expired|cannot find permits?|illegal demo|unpermitted|outdoor construction|on the weekend|illegal construction|illegal work|demolition|construction site|construction crew|development site|excavator|new development|gut\s+renovation|permit\s+displayed|construction\s+debris|off\s+hours|commercial\s+business|zoning approval|historical approval|building is for sale|constructing residential house|set\s*back\s+construction|from\s+my\s+chimney|using\s+generators|do\s+construction\s+on|stop\s+the\s+dust|dust\s+from\s+flying|smoke\s+and\s+debris|clouding\s+the\s+entire\s+block|building\s+in\s+back\s+of|in\s+front\s+of\s+the\s+yard|crane|flatbed|office\s+building|construction\s+project|construction\s+workers|national\s+holiday|kitchen\s+demo|\bthe\s+demo\b|not\s+the\s+one\s+applied\s+for|builder\s+of\s+this\s+lot|ongoing\s+construction|this\s+construction|new\s+building\s+being\s+built|new\s+construction|unwanted\s+development|crews\s+working|roofers\b|after\s+hours|at\s+[67]am\b|on\s+a\s+saturday)\b", "unpermitted/neighbor construction"),
    (r"\b(playground|park|bench|tree|branch|stump|bike rack|dog run|water fountain|water line project|(?:fire )?hydrant)\b", "park/tree/public amenity"),
    (r"\b(abandoned|vacant (?:building|lot|house|property))\b", "vacant/abandoned property"),
    (r"\b(airbnb|short[- ]term rental|vrbo)\b", "short-term rental complaint"),
    (r"\b(loud music|loud generator|constant (?:noise|hum)|noise from|barking|basketball hoop|disturbing (?:for |the )?(?:entire )?neighbor(?:s|hood)|leaf blower|flood\s*light|spotlight|bright\s+light|outdoor\s+cameras?|tenant's\s+camera|burning fires|high[- ]pitched alarm|alarm mode|in alarm|beep(?:ing)? alarms?|beeping noise|buzzing sound|whistling[^.]{0,20}sound|emanating from|noise is a nuisance|animal abuse|beaten and abused|without a leash|off[- ]?leash|pit\s*bull|construction noise|drilling the road|jack\s*hammer(?:ing)?|pile driving|amplified\s+(?:music|events?|sound)|festival|dj\b|outdoor\s+events?|live\s+music|street\s+fair|concert|power\s+tools|loud\s+inside\s+construction|emits\s+loud\s+noise|high[-\s]+pitch(?:ed)?\s+(?:noise|beeping)|low[\\-]?frequency[^.]{0,30}(?:hum|humming|noise)|humming\s+noise|rooftop\s+mechanical\s+equipment|plays?\s+music\s+at\s+(?:an\s+)?extremely\s+high\s+volume|heavy\s+bass|excessive\s+noise\s+coming\s+from\s+(?:my\s+)?neighbor|rumbling\s+noise|banging\s+noise|deafening\s+noise|generating\s+noise|noise\s+pollution|light\s+pollution|garbage\s+truck|loading\s+truck|blast\s+music|hammering\s+and\s+banging)\b", "neighbor noise/nuisance"),
    (r"\b(broken gutter|gutter issues|siding .* breaking off|metal is flapping|christmas lights)\b", "exterior building/gutter nuisance"),
    (r"\b(outside (?:of )?(?:the )?building|front of (?:the )?building|side of (?:the )?building|behind (?:the )?building|exterior of (?:the )?building|dumped|mattress(?:es)?)\b", "exterior/curbside trash or dumping"),
    (r"\b((?:at|in|inside) the school|school (?:premises|hours)|concerned parents|no\s*one living in (?:this|the) house|asbestos (?:removal|abatement) company|stands at your car door|lingers around|undocumented immigrant|furniture store)\b", "school/unoccupied/external facility"),
]


def find_matches(text: str, patterns: list[tuple[str, str]]) -> list[str]:
    reasons = []
    for pattern, label in patterns:
        if label not in reasons and re.search(pattern, text, flags=re.IGNORECASE):   # v5: one hit per label
            reasons.append(label)
    return reasons


def classify_row(row: dict) -> tuple[str, str, str]:
    request_type = (row.get("request_type") or row.get("request_type_title") or "").strip()
    summary = (row.get("summary") or "").strip()
    description = (row.get("description") or "").strip()

    rt_lower = request_type.lower()
    sum_lower = summary.lower()
    combined = f"{summary}\n{description}".strip()

    tenant_hits = find_matches(combined, TENANT_LANDLORD_PATTERNS)
    non_tenant_hits = find_matches(combined, NON_TENANT_PATTERNS)

    # 1. Inherently tenant/landlord request types
    if rt_lower in TENANT_REQUEST_TYPES:
        if (
            re.search(r"\b(businesses|tobacco|cigarettes?|food[- ]handling|paan|restaurant|retail\s+store)\b", description, flags=re.IGNORECASE)
            and not re.search(r"\b(landlords?|slumlord|tenant|apartment|lease|rent)\b", description, flags=re.IGNORECASE)
        ):
            return "non_tenant", "medium", f"request_type={request_type}; commercial/business inspection complaint"
        if (
            re.search(r"\b(concrete\s+blocks|bicycle\s+parking\s+racks|metal\s+bollards|sidewalk\s+occupancy\s+permit|division\s+of\s+traffic\s+engineering|citi\s*bike\s+station)\b", description, flags=re.IGNORECASE)
            and not re.search(r"\b(landlords?|slumlord|tenant|apartment|lease|rent)\b", description, flags=re.IGNORECASE)
        ):
            return "non_tenant", "medium", f"request_type={request_type}; public street/sidewalk/traffic infrastructure request"
        if "neighbor noise/nuisance" in non_tenant_hits and "mentions landlord/management/super" not in tenant_hits:
            return "non_tenant", "medium", f"request_type={request_type}; " + ", ".join(non_tenant_hits)
        reasons = [f"request_type={request_type}"] + tenant_hits[:3]
        return "tenant_landlord", "high", "; ".join(reasons)

    # 1b. Illegal rooming houses / units / missing C of O: a housing-code matter whatever the request type
    if "illegal rooming / units / occupancy" in tenant_hits:
        if re.search(r"\b(LLC|Inc\.?|Corp\.?|Barber|Salon|Restaurant|Store)\b", combined, flags=re.IGNORECASE) and not re.search(r"\b(apartment|unit|tenant|resident|living|SRO|rooming)\b", combined, flags=re.IGNORECASE):
            return "non_tenant", "medium", "commercial/business certificate of occupancy"
        return "tenant_landlord", "medium", "illegal rooming / units / occupancy" + (f"; request_type={request_type}" if request_type else "")

    # 2. Inherently non-tenant / city-service request types
    if rt_lower in NON_TENANT_REQUEST_TYPES:
        return "non_tenant", "high", f"request_type={request_type}"

    # 3. Litter/Debris/Garbage request type — almost always curbside/outside dumping
    # unless explicitly inside the building (e.g. hallway/stairwell/first floor).
    if rt_lower == "litter/debris/garbage":
        if "mentions tenant(s)" in tenant_hits or "residents of the building / in-building condition" in tenant_hits or re.search(r"\b(inside (?:the )?building|(?:hurt|safety|unsafe|doors and windows)[^.]{0,30}in (?:the )?building|\bthe lift\b(?=[^.]{0,60}(?:building|out of order|broken|not working))|hallways?|stairwells?|(?:first|second|third|1st|2nd|3rd)\s+floor)\b", combined, flags=re.IGNORECASE):
            return "tenant_landlord", "medium", "request_type=Litter/Debris/Garbage inside building"
        return "non_tenant", "high", "request_type=Litter/Debris/Garbage (exterior/curbside)"

    # 3b. Water Quality Issue affecting the whole building / resident's building
    if rt_lower == "water quality issue" and re.search(r"\b((?:throughout|entire|in) (?:the|her|his|their|our) building|others in building)\b", combined, flags=re.IGNORECASE):
        return "tenant_landlord", "medium", "request_type=Water Quality Issue; building-wide water issue"

    # 4. Illegal Apartment(s) — tenant/building habitability & compliance
    if rt_lower == "illegal apartment(s)":
        if not description:
            return "ambiguous", "low", "request_type=Illegal Apartment(s) with empty description"
        return "tenant_landlord", "medium", "request_type=Illegal Apartment(s)" + (f"; {tenant_hits[0]}" if tenant_hits else "")

    # 5. Empty description with generic summary
    if not description and sum_lower in {"ask a question", "housing repair/maintenance concern", ""}:
        return "ambiguous", "low", "empty description and generic summary"

    # 6. Public/exterior summary under Housing Repair/Maintenance Concern
    if sum_lower in PUBLIC_OR_EXTERIOR_SUMMARIES:
        if tenant_hits and not non_tenant_hits:
            return "tenant_landlord", "medium", f"summary={summary} overridden by: " + ", ".join(tenant_hits[:3])
        return "non_tenant", "high", f"summary={summary}" + (f"; {non_tenant_hits[0]}" if non_tenant_hits else "")

    # 6a. v5 FP fix: a homeowner asking for their own boiler/permit inspection
    if "homeowner asking for a permit inspection" in non_tenant_hits and "first-person tenant unit/lease" not in tenant_hits and "mentions landlord/management/super" not in tenant_hits:
        return "non_tenant", "medium", "homeowner asking for a permit inspection"

    # 6a2. v5 FP fix: construction / renovation where the only building word is "basement" or "2nd floor" and nothing says
    # anyone lives there or is affected inside: a neighbor or passer-by reporting work, not a tenant problem.
    # Illegal apartments being built are kept (they become housing-code cases).
    WEAK_ONLY = set(tenant_hits) <= {"part of a building named (basement / floor)"}
    if rt_lower == "construction" and WEAK_ONLY and not re.search(r"\billegal\b[^.]{0,40}\b(apartments?|units?)\b|\b(apartments?|units?)\b[^.]{0,40}\b(illegal|without permits?)\b|\bseems an apartment\b|\bconstruction of a unit\b|\b(apartments?|units|bedrooms?|egress|residential building|overcrowd\w*)\b", combined, flags=re.IGNORECASE):
        return "non_tenant", "medium", "request_type=Construction; nothing says anyone lives there or is affected inside (at most a basement/floor named)"

    # 6b. v5: the reporter is the landlord or owner ("my tenants", "as a landlord", "I own the building"): their complaint
    # is about a neighbor or their own property, not a tenant's problem, unless they also write about their own apartment
    if "reporter is the landlord/owner" in non_tenant_hits and "first-person tenant unit/lease" not in tenant_hits:
        return "non_tenant", "medium", "reporter is the landlord/owner" + (f"; {non_tenant_hits[0]}" if non_tenant_hits[0] != "reporter is the landlord/owner" else "")

    # 7. Homeowner/neighbor phrasing or unpermitted construction without landlord/tenant mention
    if (
        "homeowner/own-property phrasing" in non_tenant_hits
        or "homeowner reporting issue" in non_tenant_hits
    ) and "mentions landlord/management/super" not in tenant_hits:
        return "non_tenant", "high", ", ".join(non_tenant_hits[:3])

    if "school/unoccupied/external facility" in non_tenant_hits and "mentions landlord/management/super" not in tenant_hits and "first-person tenant unit/lease" not in tenant_hits:
        return "non_tenant", "medium", ", ".join(non_tenant_hits[:3])

    if re.search(r"\b(police report|pointing a red dot)\b", combined, flags=re.IGNORECASE) and not re.search(r"\b(landlord|slumlord|lease|rent|heat|hot water|repair|mold|leak|evict)\b", combined, flags=re.IGNORECASE):
        return "non_tenant", "medium", "police/harassment report"

    if re.search(r"\bundocumented immigrant\b", combined, flags=re.IGNORECASE):
        return "non_tenant", "medium", "non-housing/immigration tip"

    if re.search(r"\b(port?-?a[- ]?potty|water main break)\b", combined, flags=re.IGNORECASE) and "mentions landlord/management/super" not in tenant_hits:
        return "non_tenant", "medium", "public/utility facility (porta-potty or water main break)"

    if rt_lower == "construction" and re.search(r"\bstop[-\s]*work\s+order\b", combined, flags=re.IGNORECASE) and "first-person tenant unit/lease" not in tenant_hits:
        return "non_tenant", "medium", "request_type=Construction; stop work order"

    if "vacant/abandoned property" in non_tenant_hits and "mentions landlord/management/super" not in tenant_hits and "first-person tenant unit/lease" not in tenant_hits:
        return "non_tenant", "medium", ", ".join(non_tenant_hits[:3])

    if rt_lower == "construction" and re.search(r"\b(PSE&G|demolished)\b", combined, flags=re.IGNORECASE) and "someone shuts off a utility" in tenant_hits and "first-person tenant unit/lease" not in tenant_hits:
        return "non_tenant", "medium", "request_type=Construction; demolition/utility shutoff by utility company"

    if rt_lower == "construction" and ("unpermitted/neighbor construction" in non_tenant_hits or "neighbor noise/nuisance" in non_tenant_hits) and set(tenant_hits) <= {"residents of the building / in-building condition", "part of a building named (basement / floor)"} and not re.search(r"\b(apartment|apt|unit|wall|ceiling|damage|evacuate|foundation|afraid|collapse)\b", combined, flags=re.IGNORECASE):
        return "non_tenant", "medium", "request_type=Construction; " + ", ".join(non_tenant_hits[:2])

    if rt_lower == "construction" and ("unpermitted/neighbor construction" in non_tenant_hits or "neighbor noise/nuisance" in non_tenant_hits or "street/sidewalk/public right-of-way" in non_tenant_hits) and "mentions landlord/management/super" not in tenant_hits and ("first-person tenant unit/lease" not in tenant_hits or re.search(r"\b(crane|flatbed|builder of this lot|kitchen demo|stop the dust|smoke and debris)\b", combined, flags=re.IGNORECASE)):
        return "non_tenant", "medium", f"request_type=Construction; " + ", ".join(non_tenant_hits[:2])

    if "unpermitted/neighbor construction" in non_tenant_hits and "mentions landlord/management/super" not in tenant_hits and "first-person tenant unit/lease" not in tenant_hits and "mentions tenant(s)" not in tenant_hits:
        return "non_tenant", "medium", ", ".join(non_tenant_hits[:3])

    if rt_lower == "flooding" and "street/sidewalk/public right-of-way" in non_tenant_hits and "mentions landlord/management/super" not in tenant_hits and "first-person tenant unit/lease" not in tenant_hits:
        return "non_tenant", "medium", ", ".join(non_tenant_hits[:3])

    t_score = len(tenant_hits)
    nt_score = len(non_tenant_hits)

    if re.search(r"\bparking (?:garage|structure)\b", combined, flags=re.IGNORECASE) and "mentions landlord/management/super" in tenant_hits and not re.search(r"\bparked vehicle\b", combined, flags=re.IGNORECASE):
        return "ambiguous", "low", "building's own parking garage, reported to its management (resident or outside parker?)"
    if "street/sidewalk/public right-of-way" in non_tenant_hits and re.search(r"\bparking garage\b", combined, flags=re.IGNORECASE) and "first-person tenant unit/lease" not in tenant_hits:
        return "non_tenant", "medium", "parking garage structural/maintenance issue"

    if re.search(r"\b(?:family|people|someone|children)\s+living\s+there\b", combined, flags=re.IGNORECASE) and "mentions tenant(s)" not in tenant_hits and "first-person tenant unit/lease" not in tenant_hits:
        return "ambiguous", "low", "third-party observation (living there)"

    if rt_lower == "construction" and re.search(r"\b(asbestos|lead(?:-based)? paint|peeling paint)\b", combined, flags=re.IGNORECASE) and re.search(r"\b(demoli\w*|roof|outside|exterior|house|property|fence|asbestos removal)\b", combined, flags=re.IGNORECASE) and not re.search(r"\b(apartment|apt|unit|tenant|landlord|management)\b", combined, flags=re.IGNORECASE):
        return "non_tenant", "medium", "request_type=Construction; exterior/demolition asbestos or paint"

    if t_score > 0 and nt_score == 0:
        conf = "high" if t_score >= 2 or "mentions landlord/management/super" in tenant_hits else "medium"
        return "tenant_landlord", conf, ", ".join(tenant_hits[:3])

    if nt_score > 0 and t_score == 0:
        conf = "high" if nt_score >= 2 else "medium"
        return "non_tenant", conf, ", ".join(non_tenant_hits[:3])

    if t_score > 0 and nt_score > 0:
        if (
            (
                "mentions landlord/management/super" in tenant_hits
                and not re.search(r"\b(in a neighboring building|building behind|emits\s+loud\s+noise|humming\s+noise|rooftop\s+mechanical\s+equipment|plays?\s+music\s+at\s+(?:an\s+)?extremely\s+high\s+volume|heavy\s+bass|across the (?:street|road))\b", combined, flags=re.IGNORECASE)
                and not ("vacant/abandoned property" in non_tenant_hits and ("neighbor noise/nuisance" in non_tenant_hits or "neighbor/adjacent property complaint" in non_tenant_hits))
                and not re.search(r"\bencroach\b", combined, flags=re.IGNORECASE)
            )
            or "housing code/tenant compliance" in tenant_hits
            or ("mentions tenant(s)" in tenant_hits and "residents of the building / in-building condition" in tenant_hits and rt_lower != "construction")
            or ("someone shuts off a utility" in tenant_hits and "neighbor/adjacent property complaint" not in non_tenant_hits and "unpermitted/neighbor construction" not in non_tenant_hits)
            or (
                "first-person tenant unit/lease" in tenant_hits
                and "neighbor/adjacent property complaint" not in non_tenant_hits
                and (
                    (
                        "neighbor noise/nuisance" not in non_tenant_hits
                        and not (rt_lower == "construction" and "unpermitted/neighbor construction" in non_tenant_hits and not re.search(r"\b(?:in|into)\s+my\s+(?:apartment|apt|unit)\b", combined, flags=re.IGNORECASE))
                    )
                    or re.search(r"\b(?:in\s+apartments?\s+(?:above|below|across\s+from)|above\s+(?:and\s+across\s+from\s+)?(?:my|our)\s+(?:apartment|apt|unit)|interior\s+jackhammer(?:ing)?)\b", combined, flags=re.IGNORECASE)
                )
            )
        ):
            return "tenant_landlord", "medium", f"tenant signals ({', '.join(tenant_hits[:2])}) outweigh ({non_tenant_hits[0]})"
        if "neighbor/adjacent property complaint" in non_tenant_hits or "neighbor noise/nuisance" in non_tenant_hits or "unpermitted/neighbor construction" in non_tenant_hits:
            return "non_tenant", "medium", f"neighbor signals ({', '.join(non_tenant_hits[:2])})"
        return "ambiguous", "low", f"mixed signals: tenant=[{', '.join(tenant_hits[:2])}] vs non_tenant=[{', '.join(non_tenant_hits[:2])}]"

    return "ambiguous", "low", f"no strong keyword match (summary={summary})"


# v5: phrasings that have not come up yet, with the expected answer. Run: python classify_tenant_issues.py --self-test
# Add a line here whenever a new false negative or false positive turns up, so later rule changes can't undo the fix.
SELF_TESTS = [
    ("My lanlord refuses to fix the leak in my apartment ceiling", "tenant_landlord"),
    ("El dueño no arregla la calefacción, estamos sin agua caliente", "tenant_landlord"),
    ("Tenemos cucarachas y ratones en mi apartamento", "tenant_landlord"),
    ("The managment changed the locks and locked us out", "tenant_landlord"),
    ("We have had no gas for two weeks and can't cook", "tenant_landlord"),
    ("Bedbugs in my studio, the super won't respond", "tenant_landlord"),
    ("I got a 30-day notice after asking for my security deposit", "tenant_landlord"),
    ("Rent was increased illegally, overcharged since 2024, I have a Section 8 voucher", "tenant_landlord"),
    ("The front door of our building doesn't lock and the intercom is broken", "tenant_landlord"),
    ("The chairlift to our building has been broken for months", "tenant_landlord"),
    ("Everytime someone takes a shower she turns the water off", "tenant_landlord"),
    ("WE AS TENANTS CANNOT USE THE GARBAGE ROOM. DEBRIS IS EVERYWHERE IN THE BUILDING", "tenant_landlord"),
    ("Unpermitted SRO rooming operation; the property lacks a valid certificate of occupancy", "tenant_landlord"),
    ("My neighbor's roof drains onto my property, the owners refuse to fix it", "non_tenant"),
    ("As a landlord, my tenants complain about the house next door", "non_tenant"),
    ("Fire escape hanging over the sidewalk on Vroom St", "non_tenant"),
    ("Entry door swings open into public sidewalk. I request the city revoke the certificate of occupancy", "non_tenant"),
    ("Loud generator noise from the building across the street, their maintenance team does nothing", "non_tenant"),
    ("Construction elevator operation between 6am and 7am creates noise equivalent to drilling", "non_tenant", "Construction"),
    ("Building shakes when trucks pass. I'm afraid of a possible collapse. Moisture in the basement", "tenant_landlord", "Construction"),
    ("Construction work in the basement", "non_tenant", "Construction"),
    ("2nd floor renovation, no permits posted", "non_tenant", "Construction"),
    ("This property owner said he installed a new boiler and he needs to have it inspected by the City", "non_tenant"),
    ("Multiple rooms on the first floor are being used as bedrooms without proper egress", "tenant_landlord", "Construction"),
    ("Loud construction in apartments above and across from our unit after 7pm weekdays and weekends. Interior jackhammering and noisy demolition. Surrounding apartments and building shake.", "tenant_landlord", "Construction"),
    ("Ongoing and excessive noise coming from my neighbor's apartment (Apt 201). She plays music at an extremely high volume with heavy bass. I have already reported this issue to the building management twice.", "non_tenant", "Other"),
    ("Persistent, low-frequency humming noise that appears to originate from the rooftop mechanical equipment at 95 Greene Street, clearly audible from inside my apartment.", "non_tenant", "Housing Repair/Maintenance Concern"),
    ("Chronic humming noise issue coming from the rooftop of 95 Greene Street. Requesting formal city enforcement to force management respond to the multiple complaints.", "non_tenant", "Housing Repair/Maintenance Concern"),
    ("Please remove the two wide concrete blocks at Christopher Columbus Drive & Grove Street and verify the permit status of the bicycle parking racks.", "non_tenant", "Tenant & Landlord Rights issue/Inquiry"),
]


def self_test() -> int:
    bad = 0
    for t in SELF_TESTS:
        text, want = t[0], t[1]
        rtype = t[2] if len(t) > 2 else "Housing Repair/Maintenance Concern"     # optional third item: request type
        got = classify_row({"request_type": rtype, "summary": "Ask a Question", "description": text})
        if got[0] != want:
            bad += 1; print(f"FAIL want {want}, got {got[0]} ({got[2]}): {text}")
    print(f"{len(SELF_TESTS) - bad} of {len(SELF_TESTS)} self-tests pass")
    return 1 if bad else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Classify SeeClickFix CSV rows into tenant_landlord vs non_tenant vs ambiguous."
    )
    import sys
    if "--self-test" in sys.argv:
        return self_test()
    parser.add_argument("input_csv", help="Path to input SeeClickFix CSV file.")
    parser.add_argument(
        "--out-csv",
        default=None,
        help="Path to output CSV (default: <input>_classified.csv).",
    )
    args = parser.parse_args()

    in_path = Path(args.input_csv)
    out_path = Path(args.out_csv) if args.out_csv else in_path.with_name(f"{in_path.stem}_classified.csv")

    with in_path.open("r", newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    counts = Counter()
    out_rows = []
    for row in rows:
        label, confidence, reason = classify_row(row)
        counts[(label, confidence)] += 1
        row["classification"] = label
        row["confidence"] = confidence
        row["classification_reason"] = reason
        out_rows.append(row)

    extra = [c for c in ("classification", "confidence", "classification_reason") if c not in fieldnames]
    out_fields = fieldnames + extra
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=out_fields)
        writer.writeheader()
        writer.writerows(out_rows)

    print(f"Processed {len(out_rows)} rows -> {out_path}")
    for (label, conf), n in sorted(counts.items()):
        print(f"  {label:16s} ({conf:6s}): {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())