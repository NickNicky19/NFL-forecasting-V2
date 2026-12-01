# B applied execution-ledger migration

**Applied and verified.** Exactly 20 legacy records lacked recorded run IDs. They include publication/lifecycle milestones and failed-worker accounting; their contents were not dismissed as “no execution.” B moved only those exact, documentary-bound lines into a versioned lifecycle lane, preserving every byte and source ordering in an independently reopened original snapshot. All **616 existing recorded IDs remain byte-identical**, and no old record received an invented ID.

The original 417,296-byte/636-line ledger, 20 raw lifecycle lines and full documentary allowlist remain owner-local/private and in original local Git history. This is not a claim of public delivery or offhost durability. Twelve records already mirror the request-event stream; those mirrors are not extra runs or charges. The two projected lanes reconstruct every original byte.

The existing `validate_checkpoint.py` was **unchanged**. Its full validation now passes: 32,231 JSON files, 5,408 grid cells and 103 request records. The migration verifier separately passed preservation and strict current-ID checks. Eight synthetic tests cover stale inputs, unknown missing-ID records, changed documentary evidence/guard, duplicate or empty IDs, backup aliasing and original reconstruction. They add no NFL evidence.

[Reviewed commitments and actual disposition](PUBLIC_MIGRATION_DISPOSITION_V1.json) · [Migration tool](../../../../tools/migrate_execution_lifecycle_v1.py) · [Tests](../../../../tests/test_execution_lifecycle_migration.py).

This resolves the actual local schema guard. It does not authorize a future numerical run, open an account or qualify current source/model bytes. New unknown malformed records still fail; there is no blanket exception or guard relaxation. Full historical rows/allowlist are deliberately excluded from the public handoff.
