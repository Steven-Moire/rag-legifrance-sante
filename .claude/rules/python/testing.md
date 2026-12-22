---
paths:
  - "**/*.py"
  - "**/*.pyi"
---
# Python Testing

> This file extends [common/testing.md](../common/testing.md) with Python specific content.

## Framework

Use **pytest** as the testing framework.

## Coverage

```bash
pytest --cov=src --cov-report=term-missing
```

## Test Organization

Use `pytest.mark` for test categorization:

```python
import pytest

@pytest.mark.unit
def test_calculate_total():
    ...

@pytest.mark.integration
def test_database_connection():
    ...
```

## Heavy ML dependencies in CI (optional-dependency pattern)

A service that imports `torch`/`sentence-transformers`/`dvc` etc. doesn't need
the real package installed in CI if every call to it is mocked in tests — only
local dev needs the real thing. Installing it anyway just to satisfy an import
can turn a 2-minute CI install into 10+ minutes for zero test coverage benefit.

**Decision rule** — exclude a heavy dependency from the CI install when:
- it's never imported in Python during CI (called via subprocess/binary instead), **or**
- it's imported but every call to it is mocked in tests

Keep it if it's imported AND actually exercised by a test — there's no way
around installing it then.

**Pattern**, once a dependency qualifies for exclusion:

```toml
# pyproject.toml — split base deps from the heavy optional one
[project]
dependencies = ["fastapi>=0.111.0", "uvicorn[standard]>=0.29.0"]

[project.optional-dependencies]
inference = ["sentence-transformers>=2.7.0"]  # pulls torch (~800MB)
```

```
# dev-requirements.txt — CI installs this, never requirements.txt directly
# sentence-transformers excluded on purpose: mocked in tests, pulls torch (~800MB).
# Full local install: pip install -r requirements.txt
pytest>=8.0.0
pytest-cov>=5.0.0
ruff>=0.4.0
```

```python
# test — mock the lazy import via sys.modules, not the object after import
mock_st = MagicMock()
mock_st.SentenceTransformer.return_value = MagicMock()
with patch.dict(sys.modules, {"sentence_transformers": mock_st}):
    from myservice.embeddings import build_embeddings
    # ... test build_embeddings, which imports sentence_transformers lazily
```

```yaml
# CI lint step — the package genuinely isn't installed, tell pylint that's expected
- name: Lint
  run: pylint --disable=import-error --fail-under=7 src/
```

Same pattern applies to any binary-driven dependency (e.g. `dvc`, called via
subprocess, never imported in Python) — exclude it from CI's install entirely,
no mock needed since nothing imports it.

## Reference

See skill: `python-testing` for detailed pytest patterns and fixtures.
