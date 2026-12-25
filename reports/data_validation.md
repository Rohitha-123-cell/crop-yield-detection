# AgriVision AI national harvest validation

## Scope and exclusions

The legacy crop_yield.csv has 28,242 rows and 2,310 exact duplicates across its seven fields. Consolidation of environmental readings produced 13,130 unique country, crop and year keys. A later 86,559-row mixed harvests.csv and the earlier model artifacts are preserved under backups/pre_verified. The new panel is rebuilt independently.

The build covers the project country list plus eligible additions, normalized through assets/areas.json. It excludes regional aggregates, the China total including territories, historical entities without a matching reference point, and years outside 1990–2023. China represents mainland China. Hong Kong SAR is a separate area. FAO item codes below 1700 and element 5412 identify individual crop yields here. The snapshot includes 144,723 eligible official national yield figures. Excluding 59,397 without eligible pesticide observations leaves 85,326. No remaining rows lacked complete climate data. No duplicates were removed from the new join. Both the named country, crop, year key and ISO3, FAO item code, year key are unique. There are zero missing values in each of the 20 output columns. See [column counts and source checksums](validation.json).

- 122 countries and territories, 151 crop categories, 34 calendar years. All 85,326 targets come from FAOSTAT QCL. There are 969 Indian harvests across 64 crops in 1990–1992, 1994–1999 and 2003–2010. The other 121 areas supply 84,357 observations.
- The [Indian OGD resource](https://www.data.gov.in/resource/district-wise-season-wise-crop-production-statistics-1997) linked to an agricultural production CSV that timed out twice. [DES](https://desagri.gov.in/) failed TLS certificate verification. Neither contributed rows. No district or state identifiers were available for these national yields. Separate subnational seasons cannot safely be joined to national annual totals as additional harvests.
- Every row has country, Area (the legacy country input), iso3, area_code, geography_level, Year, Item, crop_code, data_source and provenance fields. Maize (corn) maps to Maize and Rice to Rice, paddy. FAO item codes are retained. No synthetic rows, repeated harvests, interpolation or replacement of missing values.

## Sources and transformations

1. Food and Agriculture Organization of the United Nations, [FAOSTAT QCL](https://www.fao.org/faostat/en/#data/QCL) and [Pesticides Use](https://www.fao.org/faostat/en/#data/RP), downloaded via the [bulk catalog](https://bulks-faostat.fao.org/production/datasets_E.json). Follow [FAO database terms](https://www.fao.org/contact-us/terms/db-terms-of-use/en/) including attribution and third-party restrictions. The filtering, joins, changes to names and units, and model results are project work. No agency endorsement is implied.
2. Direct yield figures with flag A and kg/ha were multiplied by 10 to give hg/ha. Divide hg/ha by 10,000 for tonnes/ha. No production-to-area calculation was needed. The 35 source-reported zero yields are retained. The pesticide join uses FAO area code and year, agricultural use element 5157, total item 1357 in tonnes. Across harvests 66,471 have official flag A and 18,855 have external-source flag X. Estimated and imputed flags were excluded. National totals repeat across different crops in a year.
3. [World Bank Country API](https://datahelpdesk.worldbank.org/knowledgebase/articles/898590-country-api-queries) supplies one reference coordinate per ISO3, usually the capital. Climate data were obtained from the NASA Langley Research Center POWER Project, [monthly API](https://power.larc.nasa.gov/docs/services/api/temporal/monthly/), MERRA-2 reanalysis, agricultural community. See [NASA acknowledgements](https://power.larc.nasa.gov/docs/acknowledgements/). Require matching coordinates and all twelve valid months. Sum PRECTOTCORR (mm/day) times calendar days by month, including leap years. Day-weight T2M (°C). Join these point proxies by ISO3 and calendar year, many harvests to one climate record. Annual reference-point reanalysis does not measure national cropland averages or field weather. The same modern reference point is used throughout. India's proxy is New Delhi. The annual inputs may only be known after harvest.

## Model validation

The saved 50-tree Random Forest uses Area, Item, Year, annual rainfall, national pesticide tonnes and mean temperature only. No yield, area harvested, production, target-derived features or identifiers enter the transformer beyond country and crop. Fit one-hot encoding and numeric scaling exclusively on 77,312 harvests from 1990–2020. Score the saved pipeline on 8,014 later harvests from 2021–2023 across 80 areas. Lesotho and Malaysia were unseen at training and are excluded from interactive selections. The model uses unknown-category handling in evaluation. India has no test observations. The score cannot establish performance for India or future seasons.

| Evaluation | n | R² | MAE (hg/ha) | RMSE (hg/ha) |
|---|---:|---:|---:|---:|
| Forest, full holdout | 8,014 | 0.8924 | 41,699.33 | 126,721.77 |
| Forest, paired rows | 7,558 | 0.9034 | 40,816.37 | 121,116.61 |
| Previous-year yield, paired rows | 7,558 | 0.9617 | 19,274.57 | 76,221.72 |

Previous-year yield performs better where available. This rolling benchmark looks up exactly the preceding year's observed yield for that country and crop, including earlier test years. It is evaluated separately from training. The remaining 456 test rows lack this comparison. Pooled scores mix crops with very different yield scales. [Full metrics and grouped impurity importance](verified.json).

All final yields and pesticide values were matched back to the downloaded archives. Tests recalculate climate joins, metrics and SHAP sums and check source hashes. See the README for commands.
