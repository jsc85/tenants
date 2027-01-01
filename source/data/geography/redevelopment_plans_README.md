# Jersey City redevelopment plan boundaries (partner project, Nov 25, 2026)

98 redevelopment plans, drawn from the same lot assignments that the partner project's revaluation, buildout, rent and population models use.

## Files

| File | What it is |
|---|---|
| `jc_redevelopment_plans.geojson` | One MultiPolygon per plan (WGS84 lon/lat). Load it as a map layer. Properties: `name`, `adopted`, `lots`, `homes_existing`, `homes_pipeline`, `area_acres`, `city_link`, `outline_source`. |
| `redevelopment_plan_summary.csv` | The same properties as a table. |
| `jc_redevelopment_plans_map.png` | Preview map. |

To find which plan a lot is in, join on `block_lot` to the `redevelopment_plan` column in the population handoff's `jc_lots.csv`.

## How the outlines were drawn

- **Assignment:** each tax-list parcel takes the plan named in the partner project's lot table. That table covers 5,830 lots in 98 plans.
- **Outline:** each plan's parcels are merged into one shape.
  - The outlines follow lot lines.
  - Streets inside a plan show as gaps, so a plan can look like a set of blocks.
  - Small plans covering a single lot or a few lots show as single parcels.
- **Why not the city's own layer:** the city's open-data layer has only 44 plans. Several small and recent plans are missing from it (for example 1 Exchange Place, 8 Erie, Bayfront I and Canal Crossing). The outlines here are consistent with every partner-project figure.

## Fields

- **`adopted`:** the plan's adoption date from the partner project's plan-date list, filled from the city's layer where missing.
  - 46 plans have a date; the rest are blank.
  - Amendments aren't tracked, so this is the original adoption date.
- **`homes_existing`, `homes_pipeline`:** from the partner project's population lot table as of Nov 25, 2026.
  - Totals: 72,104 existing and 23,572 pipeline.
  - Pipeline counts only buildings the tax roll lists as proposed or under construction. Approved projects not yet on the roll are in the population handoff's `projects/project_schedule.csv`.
- **`city_link`:** the city's open-data page for the plan, where it has one (39 plans).

## Caveats

- **Big plans include parks and the port.** Liberty Harbor (809 acres) takes in Liberty State Park lots. Greenville Industrial (711 acres) and Caven Point (361 acres) are mostly port and rail land. That's because the tax list files those parcels under those plans.
- **Plan names are the partner project's own.** They're close to the city's, but not always identical (for example "Journal Square 2060").
- **Areas are approximate.** They're computed on a flat projection at 40.72° N, accurate to about 1%.
