"""Les cartes du scénario : rien d'inventé, chaque champ jugé seul, et les phrases de l'édition en secours."""
import json
import unittest

import cartes_scenario as c

CONTENU = {"h1": "Un titre", "question_text": "Va-t-il pleuvoir ?", "enjeu_en_clair": {"lead": "Il pleut.", "text": "La pluie tombe. Elle dure 3 jours."},
           "dek": ["Il est tombé <strong>45</strong> mm."], "phrase_a_retenir": "45 mm sont tombés.", "reponse": {"mot": "oui", "pct": 75, "raison": "Le ciel est gris."}}
BON = {"contexte": {"titre": "La pluie s'installe", "texte": "Elle dure 3 jours."}, "savoir": {"titre": "45 mm de pluie", "texte": "Il pleut depuis lundi."},
       "raison": "Le ciel reste couvert."}


class CartesScenario(unittest.TestCase):
    def modele(self, *redactions, faux=()):
        r = iter(redactions)
        self.appels = 0

        def demander(prompt, modele, cle):
            self.appels += 1
            if modele == c.REDACTEUR:
                return next(r)
            champs = [k for k in ("contexte.titre", "contexte.texte", "savoir.titre", "savoir.texte", "raison") if f'"{k}"' in prompt]
            return {"champs": [{"champ": k, "verdict": "faux" if k in faux else "exact"} for k in champs]}
        return demander

    def test_tout_bon_du_premier_coup(self):
        t = c.ecrire(CONTENU, self.modele(BON), "cle")
        self.assertEqual((t["contexte"], t["savoir"], t["raison"], self.appels), (BON["contexte"], BON["savoir"], BON["raison"], 2))

    def test_une_phrase_trop_longue_est_refusee(self):
        long = dict(BON, raison="Le ciel reste couvert, " * 5)
        self.assertEqual(c.ecrire(CONTENU, self.modele(long, BON), "cle")["raison"], BON["raison"])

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
                                 "savoir": {"titre": "", "texte": "45 mm sont tombés."}, "raison": "Le ciel est gris."})


class Chrono(unittest.TestCase):
    PAGE = '<body><p class="eyebrow">Jeudi, économie &amp; finance</p><p class="sous-titre">Un <b>plein</b> coûte moins.</p></body>'
    CONTENU = {"h1": "Titre", "reponse": {"mot": "non", "pct": 60}}
    TEXTES = {"contexte": {"titre": "", "texte": "Le litre a baissé."}, "savoir": {"titre": "Un fait", "texte": "Un autre fait."}, "raison": "Le risque reste sérieux : 40 %."}

    def test_la_page_recoit_le_bouton_et_les_quatre_ecrans(self):
        page = c.chrono(self.PAGE, self.CONTENU, self.TEXTES, {"question": "Est-ce vrai ?", "echeance": "Fin 2027"}, "10% 20%")
        d = json.loads(page.split('id="chrono">')[1].split("</script>")[0])
        self.assertEqual([p["titre"] for p in d["pages"]], ["Est-ce vrai\u00a0?", "", "Un fait", "Non, à 60\u00a0%"])
        self.assertEqual(d["pages"][0]["texte"], "Un plein coûte moins.")
        self.assertIn("sérieux\u00a0: 40\u00a0%", d["pages"][3]["texte"])
        self.assertEqual((page.count("art-chrono"), page.count('class="eyebrow"')), (1, 1))
        self.assertEqual(c.chrono(page, self.CONTENU, self.TEXTES, {}), page)              # une seule fois

    def test_sans_reponse_ni_textes_la_page_ne_change_pas(self):
        self.assertEqual(c.chrono(self.PAGE, {"h1": "T"}, self.TEXTES, {}), self.PAGE)
        self.assertEqual(c.chrono(self.PAGE, self.CONTENU, {}, {}), self.PAGE)


if __name__ == "__main__":
    unittest.main()
