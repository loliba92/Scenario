import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import veille_flux as vf  # noqa: E402

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Espagne : la droite gagne les elections</title><link>http://a/1</link>
<pubDate>Mon, 30 Nov 2026 10:00:00 +0000</pubDate><description>&lt;p&gt;Resume&lt;/p&gt;</description></item>
<item><title>  </title></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Productivite et IA</title><link href="http://b/2"/><updated>2026-11-29T08:00:00Z</updated>
<summary>Texte</summary></entry></feed>"""


def art(titre, source, famille="actu"):
    return {"titre": titre, "source": source, "famille": famille,
            "date": datetime(2026, 11, 30, tzinfo=timezone.utc), "lien": "", "resume": ""}


def meme_mots(a, b):  # remplace meme_sujet : au moins 2 mots de 5 lettres en commun
    ra = {w for w in a.lower().split() if len(w) >= 5}
    rb = {w for w in b.lower().split() if len(w) >= 5}
    return len(ra & rb) >= 2


class ParserTest(unittest.TestCase):
    def test_rss_ignore_titre_vide_et_nettoie_html(self):
        r = vf.parser_flux(RSS)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["resume"], "Resume")
        self.assertEqual(r[0]["lien"], "http://a/1")
        self.assertIsNotNone(r[0]["date"])

    def test_atom(self):
        r = vf.parser_flux(ATOM)
        self.assertEqual(r[0]["titre"], "Productivite et IA")
        self.assertEqual(r[0]["lien"], "http://b/2")

    def test_xml_invalide_leve(self):
        with self.assertRaises(Exception):
            vf.parser_flux(b"<html>pas du xml")


class RegroupementTest(unittest.TestCase):
    def test_classement_par_nombre_de_sources_distinctes(self):
        arts = [art("Espagne droite elections Vox victoire", "Le Monde"),
                art("Espagne elections droite Vox pouvoir", "Libération"),
                art("Espagne elections droite Vox gauche", "Le Monde — une"),
                art("Estonie ferme frontiere Russie tensions", "RFI")]
        g = vf.regrouper(arts, meme=meme_mots)
        self.assertEqual(len(g), 2)
        # « Le Monde — une » et « Le Monde » comptent pour une seule source
        self.assertEqual(g[0]["sources"], ["Le Monde", "Libération"])

    def test_source_de_fond_prioritaire_a_egalite(self):
        arts = [art("Fusion nucleaire industrie decennie promesse", "Nature", "fond"),
                art("Football championnat classement journee", "RFI")]
        g = vf.regrouper(arts, meme=meme_mots)
        self.assertEqual(g[0]["familles"], ["fond"])

    def test_deja_traite_ecarte(self):
        g = vf.regrouper([art("Fusion nucleaire industrie decennie promesse", "Nature", "fond"),
                          art("Eau ressource strategique mondiale", "Le Monde")], meme=meme_mots)
        nouveaux, vus = vf.ecarter_deja_traites(
            g, ["Fusion nucleaire : industrie decennie promesse tenue ?"], meme=meme_mots)
        self.assertEqual(len(nouveaux), 1)
        self.assertEqual(len(vus), 1)
        self.assertIn("deja_traite", vus[0])

    def test_fond_prioritaire_en_grand_futur(self):
        g = vf.regrouper([art("Football championnat classement journee", "RFI"),
                          art("Football championnat classement journee finale", "Le Monde"),
                          art("Demographie vieillissement horizon 2050 mondial", "The Conversation France", "fond")],
                         meme=meme_mots)
        s = vf.selectionner(g, vf.FUTUR)
        self.assertEqual(s[0]["familles"], ["fond"])


class SourcesTest(unittest.TestCase):
    def test_une_source_en_panne_n_arrete_rien(self):
        def lecteur(src):
            if src[0] == "Libération":
                return []
            return [art("Sujet unique " + src[0], src[0])]
        arts = vf.lire_sources(vf._sources_du_registre(vf.GEO), lecteur)
        self.assertTrue(arts)
        self.assertNotIn("Libération", {a["source"] for a in arts})

    def test_chaque_registre_a_des_sources(self):
        for r in vf.REGISTRES:
            self.assertTrue(vf._sources_du_registre(r), r)

    def test_grand_futur_sans_generalistes(self):
        noms = {s[0] for s in vf._sources_du_registre(vf.FUTUR)}
        self.assertNotIn("Libération", noms)
        self.assertIn("Nature", noms)

    def test_urls_google_news_ascii(self):
        for nom, url, *_ in vf.SOURCES:
            url.encode("ascii")

    def test_bloc_vide_sans_candidat(self):
        self.assertEqual(vf.bloc_prompt([]), "")

    def test_bloc_mentionne_sources(self):
        g = vf.regrouper([art("Espagne droite elections Vox", "Le Monde")], meme=meme_mots)
        self.assertIn("Le Monde", vf.bloc_prompt(g))


if __name__ == "__main__":
    unittest.main()
