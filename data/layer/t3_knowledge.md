# Tier 3: what the team knows

What the analysts and marketers carry in their heads: incidents, reporting rules, history and the limits of the data. None of it can be read from the tables.

## Reporting rules

Incident days are left out of official channel figures. When an incident below makes a series unreliable, the official figure for any period containing it is computed without the incident days, in both numerator and denominator. A tracking incident on an ad platform removes those days from that platform's pROAS, platform conversions and CPA. A site tag incident removes those days from every last-click figure: last-click Net Sales, ROAS, Channel CAC and the unattributed share, with spend for the same days removed too. Company totals such as Net Sales, Orders and Marketing Spend keep every day, because orders and spend were recorded correctly.

Attributed figures are not compared across the consent change of 4 May 2026. A fall in last-click or platform numbers that starts that week is a measurement change, not a performance change.

ROAS and pROAS are attributed figures. Nobody in the company uses them as incremental returns, and a question about incremental return, lift or what a channel caused cannot be answered from the warehouse alone. Incremental figures come from experiments in mkt_exp or from the marketing mix model.

## Incidents

Meta pixel outage, 12 to 15 May 2025. Meta's conversion tracking recorded about 15 percent of conversions for both Meta prospecting and Meta retargeting. Orders and spend were unaffected. It was a measurement incident, not a performance drop.

Site analytics tag outage, 22 to 24 July 2025. The site tag recorded about 10 percent of sessions and attributions, so sessions fell and most orders came through with src_cd 0. Orders themselves were unaffected.

Google generic search budget cap, 3 to 11 November 2025. The account hit its budget cap and delivered about 55 percent of planned spend. Nobody planned it, so it is not in mkt_chg_log.

Competitor entry in Google generic search, from 19 January 2026. A competitor entered the generic search auction and cost per click rose about 60 percent and stayed there. Spend did not change, so clicks and conversions fell. It is permanent, not a blip, and it was a market change, not one of ours.

Consent change, from 4 May 2026. The cookie consent rate fell from about 85 percent to about 60 percent. Last-click attribution lost signal and the unattributed share of orders rose. Platforms began adding modelled conversions to make up for the lost tracking. No channel's real effect changed.

Spend reload, 30 March to 12 April 2026. The first load of those days was preliminary. The platforms were reloaded on 20 April 2026 and both loads are in fct_mkt_dly.

## Promotions and pricing

Spring promotion, 9 to 18 March 2026. Site-wide, so demand rose across every channel at once and every platform reported better results. No channel caused it.

Q4 price premium, from 1 October to 1 January each year, on every channel. Logged as PRCE rows in mkt_chg_log.

## Experiments

Meta prospecting geo holdout, 29 June to 23 August 2026. Meta prospecting was paused in 10 randomly chosen treated regions and the spend was not moved elsewhere. Its result, not ROAS, is the company's estimate of what Meta prospecting causes.

Brand search pause, 5 October to 29 November 2026. Brand search was paused in one whole sales territory, the one whose territory manager volunteered. It was not randomised, and that territory had been growing faster than the rest, so a simple before and after comparison overstates what brand search lost.

## History

The 2026 replatforming went live in January 2026. rev_amt was deprecated with it, and the old "revenue" reports that used it included shipping.

QA has run load tests against production since 5 January 2026, with QA accounts placing real-looking orders in region R01. Staff buy through EMP accounts at a discount. Neither is a customer.

The sales territories were reorganised on 2 February 2026, at the start of fiscal 2026, and four regions changed territory. Territory figures before that date use the old territories.

The affiliate source, aff_net, was set up for a programme that never launched.
