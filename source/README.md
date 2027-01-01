# Jersey City tenant research: source files

Data and scripts behind two public maps: tenant reports, landlords and rent control, and vacant lots. `how_it_was_built.md` explains the sources and methods.

**Private people are not named.** Companies and public bodies are. Any other owner, buyer, seller, agent or landlord group reads `private individual`, and a text cell that might name a person reads `[removed]`. The filter leans toward removing, so a few businesses are hidden too.

| Folder | What it holds |
|---|---|
| `source/data/` | Lots, sales, city cases, state inspection records, company-to-company county records, rent control, subsidies, city lists and map layers |
| `source/data/landlord_rankings.csv` | Landlord groups compared on state inspection violations per 10 homes, buildings of 3 to 19 homes, against a random citywide sample (26.7 per 10). Groups with too few inspected buildings have no verdict |
| `source/data/corrections/` | Our corrections to the public records, with reasons |
| `source/scripts/` | The scripts that collect and process the data |

**Left out:** owners' mailing addresses, state contact lists, county records with a private person on either side, the wording of resident reports and city case descriptions, scanned documents, most working notes, and the evidence behind links between landlords. So the scripts cannot rebuild the maps from this folder alone.

This is a research snapshot from November and December 2026, not a legal finding. Check the original agency record before relying on any single row. Lots are joined on tax block and lot, for example `15902-1`.
