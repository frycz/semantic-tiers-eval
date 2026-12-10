-- Tier 0: the warehouse schema and nothing else, as `duckdb_tables()` reports it.

CREATE TABLE cal_fsc(cal_dt DATE, fsc_yr SMALLINT, fsc_qtr SMALLINT, fsc_prd SMALLINT, fsc_wk SMALLINT, wk_start_dt DATE, dow SMALLINT);

CREATE TABLE dim_cust(cust_id VARCHAR, cust_typ VARCHAR, reg_ts TIMESTAMP, home_geo_id SMALLINT, acq_src_cd SMALLINT);

CREATE TABLE dim_geo(geo_id SMALLINT, geo_cd VARCHAR, pop_cnt BIGINT, terr_cd VARCHAR);

CREATE TABLE dim_src(src_cd SMALLINT, src_nm VARCHAR, src_typ VARCHAR, is_actv BOOLEAN);

CREATE TABLE dim_terr(terr_cd VARCHAR, terr_nm VARCHAR);

CREATE TABLE eml_cmp(cmp_id VARCHAR, snd_dt DATE, rcpt_cnt BIGINT, open_cnt BIGINT, clk_cnt BIGINT);

CREATE TABLE eml_sub(cust_id VARCHAR, sub_ts TIMESTAMP_S, unsub_ts TIMESTAMP_S);

CREATE TABLE fct_mkt_dly(dt DATE, src_cd SMALLINT, geo_id SMALLINT, "cost" DOUBLE, impr BIGINT, clk BIGINT, pltf_conv BIGINT, pltf_conv_val DOUBLE, load_ts TIMESTAMP);

CREATE TABLE fct_web_sess(dt DATE, geo_id SMALLINT, src_cd SMALLINT, sess_cnt BIGINT);

CREATE TABLE map_geo_terr(geo_id SMALLINT, terr_cd VARCHAR, eff_from DATE, eff_to DATE);

CREATE TABLE mkt_chg_log(chg_dt DATE, src_cd SMALLINT, geo_scope VARCHAR, chg_typ VARCHAR, old_val DOUBLE, new_val DOUBLE);

CREATE TABLE mkt_exp(exp_id VARCHAR, exp_design VARCHAR, src_cd SMALLINT, trt_geos VARCHAR, ctl_geos VARCHAR, start_dt DATE, end_dt DATE);

CREATE TABLE ord_hdr(ord_id VARCHAR, cust_id VARCHAR, ord_ts TIMESTAMP, geo_id SMALLINT, ord_stat VARCHAR, src_cd SMALLINT, gross_amt DECIMAL(12,2), tax_amt DECIMAL(12,2), ship_amt DECIMAL(12,2), rev_amt DECIMAL(12,2), frst_ord_flg BOOLEAN);

CREATE TABLE ord_rfnd(rfnd_id VARCHAR, ord_id VARCHAR, rfnd_dt DATE, rfnd_amt DECIMAL(12,2), rsn_cd VARCHAR);
