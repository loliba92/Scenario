import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quiz_ia  # noqa: E402

JOUR = dt.date(2026, 12, 22)


def fiche(i, niveau=3, en_clair="Le président s'est rendu au Liban auprès des soldats."):
    return {"id": f"fiche-{i}", "titre": f"Titre {i}", "titre_fr": f"Titre {i}", "en_clair": en_clair, "note": niveau}


def donnees():
    return {"genere_le": "2026-12-22", "jours": {"2026-12-22": [fiche(i) for i in range(5)] + [fiche(9, en_clair="")],
                                                 "2026-12-10": [fiche(20)]}}


def question(**k):
    q = {"source": "a-fiche-1", "question": "Où le président a-t-il passé Noël ?", "choix": ["Liban", "Mali", "Tchad", "Niger"],
         "bonne": 0, "explication": "Au Liban, auprès des Casques bleus."}
    q.update(k)
    return q


class QuizIaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._orig = (quiz_ia.PREVIEWS, quiz_ia.ARCHIVES, quiz_ia.FICHIER)
        quiz_ia.PREVIEWS, quiz_ia.ARCHIVES, quiz_ia.FICHIER = self.tmp, self.tmp, self.tmp / "quiz.json"

    def tearDown(self):
        quiz_ia.PREVIEWS, quiz_ia.ARCHIVES, quiz_ia.FICHIER = self._orig

    def test_sources_recentes_et_expliquees_seulement(self):
        s = quiz_ia.sources(donnees(), JOUR)
        self.assertIn("a-fiche-1", s)
        self.assertNotIn("a-fiche-9", s)            # sans explication
        self.assertNotIn("a-fiche-20", s)           # trop ancienne

    def test_forme_des_questions(self):
        s = quiz_ia.sources(donnees(), JOUR)
        self.assertTrue(quiz_ia.valide(question(), s))
        self.assertFalse(quiz_ia.valide(question(choix=["12 %", "15 %", "20 %", "30 %"]), s))      # un chiffre à deviner
        self.assertFalse(quiz_ia.valide(question(choix=["Liban", "Liban", "Tchad", "Niger"]), s))
        self.assertFalse(quiz_ia.valide(question(source="inconnue"), s))
        self.assertFalse(quiz_ia.valide(question(question="Quel scénario est le plus probable ?"), s))
        self.assertFalse(quiz_ia.valide(question(question="Le président au Liban : où était-il ?"), s))   # réponse dans l'énoncé

    def test_seules_les_questions_confirmees_par_le_second_modele_sont_gardees(self):
        rep = {"items": [question(), question(question="Qui a gagné ?", choix=["A", "B", "C", "D"])]}
        verif = {"items": [{"n": 1, "ok": True}, {"n": 2, "ok": False, "raison": "inexact"}]}
        qs = quiz_ia.generer(donnees(), JOUR, lambda p: rep, lambda p: verif, journal=lambda *_: None)
        self.assertEqual([q["q"] for q in qs], ["Où le président a-t-il passé Noël\u00a0?"])
        self.assertEqual(qs[0]["lien"], "actualite.html#n-fiche-1")

    def test_une_fois_par_jour_et_fenetre_glissante(self):
        vieille = {"jour": "2026-11-01", "q": "Ancienne ?", "c": ["a", "b", "c", "d"], "b": 0}
        quiz_ia.FICHIER.write_text(json.dumps({"questions": [vieille]}), encoding="utf-8")
        rep = {"items": [question()]}
        n = quiz_ia.mettre_a_jour(donnees(), lambda *_: None, lambda p: rep, lambda p: {"items": [{"n": 1, "ok": True}]})
        self.assertEqual(n, 1)
        qs = json.loads(quiz_ia.FICHIER.read_text(encoding="utf-8"))["questions"]
        self.assertEqual([q["jour"] for q in qs], ["2026-12-22"])         # la question de novembre est sortie de la fenêtre
        appels = []
        quiz_ia.mettre_a_jour(donnees(), lambda *_: None, lambda p: appels.append(p), lambda p: appels.append(p))
        self.assertEqual(appels, [])                                       # déjà fait aujourd'hui : aucun appel payant


if __name__ == "__main__":
    unittest.main()
