# KPI definitions

All figures are for one London business date, for the group or one location. The code is in
`backend/app/services/metrics.py`.

| KPI | Formula | Source |
| --- | --- | --- |
| Net revenue | Gross sales - discounts - refunds, excluding tax and tips | Toast |
| Guest covers | Sum of covers on completed orders | Toast |
| Average spend per guest | Net revenue / guest covers | Toast |
| Average order value | Net revenue / completed orders | Toast |
| Food and beverage share | Food or beverage sales / gross sales | Toast |
| Revenue growth | (Current - prior) / prior x 100, against the same weekday last week | Toast |
| Expected covers | Sum of party sizes, excluding cancelled bookings | OpenTable, Resy |
| No-show rate | No-shows / (seated + no-shows) | OpenTable, Resy |
| Cancellation rate | Cancelled / all bookings | OpenTable, Resy |
| ROAS | Attributed revenue / ad spend | Google Ads, Meta Ads |
| Cost per click | Ad spend / clicks | Google Ads, Meta Ads |

## Rules

- **N/A, not zero.** Missing data or a zero denominator gives N/A (`null` in the API).
- **Group rates are recalculated from totals.** They are never an average of the locations'
  rates, which would give a quiet site the same weight as a busy one.
- **Two kinds of covers.** Guest covers come from the till and show who ate. Expected covers
  come from bookings and show who is due. They are never added together.
- **Refunds count on the day of the original order**, even if refunded later.
- **Attributed revenue is not income.** It is what the ad platforms credit to their
  campaigns, and is kept apart from till revenue. The mock platforms report a daily total
  and do not state an attribution window; a real integration would need to record it.
- **Booking sources** show how guests booked (website, phone, partner, walk-in, Resy app),
  not which provider sent the record.

## Alerts

| Alert | Fires when | Severity |
| --- | --- | --- |
| Revenue decline | Net revenue is more than 15% below the same weekday last week | Critical |
| High no-show rate | More than 5% | Warning |
| Marketing inefficiency | ROAS is below 2.0 | Warning |
| Reservation pressure | Expected covers for lunch or dinner exceed capacity | Warning |
| Integration failure | A sync fails after its retries | Critical |

A value exactly on a threshold does not fire. Each alert is stored once per rule, location
(or provider) and date. Running the date again updates the value and keeps the
acknowledgement.
