import unittest

import actualite as a
import nouvelles_reunies as nr


def fiche(i, titre, **k):
    return {"id": i, "titre": titre, "liens": [], "extraits": [], "medias": ["M"], "domaine": "autre", "date": "2026-12-30",
            "recent": "2026-12-30T08:00:00+00:00", **k}


def donnees():
    return {"genere_le": "2026-12-30", "jours": {"2026-12-30": [
        fiche("a", "Trump menace Cuba", en_clair="Ancien résumé.", texte_du="2026-12-30T06:00:00+00:00", note=5),
        fiche("b", "Des experts doutent des drones cubains", doublon_de="a", en_clair="Aucune preuve n'est donnée.", texte_du="2026-12-30T07:00:00+00:00"),
        fiche("c", "Des vols annulés à Miami", doublon_de="b", extraits=["Au moins 40 vols annulés à Miami."]),
        fiche("d", "Seule", en_clair="Inchangé.")]}}


RESUME = "Le président américain accuse l'île de cacher des armes. Des experts contestent cette menace, faute de preuve."


def modele(faits, justes=None, resume=RESUME):
    vus = []

    def appel(prompt):
        vus.append(prompt)
        if prompt.startswith("Tu tiens"):
            return {"items": [{"id": "a", "resume": resume, "faits": faits}]}
        n = len(faits) + 1
        return {"controle": [{"numero": k, "juste": justes is None or k in justes} for k in range(1, n + 1)]}
    appel.vus = vus
    return appel


class NouvellesReunies(unittest.TestCase):
    def test_toutes_les_nouvelles_sont_lues_meme_reunies_par_etapes(self):
        d, m = donnees(), modele(["Au moins 40 vols ont été annulés à Miami."])
        self.assertEqual(nr.mettre_a_jour(d, m, journal=lambda *_: None), 1)
        it = d["jours"]["2026-12-30"][0]
        self.assertIn("40 vols", m.vus[0])
        self.assertEqual((it["en_clair"], it["points"]), (RESUME, ["Au moins 40 vols ont été annulés à Miami."]))
        self.assertEqual(d["jours"]["2026-12-30"][3]["en_clair"], "Inchangé.")
        self.assertEqual(nr.mettre_a_jour(d, m, journal=lambda *_: None), 0)          # rien de neuf : pas de nouvel appel
        a._rafraichir_date(it, d["jours"]["2026-12-30"][1])                           # au passage suivant, le doublon ne reprend pas la place
        self.assertEqual(it["en_clair"], RESUME)

    def test_phrases_refusees_inventees_ou_redites_ne_sont_pas_gardees(self):
        d = donnees()
        m = modele(["Une phrase que le contrôle refuse sur Miami.", "Près de 999 vols ont été annulés à Miami.",
                    "Des experts contestent cette menace, faute de preuve.", "Des vols sont annulés à Miami, selon l'article 3."], justes={1, 3, 4, 5})
        nr.mettre_a_jour(d, m, journal=lambda *_: None)
        self.assertEqual(d["jours"]["2026-12-30"][0]["points"], ["Des vols sont annulés à Miami."])

    def test_resume_refuse_ou_modele_en_panne_l_ancien_reste(self):
        d = donnees()
        nr.mettre_a_jour(d, modele([], justes=set()), journal=lambda *_: None)
        self.assertEqual(d["jours"]["2026-12-30"][0]["en_clair"], "Ancien résumé.")

        def panne(_):
            raise RuntimeError
        d = donnees()
        self.assertEqual(nr.mettre_a_jour(d, panne, journal=lambda *_: None), 0)
        self.assertNotIn("reunis", d["jours"]["2026-12-30"][0])

    def test_un_resume_qui_repete_le_titre_est_redemande_puis_ecarte(self):
        d, m = donnees(), modele([], resume="Trump menace Cuba, a dit Trump. Des experts contestent cette menace, faute de preuve.")
        nr.mettre_a_jour(d, m, journal=lambda *_: None)
        self.assertEqual(d["jours"]["2026-12-30"][0]["en_clair"], "Ancien résumé.")
        self.assertIn("répète le titre", m.vus[1])

    def test_gemini_ne_controle_que_si_sonnet_n_a_pas_ecrit(self):
        for claude in (True, False):
            d, m, strict = donnees(), modele(["Au moins 40 vols ont été annulés à Miami."]), modele(["Au moins 40 vols ont été annulés à Miami."])
            m.etat = {"claude": claude}
            nr.mettre_a_jour(d, m, m, strict, journal=lambda *_: None)
            self.assertEqual((len(m.vus), len(strict.vus)), (2, 0) if claude else (1, 1))

    def test_une_nouvelle_dementie_n_apporte_rien(self):
        d = donnees()
        d["jours"]["2026-12-30"][1]["depassee"] = True
        self.assertEqual(nr.groupes(d), {})

    def test_les_faits_s_affichent_sous_le_resume(self):
        self.assertEqual(a.points_de({}), "")
        self.assertIn("<li>Un &lt;fait&gt;.</li>", a.points_de({"points": ["Un <fait>."]}))


if __name__ == "__main__":
    unittest.main()
