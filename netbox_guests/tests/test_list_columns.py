# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every list field shown in a list view joins its items instead of printing a Python list (no mocks)."""

from __future__ import annotations

from importlib import import_module
from typing import Any

_tables: Any = import_module("netbox_guests.tables")
_columns: Any = import_module("netbox.tables").columns
_TestCase: Any = import_module("django.test").SimpleTestCase


def list_tables() -> list[Any]:
    """Every name in the plugin's tables module, plus the tables it generates from a spec."""
    found: list[Any] = [getattr(_tables, name) for name in dir(_tables)]
    if hasattr(_tables, "TABLES"):
        found.extend(_tables.TABLES.values())
    return found


class ArrayColumnTest(_TestCase):
    def test_list_fields_use_an_array_column(self) -> None:
        checked = 0
        for table in list_tables():
            shown: Any = getattr(table, "base_columns", None)
            meta: Any = getattr(table, "_meta", None)
            model: Any = getattr(meta, "model", None)
            if not shown or model is None:
                continue
            for field in model._meta.concrete_fields:
                if field.get_internal_type() != "ArrayField" or field.name not in shown:
                    continue
                checked += 1
                with self.subTest(table=table.__name__, field=field.name):
                    self.assertIsInstance(shown[field.name], _columns.ArrayColumn)
                    self.assertIn([], shown[field.name].empty_values)
        self.assertGreater(checked, 0)
