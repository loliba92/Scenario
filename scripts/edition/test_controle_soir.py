import datetime as dt
import unittest

import controle_soir as c


class DossierDuSoir(unittest.TestCase):
    def test_le_dossier_dit_tout_ce_qu_il_faut_relire(self):
        f = lambda i, titre, note: {"id": i, "titre": titre, "titre_fr": titre, "en_clair": "Un fait.", "note": note, "date": "2026-12-28", "recent": "2026-12-28T08:00:00+00:00",
                                    "domaine": "societe", "zone": "international", "classe": 1, "medias": ["A"], "liens": [{"source": "A", "titre": "Titre de A", "url": f"https://a.fr/{i}"}]}
        d = {"genere_le": "2026-12-28", "jours": {"2026-12-28": [f("a", "Un navire coule au large du Chili", 5), f("b", "Une grève ferme les musées de Rome", 4)]}}
        suivi = [{"quand": "2026-12-28T19:00:00Z", "reseau": "threads", "titre": "Un navire coule", "statut": "scheduled"},
                 {"quand": "2026-12-28T09:00:00Z", "reseau": "threads", "titre": "Déjà partie", "statut": "sent"}]
        t = c.dossier(d, suivi, [], dt.datetime(2026, 12, 28, 17, 40, tzinfo=dt.timezone.utc))
        self.assertIn("28/12 20 h 00 threads : Un navire coule", t)
        self.assertNotIn("Déjà partie", t)
        self.assertIn("Monde · Société, note 5", t)
        self.assertIn("article : A : Titre de A", t)


if __name__ == "__main__":
    unittest.main()
