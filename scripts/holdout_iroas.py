"""Estimate the incremental ROAS of Meta prospecting from the geo holdout, the figure quoted in section 6.4 of
results/summary.md. Free: it only reads data/warehouse.duckdb.

    uv run python scripts/holdout_iroas.py

A difference-in-differences: the 8 weeks of the holdout against the 8 weeks before it. Without the pause, the treated
regions are assumed to have changed in the same proportion as the control regions, in net sales and in spend.

    incremental ROAS = net sales lost in the treated regions / spend not made in the treated regions

Net sales follow the company definition (tier 2): valid orders of every source, without VAT and shipping, minus refunds.
It is a point estimate, without a confidence interval.
"""

from pathlib import Path

import duckdb

WAREHOUSE = Path(__file__).resolve().parent.parent / "data" / "warehouse.duckdb"
EXPERIMENT = "meta_geo_holdout"

# One row per group (treated or control) and period (before or during), the two periods of equal length.
SQL = """
WITH e AS (
  SELECT src_cd AS exp_src, string_split(trt_geos, ',') AS treated, string_split(ctl_geos, ',') AS control,
         start_dt, end_dt, start_dt - (end_dt - start_dt + 1)::INT AS before_dt
  FROM mkt_exp WHERE exp_id = ?),
g AS (
  SELECT geo_id, list_contains(treated, geo_cd) AS is_treated FROM dim_geo, e
  WHERE list_contains(treated, geo_cd) OR list_contains(control, geo_cd)),
refunds AS (SELECT ord_id, sum(rfnd_amt) / 1.23 AS rfnd_net FROM ord_rfnd GROUP BY ord_id),
sales AS (
  SELECT is_treated, o.ord_ts >= start_dt AS is_during,
         sum(o.gross_amt - o.tax_amt - o.ship_amt) - coalesce(sum(r.rfnd_net), 0) AS net_sales
  FROM ord_hdr o JOIN dim_cust c USING (cust_id) JOIN g ON g.geo_id = o.geo_id LEFT JOIN refunds r USING (ord_id), e
  WHERE o.ord_stat = 'S' AND c.cust_typ = 'B2C' AND o.ord_ts >= before_dt AND o.ord_ts < end_dt + 1
  GROUP BY ALL),
latest AS (
  SELECT * FROM fct_mkt_dly QUALIFY row_number() OVER (PARTITION BY dt, src_cd, geo_id ORDER BY load_ts DESC) = 1),
spend AS (
  SELECT is_treated, m.dt >= start_dt AS is_during, sum(m.cost) AS spend
  FROM latest m JOIN g ON g.geo_id = m.geo_id, e
  WHERE m.src_cd = exp_src AND m.dt BETWEEN before_dt AND end_dt
  GROUP BY ALL)
SELECT is_treated, is_during, net_sales::DOUBLE, coalesce(spend, 0)::DOUBLE
FROM sales LEFT JOIN spend USING (is_treated, is_during)
"""


def expected(values: dict) -> float:
    """What the treated regions would have reached during the holdout, had they changed like the control regions."""
    return values[True, False] * values[False, True] / values[False, False]


def main() -> None:
    if not WAREHOUSE.exists():
        raise SystemExit("No warehouse. Run: uv run ste fetch-data")
    with duckdb.connect(str(WAREHOUSE), read_only=True) as con:
        rows = con.execute(SQL, [EXPERIMENT]).fetchall()
    sales = {(treated, during): s for treated, during, s, _ in rows}
    spend = {(treated, during): s for treated, during, _, s in rows}

    for name, values in (("Net sales", sales), ("Meta prospecting spend", spend)):
        for treated in (True, False):
            print(f"{name}, {'treated' if treated else 'control'} regions: "
                  f"{values[treated, False]:,.0f} before, {values[treated, True]:,.0f} during")
    lost = expected(sales) - sales[True, True]
    saved = expected(spend) - spend[True, True]
    print(f"Net sales lost in the treated regions: {lost:,.0f}")
    print(f"Spend not made in the treated regions: {saved:,.0f}")
    print(f"Incremental ROAS: {lost / saved:.2f}")


if __name__ == "__main__":
    main()
