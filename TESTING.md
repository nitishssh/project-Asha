# Testing

Run the full backend test suite from the repository root:

```sh
python -m pip install -r backend/requirements.txt -r backend/requirements-schema-test.txt \
  -r backend/requirements-postgres.txt -r backend/requirements-whisper.txt
python -m pytest -q backend/tests
```

The optional storage and Whisper requirements are needed because the suite
also tests those providers.

Backend CI runs this suite on pull requests, merge queues, and pushes to
`main`.

Run the mock connector schema suite from the repository root with Python 3.12:

```sh
python -m pip install -r backend/requirements-schema-test.txt
python -m pytest -q backend/tests/test_mock_schemas.py
```

The suite checks the Draft 2020-12 schema, validates the documented fixtures, and rejects incomplete or misleading simulation receipts. GitHub Actions runs the same suite on pull requests and pushes to `main`.

The suite also calls the mock adapter for both connectors and all three simulation outcomes. It validates each emitted receipt against the schema and checks that separate calls generate different request IDs.
