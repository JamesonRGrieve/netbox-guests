# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every list opens on a link to the row's own record (screen walk W9, card 593).

A column that links a related object (a device, a pool, a catalog) does not count: a row whose only links lead to its
parents can be opened only through Edit or the hidden ID column. Byte-identical in every plugin with tables.
"""

from __future__ import annotations

import importlib
import inspect
from types import ModuleType
from typing import Any, cast

from django.core.exceptions import FieldDoesNotExist
from django.test import SimpleTestCase
from netbox.tables import NetBoxTable

PACKAGE: str = __name__.split(".")[0]
tables: ModuleType = importlib.import_module(f"{PACKAGE}.tables")


def _module_values() -> list[tuple[Any, bool]]:
    """Every value in the tables module, and the values of its dicts, each with whether it came from a dict.

    Some plugins build their tables with ``type()`` into a dict. NetBoxTable's metaclass then names its own module as
    the class's ``__module__``, so a table from one of the plugin's dicts counts as the plugin's whatever it says.
    """
    found: list[tuple[Any, bool]] = []
    for value in vars(tables).values():
        if isinstance(value, dict):
            found.extend((item, True) for item in cast("dict[Any, Any]", value).values())
        else:
            found.append((value, False))
    return found


def _lists() -> list[type[NetBoxTable]]:
    found: list[type[NetBoxTable]] = []
    for value, from_dict in _module_values():
        if inspect.isclass(value) and issubclass(value, NetBoxTable):
            meta: Any = getattr(value, "_meta", None)
            own = from_dict or value.__module__.startswith(PACKAGE)
            if own and meta is not None and meta.model is not None and value not in found:
                found.append(value)
    return found


def _is_relation(model: Any, path: str) -> bool:
    try:
        field: Any = model._meta.get_field(path.split("__")[0].split(".")[0])
    except FieldDoesNotExist:
        return False
    return bool(field.is_relation)


def links_its_row(table: Any, name: str) -> bool:
    """The column ``name`` of ``table`` links each row to the row's own record."""
    column: Any = table.base_columns.get(name)
    if column is None or getattr(column, "link", None) is None:
        return False
    path = str(column.accessor) if column.accessor else name
    meta: Any = table._meta
    return not _is_relation(meta.model, path)


class ListRowLinkTest(SimpleTestCase):
    def test_the_package_has_lists(self) -> None:
        self.assertTrue(_lists(), f"no NetBoxTable with a model in {PACKAGE}.tables")

    def test_every_list_links_each_row_to_itself(self) -> None:
        for table in _lists():
            options: Any = table.Meta  # default_columns is NetBox's, so django-tables2's _meta doesn't carry it
            with self.subTest(table=table.__name__):
                defaults = list(getattr(options, "default_columns", None) or getattr(options, "fields", None) or ())
                self.assertTrue(
                    any(links_its_row(table, name) for name in defaults),
                    f"{table.__name__}: no default column links the row itself ({defaults})",
                )
