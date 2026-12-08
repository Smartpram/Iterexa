# Migration and Database Posture

Iterexa MVP is repository-and-file based and does not currently require a database or schema migration framework.

## Current persistent state

- Trajectory JSON files
- Audit JSONL files
- Model run manifest JSON files
- Quality reports JSON files
- Local CI/CD workflow configuration

## Future database migration rules

If a persistent database is introduced, use the following implementation gate:

1. Add an explicit migration directory and migration tool.
2. Make migrations forward-only and reviewed in CI.
3. Keep every migration reversible when operational rollback is required.
4. Run migrations explicitly before application startup.
5. Validate audit/manifest compatibility in migration tests.
6. Back up state and rehearse rollback for production schemas.

No migration file is currently needed because the MVP does not own database state.
