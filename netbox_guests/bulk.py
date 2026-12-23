# SPDX-License-Identifier: AGPL-3.0-or-later
"""Import from a file and edit many at once, built from each model's own fields.

Byte-identical in every plugin with models; netbox-services holds the reference copy, and a change lands there
first (plugin map rule 31), with ``tests/test_bulk_pages.py``. A plugin ends its ``urls.py`` with
``urlpatterns += bulk_for_lists(urlpatterns)``: every ``<name>_list`` route gets ``<slug>/import/`` and
``<slug>/edit/``, named ``<name>_bulk_import`` and ``<name>_bulk_edit``, and NetBox's list view then shows its Import
and Edit Selected buttons.

- **Import** takes every field a person can edit. A link to another record is given by that record's name, its slug,
  or its number when it has neither; a link to a record type as ``app_label.model``. A file with an ``id`` column
  updates those records instead of adding new ones (NetBox's own import does that).
- **Edit Selected** leaves out what can't be the same on many records: names, slugs, unique fields, secret
  references, generic links, JSON and lists. A field that may be empty can be cleared.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from django import forms
from django.contrib.contenttypes.models import ContentType
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.forms import SimpleArrayField
from django.db import models
from django.urls import URLResolver, path
from netbox.forms import NetBoxModelBulkEditForm, NetBoxModelImportForm
from netbox.views.generic import BulkEditView, BulkImportView
from utilities.forms.fields import (
    CSVChoiceField,
    CSVContentTypeField,
    CSVModelChoiceField,
    CSVModelMultipleChoiceField,
    DynamicModelChoiceField,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from django.urls import URLPattern

# Fields NetBox fills itself or handles in its base forms (tags, custom fields, owner group).
_MANAGED = frozenset({"id", "created", "last_updated", "custom_field_data", "tags", "owner_group"})
# Fields that name or identify one record, so many records never share a value.
_IDENTIFYING = frozenset({"name", "slug"})
# Name endings of fields that hold a secret's location, which no two records share.
_SECRET_ENDINGS = ("_ref", "_secret", "secret_path")
# Lookups tried in order for a link given in a file.
_LOOKUPS = ("name", "slug")


def link_lookup(model: type[models.Model]) -> str:
    """The field a file names a linked record by: its name, its slug, or its number."""
    own = {f.name for f in model._meta.get_fields()}
    return next((name for name in _LOOKUPS if name in own), "pk")


def editable_fields(model: type[models.Model]) -> list[models.Field[Any, Any]]:
    """The model's own fields a person can set, in the model's order."""
    return [
        f
        for f in model._meta.get_fields()
        if isinstance(f, models.Field) and f.editable and not f.auto_created and f.name not in _MANAGED
    ]


def _required(field: models.Field[Any, Any]) -> bool:
    return not field.blank and not field.has_default()


def csv_field(field: models.Field[Any, Any]) -> forms.Field | None:
    """A file column for a field that NetBox's model form can't read from text, or None to let it build one."""
    label = field.verbose_name
    if isinstance(field, models.ForeignKey):
        related = cast("type[models.Model]", field.related_model)
        if related is ContentType:
            return CSVContentTypeField(queryset=ContentType.objects.all(), required=_required(field), label=label)
        return CSVModelChoiceField(
            queryset=related._default_manager.all(),
            to_field_name=link_lookup(related),
            required=_required(field),
            label=label,
        )
    if isinstance(field, models.ManyToManyField):
        related = cast("type[models.Model]", field.related_model)
        return CSVModelMultipleChoiceField(
            queryset=related._default_manager.all(), to_field_name=link_lookup(related), required=False, label=label
        )
    if field.choices:
        return CSVChoiceField(choices=field.choices, required=_required(field), label=label)
    if isinstance(field, ArrayField):
        base = cast("models.Field[Any, Any]", field.base_field)
        return SimpleArrayField(base.formfield(), required=_required(field), label=label)
    return None


def import_form(model: type[models.Model]) -> type[NetBoxModelImportForm]:
    """NetBox's import form for the model, with a column for each field a person can set."""
    fields = editable_fields(model)
    attrs: dict[str, Any] = {}
    for f in fields:
        if (col := csv_field(f)) is not None:
            attrs[f.name] = col
    meta = type("Meta", (), {"model": model, "fields": (*(f.name for f in fields), "tags")})
    return cast(
        "type[NetBoxModelImportForm]",
        type(f"{model.__name__}ImportForm", (NetBoxModelImportForm,), {**attrs, "Meta": meta}),
    )


