# Independent review of the revised W6–12 outcomes

B reconciled the full 8,664-case population from the Lab’s published controls and independently checked a 177-offer witness across four named games. Seven additional numeric outcomes were verified zeros and 14 additional views had explicit statistical DNP evidence. All 146 original known outcomes in the witness agreed with the final player boxes. Ten cases remain unresolved. The complete private Lab crosswalk has yet to be independently verified. [Reviewed Lab result](https://github.com/NickNicky19/NFL-matchup-context-lab/blob/8b0589ee442bb1a5448af6788f2134fa4bc4b6a1/reports/outcome-repairs.json) · [B’s opened sources and calculations](LAB_OUTCOME_WITNESS_V1.json)

| 2026 W6–12 category | Literal offers | Original known | Positive offense | Expanded known | Statistical DNP | Unknown |
|---|---:|---:|---:|---:|---:|---:|
| pass_att | 201 | 195 | 195 | 195 | 1 | 5 |
| pass_cmp | 201 | 193 | 195 | 195 | 1 | 5 |
| pass_int | 201 | 139 | 195 | 195 | 1 | 5 |
| pass_td | 201 | 145 | 195 | 195 | 1 | 5 |
| pass_yd | 201 | 193 | 195 | 195 | 1 | 5 |
| rec | 2350 | 1339 | 1762 | 1848 | 4 | 498 |
| rec_yd | 2350 | 1326 | 1762 | 1848 | 4 | 498 |
| rush_att | 642 | 430 | 477 | 524 | 1 | 117 |
| rush_rec_yd | 1474 | 371 | 1169 | 1245 | 4 | 225 |
| rush_yd | 843 | 594 | 672 | 719 | 2 | 122 |

The first revision added 1,892 numeric outcomes including 1,241 zeros. The next added 342 including 341 zeros and 17 statistical DNP views. Of those 342 numeric outcomes, 338 concerned nonoffensive-only appearances. B checked the code path requiring literal zero offensive snaps, positive defensive or special-teams snaps and compatible box/credited values. B’s four games supply independent numerical evidence for offensive appearances only. Combined yards require both components. The remaining 1,485 cases comprise 1,417 missing exact boxes, 54 without an unambiguous event/roster, 12 unresolved stable identities and two unresolved appearances.

B verified a reporting ambiguity in the published ordinary direction counts. A strict point tie enters the same “unresolved” bucket as a missing actual. Twenty-eight, 32 and 36 rows with known actuals enter that bucket under no, half and full strength. Original case identities and numerical grades stay intact. The positive-offense and subsequent nonoffensive follow-ups have different participation contracts. Each probability owner must declare which appearances qualify before grading. The full usable any-TD offensive-component pairs increase from 22 to 3,797 of 4,646, with 729 affirmative events. Exact bookmaker settlement remains outside this scope. Zero of 4,646 have every exact chart component. [Grading implementation](https://github.com/NickNicky19/NFL-matchup-context-lab/blob/8b0589ee442bb1a5448af6788f2134fa4bc4b6a1/lab/outcome_repairs_impact.py)

The private witness freezes player/event, market, line, origin, book and selected side. B independently verified seven additional numeric cases (one passing-INT zero, two passing-TD zeros, two reception zeros and two receiving-yard zeros) and 14 statistical DNP category views across four players. B bound a literal final box field and event-specific positive offensive snaps for all seven numeric additions. The four nonappearances were supported by the named team account, final recap, stable ID, opponent and absence of contrary workload. The eight newly opened sources were later versions. The exact snap-count body reopened with its registered digest. Three other original locked asset IDs returned HTTP 404. The private evidence preserves every provenance limitation. Unavailable or missing component rows received no synthetic zero.

B regraded the supported subset of the original v1/v2 probability rows and ordered lists without changing forecasts, probabilities, calibration or entries. Original and sensitivity grades coexist. The C review route has the private scientific artifact identification. Full revised probabilities require the Lab’s permitted row-level crosswalk on the frozen offer keys. Different support and later observations preclude claiming a live record. [C coordination](https://github.com/NickNicky19/NFL-forecasting-NGS-C/pull/65#issuecomment-7390984818)

## Measured value and B product compatibility

B reconciled 78 published workload-versus-provider comparisons from seven weekly partitions, using each comparison’s matched count. All 26 distinct role/category/method groups had higher MAE than the best of literal provider, saved half strength and saved full strength on that group’s own cases. The strongest provider arm is a descriptive reference. The provider horizons and later-vintage workload reconstructions differ. [Lab workload study](https://github.com/NickNicky19/NFL-matchup-context-lab/blob/8b0589ee442bb1a5448af6788f2134fa4bc4b6a1/reports/workload-study.md)

| Role and challenger | Matched | Challenger MAE | Best matched provider MAE |
|---|---:|---:|---:|
| QB passing_yards, volume-times-rate-v1 | 163 | 63.689 | 53.150 |
| RB rushing_yards, volume-times-rate-v1 | 347 | 24.548 | 24.084 |
| WR receptions, volume-times-rate-v1 | 520 | 1.602 | 1.478 |
| WR receiving_yards, volume-times-rate-v1 | 517 | 26.730 | 24.650 |
| TE receptions, volume-times-rate-v1 | 311 | 1.493 | 1.419 |
| TE receiving_yards, volume-times-rate-v1 | 309 | 18.656 | 17.305 |
| TE receptions, snap-times-usage-v1 | 316 | 1.450 | 1.406 |
| WR receptions, snap-times-usage-v1 | 522 | 1.554 | 1.480 |
| RB carries, snap-times-usage-v1 | 352 | 4.189 | 3.946 |
| QB attempts, snap-times-usage-v1 | 162 | 7.780 | 6.647 |

The Lab’s earlier volume-times-rate receiving estimate also worsened MAE versus its own player mean by 0.624 yards over 4,473 WR cases and 0.665 over 2,236 TE cases. Opponent-residual adjustment improved QB passing-yard MAE by 0.870 against a player mean on 838 cases; WR yards improved by 0.023 on 3,226 and TE yards worsened by 0.281 on 1,175. Player-level shrinkage improved Brier against role prevalence at all ten registered fixed thresholds. These are numerical and statistical-threshold comparisons with distinct controls. The same-data comparative advantage against B’s native saved laws remains unestablished.

- B’s H-RECENT lower median consumes earlier appearance-conditioned, signed receiving yards at its existing time boundary. Lab defensive rankings, snap projections, target rates or comparable-player weights would change the frozen product. The historical cutoff, target semantics and player/position pooling must be matched before proposing a successor.
- D2 Leaf already adds opponent-position exposure, rate, shrinkage, support and age to 20 player-history inputs. C02 Leaf and the absolute-loss HGB have their own exact feature contracts. Passing attempts, passing yards, passing TDs, INTs, rushing attempts/yards, receptions and combined yards all retain their exact training and update policies. A renamed defensive rank cannot replace a trained input column. [Executed D1/D2 comparison](../../continuation-20261030c/qualified-defense-information-v1/README.md)
- For B’s FTN B2 completion count law, preserve the charting denominator, earlier-generated attempt exposure, B0 fallback and exact conditional count law. The strong same-event references include B2 and the separately registered direct GLM. Opponent-adjusted snap usage would require a chronological new information block. The closest opportunity-v1 joint test lost probability quality. [B opportunity results](../../information-skill-follow-through-01/B/opportunity-v1/README.md)
- The smallest new B question for C to consider is whether earlier QB snaps multiplied by a partially pooled pass-attempts-per-snap rate explains residual attempt-volume error beyond the C02 Leaf control and opportunity-v1. Measure incremental value on the same actual offers and keep conversion fixed initially. The snap-only replacement lost to saved full Classic in the Lab on 162 QB attempt outcomes. Proposed only. No training or execution allocation opened.
- Anytime TD retains its established rushing/receiving event; nonoffensive-only participation and bookmaker action need explicit support. Exact chart PPR remains incomplete. Neither can inherit numerical-yardage performance.

At the reviewed Lab head the named tactical, saved-law and role-peer protocols were present; corresponding new result bodies were absent from the inspected main tree. The newly witnessed W13 ordinary-play FTN correction is a distinct Lab-issued research forecast. B did not use it as a Thursday player query or as evidence of a matchups/peer accuracy gain. [Tactical protocol](https://github.com/NickNicky19/NFL-matchup-context-lab/blob/8b0589ee442bb1a5448af6788f2134fa4bc4b6a1/docs/registrations/tactical-matchups-v1.json) · [Role-peer protocol](https://github.com/NickNicky19/NFL-matchup-context-lab/blob/8b0589ee442bb1a5448af6788f2134fa4bc4b6a1/docs/registrations/role-peer-control-v1.json) · [FTN witness](https://github.com/NickNicky19/NFL-matchup-context-lab/blob/8b0589ee442bb1a5448af6788f2134fa4bc4b6a1/docs/receipts/play-distribution-2026-w13-ftn-correction.json)
