import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import enrichir_banque as x


def fiche(nom, **k):
    return {"nom": nom, "largeur": 1600, "licence": "CC BY 4.0", "licence_url": "u", "auteur": "Photo: Jeanne Roy", "date": f"{dt.date.today().year}-02-01",
            "origine": "https://commons.wikimedia.org/wiki/File:" + nom, "image": "https://exemple/" + nom, **k}


class Enrichir(unittest.TestCase):
    def test_les_plus_cites_sont_cherches_mois_par_mois(self):
        """Commons range Donald Trump par mois : le dossier de l'année est vide (30 décembre 2026)."""
        vues = []
        def interroger(hote, q, *_):
            vues.append(q.get("cmtitle", ""))
            return {"query": {"categorymembers": [{"title": "File:President Donald Trump speaks in the Oval Office.jpg"}] if "Speeches" in vues[-1] else []}}
        self.assertEqual(x.candidates("Donald Trump", interroger, 85), ["President Donald Trump speaks in the Oval Office.jpg"])
        self.assertEqual(len([v for v in vues if v]), 3 + 1 + x.MOIS_FOUILLES)
        vues.clear()
        x.candidates("Donald Trump", interroger, 3)
        self.assertEqual(len([v for v in vues if v]), 3)
        self.assertFalse(x.nom_seul("Donald Trump and Elon Musk in the Oval Office.jpg", "Donald Trump"))

    def test_photos_en_largeur_pour_les_plus_cites(self):
        """Un portrait serré perd la tête dans un cadre large (30 décembre 2026) : plusieurs photos larges pour une personne souvent citée."""
        from unittest import mock
        sujet = {"photos": [{"fichier": "serre-1.jpg"}, {"fichier": "large-1.jpg"}]}
        with mock.patch.object(x.b, "tient_en_large", lambda f: "large" in f.name):
            self.assertEqual(x.manque_de_larges(sujet, 3), x.LARGES_VOULUES - 1)
            self.assertEqual(x.manque_de_larges(sujet, 1), 0)

    def test_le_fichier_ne_nomme_que_la_personne(self):
        oui = ["Emmanuel Macron February 2025 (cropped).jpg", "Macron au Salon de l'agriculture.jpg"]
        non = ["Emmanuel Macron, Xi Jinping.jpg", "Macron and Merz.jpg", "Protest against Macron.jpg", "Isaac Herzog 2025.jpg", "Signature of Macron.jpg", "Macron banner on a building.jpg", "Macron coin reverse.jpg"]
        self.assertEqual([x.nom_seul(f, "Emmanuel Macron") for f in oui + non], [True] * 2 + [False] * 7)

    def test_plus_on_est_cite_plus_on_a_de_photos(self):
        self.assertEqual([x.droit(n) for n in (0, 4, 11, 44)], [2, 2, 4, 8])

    def test_licence_date_largeur(self):
        jour = dt.date.today()
        self.assertTrue(x.acceptable(fiche("a.jpg"), jour))
        for k in ({"licence": "Fair use"}, {"licence": "CC BY-NC 4.0"}, {"date": "2009"}, {"date": ""}, {"largeur": 500}, {"auteur": ""}):
            self.assertFalse(x.acceptable(fiche("a.jpg", **k), jour), k)
        self.assertEqual(x.credit(fiche("a.jpg")), "Jeanne Roy / CC BY 4.0")
        self.assertEqual(x.credit(fiche("a.jpg", licence="Public domain")), "Jeanne Roy")

    def test_un_mort_ou_une_page_douteuse_n_entre_pas(self):
        def wiki(titre, *categories):
            return lambda hote, p: {"query": {"pages": [{"title": titre, "categories": [{"title": "Catégorie:" + c} for c in categories]}]}}
        self.assertTrue(x.personne_vivante("Jean Dupont", wiki("Jean Dupont", "Naissance en mai 1970")))
        self.assertFalse(x.personne_vivante("Jean Dupont", wiki("Jean Dupont", "Naissance en mai 1930", "Décès en mai 2026")))
        self.assertFalse(x.personne_vivante("Jean Dupont", wiki("Affaire Dupont", "Naissance en mai 1970")))
        self.assertFalse(x.personne_vivante("La Chine", wiki("La Chine", "Pays d'Asie")))

    def test_chacun_son_tour(self):
        """24 au 29 décembre 2026 : les mêmes noms revenaient chaque jour et plus aucune photo n'entrait."""
        titres = ["La Havane sous les bombes"] * 9 + ["Clint Eastwood est mort"] * 8 + ["Teddy Riner en campagne"] * 3
        self.assertEqual(x.nouveaux_noms(titres, {}), ["Clint Eastwood", "Teddy Riner"])
        banque = {f"Jean Dupont{i}": {"type": "personne", "mots": [f"Dupont{i}"], "photos": []} for i in (3, 0, 1, 2)}
        vus, recherches = [], {}

        def candidates(nom, *_):
            vus.append(nom)
            if nom.endswith("0"):
                raise x.Sature("maxlag")
            if nom.endswith("3"):
                raise IndexError("surprise")
            return []
        with mock.patch.object(x, "candidates", candidates), mock.patch.object(x, "personne_vivante", return_value=False):
            x.enrichir(banque, {}, titres, Path("/nonexistent"), [], None, None, recherches)
            self.assertEqual((len(vus), sorted(recherches)), (4, ["Clint Eastwood", "Jean Dupont1", "Jean Dupont2", "Teddy Riner"]))
            self.assertEqual(x.nouveaux_noms(titres, {}, recherches), [])
            self.assertEqual([n for n, _ in x.a_servir(titres, banque, recherches)], ["Jean Dupont3", "Jean Dupont0"])      # pas de réponse : réessayé dès demain

    def test_categorie_de_commons(self):
        def wiki(hote, p):
            if "commons" in hote:
                return {"query": {"categorymembers": [{"title": "Jean Dupont"}, {"title": "File:Jean Dupont 2026.jpg"}, {"title": "File:Autre.jpg"}]}}
            return {"query": {"pages": [{"title": "Jean Dupont", "images": [{"title": "Fichier:Jean Dupont 2025.jpg"}]}]}}
        self.assertEqual(x.candidates("Jean Dupont", wiki), ["Jean Dupont 2025.jpg", "Jean Dupont 2026.jpg"])

    def test_un_visage_seul_sinon_refus_et_un_site_sature_n_efface_rien(self):
        from PIL import Image
        tampon = io.BytesIO()
        Image.new("RGB", (1000, 800)).save(tampon, "JPEG")
        banque = {"Jean Dupont": {"type": "personne", "mots": ["Dupont"], "photos": []}}
        refus, ajoutees = {}, []
        with tempfile.TemporaryDirectory() as d, mock.patch.object(x, "candidates", return_value=["a.jpg", "b.jpg", "c.jpg", "d.jpg"]), \
                mock.patch.object(x, "fiches", return_value=[fiche(n + ".jpg") for n in "abcd"]), \
                mock.patch.object(x, "sans_texte", side_effect=[None, False, True]), \
                mock.patch.object(x.point_focal, "nombre_de_visages", side_effect=[2, 1, 1, 1]):
            x.enrichir(banque, refus, [], Path(d), ajoutees, None, lambda u: tampon.getvalue())
            self.assertEqual([p.name for p in Path(d).iterdir()], ["jean-dupont-1.jpg"])
        self.assertEqual((ajoutees, list(refus)), (["d.jpg"], ["a.jpg", "c.jpg"]))          # b : sans avis, elle attendra
        json.dumps(banque)

        def sature(*_):
            raise x.Sature("429")
        with self.assertRaises(x.Sature):
            x.enrichir({"Jean Dupont": {"type": "personne", "mots": ["Dupont"], "photos": []}}, {}, [], Path("/nonexistent"), [], sature)

    def test_la_meme_scene_n_entre_pas_deux_fois(self):
        from PIL import Image
        im = Image.radial_gradient("L").resize((900, 1200)).convert("RGB")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.jpg"
            im.resize((450, 600)).save(f)
            self.assertTrue(x.deja_vue(im, [f]))
            self.assertFalse(x.deja_vue(im.rotate(90).crop((0, 0, 300, 1200)), [f]))
            self.assertFalse(x.deja_vue(im, [Path(d) / "absente.jpg"]))

    def test_un_theme_ne_garde_que_le_passe_partout(self):
        from PIL import Image

        def octets(n):
            t = io.BytesIO()
            Image.radial_gradient("L").rotate(n * 45).crop((n * 20, 0, 200, 150)).resize((1500, 1000)).convert("RGB").save(t, "JPEG")
            return t.getvalue()
        themes = {"Ukraine": {"mots": ["Ukraine"], "recherches": ["Kyiv"]}}
        banque, refus = {}, {}
        noms = ["Kyiv 1.jpg", "Kyiv 2.jpg", "Kyiv petite.jpg"]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(x, "photos_de_theme", return_value=[noms]), \
                mock.patch.object(x, "fiches", return_value=[fiche(noms[0]), fiche(noms[1]), fiche(noms[2], largeur=800)]):
            n = x.enrichir_themes(banque, refus, ["L'Ukraine en hiver"], themes, Path(d), None, lambda u: octets(int(u[-5])), mock.Mock(side_effect=[True, False]))
        self.assertEqual((n, list(refus), banque["Ukraine"]["type"], banque["Ukraine"]["mots"]), (1, ["Kyiv 2.jpg"], "theme", ["Ukraine"]))

    def test_un_theme_passe_apres_les_personnes_et_jamais_pour_un_evenement_precis(self):
        b = x.b
        banque = {"Japon": {"type": "theme", "mots": ["Japon"], "photos": [1, 2, 3]}, "Jean Dupont": {"type": "personne", "mots": ["Dupont"], "photos": [1]},
                  "Cuba": {"type": "theme", "mots": ["Cuba"], "photos": [1, 2]}}
        self.assertEqual(b.sujet_de("Le Japon relève ses taux", banque), "Japon")
        self.assertEqual(b.sujet_de("Au Japon, Dupont rassure", banque), "Jean Dupont")
        self.assertIsNone(b.sujet_de("Séisme au Japon", banque))
        for titre in ("Trois morts au Japon", "Le Japon frappé par une tempête", "L'image du jour : le Japon vu du ciel"):
            self.assertIsNone(b.sujet_de(titre, banque), titre)
        self.assertEqual(b.sujet_de("Au Japon, une cyberattaque sans gravité", banque), "Japon")
        self.assertIsNone(b.sujet_de("Cuba ouvre ses ports", banque))          # deux photos seulement : pas encore

    def test_recherche_saturee_la_categorie_prend_le_relais(self):
        def wiki(_, p):
            if p["list"] == "search":
                raise x.Sature("saturé")
            return {"query": {"categorymembers": [{"title": "File:Kyiv 1.jpg"}, {"title": "File:Map of Kyiv.jpg"}]}}
        self.assertEqual(x.photos_de_theme(["Kyiv"], wiki), [["Kyiv 1.jpg"]])

        def muet(*_):
            raise x.Sature("saturé")
        with self.assertRaises(x.Sature):
            x.photos_de_theme(["Kyiv"], muet)

    def test_la_recherche_part_de_ce_qui_manque(self):
        banque = {"Cuba": {"type": "theme", "mots": ["Cuba"], "photos": [1, 2, 3]}}
        nouvelles = [{"id": "a", "titre": "Prisons : 9 500 détenus dorment par terre", "note": 4}, {"id": "b", "titre": "Cuba se dit prêt à discuter", "note": 4},
                     {"id": "c", "titre": "La tempête Eric prive la France de courant", "note": 5}, {"id": "d", "titre": "Une petite nouvelle", "note": 1}]
        manquants = x.titres_sans_photo({"jours": {"2027-01-02": nouvelles}}, banque)
        self.assertEqual(manquants, [nouvelles[0]["titre"]])                       # ni déjà servie, ni événement précis, ni mineure
        propose = lambda _: {"themes": [{"nom": "Prison", "mots": ["prison", "prisons"], "recherches": ["prison corridor"]},      # noqa: E731
                                        {"nom": "Tempêtes", "mots": ["tempête"], "recherches": ["storm"]},                        # la photo du journal est gardée
                                        {"nom": "Cuba", "mots": ["cubain"], "recherches": ["Havana"]},                            # déjà prévu
                                        {"nom": "Golf", "mots": ["golf"], "recherches": ["golf course"]}]}                        # ne sert aucun titre
        nouveaux = x.proposer_themes(manquants, banque, {}, propose)
        self.assertEqual(list(nouveaux), ["Prison"])
        self.assertEqual(x.themes_a_servir(manquants, banque, nouveaux, {}), ["Prison"])
        self.assertEqual(x.themes_a_servir(manquants, banque, nouveaux, {"thème Prison": "2999-01-01"}), [])      # cherché en vain : une semaine de pause

    def test_chaque_theme_a_sa_part_des_regards(self):
        themes = {n: {"mots": [n], "recherches": [n]} for n in ("Prisons", "Emploi", "Camions")}
        fiche = lambda f: {"nom": f, "origine": f, "licence": "CC0", "auteur": "A", "largeur": 2000, "date": "2024", "image": f}      # noqa: E731
        from PIL import Image
        vus, tampon = [], io.BytesIO()
        Image.new("RGB", (1500, 1000)).save(tampon, "JPEG")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(x, "photos_de_theme", side_effect=lambda q, _: [[f"{q[0]} {i}.jpg" for i in range(9)]]), \
                mock.patch.object(x, "fiches", side_effect=lambda noms, _: [fiche(f) for f in noms]), mock.patch.object(x, "deja_vue", return_value=False):
            x.enrichir_themes({}, {}, [], themes, Path(d), None, lambda u: tampon.getvalue(), lambda im, nom: bool(vus.append(nom)), choisis=list(themes), regards=12)
        self.assertEqual([vus.count(n) for n in themes], [4, 4, 4])

    def test_les_themes_du_depot_sont_bien_formes(self):
        for nom, t in x.b._lire(x.THEMES).items():
            self.assertTrue(t["mots"] and t["recherches"], nom)
            x.re.compile(t.get("sauf", ""))


if __name__ == "__main__":
    unittest.main()
