# Order-first workbench and seller-order-pair scope

ShopOps is used as an operations workbench, not as an explanatory report site. The first screen is therefore a capacity-constrained order queue; model health and business background sit in review pages so a user can decide which orders to inspect before reading caveats.

Seller evidence uses delivered order items as the unit of attribution. A seller is counted once per order it participates in, so multi-seller orders appear in each seller's history. This differs from the legacy main-seller quadrant report, which uses one representative seller per order. The workbench states the item-seller scope explicitly and does not add seller GMVs into a platform total.

## Consequences

- Seller counts and quadrant thresholds in the workbench can differ from the legacy main-seller report; both definitions must remain labelled.
- Order details are split by purchase date so opening a row loads only that day's JSON.
- Local triage status lives in browser storage and must never be presented as a production write-back or measured intervention effect.
