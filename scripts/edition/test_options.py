"""Les options passées aux programmes existent. Le 29 décembre 2026, « --timeout » avait été retirée d'un programme que GitHub appelait encore
avec : l'édition du lendemain n'a pas pu être préparée, et le décryptage qui l'attendait non plus."""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROGRAMMES = [p for p in (ROOT / "scripts").rglob("*.py") if not p.name.startswith("test_")]


def options(texte: str) -> tuple[set[str], set[str], bool]:
    """(options déclarées, attributs args.x utilisés, le programme lit-il ses options avec argparse)"""
    arbre = ast.parse(texte)
    noms, dests = set(), set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "add_argument":
            libelles = [a.value for a in n.args if isinstance(a, ast.Constant)]
            noms |= set(libelles)
            dest = next((k.value.value for k in n.keywords if k.arg == "dest"), None)
            longs = [x for x in libelles if x.startswith("--")] or libelles
            dests.add(dest or (longs[0].lstrip("-").replace("-", "_") if longs else ""))
    return noms, dests, "ArgumentParser" in texte


class OptionsTest(unittest.TestCase):
    def test_les_workflows_n_utilisent_que_des_options_connues(self):
        par_nom = {}
        for p in PROGRAMMES:
            par_nom.setdefault(p.name, []).append(p)
        for w in (ROOT / ".github" / "workflows").glob("*.yml"):
            texte = re.sub(r"\\\n\s*", " ", w.read_text(encoding="utf-8"))
            for m in re.finditer(r"python3? (?:-\w )?(?:[\w./-]*/)?(\w+\.py)([^\n|&;>]*)", texte):
                for p in par_nom.get(m.group(1), []):
                    source = p.read_text(encoding="utf-8")
                    if "ArgumentParser" not in source:          # sans argparse, une option inconnue est ignorée
                        continue
                    for opt in re.findall(r"(?<![\w-])--[a-z][\w-]*", m.group(2)):
                        self.assertTrue(re.search(rf"[\"']{re.escape(opt)}[\"'=]", source), f"{w.name} : {p.name} ne connaît pas {opt}")

    def test_chaque_option_lue_est_declaree(self):
        for p in PROGRAMMES:
            texte = p.read_text(encoding="utf-8")
            noms, dests, analyse = options(texte)
            if not analyse or "set_defaults" in texte or "add_subparsers" in texte:
                continue
            for fn in ast.walk(ast.parse(texte)):
                if isinstance(fn, ast.Assign) and isinstance(fn.targets[0], ast.Name) and isinstance(fn.value, ast.Call) \
                        and getattr(fn.value.func, "attr", "") == "parse_args":
                    var = fn.targets[0].id
                    lus = {n.attr for n in ast.walk(ast.parse(texte)) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == var}
                    self.assertFalse(lus - dests, f"{p.name} lit une option jamais déclarée")


if __name__ == "__main__":
    unittest.main()
