"""Les cartes du scénario : rien d'inventé, chaque champ jugé seul, et les phrases de l'édition en secours."""
import unittest

import cartes_scenario as c

CONTENU = {"h1": "Un titre", "question_text": "Va-t-il pleuvoir ?", "enjeu_en_clair": {"lead": "Il pleut.", "text": "La pluie tombe. Elle dure 3 jours."},
           "dek": ["Il est tombé <strong>45</strong> mm."], "phrase_a_retenir": "45 mm sont tombés.", "reponse": {"mot": "oui", "pct": 75, "raison": "Le ciel est gris."}}
BON = {"contexte": {"titre": "La pluie s'installe", "texte": "Elle dure 3 jours."}, "savoir": {"titre": "45 mm de pluie", "faits": ["Un.", "Deux.", "Trois.", "Quatre."]},
       "raison": "Le ciel reste couvert."}


class CartesScenario(unittest.TestCase):
    def modele(self, *redactions, faux=()):
        r = iter(redactions)
        self.appels = 0

        def demander(prompt, modele, cle):
            self.appels += 1
            if modele == c.REDACTEUR:
                return next(r)
            champs = [k for k in ("contexte.titre", "contexte.texte", "savoir.titre", "raison", "fait 1", "fait 2", "fait 3", "fait 4") if f'"{k}"' in prompt]
            return {"champs": [{"champ": k, "verdict": "faux" if k in faux else "exact"} for k in champs]}
        return demander

    def test_tout_bon_du_premier_coup(self):
        t = c.ecrire(CONTENU, self.modele(BON), "cle")
        self.assertEqual((t["contexte"], t["savoir"]["faits"], t["raison"], self.appels), (BON["contexte"], ["Un.", "Deux.", "Trois."], BON["raison"], 2))

    def test_un_fait_refuse_est_laisse_de_cote_sans_nouvel_essai(self):
        t = c.ecrire(CONTENU, self.modele(BON, faux=("fait 2",)), "cle")
        self.assertEqual((t["savoir"]["faits"], self.appels), (["Un.", "Trois.", "Quatre."], 2))

    def test_un_champ_refuse_deux_fois_reprend_l_edition(self):
        t = c.ecrire(CONTENU, self.modele(BON, BON, faux=("raison",)), "cle")
        self.assertEqual((t["raison"], t["contexte"]), ("Le ciel est gris.", BON["contexte"]))

    def test_nombre_invente_refuse(self):
        t = c.ecrire(CONTENU, self.modele(*[dict(BON, raison="Il pleut 99 jours.")] * 2), "cle")
        self.assertEqual(t["raison"], "Le ciel est gris.")

    def test_panne_ou_sans_cle(self):
        def panne(*_):
            raise ValueError
        for t in (c.ecrire(CONTENU, panne, "cle"), c.ecrire(CONTENU, panne, "")):
            self.assertEqual(t, {"contexte": {"titre": "", "texte": "La pluie tombe. Elle dure 3 jours."},
                                 "savoir": {"titre": "", "faits": ["45 mm sont tombés."]}, "raison": "Le ciel est gris."})


if __name__ == "__main__":
    unittest.main()
