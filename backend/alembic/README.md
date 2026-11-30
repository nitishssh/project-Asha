# Pilot migrations

The current demo does not run migrations automatically. For a pilot database:

```sh
DATABASE_URL=postgresql+asyncpg://asha:password@localhost:5432/asha \
  python -m alembic -c backend/alembic.ini upgrade head
```

The initial revision mirrors the existing supervisor SQLite tables. Endpoint
cutover remains a separate step after dual-backend contract tests pass.
