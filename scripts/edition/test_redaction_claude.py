import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import generate_daily_edition as g
import redaction_claude as r


def flux(part, texte="OK"):
    return [{"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {"seven_day": {"utilization": part}, "five_hour": {"utilization": 0.0}}}},
            {"type": "result", "result": texte, "usage": {"input_tokens": 5, "output_tokens": 7}}]


class T(unittest.TestCase):
    def setUp(self):
        r._ferme[0] = False

    def test_claude_ecrit(self):
        with mock.patch.dict("os.environ", {"CLAUDE_CODE_OAUTH_TOKEN": "x"}), mock.patch.object(r.rc, "claude", side_effect=[flux(0.1), flux(0.1, '```json\n{"h1": "Titre"}\n```')]) as c, \
                mock.patch.object(g, "call_openrouter") as secours:
            contenu, usage = g.ecrire_edition("p", "m", "c")
        self.assertEqual((contenu, usage["cost"]), ({"h1": "Titre"}, 0))
        secours.assert_not_called()
        self.assertEqual((c.call_args_list[1].args[1], r.rc.MODELE), ("sonnet", "opus"))      # l'un écrit, l'autre vérifie

    def test_forfait_entame_ou_jeton_refuse(self):
        for effet in ([flux(0.95)], RuntimeError("401")):
            r._ferme[0] = False
            with mock.patch.dict("os.environ", {"CLAUDE_CODE_OAUTH_TOKEN": "x"}), mock.patch.object(r.rc, "claude", side_effect=effet) as c, \
                    mock.patch.object(g, "call_openrouter", return_value=({}, {})) as secours:
                g.ecrire_edition("p", "m", "c")
                g.ecrire_edition("p", "m", "c")
            self.assertEqual((c.call_count, secours.call_count), (1, 2))      # Claude n'est pas rappelé après un refus

    def test_titres_par_sonnet_puis_secours(self):
        rep = '{"items": [{"id": "x"}]}'
        with mock.patch.dict("os.environ", {"CLAUDE_CODE_OAUTH_TOKEN": "x"}), \
                mock.patch.object(r.rc, "claude", side_effect=[flux(0.1), flux(0.1, rep), flux(0.1, "illisible"), flux(0.95, rep)]) as c:
            secours = mock.Mock(return_value="gemini")
            appel = r.pour_titres(secours, lambda *_: None)
            self.assertEqual([appel("p") for _ in range(5)], [{"items": [{"id": "x"}]}, "gemini", {"items": [{"id": "x"}]}, "gemini", "gemini"])
            self.assertEqual((c.call_count, c.call_args_list[1].args[1]), (4, "sonnet"))      # réserve atteinte en route : plus aucun appel

    def test_titres_forfait_entame_panne_ou_sans_jeton(self):
        for jeton, effet, appels in (("x", [flux(0.95)], 1), ("x", RuntimeError("401"), 1), ("x", FileNotFoundError(), 1), ("", None, 0)):
            lignes = []
            with mock.patch.dict("os.environ", {"CLAUDE_CODE_OAUTH_TOKEN": jeton}), mock.patch.object(r.rc, "claude", side_effect=effet) as c:
                appel = r.pour_titres(lambda p: "gemini", lignes.append)
                self.assertEqual((appel("p"), appel("p"), c.call_count), ("gemini", "gemini", appels))
            self.assertNotRegex(" ".join(lignes), r"\d+ ?%")      # journal public : jamais la part restante

    def test_sans_jeton(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(r.ecrire("p"))

    def test_decryptage(self):
        import decryptage as d
        sujet, faits = {"titre": "t"}, [{"id": 1, "fait": "f"}]
        article = {"titre": "T", "sections": [{"intertitre": "i"}]}
        import json
        with mock.patch.dict("os.environ", {"CLAUDE_CODE_OAUTH_TOKEN": "x"}), mock.patch.object(d, "demander", return_value={"titre": "secours"}) as secours, \
                mock.patch.object(r.rc, "claude", side_effect=[flux(0.1), flux(0.1, json.dumps(article)), flux(0.1), flux(0.1, "illisible")]) as c:
            journal = []
            self.assertEqual(d.rediger(sujet, faits, "k", journal, [], claude=True), article)
            self.assertEqual(journal[0]["cout"], 0)
            self.assertIn("FAITS et les REPÈRES", c.call_args_list[1].args[0])
            self.assertEqual(c.call_args_list[1].args[1], "sonnet")
            self.assertEqual(d.rediger(sujet, faits, "k", journal, [], claude=True), {"titre": "secours"})      # réponse illisible : Gemini
            d.rediger(sujet, faits, "k", journal, [])                                                             # troisième essai : sans Claude
        self.assertEqual((c.call_count, secours.call_count), (4, 2))

    def test_l_edition_de_demain_d_abord(self):
        import datetime as dt
        import tempfile
        import decryptage as d
        with tempfile.TemporaryDirectory() as t, mock.patch.dict("os.environ", {"CLAUDE_CODE_OAUTH_TOKEN": "x"}), mock.patch.object(d, "APERCUS", Path(t)), \
                mock.patch.object(d, "REGLAGE", Path(t) / "r.json"), mock.patch.object(d.publication, "index", return_value=[]), \
                mock.patch.object(d, "depense_du_jour", return_value=None):
            (Path(t) / "r.json").write_text('{"actif": true}')
            quand = dt.datetime(2026, 12, 29, 13, 5, tzinfo=d.publication.PARIS)
            self.assertIn("passe d'abord", d.automatique("k", quand))
            self.assertIn("dépense", d.automatique("k", quand.replace(hour=18)))
            (Path(t) / "2026-12-30.content.json").write_text("{}")
            self.assertIn("dépense", d.automatique("k", quand))


if __name__ == "__main__":
    unittest.main()
