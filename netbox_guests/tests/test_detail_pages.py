# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every detail view resolves a template, and every model's fields render as detail rows.

The same in every netbox-* plugin, like ``detail.py``: a view that would 500 with
TemplateDoesNotExist, or a model whose fields detail_rows cannot read, fails here without a
database.
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from types import ModuleType, SimpleNamespace
from typing import Any

from django.contrib.auth.models import Group
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.template.loader import select_template
from django.test import RequestFactory, SimpleTestCase
from extras.models import JournalEntry
from netbox.views import generic

PACKAGE: str = __name__.split(".")[0]
detail: ModuleType = importlib.import_module(f"{PACKAGE}.detail")


def _view_modules() -> list[ModuleType]:
    views = importlib.import_module(f"{PACKAGE}.views")
    if not hasattr(views, "__path__"):
        return [views]
    names = [f"{views.__name__}.{m.name}" for m in pkgutil.iter_modules(views.__path__)]
    return [views, *(importlib.import_module(name) for name in names)]


def _detail_views() -> list[type[generic.ObjectView]]:
    found: dict[str, type[generic.ObjectView]] = {}
    for module in _view_modules():
        for _, cls in inspect.getmembers(module, inspect.isclass):
            # A base class such as GenericDetailView has no queryset: only concrete views count.
            if not issubclass(cls, generic.ObjectView) or getattr(cls, "queryset", None) is None:
                continue
            if cls.__module__.startswith(PACKAGE + "."):
                found[f"{cls.__module__}.{cls.__qualname__}"] = cls
    return list(found.values())


class DetailPageTest(SimpleTestCase):
    def test_every_detail_view_resolves_a_template(self) -> None:
        views = _detail_views()
        self.assertTrue(views)
        for view in views:
            with self.subTest(view=view.__name__):
                name = view().get_template_name()
                names: list[str] = [name] if isinstance(name, str) else list(name)
                select_template(names)

    def test_every_model_lists_its_fields(self) -> None:
        for view in _detail_views():
            model = view.queryset.model
            with self.subTest(model=model.__name__):
                rows = detail.detail_rows(model())
                self.assertTrue(all(set(row) == {"label", "kind", "value"} for row in rows))

    def test_labels_keep_initialisms_in_capitals(self) -> None:
        for name, label in (
            ("dns provider", "DNS provider"),
            ("max size mb", "Max size MB"),
            ("openbao path", "OpenBao path"),
            ("innodb buffer pool size", "InnoDB buffer pool size"),
            ("kv cache quant", "KV cache quant"),
            ("SSL mode", "SSL mode"),
            ("capital letter", "Capital letter"),
        ):
            with self.subTest(name=name):
                self.assertEqual(detail.field_label(name), label)


def _row_for(field: models.Field[Any, Any], name: str, value: object) -> dict[str, object]:
    """``detail._field_row`` for a stand-alone field named ``name`` on an object holding ``value``."""
    field.set_attributes_from_name(name)
    return detail._field_row(SimpleNamespace(**{name: value}), field)


class DetailRowTest(SimpleTestCase):
    def test_json_text_is_empty_for_nothing_and_sorted_json_otherwise(self) -> None:
        empties: tuple[object, ...] = (None, {}, [])
        for empty in empties:
            with self.subTest(value=empty):
                self.assertIsNone(detail._json_text(empty))
        self.assertEqual(detail._json_text({"b": 1, "a": [2]}), '{\n  "a": [\n    2\n  ],\n  "b": 1\n}')

    def test_array_field_row_lists_every_item_as_text(self) -> None:
        field = ArrayField(models.CharField(max_length=10), verbose_name="allowed ports")
        self.assertEqual(
            _row_for(field, "ports", [80, "443"]),
            {"label": "Allowed ports", "kind": "list", "value": ["80", "443"]},
        )
        self.assertEqual(_row_for(field, "ports", None)["value"], [])

    def test_json_field_row_is_preformatted_json_or_empty(self) -> None:
        field = models.JSONField(verbose_name="extra data")
        row = _row_for(field, "extra", {"k": "v"})
        self.assertEqual((row["label"], row["kind"], row["value"]), ("Extra data", "json", '{\n  "k": "v"\n}'))
        self.assertIsNone(_row_for(field, "extra", {})["value"])

    def test_text_and_plain_rows_turn_empty_strings_into_none(self) -> None:
        self.assertEqual(_row_for(models.TextField(), "notes", "")["value"], None)
        self.assertEqual(_row_for(models.TextField(), "notes", "hi"), {"label": "Notes", "kind": "text", "value": "hi"})
        self.assertEqual(_row_for(models.CharField(max_length=5), "code", "")["value"], None)
        self.assertEqual(_row_for(models.IntegerField(), "count", 0), {"label": "Count", "kind": "plain", "value": 0})

    def test_bool_row_keeps_the_value(self) -> None:
        self.assertEqual(_row_for(models.BooleanField(), "enabled", False)["kind"], "bool")
        self.assertIs(_row_for(models.BooleanField(), "enabled", False)["value"], False)

    def test_generic_foreign_key_is_one_object_row_without_its_parts(self) -> None:
        rows = {str(row["label"]): row for row in detail.detail_rows(JournalEntry())}
        self.assertEqual(rows["Assigned object"], {"label": "Assigned object", "kind": "object", "value": None})
        self.assertNotIn("Assigned object type", rows)
        self.assertNotIn("Assigned object id", rows)
        self.assertNotIn("Comments", rows)

    def test_many_to_many_of_an_unsaved_instance_is_an_empty_objects_row(self) -> None:
        rows = {str(row["label"]): row for row in detail.detail_rows(Group())}
        self.assertEqual(rows["Permissions"], {"label": "Permissions", "kind": "objects", "value": []})


class GenericDetailViewTest(SimpleTestCase):
    def test_a_view_template_name_wins_over_the_model_templates(self) -> None:
        view = detail.GenericDetailView()
        view.template_name = "example/own.html"
        self.assertEqual(view.get_template_name(), "example/own.html")

    def test_extra_context_has_the_rows_and_whether_the_model_has_comments(self) -> None:
        request = RequestFactory().get("/")
        view = detail.GenericDetailView()
        entry = JournalEntry()
        context = view.get_extra_context(request, entry)
        self.assertEqual(context["detail_rows"], detail.detail_rows(entry))
        self.assertIs(context["detail_has_comments"], True)
        self.assertIs(view.get_extra_context(request, Group())["detail_has_comments"], False)
