import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pronostic as p


def brief(f, s, d, **pro):
    return {"sujet": {"question_posee": "Le système sera-t-il remplacé avant l'été 2027 ?"}, "sources": [{"id": "a"}],
            "scenarios_prospectifs": {k: {"resume": "Un fait précis se produit avant l'été.", "probabilite_suggeree": v, "reponse": "oui" if k == "favorable" else "non"}
                                      for k, v in zip(p.CLES, (f, s, d))},
            "pronostic": {"favori": "stable", "echeance": "juin 2027", "raison": "r", "second": "s", "contraire": "c",
                          "precedents": [], "indecision": "", **pro}}


class Pronostic(unittest.TestCase):
    def test_partages_sans_choix_refuses(self):
        for t in ((25, 50, 25), (30, 45, 25), (20, 60, 20)):
            self.assertTrue(p.controle(brief(*t)), t)
        for t in ((30, 55, 15), (10, 65, 25), (15, 50, 35)):
            self.assertEqual(p.controle(brief(*t)), [], t)

    def test_reponse_nette(self):
        b = brief(30, 55, 15)
        self.assertEqual((p.reponse(b)["mot"], p.reponse(b)["pct"]), ("non", 70))
        for k in p.CLES:
            b["scenarios_prospectifs"][k]["reponse"] = "non"
        self.assertIsNone(p.reponse(b))
        self.assertTrue(p.controle(b))

    def test_indecision_expliquee_acceptee(self):
        self.assertEqual(p.controle(brief(25, 50, 25, indecision="Le rapport d'enquête, attendu en mars, dira si l'usine peut rouvrir.")), [])

    def test_question_et_scenarios_flous(self):
        b = brief(30, 55, 15)
        b["sujet"]["question_posee"] = "La sécurité peut-elle être rétablie ?"
        b["scenarios_prospectifs"]["stable"]["resume"] = "Le statu quo se prolonge."
        self.assertEqual(len(p.controle(b)), 2)

    def test_precedent_invente_refuse(self):
        self.assertTrue(p.controle(brief(30, 55, 15, precedents=[{"cas": "x", "issue": "y", "source": "inconnue"}])))

    def test_trancher_corrige_sans_jamais_bloquer(self):
        b, bon = brief(25, 50, 25), brief(30, 55, 15)
        rep = {"question_posee": bon["sujet"]["question_posee"], "scenarios_prospectifs": bon["scenarios_prospectifs"], "pronostic": bon["pronostic"]}
        n, reste, _ = p.trancher(copy.deepcopy(b), "", appel=lambda *a, **k: (rep, {"cost": 0.01}))
        self.assertEqual((reste, n["scenarios_prospectifs"]["stable"]["probabilite_suggeree"]), ([], 55))

        def second_regard(consigne, *a, **k):         # la réécriture passe, mais deux scénarios disent la même chose : le défaut remonte
            return ({"defauts": ["favorable et stable se confondent"]}, {}) if "Tu contrôles" in consigne else (rep, {})
        self.assertIn("se confondent", p.trancher(copy.deepcopy(b), "", appel=second_regard)[1][0])

        def panne(*a, **k):
            raise OSError
        self.assertEqual(p.trancher(b, "", appel=panne)[0], b)


class Nettoyage(unittest.TestCase):
    def test_formules_creuses(self):
        c = p.nettoyer({"cards": {"stable": {"why": ["<p>Dans ce deuxième scénario, l'Union achète ailleurs.</p>"]}},
                        "essentiel_box": ["a", "b", "<strong>Notre réponse :</strong> L'Europe évite la rupture."]})
        self.assertEqual(c["cards"]["stable"]["why"], ["<p>L'Union achète ailleurs.</p>"])
        self.assertIn("</strong> l'Europe", c["essentiel_box"][2])

    def test_le_calcul_de_la_reponse_ne_s_affiche_pas(self):
        c = p.nettoyer({"cards": {}, "essentiel_box": ["<strong>Notre réponse :</strong> non, à 75 % (en cumulant notre scénario à 55 % et l'autre à 20 %). Les stocks suffisent."]})
        self.assertEqual(c["essentiel_box"][0], "<strong>Notre réponse :</strong> non, à 75 %. Les stocks suffisent.")


class Typographie(unittest.TestCase):
    def test_aucun_signe_seul_en_debut_de_ligne(self):
        import generate_daily_edition as g
        self.assertEqual(g.insecables_paragraphes('<p class="a">Oui : 55 % <b>« non » ?</b></p><h2>a ?</h2>'),
                         '<p class="a">Oui&nbsp;: 55&nbsp;% <b>«&nbsp;non&nbsp;»&nbsp;?</b></p><h2>a ?</h2>')


class SousLaReponseTest(unittest.TestCase):
    CARTES = {"favorable": {"pct": 25}, "stable": {"pct": 55}, "degrade": {"pct": 20}}

    def test_le_calcul_est_montre_quand_il_est_juste(self):
        import build_html
        contenu = {"cards": self.CARTES, "reponse": {"mot": "non", "pct": 75}, "reponse_scenarios": ["stable", "degrade"]}
        h = build_html._reponse_html(contenu)
        self.assertIn("Stable 55&nbsp;% + dégradé 20&nbsp;%. Une estimation, pas une certitude", h)
        self.assertNotIn("d-ou", build_html._reponse_html(dict(contenu, reponse={"mot": "non", "pct": 70})))
        self.assertNotIn("d-ou", build_html._reponse_html({"reponse": {"mot": "non", "pct": 75}, "cards": self.CARTES}))


if __name__ == "__main__":
    unittest.main()
