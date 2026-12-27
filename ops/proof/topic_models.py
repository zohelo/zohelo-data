"""Runs the models of the topics (warehouse/models/gold/topics) in memory, without dbt and without a store.

    from ops.proof.topic_models import Topics

    topics = Topics("2026-12-27")
    topics.put("topic", [{"topic_key": "inflation", "status": "active"}])
    topics.build("topic_daily")
    topics.rows("select heat from topic_daily")

The program text is made as dbt makes it, with ref, source, var, config, topics_setting (from the block `topics:` of
warehouse/warehouse.yaml) and topics_as_of. A table that a model asks for and that was not put is an error that names
it. asked holds the names a model asked for, settings what its config line says.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import duckdb
import jinja2
import pyarrow as pa
import yaml

ROOT = Path(__file__).resolve().parents[2]
MODELS = "warehouse/models/gold/topics"


class Topics:
    """A small warehouse for the day as_of ("2026-12-27", in Warsaw)."""

    def __init__(self, as_of: str) -> None:
        self.as_of = as_of
        self.connection = duckdb.connect()
        self.asked: dict[str, list[str]] = {}
        self.settings: dict[str, dict[str, Any]] = {}
        self.topics = yaml.safe_load((ROOT / "warehouse/warehouse.yaml").read_text(encoding="utf-8"))["topics"]

    def put(self, name: str, rows: list[dict[str, Any]] | pa.Table) -> None:
        """A table that the models read."""
        held = rows if isinstance(rows, pa.Table) else pa.Table.from_pylist(rows)
        self.connection.register("held", held)
        self.connection.execute(f'create or replace table "{name}" as select * from held')
        self.connection.unregister("held")

    def setting(self, path: str) -> Any:
        """topics_setting("weights.news")."""
        value: Any = self.topics
        for part in path.split("."):
            value = value[part]
        return value

    def text(self, model: str) -> str:
        """The program text of a model, ready to run."""
        asked = self.asked[model] = []
        said = self.settings[model] = {}

        def ref(name: str) -> str:
            asked.append(name)
            return f'"{name}"'

        def config(**named: Any) -> str:
            said.update(named)
            return ""

        given: dict[str, Callable[..., Any]] = {
            "ref": ref,
            "source": lambda _group, name: ref(name),
            "config": config,
            "var": lambda _name, usual=None: usual,
            "topics_setting": self.setting,
            "topics_as_of": lambda: f"date '{self.as_of}'",
        }
        program = (ROOT / MODELS / f"{model}.sql").read_text(encoding="utf-8")
        return jinja2.Environment(undefined=jinja2.StrictUndefined).from_string(program).render(**given)

    def build(self, *models: str) -> None:
        """Makes the tables, in this order."""
        for model in models:
            self.connection.execute(f'create or replace table "{model}" as {self.text(model)}')

    def rows(self, question: str) -> list[tuple[Any, ...]]:
        """The answer to a question."""
        return self.connection.execute(question).fetchall()
