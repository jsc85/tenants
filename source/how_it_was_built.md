# Jersey City Tenant Research: How It Was Built

Updated December 29, 2026

## What this is

This is a building-by-building picture of Jersey City rental housing, made for a tenant nonprofit that handles evictions. It joins who owns each building, what tenants have reported, what the city and state found, and whether the building is under rent control.

This document explains how it is built: where each source comes from, the scripts that process it, and the rules applied along the way. It describes how things work now. Dated changes are kept in a separate internal log.

The work covers all 35,699 lots on the city's tax map. It is a research picture, not a legal finding: every status and link carries its evidence and a confidence level.

**What the work produces**

- **A public housing map** ("Jersey City Tenant Research"): tenant reports, top landlords, rent-control status, sales under $1,000, and what happens to complaints.
- **A public vacant lots map** ("Jersey City Vacant Lots"): vacant land, vacant buildings, parking lots, unbuilt projects and land assemblages.
- **Lot-level and landlord-level tables** behind the maps.
- **An internal building condition score**, kept off the maps.
- **The scripts** that rebuild all of it from the source files.

The maps name companies, not individual owners. The one exception is some landlord group names, which include the name a business is known by. The internal tables do name individuals.

## Where every piece of data comes from

Every source below is public or came from a public-records request, except the partner project's own tables. All of them are joined on the tax block and lot (for example 15902-1), the one ID every agency shares.

**Property and ownership**

