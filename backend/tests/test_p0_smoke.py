import ast
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import inspect

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="masteryos_p0_", ignore_cleanup_errors=True)
_TEST_DB_PATH = Path(_TEST_DB_DIR.name) / "p0_test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH.as_posix()}"

from google import genai  # noqa: E402, F401
from app.core.config import settings  # noqa: E402
from app.db.base import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


def _extract_migrated_schema(migrations_dir: Path) -> dict[str, set[str]]:
    """Parse op.create_table and op.add_column calls across Alembic migrations."""
    tables: dict[str, set[str]] = {}
    for migration_path in sorted(migrations_dir.glob("*.py")):
        tree = ast.parse(migration_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "op"
            ):
                continue
            if (
                node.func.attr == "create_table"
                and node.args
                and isinstance(node.args[0], ast.Constant)
            ):
                table_name = node.args[0].value
                cols = set()
                for arg in node.args[1:]:
                    if (
                        isinstance(arg, ast.Call)
                        and isinstance(arg.func, ast.Attribute)
                        and isinstance(arg.func.value, ast.Name)
                        and arg.func.value.id == "sa"
                        and arg.func.attr == "Column"
                        and arg.args
                        and isinstance(arg.args[0], ast.Constant)
                    ):
                        cols.add(arg.args[0].value)
                tables[table_name] = cols
            elif (
                node.func.attr == "add_column"
                and len(node.args) >= 2
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[1], ast.Call)
                and node.args[1].args
                and isinstance(node.args[1].args[0], ast.Constant)
            ):
                table_name = node.args[0].value
                col_name = node.args[1].args[0].value
                tables.setdefault(table_name, set()).add(col_name)
    return tables


def test_p0_sqlite_schema_and_api_boot(monkeypatch):
    """Verify SQLite initialization, seeding, REST decide/reflect flow, and google-genai import."""
    assert "p0_test.db" in str(engine.url), f"Expected isolated test DB, got {engine.url}"

    class _FakeModels:
        def generate_content(self, **kwargs):
            schema = kwargs["config"].response_schema
            if schema.__name__ == "_GeminiTutorOutput":
                return SimpleNamespace(
                    text=json.dumps(
                        {
                            "tutor_message": "Good point on validation. What risk still remains if communication is delayed?",
                            "targeted_hint": "Think about stakeholder visibility during a 15-minute slip.",
                            "scaffolding_level": 1,
                            "response_classification": "correct_understanding",
                            "understanding_progressing": True,
                            "evidence_quote": "communicate the concrete security risk",
                        }
                    )
                )
            return SimpleNamespace(
                text=json.dumps(
                    {
                        "correctness_assessment": "correct",
                        "identified_misconception": "No misconception detected",
                        "reasoning_explanation": "Learner prioritized mandatory security validation over press pressure.",
                        "confidence": 0.91,
                        "uncertainty_reason": None,
                        "evidence_quote": "Mandatory security validation gates may never be bypassed",
                        "socratic_hint": "How would you communicate a 15-minute slip to an anxious stakeholder?",
                    }
                )
            )

    class _FakeClient:
        def __init__(self, **kwargs):
            self.models = _FakeModels()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unit-test-fake-key")
    monkeypatch.setattr(genai, "Client", _FakeClient)

    with TestClient(app) as client:
        health_res = client.get("/health")
        assert health_res.status_code == 200
        assert health_res.json()["status"] == "healthy"

        scenarios_res = client.get("/api/scenarios/1")
        assert scenarios_res.status_code == 200
        scenario = scenarios_res.json()
        assert scenario["scenario_id"] == 1
        assert scenario["difficulty"] == 2
        assert "Zero-Trust Launch Governance Standard" in scenario["learning_material"]
        assert "expected_answer" not in scenario
        assert len(scenario["branches"]) == 3

        decide_res = client.post(
            "/api/scenarios/1/decide",
            json={
                "learner_id": 1,
                "branch_id": 2,
                "time_spent_seconds": 10.5,
                "hints_used": "",
                "cognitive_load_signal": "moderate",
                "reflection_text": "Security validation cannot be skipped for deadlines.",
            },
        )
        assert decide_res.status_code == 200
        decide_data = decide_res.json()
        assert decide_data["is_optimal"] is True
        assert decide_data["diagnosis"]["correctness_assessment"] == "correct"
        assert decide_data["mastery_status"]["attempts"] >= 1
        assert decide_data["mastery_status"]["mastery_state"] == "Developing"
        assert decide_data["mastery_status"]["mastery_achieved"] is False

        reflect_res = client.post(
            "/api/scenarios/1/reflect",
            json={
                "learner_id": 1,
                "reflection_text": "Security validation prevents downstream incidents.",
                "previous_branch_id": 2,
            },
        )
        assert reflect_res.status_code == 200
        assert reflect_res.json()["status"] == "reflection_recorded"
        assert reflect_res.json()["reassessment_unlocked"] is True

    inspector = inspect(engine)
    db_tables = set(inspector.get_table_names())
    assert set(Base.metadata.tables.keys()).issubset(db_tables)
    scenario_db_cols = {c["name"] for c in inspector.get_columns("scenarios")}
    assert {"difficulty", "learning_material", "expected_answer"}.issubset(scenario_db_cols)
    engine.dispose()


def test_alembic_migrations_match_sqlalchemy_models():
    """Verify cumulative Alembic migrations and SQLAlchemy ORM models share identical tables and columns."""
    migrations_dir = BACKEND_DIR / "alembic" / "versions"
    migration_tables = _extract_migrated_schema(migrations_dir)
    orm_tables = {
        name: {col.name for col in table.columns}
        for name, table in Base.metadata.tables.items()
    }

    assert set(migration_tables.keys()) == set(orm_tables.keys())
    for table_name, mig_cols in migration_tables.items():
        assert mig_cols == orm_tables[table_name], (
            f"Column mismatch on table '{table_name}': "
            f"migration={sorted(mig_cols)}, orm={sorted(orm_tables[table_name])}"
        )
