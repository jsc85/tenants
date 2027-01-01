"""What the city said on each SeeClickFix report: read from the report's comment thread in jc_housing.csv.
Fields per report:
  city_action        none | routed only (assigned / recategorized, no words) | acknowledgement only (thank-you, "acknowledged",
                     duplicate notice) | substantive reply
  assigned           yes if the report was assigned to anyone; assigned_to = the last assignee
  assigned_inspector yes if it was assigned to a named Code Compliance (or other) inspector
  inspector_promised yes if the city wrote that an inspector / investigator would go out or the matter is being investigated
                     (rent control reviews and referrals to other agencies left out)
  inspection_result  what the inspector reported, the last one stated:
                     summons issued | notice of violation | warning issued | no cause for action | condition abated |
                     no access / complainant unreachable | outside city jurisdiction | inspected, other note
  rent_control_check yes for Rent Control Status Requests and reports the city recategorized to or from rent control,
                     or where the city wrote about the property's rent control status
  rent_control_answer covered | not covered | under review (no answer yet) | no reply on rent control
  marked_duplicate   yes if the city marked it a duplicate of another report
  followed_up        no = no city words at all beyond routing (city_action none or routed only)
Comment authors count as city when the name is the city account or carries a department or title (RRC, Code Compliance,
Housing Preservation, Construction Code, Tenant/Landlord, Zoning, JCMUA, Veolia, Inspector, Supervisor, ...).
"Portside Towers" is the building's own account (management), not the city."""
import re

CITY = re.compile(r"^(Jersey City, NJ$|.*(RRC|Housing Preservation|Code Compliance|Construction Code|Tenant/?\s*landlord|JCMUA|"
                  r"Veolia|Zoning|Parks|Engineering|HHS|Health|Inspector|Supervisor|Director|Official|Clerk|Division|Dept|"
                  r"Department|Landlord/Tenant|Rent Leveling))", re.I)
ASSIGN = re.compile(r"assigned this issue to (.+)$", re.I)
ROUTE = re.compile(r"^(.*assigned this issue to .*|This issue was recategorized from .*)$", re.I | re.S)
DUP = re.compile(r"marked as a duplicate|appears to be a duplicate", re.I)
ACK = re.compile(r"^(?:[A-Z][a-z]+ [A-Z]\.?:\s*)?(acknowledged\.?|Thank you for reporting an issue to the City of Jersey City\.?|"
                 r"Your service request has been received.*automated response.*)$", re.I | re.S)
PROMISE = re.compile(r"inspector (?:will|is going|has been (?:sent|dispatched))|will be out|dispatched|sending an inspector|"
                     r"inspection (?:is |has been )?scheduled|scheduled an inspection|will (?:be )?investigat|"
                     r"(?:is|are) (?:currently )?being investigated|forwarded (?:it |this )?to (?:an |the )?inspector|"
                     r"referred (?:it |this )?to (?:an |the )?inspector|inspector needs access|will send an inspector", re.I)
RESULTS = [
    ("summons issued", re.compile(r"issued summons|summons(?:es)?\b.{0,25}issued|issued (?:a )?summons|summons(?:es)? (?:to|for|written)", re.I)),
    ("notice of violation", re.compile(r"notice of violation|\bNOV\b|violations? (?:was |were |have been )?(?:issued|cited|written)|issued (?:a )?violations?", re.I)),
    ("warning issued", re.compile(r"issued a warning|warning (?:was )?issued|stop work order", re.I)),
    ("condition abated", re.compile(r"condition\(?s?\)? abated|has been (?:repaired|corrected|resolved)|complied", re.I)),
    ("no access / complainant unreachable", re.compile(r"no access|could not (?:gain|get) access|unable to (?:gain )?access|"
                                                         r"never called back|no answer|insufficient information|did not provide", re.I)),
    ("outside city jurisdiction", re.compile(r"out of (?:our )?(?:municipality )?jurisdiction|not (?:within|under) (?:our|the city'?s?) jurisdiction", re.I)),
    ("no cause for action", re.compile(r"no cause\b|no violations? (?:were |was )?(?:observed|found)|unfounded", re.I)),
]
TEMPLATE = re.compile(r"has investigated your complaint and found:? (.{0,80})", re.I | re.S)
INSPECTED = re.compile(r"has investigated your complaint|inspector (?:was there|spoke|arrived|went)|inspection was done|upon (?:my|the) "
                       r"(?:earlier )?inspection|at the time of (?:the )?inspection", re.I)