| Source | Published by | How it is obtained | Period | What is taken from it |
| --- | --- | --- | --- | --- |
| MOD-IV property tax list, Hudson County, district 0906 (Jersey City) | NJ Division of Taxation | County text file, downloaded (64,821 records) | 2026 tax year | Block, lot, address, property class, building description (stories, homes), tax-bill mailing address, assessments |
| SR-1A deed sales | NJ Division of Taxation | Compiled from the state's sales files by a partner Jersey City property-research project | 2019 to June 2026 | Sale date, price, usable or non-usable code, extra lots on the deed. Buyer and seller names are blank |
| Owner names and parcel outlines | [jct.rbw.sh](https://jct.rbw.sh), a public site (repo runsascoded/jc-taxes) built from the city's tax inquiry system and the state's 2024 NJGIN parcels | Lot file, downloaded | 2026 tax bills | Current owner name on each lot; lot outlines for the maps |
| Year built, redevelopment plan areas, tax status, neighborhoods, planned projects | The partner project's lot and project tables | Data files only; none of its code runs here | 2026 | Homes per lot (existing and planned), plan areas for the rent-control rules, 49 neighborhoods |
| Recorded documents (deeds, mortgages, leases, agreements, tax sale certificates, foreclosure filings) | Hudson County Register, [acclaim.hcnj.us](https://acclaim.hcnj.us/AcclaimWeb) | Searches of the public index by name, block, price or document type. Selected documents are opened and read | 1990 on | Who bought from whom, lenders, tax liens, foreclosure filings, who signs for a company |
| Planning and zoning applications | City open data, [data.jerseycitynj.gov](https://data.jerseycitynj.gov) | Downloaded by hand (the site blocks automated fetching) | 2021 to 2026 | The 10% ownership disclosure and contact office on development applications |

**Complaints and enforcement**

| Source | Published by | How it is obtained | Period | What is taken from it |
| --- | --- | --- | --- | --- |
| Tenant reports | [SeeClickFix](https://seeclickfix.com), the city's 311 portal | The site's public API, for a chosen list of request types | 2021 on | Report type, status, address, map pin, city replies, opened and closed dates. Reporter names are not published |
| City code, health, construction, zoning and vacant-property cases | City permit portal (EnerGov), [jerseycitynj-energovpub.tylerhost.net](https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice) | Address and parcel searches for chosen lots, plus a citywide search for cases at a notice, escalated or summons status | Housing code 2009 to 2015 and 2024 on; Health Department 2015 to 2023 | Complaint cases by topic, open cases, violation notices and summonses |
| Abandoned property, vacant lot and vacant building lists | City of Jersey City | Published PDFs, turned into tables | 2026 lists | Flags per lot |
| Multiple-dwelling registry | NJ Department of Community Affairs (DCA), Bureau of Housing Inspection dashboard | Browser saves of the public dashboard, decoded offline | November 2026 | Registered owner and agent, homes, built date |
| State inspection pages and reports | DCA property portal, [njdcaportal.dynamics365portals.us](https://njdcaportal.dynamics365portals.us) | Targeted lookups, one registration at a time | Each building's full history on the portal | Inspections, violation counts, itemized findings, fines, balances, court judgments |
| Construction permits, licensed rooming houses, PILOT agreements | DCA | Public files, filtered to Jersey City | Mostly 2005 to 2024 | New buildings, homes added, certificates of occupancy |

**Subsidy and rent control**

| Source | Published by | How it is obtained | Period | What is taken from it |
| --- | --- | --- | --- | --- |
| Section 8 contracts and properties; FHA-insured mortgages; Low-Income Housing Tax Credit projects | U.S. Department of Housing and Urban Development (HUD) | Public databases, filtered to Jersey City | Current to Oct 2026; tax credits placed through 2024 | Subsidy programs and end dates per building |
| Regulated properties | NJ Housing and Mortgage Finance Agency (NJHMFA) | Public list | 2026 | State-regulated rents |
| NJ Guide to Affordable Housing, Hudson County | DCA | Published guide | 2022 edition | Affordable developments and their programs |
| City affordability agreements | Hudson County Register | Recorded agreements, opened and read | 2008 on | Restricted homes per building, income limits, end dates |
| Public housing lots | Jersey City Housing Authority, checked against the tax list | Compiled lot by lot | 2026 | Public housing (not rent-controlled) |
| Rent-control list | City of Jersey City, rentcontrol.jcnj.org | The data file behind the city's map (1,732 entries, 20,651 units) | Generated Aug 3, 2026 | The city's own word on which buildings are controlled |
| Exemption filings 1987 to 2022 | City of Jersey City, produced to [Sarah Levine's 2022 records request](https://www.sarahmakesmaps.com/blog/mapping-rent-control) | Her published list and files | 128 properties | Which buildings claimed an exemption, and what the city granted |
| Exemption cases since October 2023 | City permit portal | Keyword search; documents opened without a login | 14 cases | Newer exemption claims and their outcomes |
| Rent-control ordinance, Chapter 260 | City municipal code | Text of the chapter | Current | The rules applied |
| Tax appeals | Hudson County Board of Taxation and NJ Tax Court | A spreadsheet, matched to lots | Recent years (1,243 appeals) | Appeals filed after a building joined the rent-control list |

**Map layers**

| Source | Published by | How it is obtained | What is taken from it |
| --- | --- | --- | --- |
| Street lines | [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors (ODbL), served by OpenFreeMap | 28 map tiles, fetched once | Streets and highways (footpaths, alleys, rail and ferries left out) |
| Redevelopment plan areas | City redevelopment plans, as compiled by the partner project | Their files, drawn from the tax lots assigned to each plan | Plan name, adoption year, existing and planned homes |

## Snapshots and coverage

Most of this data is a snapshot, and several sources were searched for a chosen set of buildings or names, not citywide. A building missing from a targeted search has not been looked up yet; it does not mean the record is clean.

| Source | Latest pull | Scope | What it leaves out |
| --- | --- | --- | --- |
| MOD-IV tax list | Nov 2026 | Complete for Jersey City | Changes after the file date; new buildings are often still listed as proposed |
| Owner names (jct.rbw.sh) | Nov 2026 | Complete, current to about Sept 1, 2026 | Later sales, which come from county deeds |
| SR-1A deed sales | Dec 2026 | Complete for deeds in the state file | Deeds after June 30, 2026 |
| County deeds by price | Dec 29, 2026 | Every deed of $100,000 or more since January 2026 | Cheaper deeds; sales of the company that owns a building, which leave no deed |
| County index by name | Dec 29, 2026 | **Targeted:** about 5,000 search names: landlord groups, single-building companies with 5 or more homes, owners of rent-controlled buildings, assemblage owners, large commercial and land owners | Every other owner |
| SeeClickFix reports | Dec 28, 2026 | The chosen request types, kept by the classification script | Request types the city keeps private; anything before 2021 |
| City cases by lot | Nov 13 to Dec 29, 2026 | **Targeted:** about 6,400 lots, including every standing building of 5 or more homes and every company-owned building of 3 to 4 homes | Most individually owned buildings of 3 to 4 homes. Statuses are as of each lot's own pull |
| City notice and summons search | Dec 29, 2026 | Citywide, by status (1,246 cases) | Cases that moved on to another status |
| State registry dashboard | Nov 11 to 18, 2026 | The dashboard's views, as displayed | Rows a capture cut short |
| State inspection pages | Nov 13 to Dec 29, 2026 | **Targeted:** about 3,800 registrations with inspection history, and about 4,300 with owner contacts, of about 6,200 | Mostly buildings of 3 to 4 homes |
| Itemized state inspection reports | Dec 13, 2026 | 712 reports, 43,653 items | Buildings without a report on the portal |
| Certificates of occupancy | Nov 24, 2026 | Every case from 2019 to 2026 | Before 2019 |
| Exemption cases on the city portal | Nov 24, 2026 | Every case visible | Claims before October 2023, which are not online |
| Exemption filings 1987 to 2022 | As produced in late 2022 | 99 of 139 documents read | The city has not confirmed the set is complete |
| City rent-control list | August 2026 | The city's list as of that copy | Buildings the city has added since |
| HUD, tax-credit and NJHMFA records | Oct 2026 | Complete for those programs | 4 records whose address matched no lot |

Check any status against the live source before relying on it for a current case.

## How lots, addresses and homes are counted

Every record ends up on one tax lot. Most sources give only a typed address, so matching addresses to lots is the core of the work.

**Standardizing addresses.** Every address is rewritten in Postal Service style: upper case, no punctuation, AVE / ST / BLVD, 1ST / 2ND. Ranges such as 564-6 mean 564 to 566, on one side of the street. Jersey City variants are folded together: JFK and John F. Kennedy become Kennedy, M.L. King becomes MLK, St. Pauls becomes Saint Pauls. Every street name in the tax list was reviewed, which cut 734 spellings to 608 real streets. These corrections apply only to Jersey City property addresses, never to mailing addresses elsewhere. In mailing addresses, a suite reads the same however it is written: "#STE-15", "STE 15", "S-15" and "SUITE 15" are all suite 15.

**Matching an address to a lot**, best first:

1. **Exact:** the house number falls inside a lot's range, same street, same side.
2. **Near:** the nearest lot on the same side within 6 house numbers.
3. **Fuzzy:** a misspelled street matched to the closest real spelling, then exact or near.
4. **None:** placed by map coordinates instead, or listed as unplaced.

Where a record has a map pin (SeeClickFix), the pin decides the lot and the address is the check. Disagreements are reviewed by hand. State registrations filed on the wrong lot are moved one by one, with the reason recorded. Corner buildings are often registered under their side street, so a building that looks unregistered is first compared with its neighbors’ registrations by owner and number of homes, then searched by address on the state portal. A home count that disagrees with the state’s is changed only when a second source agrees. Where the state names a different owner, the county deed decides.

**Counting homes**

- Existing homes and planned homes are kept apart. The tables mark lots whose count comes from a building still proposed or under construction.
- The tax list is the starting point. It is often out of date for new buildings, so a building counts as open when the city has issued a certificate of occupancy or the state has registered it. Each such change names its record.
- A large building that sits on several lots of one owner counts once.
- Condo complexes are capped at their real number of units.
- Misread tax-list text is corrected by hand.

**Opening dates.** For buildings built since 2019, the opening date is the city's first certificate of occupancy, or else the state's first registration, or else January 1 of the year built. City cases and tenant reports from before that date are about the site or the old building, so they are kept but not linked to the new one.

**Displayed spellings.** Obvious street typos on the tax list (Monticelo, Tonele, Kenedy) are fixed on the maps. Company names keep their legal spelling, typos and all.

## How owners are grouped into landlords

Landlords often hold each building in a separate LLC, so lots are linked into landlord groups. Each link records its evidence and a confidence level, and weak links are reviewed by a person before use.

**What links two lots**, strongest first:

| Evidence | Where it comes from | Reviewed by hand? |
| --- | --- | --- |
| Same company name | Tax list owner names | No |
| Same person at the same mailing address | Tax list owner and mailing address | No |
| Same tax-bill mailing address, suite kept | Tax list mailing address | No, but addresses of managers, lenders, lawyers and tax services never link, nor do busy shared suites |
| Near-identical names or addresses | Tax list | Yes, pair by pair |
| Same officers or agent on state registrations | DCA registry and property pages | Yes |
| Recorded documents tying companies together (one person signs for both, one loan covers both, transfers between them) | County register | Yes, and the document is cited |
| A researched parent company | News, company sites, filings | Yes, with the source noted |

**What never links owners:** a shared surname or name fragment alone. Two groups that look alike but are separate are kept apart on purpose, with the reason recorded. A signature shows who signed, not who owns the company, so a lot where only a signer's name is known stays ungrouped. An officer on a state registration may only be the manager, so groups named or linked by officer are checked against who signs the county mortgages (find\_shared\_officers.py lists the officers that separate owners share). After a sale the tax bill can carry the seller’s address for months, so a recently sold lot is linked by the buyer’s address from the deed or mortgage instead (deed\_buyer\_addresses.csv, or the mailing\_override column of owner\_overrides.csv). Two owners who appear together on one joint venture are not merged, and joint ventures are not named.

**Finding new links.** `find_llc_links.py` compares every pair of landlord groups on several kinds of evidence at once: the same officer on state pages, a shared office or mailbox, papers signed together at the county, and one loan covering both. `county_link_candidates.py` ranks pairs that share county documents. Every pair is read before it links anything, because most shared documents are ordinary sales and loans. State registrations sometimes misspell a principal, so officer matches are also checked by the manager's or agent's address.

**Confidence.** High and medium-high links join groups on the map. Medium links stay as separate rows in internal files until more evidence turns up. Where buildings are joined by a shared management company, each building's panel shows how strong the ownership evidence is: confirmed (a reported purchase), strong (shared loans), likely (the principals are officers of the owning company) or unconfirmed (only the billing address).

**Naming.** Public group names use company names where one is known, for example "Cobalt Homes / Nevin St companies". Some include the name of the person a landlord business is known by. Individually owned lots show “Individual owner”, and mailing addresses that individuals also use are left off. Names for landlords with several lots go in `group_labels.csv`. For a landlord with one lot, the company behind it goes in the parent column of `owner_overrides.csv`, and the maps show it in brackets after the owner.

**Condominiums.** Condominium associations are never put in a group, because the units belong to their buyers.

**State transportation land.** NJ Transit and the NJ Department of Transportation are separate agencies but are shown as one owner group on the vacant lots map.

**When a linking lot leaves a group.** A group can hang together through one lot. When that lot is sold or corrected, the group can split, and a name anchored on that lot moves with it. The fix is a direct link between the remaining halves and a new anchor lot for the name. An out-of-date billing address can also join lots that have different owners. The mailing\_override column of owner\_overrides.csv separates them, with the recorded document as its source.

### Sales after the tax list

The tax list lags behind sales, so newer owners come from the county register.

- **Deeds by price.** The register's Consideration page finds every deed above a price, with no owner name needed. `make_deed_updates.py` writes `deed_owner_updates.csv`: the buyer on the newest deed for each whole lot, when the lot number is ours and either the seller or the address also matches. Condo units, part lots, easements and unclear cases go to `deed_owner_review.csv` instead.
- **What a sale does.** A sold lot leaves the seller's group and loses the seller's mailing address. It joins the buyer's group once the buyer's address or name is known. Addresses read from deeds go in deed\_buyer\_addresses.csv and are matched like tax-bill addresses.
- **Reading the deed.** The index does not show the buyer's address or what was sold, so larger deeds are opened. A deed can cover a part share or only the land under a ground lease, in which case the owner shown does not change.
- **One-dollar deeds.** A deed for $1 to a company at the owner's own address is not treated as a sale. The new company name is shown and the lot stays in the same group.
- **Other evidence.** A reliable news report can also move a lot, through `owner_overrides.csv`, with the article as its source.

**Searching by tax block.** `pull_county_index.py --block` lists every recorded document on a tax block, whoever the parties are. It finds purchases by companies whose names nobody would think to search. Settlement notices are useful here, because they often name the real buyer before the deed goes to a new LLC.

**Documents indexed under the wrong lot.** The county index sometimes lists only the first lots named in a document. The definition of the site inside the document decides which lots it covers, not the index.

**Sales lists and trends.** `make_all_sales.py` lists every sale of $100,000 or more since July 1, 2026, with a category and price. `make_price_comparison.py` and `make_monthly_trend.py` compare them with the state sales file. For January to June 2026 the county lists about 4 percent more sales than the state, so small changes in volume across mid-2026 mean little. Corrections go in `sales_corrections.csv`.

### Affordability agreements

The register also holds agreements between the city and developers. Some restrict part of a newer building to income-qualified tenants. `pull_county_index.py --doc-type 120` lists them, `make_agreement_targets.py` picks the ones with private owners, `pull_county_documents.py` saves them, and `ocr_agreements.py` turns them into text. `make_city_agreements.py` holds what was read, with book and page.

The map shows the number of restricted homes, not the whole building. The counts are what the documents require, not proof of how the homes are leased. "Workforce" homes are for households at 80 to 120 percent of the area median income. For long documents only the first 25 pages were searched.

For planned projects, the vacant lots map shows how many restricted homes the project owes (`planned_restricted_homes.csv`). Most are promises in redevelopment agreements, which can be amended.

## How rent-control status is decided

Of the lots checked so far, 2,428 have a status: 1,797 likely covered, 582 likely not covered and 49 unclear. The city's August 2026 list supplies 1,730 of the covered ones; the other 698 buildings are our own research. These are research findings, not legal determinations.

**The order of checks**

1. **On the city's list?** Then it counts as rent-controlled, whatever else was found. Where research points to an exemption, the building is marked low confidence and the conflict is noted. The one exception is a public housing lot on the list, which is marked not covered. The city lists 45 entries under the wrong lot; each counts on the building it names, and the mistyped lot gets no status from it.
2. **Fewer than 5 homes, public housing, or rents set by HUD or NJHMFA?** Not covered. This includes the other lots of scattered-site HUD complexes, where one contract lists more assisted homes than its own lot holds.
3. **Redevelopment area, 25 or more homes, built after the plan was adopted (260-1A(3))?** Permanently exempt, no filing needed. Buildings that predate their plan (for example Portside) do not qualify.
4. **Conversion from non-housing use (260-1A(5))?** Permanently exempt.
5. **Certified vacant before July 1, 1998?** Permanently exempt when the city's certificate is in the file.
6. **30-year new-construction exemption (260-6C)?** Counts only if the owner filed the claim at least 30 days before the certificate of occupancy. It is shown as "exempt until a given year at most", because it ends sooner if the first mortgage is paid off.
7. **Built 1996 or later, not on the list, no claim on file?** Likely not covered, at low confidence, because the city's exemption records have gaps.
8. **Built before 1987 and nothing above applies?** Presumed covered, at medium confidence.
9. **Anything else?** Unclear: no reliable build year, built 1987 to 1995 with no claim on file, or a claim on hold or voided.

A written reply from the city's Bureau of Rent Leveling about a building overrides our own call for it.

**Exemption filings.** 126 of the 128 properties in the 1987 to 2022 filings are matched to tax lots, and 99 of the 139 documents have been read. For each one the record shows what the owner claimed and whether the city granted it. A filing on record but unread leaves the building unclear. All 14 online cases since October 2023 have been read; one marked Complete or Approved counts as a confirmed exemption, and one that is void, on hold or only submitted does not.

**Condominiums and co-ops.** Chapter 260 covers buildings with housing spaces rented to tenants and exempts those of four or fewer. The city's replies treat individually owned condominium units as not covered, while Portside Towers, a condominium on paper whose units one company rents out, was ruled covered. The tax list bills each unit separately, so the bills show who holds the units:

- **Mostly separate addresses:** the units belong to separate owners. The building is left off the Rent control tab, unless a tenant asked about it.
- **One address holds at least half the units, and 5 or more:** one owner may be renting them out. Marked likely not covered, at low confidence, until that owner is checked.
- **Unit records cover under 80% of the homes:** likely not covered, at low confidence.

An owner renting 5 or more units in an individually owned building may still be covered.

**Build years.** The tax list's year comes first, corrected by permits, certificates and listings where they disagree. The state registry's date is not used as the year, because it is often the date of registration. Where no year is known, the state’s sales file gives the decade, kept in its own column (build\_decade): it matches the tax list's decade 99 percent of the time. State registration numbers help where both are blank: 99 percent of registered buildings numbered below 0906025000 with a known year were built before 1987.

**"Leave out market-rate buildings outside rent control."** This toggle on the Top landlords tab drops buildings with a confirmed exemption, buildings under the redevelopment-area rule, and buildings of 25 or more homes marked likely not covered. Subsidized and income-restricted buildings always stay, and so do smaller market-rate buildings of uncertain status.

## Violations, complaints and inspections

A housing problem is followed through four stages: complaint, city case, state inspection, court. Each source is kept in its own column and never added together, and a complaint is never treated as a confirmed violation.

| Stage | What there is | What is missing |
| --- | --- | --- |
| Tenant complaint | SeeClickFix reports from a chosen set of housing and health request types | Private request types and earlier years (a records request is needed) |
| City case | Complaint cases, violation notices and summonses on the lots searched | Inspection results: the portal shows cases and statuses, not what inspectors found |
| State inspection | Violation counts, itemized findings, fines, balances and judgments | Most registrations of 3 to 4 homes |
| Court | State penalty judgments; city summonses | Landlord-tenant and municipal court outcomes |

A building that shows up at every stage is the strongest case. City complaint counts for a landlord group cover only the buildings searched, with the coverage shown.

**How the SeeClickFix reports are chosen.** The pull asks for a chosen list of request types. `classify_tenant_issues.py` then labels each report as a tenant or landlord issue, not a tenant issue (neighbor, street, park, construction noise, short-term rental) or ambiguous, with a confidence and a reason. Only the tenant and landlord reports go on the map. Each is placed by its map pin and checked against its typed address.

**Repeat filings.** Portside Towers accounts for most of the reports, mainly daily re-filings tied to a rent-control dispute. The complaints tab groups reports into distinct problems (same building and kind, within 30 days), but building and landlord counts still count every report.

**City case statuses.** A case keeps one status, the newest known. The citywide status search decides for cases still at a notice, escalated or summons status. For a case that has left that list, a later lookup of the lot decides, so a case the city closed is shown as closed. If there is no later lookup, the last known status stays until the lot is searched again. Cases closed as unfounded, and voided ones, do not count as evidence that a building is vacant.

**Comparing landlords fairly.** The measure is state violations per 10 homes at the last inspection, in buildings of 3 to 19 homes. The baseline is a random sample of 300 registrations: 26.7. A group is marked above or below only when its resampled range excludes the baseline, and groups with fewer than 5 inspected buildings are not rated. Large corporate high-rises are judged separately.

**Financial distress tier.** Built from the county index: foreclosure and lender suits, tax-lien sales and city redemptions since 2019, per landlord group, in four tiers. The tier is a column in the Top landlords and Rent control tables; blank means none found in the records searched. A filing is not a finding about the owner, and each case's status still needs checking with the court. The working file with case detail stays internal.

**Sales under $1,000.** The map lists deeds under $1,000 on lots with 3 or more homes, from the SR-1A file. Most are transfers between family members or related companies.

## Vacant lots map

A separate map shows about 3,400 lots that are vacant, parked on, abandoned or not yet built. Not every lot on it is empty: parking lots and lots with little building value may be in use, so an owner’s total is split by type.

**What puts a lot on the map.** Each lot has one type, checked in this order:

1. The city's abandoned property list, then lots under construction. Construction sites come from the partner project’s list of projects (project\_schedule.csv) and the planning cases, and this type outranks any older vacancy case. Projects that list calls built are left off.
2. The city's vacant building list, a city vacant-property case, or a state registry status of vacant, boarded and sealed, or under renovation
3. Parking or a paved lot
4. Approved or proposed but not built
5. Vacant land (tax class 1 or a "vacant" description)
6. A private lot with little or no building value
7. A public building with no homes in use

**What is left out**

- **Parks, piers and water**, always, including state land at Liberty State Park and Caven Point.
- **Schools, churches and condo common areas**, unless a city list or the state registry names them.
- **Unbuildable land** as listed by the partner project (slivers, rail, streets, utilities).
- **Finished buildings.** A building with homes in it is left out when its state registration is active, or when it has 40 or more homes and real building value, unless it is on the city's abandoned or vacant building lists. Buildings with tax deals can sit on land the city taxes as vacant, so the tax class alone is not enough. A certificate of occupancy for homes outweighs any older vacancy evidence, including the city’s lists. A single city notice does not make an occupied apartment building vacant. Roads, strips, golf courses, highway and rail land are left out even when the city has opened a case on them.
- **New houses.** A lot leaves the map when a certificate of occupancy for new homes is recorded.
- **Old vacancy cases.** A vacancy case from before the present building was finished does not count.

**Planned projects.** Planning status and home counts come from the partner project's change files (`partner_inputs/`), and from `planned_homes_overrides.csv` for plans the city's records do not have yet. A project's homes are counted on its first lot, undecided applications are marked pending, and an undecided application never replaces an approved home count.

**Land assemblages.** A filter shows owners piecing together runs of adjacent lots. `find_assemblages.py` counts two lots as touching when their outlines share at least 3 metres of edge. An assemblage is one private owner holding 3 or more touching lots, at least one of them on the vacant map. Finished high-rises are left out, as owned lots and as gaps: 7 or more stories, 100 or more homes where the tax list gives no height, or 300 or more homes at any height. A gap is someone else's lot between two of the owner's lots, no bigger than 1.5 times the larger of them. With the filter on, the assembler's built lots are added in a paler color and gaps are outlined with dashes.

**Owners.** Owner groups are the same as on the housing map. Individually owned lots say "Individual owner", or "Individual co-owners" when several people are on the deed, with no name or mailing address. A group that holds some lots through a company is shown under that company’s name. Lots with no name on the tax list say “Owner not listed”, because some names are withheld by law. The tax list cuts off or misspells some company, church and agency names so that they read like a person’s; owner\_types.csv lists those names and what each one is. The build stops if a person’s name would appear on the public map.

## Building condition score (internal)

The condition score ranks rental buildings of 10 or more homes by inspection, complaint and enforcement records. It is kept off the maps and is for internal review only. The scripts are `make_condition_score.py` and `make_condition_score_review.py`.

**Two scores.** The overall score compares each building's rate per home with the city rate. The peer score compares each building with similar ones (size, age band, ward), using expected counts from a Poisson model. Both combine three parts on a scale of 0 to 100, where 50 is average and higher is worse.

| Part | Weight | What it counts |
| --- | --- | --- |
| Inspectors | 60% | State violations weighted by how long they stayed open (at most 12 months after the last re-inspection), plus city enforcement cases |
| Tenant complaints | 30% | City complaints and SeeClickFix reports, grouped into episodes; at most one per reporter per building per quarter |
| Not fixed | 10% | State penalties and unpaid balances, compared per building |

**Seriousness.** Each building's latest itemized state report is read. An item is serious when the inspector flagged it as life safety, or when it is pests, leaks and mold, or heat and hot water. Serious items count 3, other items 1, paperwork 0.5, and apartments inspectors could not enter 0. Items carried over from an earlier inspection count double. For slow fixes, a minor item left open counts a sixth as much as a serious one. Each stretch of open violations counts half as much for every 2 years since it ended.

**City construction cases.** Unsafe-structure orders weigh most. Stop-work, permit and demolition activity count for nothing. The same type within 90 days counts as one incident.

**Buildings left out.** Buildings not yet built or open less than a year, condos and co-ops, and lots whose homes are counted under another lot.

**Build years.** Buildings converted into housing are scored by the year the homes were made. The state registry's "01/1901" is a placeholder and is ignored.

**Reading state visits.** When the state logs several visits under one re-inspection label, they are read in visit-date order. A visit logged as an obstruction does not count as an inspection, so the last completed one is used.

**Known limits.** The tenant part depends on which SeeClickFix request types are public. Co-op and condo residents may complain to their board instead of the city, so those buildings can look better than they are.

## Problems raised in the 2022 rent-control mapping, and where they stand

Sarah Levine's [Mapping rent control](https://www.sarahmakesmaps.com/blog/mapping-rent-control) post lists the data problems she hit. Most are solved here with sources she did not have.

| Problem in the 2022 work | Where it stands now |
| --- | --- |
| Parcel data last updated in 2018 | Solved: the 2026 tax list and lot outlines for all 35,699 lots |
| No unit counts; property class used as a proxy | Solved: homes per lot from building descriptions, checked against state registry counts and condo unit records |
| Class errors (The Beacon coded vacant, Portside coded commercial) | Solved: homes and ownership do not rely on class codes |
| Finding buildings of 25+ homes in redevelopment areas | Solved: plan area and adoption year per lot, so the 260-1A(3) rule runs automatically |
| Filings that do not comply are not automatic exemptions | Applied: a 30-year claim counts only if filed 30 or more days before the certificate of occupancy |
| Filings after 2022 | Partly solved: online cases from October 2023 on. January to October 2023 is still a gap |
| Building years missing or unreliable | Partly solved: 577 lots with 10 or more homes still have no year on the tax list |
| Public housing compiled by hand | Solved: a Housing Authority list verified lot by lot |
| Results searchable for tenants | Solved: the map's rent-control tab |
| Legal readings ("newly constructed"; "four families or less") | Same readings as the 2022 work. Neither is settled law |

**Her open question: why do some buildings with exemption filings look older than 1987?** 48 of the 128 properties carry a build year before 1987. Of the 42 whose filings have been read, 30 are vacant-building exemptions (old buildings certified vacant before July 1, 1998, then rehabilitated), 9 are conversions from non-residential use, and 3 are other cases. These exemptions do not depend on the construction year, so the dates are not errors.

## Known gaps and limits

- **No city inspection results.** The city portal shows cases, not findings.
- **Exemption claims from January to October 2023** are in neither the older archive nor the portal.
- **Unread filings.** 40 of the 139 filing documents from 1987 to 2022.
- **The tax list lags.** New buildings can show as proposed for a year or more.
- **Buildings of 3 to 4 homes** are only partly covered on the state and city sides.
- **Company sales.** Selling the company that owns a building leaves no deed, so the change of owner does not show.
- **No court outcomes** for landlord-tenant or municipal cases.
- **Owner data permission.** Use of the owner names from jct.rbw.sh is still to be confirmed with its author.

## Rules we follow

**Collecting data politely**

- Only targeted lookups, never bulk copies of a state or city database.
- Every script identifies itself honestly, pauses between requests, saves what it gets so nothing is fetched twice, and stops at the first error.
- Rent rolls and other documents listing tenants are not downloaded.
- Several sources have no published download: the city portal, the state portal, the state dashboard and the county register. For these, a volunteer used each site normally in a browser and saved the session (a HAR file). The scripts repeat only the requests that person's browser made. SeeClickFix is the exception, because it has a public API.

**Privacy**

- The public maps name companies only. Individual owners, company officers, and mailing addresses that individuals also use stay internal. Some group names include the name the business is known by.
- Public notes about a landlord group come only from `public_group_notes.csv`. A working note that has not been rewritten for the public is left off.
- Protected residences (under New Jersey's Daniel's Law) are never placed on the maps.
- SeeClickFix reporter names are not published.

**Honesty in the numbers**

- Every link and status carries its evidence and a confidence level.
- The city's own list beats our research on rent control.
- Every change is logged with its date and reason in the internal change log, and the project is backed up after each one.

## The scripts and how they work

Everything is plain Python 3, reading and writing CSV files. The vacant lots map also needs the shapely package.

**Shared address tools**

| Script | What it does |
| --- | --- |
| jc\_address.py | Standardizes an address line and holds the display fixes for street typos |
| build\_address\_lookup.py | Reads the tax list and the lot file, and writes the address-to-lot lookup, mailing addresses with grouping keys, and condo unit counts |
| match\_address.py | The matcher: given any address, returns the lot, the method and a confidence |
| geocode\_blocks.py | Places "100 block of" addresses, intersections and street-only locations on lots |

**Collection scripts.** Each reads a target list, saves every answer so a rerun skips what is done, and stops at the first error.

| Script | Source | How it works |
| --- | --- | --- |
| fetch\_jersey\_city\_issues.py | SeeClickFix API | Fetches the chosen request types for a date range, with city comments |
| classify\_tenant\_issues.py | The fetched SeeClickFix file | Labels each report as described above. `--self-test` checks its examples |
| `pull_city_code_cases.py`, `pull_energov_parcels.py` | City permit portal | Search by address, or by parcel, and save every case |
| pull\_city\_summonses.py | City permit portal | Citywide search for cases at a notice, escalated or summons status |
| pull\_dca\_property\_pages.py | State property portal | Opens each registration's page and saves contacts, inspections, bills and judgments |
| `pull_dca_inspection_reports.py`, `parse_dca_inspection_reports.py` | State property portal | Download the itemized inspection reports and turn them into tables |
| decode\_powerbi\_har.py | State registry dashboard | Decodes a browser save offline. It makes no requests |
| pull\_county\_index.py | County register | Searches the index by name, tax block, price or document type |
| `pull_county_documents.py`, `ocr_agreements.py` | County register | Save chosen documents and turn them into text |
| `filter_to_jersey_city.py`, `parse_city_lists.py` | State files, city PDFs | Cut statewide files to Jersey City; turn PDF lists into tables |

The rent-control research has its own city portal scripts in `scripts/energov_rent_control/`: exemption cases, certificates of occupancy, and permits for buildings under construction.

**Processing scripts**

| Script | What it does |
| --- | --- |
| apply\_registry\_corrections.py | Moves state registrations filed on the wrong lot, from a hand-checked list |
| make\_opening\_dates.py | Works out when each new building opened |
| dca\_portal\_summary.py | One row per registration: last inspection, violations, fines, balances, judgments |
| city\_code\_cases\_summary.py | One status per city case, sorted by topic per lot |
| build\_reports.py | Places each tenant report on a lot and counts reports per building |
| subsidy\_by\_lot.py | Matches HUD, tax-credit and NJHMFA records to lots |
| build\_portfolios.py | The core step: joins lots into landlord groups, counts homes, applies the rent-control checks, writes the lot and landlord tables |
| rank\_portfolios.py | Rates each group's violations against the random-sample baseline |
| make\_ownership\_evidence.py | Rates the ownership evidence for buildings in manager-linked groups |
| `county_match.py`, `analyze_county_index.py`, `build_distress_list.py` | Match county rows to owners and summarize suits and liens |
| `fuzzy_candidates.py`, `linking_review.py`, `find_llc_links.py`, `county_link_candidates.py` | Write lists of possible links for a person to review |
| `make_deed_updates.py`, `make_all_sales.py`, `make_monthly_trend.py` | New owners from deeds; sales lists and trends |
| `build_map.py`, `build_vacant_map.py`, `find_assemblages.py`, `build_streets.py` | Build the two public maps |
| `public_text.py`, `public_sources.py` | Keep names, addresses and working notes off the public maps, and set source labels |
| `make_llc_mappings.py`, `make_lot_lists.py`, `make_lot_facts.py`, `make_rc_files.py`, `make_standalone_maps.py` | Write the files other projects use, and single-file copies of the maps |
| consolidate\_sources.py, county\_records.py | Combine every pull into one file per source for the shared source data, without repeats (the newest copy of a city case or state record wins); let other scripts read the combined county file |

**Hand-checked inputs.** Corrections a person made are kept as small CSV files, each row with its source and reason: owner research, opened buildings, registration moves, approved and rejected links, group names, rent-control statuses. The scripts read them on every rebuild, so a correction is never lost when a source file is refreshed.

## How to update it

`./run_all.sh` reruns the processing scripts in order from the source files. It stops at the first error and ends by backing up the project. Add `--subsidy` when the subsidy files change. Publishing the maps is a separate step.

Then run `./run_outputs.sh`. It writes the tables other people use and the single-file maps, stops if a working note has reached a public file, copies what changed into the shared folders, combines the source data into one file per source, rebuilds the zips and backs up.

**What the rebuild does, in order**

1. Registration corrections and opening dates.
2. State and city summaries.
3. Tenant reports placed on lots, and subsidy if asked.
4. Landlord groups, homes and rent control, then the reports again with the new groups.
5. Ratings and ownership evidence.
6. The two maps, review lists, lot facts and sales workbook, then the source labels and the backup.

**Refreshing a source.** Replace its file and rerun.

| Source | How often |
| --- | --- |
| SeeClickFix reports | Monthly |
| City notice and summons search | Monthly, then look up the lots of any case that left the list |
| County deeds by price | Monthly |
| City cases and exemption cases by lot | Quarterly, targeted |
| State inspection pages | Quarterly: buildings whose next inspection date has passed, largest first |
| City rent-control list | When the city updates it |
| MOD-IV tax list and SR-1A sales | Yearly, when the state publishes |
| County index by name | When a group needs research |

**Search lists.** Lists of names and lots to look up are made by scripts and handed to the person who runs the pulls. `make_county_gap_list.py` lists owner names no county search has covered. City lists are named `city_targets_NN.csv` and state lists `dca_portal_targets_tierNN.csv`; results are read on the next rebuild. A list is not changed once it has been run.
