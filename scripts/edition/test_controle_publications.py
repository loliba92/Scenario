import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "social"))
import controle_publications as c  # noqa: E402

SOIR = dt.datetime(2026, 12, 24, 18, 30, tzinfo=dt.timezone.utc)          # jeudi, 19 h 30 à Paris


def post(texte, reseau="facebook", quand="2026-12-24T19:30:00.000Z", statut="scheduled", ident="1", erreur=None):
    return {"id": ident, "channelService": reseau, "status": statut, "dueAt": quand, "text": texte, "error": {"message": erreur} if erreur else None}


class Regles(unittest.TestCase):
    def test_un_doublon_se_voit_deux_sujets_voisins_non(self):
        a = "SpaceX reconnaît avoir limité Starlink en Ukraine pour un usage militaire"
        self.assertTrue(c.meme_sujet(a, "Starlink limité en Ukraine : SpaceX reconnaît un usage militaire bloqué"))
        self.assertFalse(c.meme_sujet("Emmanuel Macron annonce que le Rasonque pourrait être disponible en janvier",
                                      "Emmanuel Macron demande au président iranien de faire cesser les actions hostiles"))
        posts = [post(a, quand="2026-12-24T10:00:00Z", ident="1"), post(a + " non autorisé", ident="2"), post(a, "threads", ident="3")]
        self.assertEqual([(x["id"], y["id"]) for x, y in c.doublons(posts)], [("1", "2")])
        meteo = [post("La météo de l’actu, jeudi 24 décembre\u00a0: 3,4/10 dans le monde"), post("La météo de l’actu, jeudi 24 décembre")]
        self.assertEqual(c.doublons(meteo), [])

    def test_le_scenario_du_jour_n_est_jamais_retire(self):
        self.assertTrue(c.est_scenario("reseaux-2026-12-27-scenario-du-jour.jpg"))
        self.assertFalse(c.est_scenario("reseaux-2026-12-27-tchad-au-moins-56-soldats.jpg"))
        self.assertFalse(c.est_scenario(""))

    def test_une_publication_retiree_a_tort_peut_repartir(self):
        import datetime as dt
        import envoi_buffer
        etat = {"envois": {"g": {"quand": "2026-12-27T08:00:00Z", "reseaux": {"facebook": "retirée", "threads": "retirée"}}}}
        envoi_buffer.retirer(etat, ["g"], None, dt.datetime(2026, 12, 27, 6, 20, tzinfo=dt.timezone.utc), remplacer=True)
        self.assertEqual(etat["envois"]["g"], {"quand": "2026-12-27T08:00:00Z", "reseaux": {}})

    def test_ce_que_buffer_dit_d_anormal(self):
        meteo = [post("La météo de l’actu, jeudi 24 décembre", r) for r in ("facebook", "instagram", "threads")]
        self.assertEqual(c.regles(meteo, SOIR), [])
        self.assertIn("sur threads", c.regles(meteo[:2], SOIR)[0])
        for p, mot in ((post("Un titre tout à fait normal", erreur="Image too large"), "Refusée"), (post("Un titre tout à fait normal", quand="2026-12-24T17:00:00Z"), "Pas partie"),
                       (post("None"), "trop court"), (post("Un titre avec {credit} dedans"), "abîmé"), (post("Un titre avec 👉 dedans"), "Émoji")):
            self.assertTrue(any(mot in s for s in c.regles(meteo + [p], SOIR)), mot)


    def test_une_matinee_sans_nouvelle_sur_threads_est_signalee(self):
        import datetime as dt
        midi = dt.datetime(2026, 12, 24, 12, 20, tzinfo=dt.timezone.utc)
        scenario = post("Le scénario du jour, une question", "threads", quand="2026-12-24T08:00:00Z")
        nouvelle = post("Une nouvelle importante du matin", "threads", quand="2026-12-24T09:00:00Z")
        self.assertTrue(any("Aucune nouvelle sur Threads" in s for s in c.regles([scenario], midi)))
        self.assertFalse(any("Aucune nouvelle sur Threads" in s for s in c.regles([scenario, nouvelle], midi)))


class Images(unittest.TestCase):
    def test_format_et_image_vide(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.jpg"
            self.assertEqual(c.image_saine(f), "image absente")
            Image.new("RGB", (1080, 1350)).save(f)
            self.assertEqual(c.image_saine(f), "image presque vide")
            Image.radial_gradient("L").resize((1080, 1350)).save(f)
            self.assertIsNone(c.image_saine(f))
            Image.radial_gradient("L").resize((400, 1350)).save(f)
            self.assertIn("format", c.image_saine(f))

    def test_un_defaut_doit_etre_vu_deux_fois_et_une_image_n_est_relue_qu_une_fois(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.jpg"
            Image.radial_gradient("L").resize((1080, 1350)).save(f)
            logo, texte = [{"type": "logo", "detail": "un logo"}], [{"type": "texte", "detail": "coupé"}]
            with mock.patch.object(c, "images_du_jour", return_value=[(f, ["Titre"])]):
                bilan = {}
                self.assertEqual(c.relire_images("2026-12-24", {}, "cle", mock.Mock(side_effect=[logo, texte])), [])
                self.assertEqual(len(c.relire_images("2026-12-24", bilan, "cle", mock.Mock(side_effect=[logo, logo]))), 1)
                jamais = mock.Mock()
                c.relire_images("2026-12-24", bilan, "cle", jamais)
                jamais.assert_not_called()
                muet = {}
                c.relire_images("2026-12-24", muet, "cle", lambda *_: None)
                self.assertEqual(muet["images"], {})             # sans réponse : relue au passage suivant

    def test_la_question_se_remplit(self):
        self.assertIn('{"defauts"', c.QUESTION.format(titres="- a"))


class RepublicationTest(unittest.TestCase):
    def test_une_republication_demandee_n_est_pas_retiree(self):
        import json
        import tempfile
        from unittest import mock
        quand = lambda h: (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
        texte = "Trump refuse de signer la loi sur les puces électroniques"
        posts = [{"id": "1", "channelService": "instagram", "status": "sent", "dueAt": quand(-3), "text": texte},
                 {"id": "2", "channelService": "instagram", "status": "scheduled", "dueAt": quand(3), "text": texte}]
        for republiees, attendu in (([], True), (["g"], False)):
            with tempfile.TemporaryDirectory() as d:
                racine = Path(d)
                (racine / "data").mkdir()
                (racine / "data/buffer.json").write_text(json.dumps({"envois": {"g": {"quand": quand(3), "reseaux": {"instagram": "2"}}}, "republiees": republiees}))
                with mock.patch.multiple(c, ROOT=racine, BILAN=racine / "b.json", ALERTE=racine / "a.md", A_RETIRER=racine / "r.txt",
                                         lire_buffer=lambda *a: posts, regles=lambda *a: [], relire_images=lambda *a: []), \
                        mock.patch.dict(c.os.environ, {"BUFFER_API_KEY": "x"}):
                    c.main()
                self.assertEqual((racine / "r.txt").exists(), attendu)


if __name__ == "__main__":
    unittest.main()