RC_TOPIC = re.compile(r"rent.?control|rent leveling", re.I)
RC_NOT = re.compile(r"not subject to (?:the )?rent control|exempt from (?:the )?(?:rent control|rent restrictions)|is exempt|"
                    r"not (?:covered|regulated) by rent control", re.I)
RC_YES = re.compile(r"(?:is|are|being) subject to (?:the )?rent control|subject to the provisions of the rent control|"
                    r"recognizes the property .{0,80}subject to rent control|registration .{0,80}indicates .{0,40}subject to rent control", re.I | re.S)
RC_REVIEW = re.compile(r"currently (?:being )?(?:reviewing|reviewed|investigat)|being investigated|under review|in receipt of your inquiry|"
                       r"has received your (?:request|inquiry)|update will be provided", re.I)


def parse(c):
    out = []
    for p in re.split(r" \| (?=\[20\d\d-)", c or ""):
        m = re.match(r"\[([^\]]+)\] ([^:]+?): ?(.*)", p, re.S)
        if m:
            out.append((m.group(1), m.group(2).strip(), m.group(3).strip()))
    return out


def classify(comments, request_type=""):
    city = [(t, a, s) for t, a, s in parse(comments) if CITY.match(a)]
    words = [(t, a, s) for t, a, s in city if s and not ROUTE.match(s)]          # city comments with words, not routing
    assignees = [ASSIGN.search(s).group(1).strip() for _, _, s in city if ASSIGN.search(s)]
    routed = any(ROUTE.match(s) for _, _, s in city)
    subst = [s for _, _, s in words if not ACK.match(s) and not DUP.search(s)]
    action = ("substantive reply" if subst else "acknowledgement only" if words else "routed only" if routed else "none")
    text = " || ".join(s for _, _, s in words)
    result = ""
    for _, _, s in words:                                                          # the last stated result wins
        if RC_TOPIC.search(s):
            continue                                                               # rent control replies are not inspections
        t = TEMPLATE.search(s)                                                     # the city's standard result sentence first
        if t and not re.search(r"jurisdiction", s, re.I):
            s = t.group(1)
        for name, rx in RESULTS:
            if rx.search(s):
                result = name
                break
        else:
            if INSPECTED.search(s) and not result:
                result = "inspected, other note"
    recat = any("recategorized" in s.lower() and RC_TOPIC.search(s) for _, _, s in city)
    rc_words = [s for _, _, s in words if RC_TOPIC.search(s) and not DUP.search(s)]
    rc_check = request_type == "Rent Control Status Request" or recat or bool(rc_words)
    rc = ""
    if rc_check:
        rc = "no reply on rent control"
        for s in rc_words + [s for _, _, s in words if request_type == "Rent Control Status Request" and s not in rc_words]:
            n, y = RC_NOT.search(s), RC_YES.search(s)                  # both can appear; the first stated is the answer
            if n and (not y or n.start() < y.start()):
                rc = "not covered"
            elif y:
                rc = "covered"
            elif RC_REVIEW.search(s) and rc == "no reply on rent control":
                rc = "under review (no answer yet)"
    return dict(
        city_action=action,
        assigned="yes" if assignees else "no", assigned_to=assignees[-1] if assignees else "",
        assigned_inspector="yes" if any(re.search(r"inspector", a, re.I) for a in assignees) else "no",
        inspector_promised="yes" if any(PROMISE.search(s) and not RC_TOPIC.search(s) and not re.search(r"you must contact", s, re.I)
                                        for _, _, s in words) else "no",
        inspection_result=result,
        rent_control_check="yes" if rc_check else "no", rent_control_answer=rc,
        marked_duplicate="yes" if any(DUP.search(s) for _, _, s in city) else "no",
        followed_up="no" if action in ("none", "routed only") else "yes",
        city_comment_text=text[:1500])
