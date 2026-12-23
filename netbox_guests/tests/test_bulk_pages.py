# SPDX-License-Identifier: AGPL-3.0-or-later
"""Import and Edit Selected (``bulk.py``): every list has both pages, and each kind of field gets the right column.

Byte-identical in every plugin with models, like ``bulk.py``. The field checks use stand-alone fields and NetBox's own
models, so every branch of ``bulk.py`` runs whatever fields the plugin's models happen to have.
"""

from __future__ import annotations

import importlib
from types import ModuleType
from typing import Any

from dcim.models import Site
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.forms import SimpleArrayField
from django.db import models
from django.test import TestCase
from django.urls import URLPattern, URLResolver, include, path, reverse
from utilities.forms.fields import (
    CSVChoiceField,
    CSVContentTypeField,
    CSVModelChoiceField,
    CSVModelMultipleChoiceField,
    DynamicModelChoiceField,
)

PACKAGE: str = __name__.split(".")[0]
bulk: ModuleType = importlib.import_module(f"{PACKAGE}.bulk")
urls: ModuleType = importlib.import_module(f"{PACKAGE}.urls")


def _field(field: models.Field[Any, Any], name: str) -> models.Field[Any, Any]:
    field.set_attributes_from_name(name)
    return field


def _lists(patterns: Any = None) -> list[URLPattern]:
    """Every ``<name>_list`` route, those inside an ``include()`` too (host and floorplan have only those)."""
    found: list[URLPattern] = []
    for p in urls.urlpatterns if patterns is None else patterns:
        if isinstance(p, URLResolver):
            found += _lists(p.url_patterns)
        elif str(p.name).endswith("_list"):
            found.append(p)
    return found


CT_LINK = _field(models.ForeignKey(ContentType, on_delete=models.CASCADE), "object_type")
GROUP_LINK = _field(models.ForeignKey(Group, on_delete=models.CASCADE, blank=True, null=True), "group")
GROUPS = _field(models.ManyToManyField(Group, blank=True), "groups")
KIND = _field(models.CharField(max_length=10, choices=[("a", "A")]), "kind")
PORTS = _field(ArrayField(models.PositiveIntegerField()), "ports")
NOTE = _field(models.CharField(max_length=10, blank=True), "note")
ENABLED = _field(models.BooleanField(default=True), "enabled")
NAME = _field(models.CharField(max_length=10), "name")
SECRET = _field(models.CharField(max_length=10), "db_secret")
DATA = _field(models.JSONField(default=dict), "data")


class BulkPagesTest(TestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_user(username="admin", is_superuser=True)
        self.client.force_login(user)

    def test_every_list_has_an_import_and_an_edit_page(self) -> None:
        lists = [str(p.name)[: -len("_list")] for p in _lists()]
        for name in lists:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(f"plugins:{PACKAGE}:{name}_bulk_import")).status_code, 200)
                self.assertEqual(self.client.post(reverse(f"plugins:{PACKAGE}:{name}_bulk_edit")).status_code, 302)


class BulkFormsTest(TestCase):
    def test_a_file_column_per_kind_of_field(self) -> None:
        self.assertIsInstance(bulk.csv_field(CT_LINK), CSVContentTypeField)
        link = bulk.csv_field(GROUP_LINK)
        self.assertIsInstance(link, CSVModelChoiceField)
        self.assertEqual(link.to_field_name, "name")
        self.assertIsInstance(bulk.csv_field(GROUPS), CSVModelMultipleChoiceField)
        self.assertIsInstance(bulk.csv_field(KIND), CSVChoiceField)
        self.assertIsInstance(bulk.csv_field(PORTS), SimpleArrayField)
        self.assertIsNone(bulk.csv_field(NOTE))

    def test_edit_selected_leaves_out_what_many_records_cannot_share(self) -> None:
        for field in (NAME, PORTS, DATA, SECRET, CT_LINK, GROUPS):
            with self.subTest(field=field.name):
                self.assertIsNone(bulk.bulk_field(field))
        self.assertIsInstance(bulk.bulk_field(GROUP_LINK), DynamicModelChoiceField)
        self.assertIsInstance(bulk.bulk_field(ENABLED), forms.NullBooleanField)
        self.assertIsInstance(bulk.bulk_field(KIND), forms.ChoiceField)
        self.assertIsInstance(bulk.bulk_field(NOTE), forms.CharField)

    def test_a_linked_record_is_named_by_its_name_else_its_number(self) -> None:
        self.assertEqual(bulk.link_lookup(Group), "name")
        self.assertEqual(bulk.link_lookup(ContentType), "pk")

    def test_whole_forms_for_a_model(self) -> None:
        importer = bulk.import_form(Site).base_fields
        self.assertIsInstance(importer["region"], CSVModelChoiceField)
        self.assertIn("description", importer)
        editor = bulk.bulk_edit_form(Site)
        self.assertNotIn("name", editor.base_fields)
        self.assertIn("region", editor.nullable_fields)
        self.assertNotIn("status", editor.nullable_fields)

    def test_lists_inside_an_include_get_pages_at_their_path(self) -> None:
        first = _lists()[0]
        other = path("x/", first.callback, name="other")
        nested = [path("nested/", include([path("", first.callback, name="thing_list"), other]))]
        self.assertEqual([p.name for p in _lists(nested)], ["thing_list"])
        found = bulk.bulk_for_lists(nested)
        self.assertEqual(
            [(str(p.pattern), p.name) for p in found],
            [("nested/import/", "thing_bulk_import"), ("nested/edit/", "thing_bulk_edit")],
        )
