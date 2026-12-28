import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import build_html as b
import edition_journal as ej
import generate_daily_edition as g


def contenu(mots=50, n=8, titres=(2, 4, 6)):
    return {"dek": ["mot " * mots] * n, "intertitres": [{"avant": i, "titre": "Cuba rompt avec Washington"} for i in titres]}


class T(unittest.TestCase):
    def test_texte_aere_accepte(self):
        self.assertEqual(g.defauts_d_aeration(contenu()), [])

    def test_trop_dense_ou_sans_intertitre(self):
        self.assertEqual(len(g.defauts_d_aeration(contenu(110, 6, ()))), 3)

    def test_intertitre_mal_forme_ignore(self):
        c = contenu(titres=(-1, 2, 99))
        c["intertitres"] += ["x", {"avant": True, "titre": "Un titre correct"}, {"avant": 3, "titre": 4}]
        self.assertEqual(list(b.intertitres_valides(c)), [2])

    def test_question_qui_redit_le_titre(self):
        f = ej.echeance_si_redite
        self.assertEqual(f("Cuba : les États-Unis vont-ils frapper une nouvelle fois ?", "Les États-Unis frapperont-ils Cuba une nouvelle fois d'ici le 30 juin 2027 ?"), "30 juin 2027")
        self.assertEqual(f("Puces IA : les États-Unis bloquent la Chine", "La nouvelle loi américaine parviendra-t-elle à priver la Chine des puces d'IA de pointe d'ici fin 2027 ?"), "")
        self.assertEqual(f("Tchad : Boko Haram tue 56 soldats, le Sahel s'embrase-t-il ?", "L'armée tchadienne contiendra-t-elle les attaques de Boko Haram dans la région du lac Tchad d'ici fin 2027 ?"), "")

    def test_bandeau_d_ouverture_toujours_present(self):
        bloc = '<div class="enjeu-box">\n  <p class="enjeu-lead">Accroche.</p>\n  <p class="enjeu-text">Le contexte en bref. La suite. La fin.</p>\n</div>'
        neuf = ej.ouverture_de_contexte(bloc)
        self.assertIn('<p class="enjeu-lead">Le contexte en bref.</p>', neuf)
        self.assertIn('<p class="enjeu-text">La suite. La fin.</p>', neuf)
        self.assertNotIn("Accroche", neuf)


if __name__ == "__main__":
    unittest.main()
