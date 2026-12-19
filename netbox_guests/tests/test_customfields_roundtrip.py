# SPDX-License-Identifier: AGPL-3.0-or-later
"""install() and uninstall() on the migrated test DB: re-running install changes nothing, uninstall removes
everything the plugin owns, and install then puts it all back (no mocks)."""

from __future__ import annotations

from importlib import import_module
from typing import Any

from netbox_guests.customfields import CHOICE_SETS

_SPECS: Any = import_module("netbox_guests.customfields").SPECS
_install: Any = import_module("netbox_guests.customfields").install
_uninstall: Any = import_module("netbox_guests.customfields").uninstall
_apps: Any = import_module("django.apps").apps
_TestCase: Any = import_module("django.test").TestCase
_extras: Any = import_module("extras.models")


def _owned() -> tuple[int, int]:
    names = [spec["name"] for spec in _SPECS]
    fields = _extras.CustomField.objects.filter(name__in=names).count()
    choice_sets = _extras.CustomFieldChoiceSet.objects.filter(name__in=list(CHOICE_SETS)).count()
    return fields, choice_sets


class CustomFieldRoundTripTest(_TestCase):
    def test_install_is_idempotent_and_reversible(self) -> None:
        expected = (len(_SPECS), len(CHOICE_SETS))
        _install(_apps)
        self.assertEqual(_owned(), expected)
        _uninstall(_apps)
        self.assertEqual(_owned(), (0, 0))
        _install(_apps)
        self.assertEqual(_owned(), expected)
        for spec in _SPECS:
            with self.subTest(field=spec["name"]):
                field = _extras.CustomField.objects.get(name=spec["name"])
                attached = {(kind.app_label, kind.model) for kind in field.object_types.all()}
                self.assertEqual(attached, set(spec["objects"]))
