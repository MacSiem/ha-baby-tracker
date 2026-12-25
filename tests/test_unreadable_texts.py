"""A household member is told that a file cannot be read, without the administrator's steps."""

from __future__ import annotations

import ast
import pathlib
import unittest
from types import SimpleNamespace

SOURCE = pathlib.Path(__file__).resolve().parents[1] / "custom_components/ha_baby_tracker/websocket_api.py"

HOUSEHOLD = {
    ("diary", "damaged"): {
        "en": "The diary cannot be read. Ask a Home Assistant administrator to repair the file.",
        "pl": "Nie można odczytać dziennika. Poproś administratora Home Assistant o naprawę pliku."},
    ("access", "damaged"): {
        "en": "The access rules cannot be read. Ask a Home Assistant administrator to repair the file.",
        "pl": "Nie można odczytać zasad dostępu. Poproś administratora Home Assistant o naprawę pliku."},
    ("diary", "unreadable"): {
        "en": "The diary cannot be read. The card tries again by itself.",
        "pl": "Nie można odczytać dziennika. Karta sama spróbuje ponownie."},
    ("access", "unreadable"): {
        "en": "The access rules cannot be read. The card tries again by itself.",
        "pl": "Nie można odczytać zasad dostępu. Karta sama spróbuje ponownie."},
}


def told(what: str, reason: str, is_admin: bool) -> dict[str, str]:
    """Run the module's texts and _unreadable_children without Home Assistant."""
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    body = [node for node in tree.body
            if (isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id.startswith(("_WAY_OUT", "_CANNOT_READ", "_ASK", "UNREADABLE"))
                for t in node.targets))
            or (isinstance(node, ast.FunctionDef) and node.name == "_unreadable_children")]
    child = SimpleNamespace(disabled_by=None, title="QA")
    hass = SimpleNamespace(data={"d": {"u": {"one": (reason, what, {})}}},
                           config_entries=SimpleNamespace(async_get_entry=lambda entry_id: child))
    scope = {"DOMAIN": "d", "DATA_UNREADABLE": "u", "HomeAssistant": object, "Any": object,
             "may_read_child": lambda *args: True,
             "effective_feature_capabilities": lambda *args, **kwargs: {"panel": {"visible": True}}}
    future = ast.parse("from __future__ import annotations").body
    exec(compile(ast.Module(body=future + body, type_ignores=[]), str(SOURCE), "exec"), scope)
    user = SimpleNamespace(id="x", is_active=True, is_admin=is_admin)
    [item] = scope["_unreadable_children"](hass, user)
    return item["message"]


class UnreadableTextTests(unittest.TestCase):
    def test_household_is_not_given_the_steps_of_an_administrator(self) -> None:
        for (what, reason), expected in HOUSEHOLD.items():
            with self.subTest(what=what, reason=reason):
                self.assertEqual(told(what, reason, False), expected)

    def test_administrator_keeps_the_steps_and_the_name(self) -> None:
        for what, reason in HOUSEHOLD:
            with self.subTest(what=what, reason=reason):
                message = told(what, reason, True)
                self.assertIn(": QA.", message["en"])
                self.assertIn(": QA.", message["pl"])
                if reason == "damaged":
                    self.assertIn("Settings → System → Repairs", message["en"])
                    self.assertIn("Ustawienia → System → Problemy", message["pl"])
                else:
                    self.assertIn("check its permissions", message["en"])
                    self.assertIn("sprawdź jego uprawnienia", message["pl"])


if __name__ == "__main__":
    unittest.main()
