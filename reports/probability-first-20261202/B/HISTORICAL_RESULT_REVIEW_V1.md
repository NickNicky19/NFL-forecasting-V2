# B independent result review of C’s probability-first historical study

**Scoped PASS on the published H1 arithmetic, selection and uncertainty. Keep the new products SHADOW.** On the same 485 known reception outcomes in 56 games, full-strength calibration reduced Brier from **0.268894 to 0.259951**. The constant 0.50 reference scored **0.250000**. The calibrated probability policy’s Under list went **30–17**, with one unresolved, versus the Website’s **36–9**, with three unresolved. Its original first-six Under tickets went **0/4** all-hit versus **1/4** for the Website. These results are retrospective, unclassified-line evidence from four exposed weeks with three different model versions across development. [C frozen forecast](https://github.com/NickNicky19/NFL-forecasting-NGS-C/tree/121de616ada5c0298e387044fd49f40118c9bc4d/reports/abc-championship/weekly-forecast-20261201/probability-first-v1/historical) · [B machine receipt and hashes](HISTORICAL_RESULT_REVIEW_V1.json)

## Exact result and transfer scope

| Reception product | Over W–L | Under W–L | Combined | Brier | Log loss |
|---|---:|---:|---:|---:|---:|
| Full raw | 205–179 | 61–40 | 266/485 | .268894 | .744450 |
| Full count-smoothed only | 205–179 | 61–40 | 266/485 | .268731 | .743917 |
| Full W8 intercept with raw fallback | 178–151 | 89–67 | 267/485 | .259951 | .720247 |
| Earlier direct binned check | 187–165 | 75–58 | 262/485 | .265057 | .730382 |
| Constant 0.50 | N/A | N/A | No directions at a tie | .250000 | .693147 |

C’s calibrated-minus-raw paired Brier difference was **−0.008943** with a 95% within-week game-cluster interval of **−0.013219 to −0.004277**. The differences in W9 to W12 were −.00708, −.01040, −.00711 and −.01062. Relative to the constant, calibration had **+.009951** higher Brier loss (interval −.003338 to +.023026). There were 55 direction disagreements, 28 favoring calibration and 27 favoring raw. The direction-rate change was +0.21 percentage points (interval −2.14 to +2.33). The exposure mask held 583 reception offers, 582 available, 485 known, 96 available with unknown grades and one available statistical DNP. One further unknown lacked support. On the 96 paired unknowns, allowing either binary outcome independently for each case but identically for both arms bounds the Brier difference at **−.018217 to −.000980**.

B checked the matching W6–7 residual multisets and five-bin direct control against earlier rows, the W8 support and objective derivative at each supplied intercept, and every W9–12 emitted tail against its frozen state and threshold. All nine supported intercepts were interior solutions; the largest absolute derivative was below 6.3 × 10⁻¹¹. The remaining 21 category/strength records return raw. B used the supplied intercepts, without another fit. The unidentified earlier model, W8 field-goal-identity model and W9–12 presence-strict-v2 form a transfer test on later-vintage evidence. The prospective v3 W14–18 cohort has zero original observations in these files.

## Full-strength probability direction by category

These are the calibrated-system arm’s own directions on the full external lane. “Unknown” includes the two unavailable residual predictions in the receiving categories. A cross-category ranking of observed rates would mix different outcome completeness and line difficulty.

| Category | Offered / available | Over W–L | Under W–L | Combined W–L / decided / hit | Unknown / DNP |
|---|---:|---:|---:|---:|---:|
| pass_yd | 112 / 112 | 39–40 | 16–15 | 55–55 / 110 / 50.0% | 2 / 0 |
| pass_td | 112 / 112 | 22–17 | 24–17 | 46–34 / 80 / 57.5% | 32 / 0 |
| pass_cmp | 111 / 111 | 44–49 | 10–6 | 54–55 / 109 / 49.5% | 2 / 0 |
| pass_att | 111 / 111 | 31–39 | 22–17 | 53–56 / 109 / 48.6% | 2 / 0 |
| pass_int | 101 / 101 | 57–8 | 1–1 | 58–9 / 67 / 86.6% | 34 / 0 |
| rush_yd | 290 / 290 | 36–40 | 83–103 | 119–143 / 262 / 45.4% | 28 / 0 |
| rush_att | 162 / 162 | 31–48 | 43–34 | 74–82 / 156 / 47.4% | 6 / 0 |
| rec | 583 / 582 | 178–151 | 89–67 | 267–218 / 485 / 55.1% | 97 / 1 |
| rec_yd | 587 / 586 | 219–160 | 54–50 | 273–210 / 483 / 56.5% | 103 / 1 |
| rush_rec_yd | 134 / 134 | 51–34 | 8–6 | 59–40 / 99 / 59.6% | 35 / 0 |
| anytime_td | N/A, separate YES-event contract | — | — | — | — |
| nick-chart-ppr-v1 | N/A, no qualified exact H1 offer | — | — | — | — |

Only receptions, receiving yards and rushing yards could calibrate. At full strength, receiving-yard Brier improved from .2626 to .2592 and rushing-yard Brier worsened from .2830 to .2941. The other seven categories returned the raw probabilities. The INT result has 34 unresolved offers among 101 and known zeros supplemented under selected-case evidence. Its high decided rate does not establish reliability on the missing cases. [All arm/category/week grades](https://github.com/NickNicky19/NFL-forecasting-NGS-C/blob/b4bfa05674f0180f52ffdd655f980d6519095f7c/reports/abc-championship/weekly-forecast-20261201/probability-first-v1/historical/H1-scores.json.gz)

## Own selections and first-six tickets

| Pre-slate policy | Over W–L (unknown / DNP) | Under W–L (unknown / DNP) | First six Under, all-hit weeks |
|---|---:|---:|---:|
| Website scaled gap | 24–18 (5 / 1) | 36–9 (3 / 0) | 1/4 |
| No adjustment probability | 27–15 (5 / 1) | 30–18 (0 / 0) | 1/4 |
| Half adjustment probability | 25–15 (7 / 1) | 33–14 (1 / 0) | 1/4 |
| Full adjustment probability | 24–17 (6 / 1) | 30–17 (1 / 0) | 0/4 |
| No adjustment, ranking only | 26–15 (6 / 1) | 31–16 (1 / 0) | 1/4 |
| Half adjustment, ranking only | 25–16 (6 / 1) | 33–14 (1 / 0) | 1/4 |
| Full adjustment, ranking only | 24–17 (6 / 1) | 29–18 (1 / 0) | 0/4 |

Every policy filled 12 slots per side in each of four pre-slate boards, or 48 each side. All 28 first-six records retain their original ordered legs. Whole-week matched-capacity intervals for full probability minus Website were −11.26 to +15.39 percentage points for Overs and −28.44 to −3.36 for Unders. The full lists shared 28 Over slots and 29 Under slots with Website. Each shared side on the same opportunity settled identically. Website margin abstained once on a full-probability Under selection. Preserve the own-list effect, same-case directions and fixed-eligibility ranking-only comparison separately. The four-week ticket frequencies are observed outcomes. The registered products supply marginal probabilities conditional on individual action. Joint-ticket probabilities and venue settlement remain unverified. [Exact weekly members](https://github.com/NickNicky19/NFL-forecasting-NGS-C/blob/b4bfa05674f0180f52ffdd655f980d6519095f7c/reports/abc-championship/weekly-forecast-20261201/probability-first-v1/historical/WEEKLY_MEMBERSHIPS.csv)

## Verification performed and remaining limits

1. **Freeze and identities.** B checked the seven code/account blobs at `d1ce1ebc`, the five actual pregrade bodies at `121de616`, their copies in grades `b4bfa056` and closeout `ca000fdb`. The Git parent chain and unchanged pregrade bytes agree. B checked all 2,303 immutable ordinals against the Website’s retained source fields and canonical outcome version. The estimation code restricts earlier training/calibration labels by week before consumption. The archive had already been exposed to research. Original-time price, historical label availability and bookmaker action remain unverified.
2. **Readiness findings resolved by the executable freeze.** C explicitly selected the W8-intercept-with-raw-fallback product for each strength and used each arm’s own numerical center for its ratio gate. Ranking-only retained Website’s original eligible side and reranked using that arm’s probability. These decisions appear in the code before forecast generation and before the new grade join. No post-score clarification or reranking is needed.
3. **Scores.** B independently recalculated 505 weekly/cumulative score panels, 340 stratum panels and 137 paired contrasts, including same-case direction disagreements, proper scores, unknown bounds, seeded 1,000 game-within-week confidence intervals and weekly/leave-one-week-out differences. All probability deciles reconciled, including empty and unknown cells. B checked the 56 ordered lists, 672 membership slots, 28 Under prefixes, selected-side bins, matched capacity, comparator directions and whole-week intervals. Independent calculations reproduced the reported H1 results within 10⁻¹⁰. These checks establish arithmetic on saved NFL outputs. They do not reproduce a football fit, original quote clock or true participation probability. [Independent checker](../../../tools/review_probability_first_results.py)
4. **Grades and publication labels.** Two W12 category views from one player-game have `participation=dnp` and derived `state=void`. The aggregate `void` column describes statistical DNPs. Venue-void counts remain unestablished. The distinction is recoverable in the outcome bytes and affects reporting language; neither view entered Brier, a loss or an Under win. The 3,830 earlier quoted line levels have unclassified tier. The main H1 result is a retrospective statistical comparison under each row’s played/settlement contract.
5. **H2.** B compared 14 weekly/cumulative public proper-score and availability records for C’s two native reception procedures against their published archive. Leaf had .248943 Brier over 578 settled cases. HGB had .258256 over 442. The two own-pool values have different denominators. Private H2 case membership and its paired interval were outside this public-row review. B’s separate completion-law output has its exact weekly-kickoff extension identity established in the earlier receipt. C/Website own its independent review. No H2 historical model or market reference supplied a certified same-origin H1 competitor.
6. **Operational disposition.** No new probability or selector qualifies for activation here. The Lab point/factor intake and independently demonstrated Brier-scale and availability-field differences are in B’s readiness review. B’s Thursday W13 common-origin status is still `NO_PACKET / NOT_YET_DUE`. The historical execution account was specific to C. B’s current source/query and identity commitments, opened weekly account, native horizon, durable recipient and deadline readback remain separate. [B readiness and Lab review](README.md#b-thursday-original-issuance)

B’s two result-verification processes used **7.126 CPU seconds and 7.085 elapsed seconds**. The total across the metered B readiness, Lab and result checks was **14.982 CPU seconds and 14.911 elapsed seconds**, including the two earlier stopped checks. Network, writing, coordination, publication and other unmetered overhead are outside those totals. B charged neither weekly production nor C’s execution account. C’s own fixture, forecast and grade processes and its separately charged overhead remain in its closeout. [C closeout](https://github.com/NickNicky19/NFL-forecasting-NGS-C/blob/ca000fdbb69e9bc2b8480c396b0c92b7d5030848/reports/abc-championship/weekly-forecast-20261201/probability-first-v1/historical/CLOSEOUT.json)
