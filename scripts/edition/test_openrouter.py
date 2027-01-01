import io
import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import openrouter as o


def demande(modele):
    return urllib.request.Request("https://x/", data=json.dumps({"model": modele}).encode(), headers={"Authorization": "Bearer x"})


class TarifTest(unittest.TestCase):
    def setUp(self):
        o._refus = 0

    def passer(self, modele, *reponses):
        envois, suite = [], iter(reponses)

        def ouvre(req, timeout=0):
            envois.append(json.loads(req.data).get("service_tier"))
            r = next(suite)
            if isinstance(r, Exception):
                raise r
            return io.BytesIO(json.dumps(r).encode())
        with mock.patch.object(urllib.request, "urlopen", ouvre):
            with o.ouvrir(demande(modele)) as r:
                return envois, json.load(r)

    bonne = {"choices": [{"message": {"content": "ok"}}], "usage": {"cost": 1}}

    def test_gemini_au_tarif_reduit_d_abord_deepseek_sans_changement(self):
        self.assertEqual(self.passer("google/gemini-3.7-flash", self.bonne), (["flex"], self.bonne))
        self.assertEqual(self.passer("deepseek/deepseek-v4-flash", self.bonne), ([None], self.bonne))

    def test_refuse_le_meme_appel_repart_au_tarif_courant(self):
        for panne in (urllib.error.HTTPError("x", 429, "", {}, None), TimeoutError(), {"error": "occupé"}):
            self.assertEqual(self.passer("google/gemini-3.7-flash", panne, self.bonne), (["flex", None], self.bonne))
        self.assertEqual(self.passer("google/gemini-3.7-flash", self.bonne)[0], [None])          # trois refus de suite : on n'insiste plus

    def test_jamais_claude(self):
        with self.assertRaises(ValueError):
            o.ouvrir(demande("anthropic/claude-sonnet-5"))


if __name__ == "__main__":
    unittest.main()
