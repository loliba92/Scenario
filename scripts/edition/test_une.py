"""Tests de la une, la liste commune au site, aux réseaux et au Reel (python3 scripts/edition/test_une.py)."""
import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualite as a  # noqa: E402
import une  # noqa: E402


def it(k, note, titre, jour="2027-01-01", **x):
    f = {"id": k, "titre": titre, "titre_fr": titre, "en_clair": "Un fait.", "note": note, "zone": "international", "domaine": "international", "date": jour,
         "recent": f"{jour}T10:00:00+00:00", "medias": ["A", "B"], "liens": [{"source": "A", "titre": titre, "url": f"https://a.fr/{k}"}]}
    return f | {"titre_relu": a.marque_titre(f)} | x


class Une(unittest.TestCase):
    def setUp(self):
        self.fiches = [it("a", 5, "La Russie bombarde Kiev"), it("b", 4, "Les prix du pétrole bondissent", "2026-12-31"), it("c", 2, "Une petite nouvelle"), it("d", 4, "Grève des urgences"),
                       it("e", 5, "Titre douteux", titre_a_revoir="x"), it("f", 5, "Un titre jamais relu", titre_relu=None), it("g", 5, "Un seul média", medias=["A"])]
        self.d = {"genere_le": "2027-01-01", "jours": {"2027-01-01": self.fiches}}

    def test_seules_les_nouvelles_sures(self):
        self.assertEqual({x["id"] for x in une.eligibles(self.d)}, {"a", "b", "d"})

    def test_une_date_fausse_n_entre_pas(self):
        """31 décembre 2026 : une taxe « en vigueur depuis le 1er janvier », écrite la veille."""
        self.d["jours"]["2027-01-01"] = [it("x", 5, "Trump taxe le cuivre"), it("y", 5, "Trump taxe le bois")]
        for f, texte in zip(self.d["jours"]["2027-01-01"], ("Elle est en vigueur depuis le 1er janvier.", "Elle s'appliquera le 1er janvier.")):
            f["en_clair"] = texte
            f["titre_relu"] = a.marque_titre(f)
        with mock.patch.object(une.dates_texte, "aujourdhui", return_value=dt.date(2026, 12, 31)):
            self.assertEqual([x["id"] for x in une.eligibles(self.d)], ["y"])

    def test_le_modele_classe_et_tous_les_ecrans_suivent(self):
        rang = {x["id"]: n for n, x in enumerate(une.eligibles(self.d), 1)}
        self.assertEqual(une.choisir(self.d, lambda p: {"ordre": [{"n": rang["b"]}, {"n": rang["a"]}, {"n": 99}, {"n": rang["d"]}]}), ["b", "a", "d"])
        self.assertEqual([x["id"] for x in a.tete_du_jour(self.d, 3)], ["b", "a", "d"])
        self.assertEqual([x["id"] for x in a.semaine_affichee(self.d)[0]][:3], ["b", "a", "d"])

    def test_modele_muet_les_notes_decident(self):
        self.assertEqual(une.choisir(self.d, lambda p: {})[0], "a")

    def test_une_fiche_regroupee_cede_la_place(self):
        self.d["la_une"] = ["b", "a"]
        self.fiches[1]["doublon_de"] = "d"
        self.assertEqual([x["id"] for x in une.la_une(self.d)], ["d", "a"])

    def test_visible_sans_rien_ouvrir(self):
        """1er janvier 2027 : une nouvelle envoyée sur les réseaux était repliée sous « Hier »."""
        self.d["jours"]["2026-12-31"] = [it("v", 4, "Prisons : des détenus dorment par terre", "2026-12-31")]
        self.d["la_une"] = ["b"]
        with mock.patch.object(une, "envoyees", return_value={"v"}):
            page = a.rendre_fil(self.d, {"jours": {}}).partition("<template")[0]
        jour = page.partition('data-jour="2027-01-01"')[2].partition("</section>")[0]
        for k in "bv":
            self.assertRegex(jour, f'id="n-{k}"[^>]*data-haut')
        self.assertIn(" · Hier", jour)


class AnciennesAdressesTest(unittest.TestCase):
    def test_le_lien_d_une_nouvelle_reunie_mene_a_celle_qui_reste(self):
        from unittest import mock
        d = {"jours": {"2027-01-01": [{"id": "a", "doublon_de": "b"}, {"id": "b", "doublon_de": "c"}, {"id": "c"}, {"id": "x", "doublon_de": "c"}]}}
        with mock.patch.object(une, "_publiees", return_value=[{"id": "a"}, {"id": "c"}]):
            self.assertEqual(une.anciennes_adresses(d), {"c": ["a"]})          # de proche en proche ; « x » n'a jamais été envoyée


if __name__ == "__main__":
    unittest.main()
