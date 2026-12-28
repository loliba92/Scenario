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
        with mock.patch.dict("os.environ", {"CLAUDE_CODE_OAUTH_TOKEN": "x"}), mock.patch.object(r.rc, "claude", side_effect=[flux(0.1), flux(0.1, '```json\n{"h1": "Titre"}\n```')]), \
                mock.patch.object(g, "call_openrouter") as secours:
            contenu, usage = g.ecrire_edition("p", "m", "c")
        self.assertEqual((contenu, usage["cost"]), ({"h1": "Titre"}, 0))
        secours.assert_not_called()

    def test_forfait_entame_ou_jeton_refuse(self):
        for effet in ([flux(0.95)], RuntimeError("401")):
            r._ferme[0] = False
            with mock.patch.dict("os.environ", {"CLAUDE_CODE_OAUTH_TOKEN": "x"}), mock.patch.object(r.rc, "claude", side_effect=effet) as c, \
                    mock.patch.object(g, "call_openrouter", return_value=({}, {})) as secours:
                g.ecrire_edition("p", "m", "c")
                g.ecrire_edition("p", "m", "c")
            self.assertEqual((c.call_count, secours.call_count), (1, 2))      # Claude n'est pas rappelé après un refus

    def test_sans_jeton(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(r.ecrire("p"))


if __name__ == "__main__":
    unittest.main()
