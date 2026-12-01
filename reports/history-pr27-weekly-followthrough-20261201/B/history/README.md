# B independent PR #27 history-repair disposition

**PASS within the executed technical scope.** The feature-history adapter is implemented at requested head `3375803feac7fe05341140e11594e76e9319086d` and landed successor `420fb9d390a1c84d11ed5a67d027d75fcf031117`. This supersedes B’s earlier “implementation undelivered” finding for the older `ab10cbe` head. It establishes no forecasting gain or delivered/served-v3 claim.

B executed **21 new adapter regression tests and 34 independent assertions**, including the two actual retained W4 zero observations through the new admission and both history paths. Both zeros reached target history and the peer-history view; native source/file/in-memory bytes stayed unchanged, and a post-cutoff version of one real observation remained unknown. Actual bounded production functions were compiled from the pinned source for these checks; no full builder or network worker ran. The old 44-case sensitivity, 86-case grading and completed masks were reused, not repeated.

| Boundary | Scoped finding |
|---|---|
| Admission | Exact metric/event/identity/period/value binding; prior-week and source/availability cutoff gates; selected-case source corpus remains partial |
| Target history/fallback | Same derived prior-week rows reach `build_history` and explicit `forecast_base` / `forecast_base_source`; no division of rounded forecasts |
| Peer history | Same derived rows reach `Matchups`, including matchup actuals and other-known-game means |
| Participation | Native played evidence or qualified positive official attempts; no zero-created `gp`, snaps, position or other components |
| Conflicts/deduplication | Known native values retain precedence and remain usable; a contradictory supplement is rejected and annotated. Passing-counter conflict also rejects the supplement. Conflicting historical peer roles are withheld from the peer role population. Equal positives corroborate once, without adding player-games |
| Native preservation | Deep-copy effective view; exact pre-refresh byte encoding retained before ordinary refresh; write-once collisions checked |
| Versioning | New v3 model/feature identity, alpha1 and V17 source policy; six checked engine hashes and unchanged grader bytes agree |
| Original-time/predictive/served claims | NOT_ESTABLISHED / NOT_TESTED / NOT_CHECKED |

[Executed assertions](NEW_ADAPTER_ASSERTIONS_V1.json) · [Full disposition and source references](PR27_REVIEW_V1.json) · [Exact source-body commitments](CODE_READBACK_V1.json).

Production integration is explicit: `build.run(history_admission_version=VERSION)` obtains independently revalidated source observations, reconciles a separate view, applies historical membership and supplies that same view to target history and peer matchup construction. The old `verified_int_outcomes()` source validator remains unchanged and grading-only; its grade-map return is not inserted into features. B compared its actual bytes to the previously checked version.

Source availability is conservatively anchored to exact-body first-proven December1 reopenings. Changed membership bytes receive the new observation time; late contradictory records cannot change an earlier eligible view. Those owner-local anchor timestamps were examined as a declared contract, not independently authenticated first-publication clocks. November observations are not backdated into W4–9. Historical membership remains **reported reconstruction**, with proxy/unknown fallbacks; neither full league coverage nor an authentic original cohort is claimed.

Website’s published population metadata separately reports native proxy, values-only and event-membership counts. B did not rerun that full population, all 88 new-loader rows, 63 source bodies, source identity bios or 1,684 formula queries. The 48-zero corpus remains partial selected-case evidence. The prior exact 44-case zero-only sensitivity is still valid for its fixed inputs; it does not turn a later membership change into the same experiment.

The landed release changes the source/input version from presence-v2 to verified-history-v3, preserving old source pins, caches, original forecasts and grades. It is a technical correction, not a new accuracy competition. Actual hosted writer execution, current v3 forecasts, server proof, served values/labels/expiry/fallback and controlled rollback still need their own observable receipts. No new M3, strength, confidence or Top Picks activation follows. Boolean ANY_TD, full touchdown count, legacy PPR and exact chart PPR remain separate contracts.

**Charges:** 14 metadata/code/report GETs; 12 actual body commitments, with one profile response containing metadata only. Two previously retained W4 source bodies were reused locally. The scoped independent worker used **0.305706534 CPU / 0.306177536 controlled-wall seconds**; retrieval/preparation/assistant/reporting overhead is incompletely metered. No fit, new forecast, canonical regrade, external source collection, peer write or closed-account transfer occurred.

[Website repair source](https://github.com/NickNicky19/nicks-expert-nfl-picks/tree/420fb9d390a1c84d11ed5a67d027d75fcf031117/docs/verified-history-repair-v1) · [Actual new adapter](https://github.com/NickNicky19/nicks-expert-nfl-picks/blob/420fb9d390a1c84d11ed5a67d027d75fcf031117/pull/history_admission_v1.py).

Conflict semantics are deliberately narrower than dropping every disputed native row. `CONFLICT_NATIVE_KNOWN` preserves the existing native statistic in the derived view and records the rejected supplemental value. `CONFLICT_MATCHING_PASSING_COUNTERS` preserves native fields and withholds the supplement pending identity review. The adapter does not independently invalidate or rewrite native inputs. Membership conflicts withhold the historical peer role in `Matchups`/defense ranks; target history still follows its declared native played/stat contract. These are explicit precedence policies, not proof that a contradictory native value is correct. The supplied corpus owner reports zero such native-value conflicts; B checked the policy with fixtures, not a new whole-population conflict census.