def _unique(field: Any) -> bool:
    return bool(field.unique)


def bulk_field(field: models.Field[Any, Any]) -> forms.Field | None:
    """A field for Edit Selected, or None when one value can't fit many records."""
    if field.name in _IDENTIFYING or _unique(field) or isinstance(field, (models.JSONField, ArrayField)):
        return None
    if field.name.endswith(_SECRET_ENDINGS):
        return None
    label = field.verbose_name
    if isinstance(field, models.ForeignKey):
        related = cast("type[models.Model]", field.related_model)
        if related is ContentType:
            return None
        return DynamicModelChoiceField(queryset=related._default_manager.all(), required=False, label=label)
    if isinstance(field, models.ManyToManyField):
        return None
    if isinstance(field, models.BooleanField):
        return forms.NullBooleanField(required=False, label=label)
    if field.choices:
        choices = cast("Iterable[tuple[Any, Any]]", field.choices)
        return forms.ChoiceField(choices=[("", "---------"), *choices], required=False, label=label)
    return cast("forms.Field | None", field.formfield(required=False))


def bulk_edit_form(model: type[models.Model]) -> type[NetBoxModelBulkEditForm]:
    """NetBox's Edit Selected form for the model. Fields that may be empty can be cleared."""
    attrs: dict[str, Any] = {}
    nullable: list[str] = []
    for f in editable_fields(model):
        if (col := bulk_field(f)) is None:
            continue
        attrs[f.name] = col
        if f.null or (f.blank and isinstance(f, (models.CharField, models.TextField))):
            nullable.append(f.name)
    return cast(
        "type[NetBoxModelBulkEditForm]",
        type(
            f"{model.__name__}BulkEditForm",
            (NetBoxModelBulkEditForm,),
            {**attrs, "model": model, "nullable_fields": tuple(nullable)},
        ),
    )


def bulk_urls(model: type[models.Model], slug: str, name: str, table: Any, filterset: Any) -> list[URLPattern]:
    """The Import and Edit Selected pages of one model, under the same slug as its list."""
    queryset = model._default_manager.all()
    importer = type(
        f"{model.__name__}BulkImportView", (BulkImportView,), {"queryset": queryset, "model_form": import_form(model)}
    )
    editor = type(
        f"{model.__name__}BulkEditView",
        (BulkEditView,),
        {"queryset": queryset, "filterset": filterset, "table": table, "form": bulk_edit_form(model)},
    )
    return [
        path(f"{slug}/import/", cast("type[BulkImportView]", importer).as_view(), name=f"{name}_bulk_import"),
        path(f"{slug}/edit/", cast("type[BulkEditView]", editor).as_view(), name=f"{name}_bulk_edit"),
    ]


def bulk_for_lists(patterns: Sequence[Any], prefix: str = "") -> list[URLPattern]:
    """Import and Edit Selected for every ``<name>_list`` route in ``patterns`` (included ones too), at its path."""
    found: list[URLPattern] = []
    for p in patterns:
        if isinstance(p, URLResolver):
            found += bulk_for_lists(p.url_patterns, prefix + str(p.pattern))
        elif str(p.name).endswith("_list"):
            view: Any = p.callback.view_class
            slug = (prefix + str(p.pattern)).rstrip("/")
            found += bulk_urls(view.queryset.model, slug, p.name[: -len("_list")], view.table, view.filterset)
    return found
