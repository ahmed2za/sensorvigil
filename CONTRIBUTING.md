# Contributing

Thanks for your interest. Issues and pull requests are welcome.

## Before you open a pull request

Run the same checks CI runs:

```bash
cd backend
uv sync
uv run ruff check . ../simulator
uv run ruff format --check . ../simulator
uv run mypy
uv run pytest --cov            # fails below 90% coverage

cd ../frontend
npm ci
npm run typecheck
npm test
```

## Conventions

- **Commits** follow [Conventional Commits](https://www.conventionalcommits.org/):
  `feat(api): ...`, `fix(detector): ...`, `docs: ...`.
- **Layers:** the domain imports nothing from FastAPI, SQLAlchemy or paho.
  New infrastructure goes in `adapters/` behind a port in `domain/ports.py`.
- **Schema changes** need an Alembic migration. The app never calls `create_all`.
- **Decisions** that change the architecture get a short ADR in `docs/adr/`.
- **UI:** colour only for abnormal states, always paired with a shape or a
  word, and text contrast at WCAG AA or better.
