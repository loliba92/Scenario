import unittest

import controle_ecrans as c


def accueil(*cartes, note="3"):
    lis = "".join(f'<li><a href="actualite.html#n-{i}"><span class="ach-titre">{t}</span></a></li>' for i, t in cartes)
    return f'<ol class="ach-liste">{lis}</ol><p class="mh-gen"><b>{note}<i>/10</i></b></p>'


def fil(*cartes, lecteur=None):
    f = "".join(f'<article class="fl" id="n-{i}"></article>' for i, _ in cartes)
    t = "".join(f'<article data-tete="1" class="nw" data-id="{i}" data-date="2026-12-25"><h3 class="nw-titre">{x}</h3></article>' for i, x in (cartes if lecteur is None else lecteur))
    return f'{f}<template id="liste-semaine">{t}</template><script type="application/json" id="climat-jours">{{"2026-12-25": {{"s": 27, "f": []}}}}</script>'


CLIMAT = '<div class="cl-jours"><div><b>3</b></div></div>'
A, B = ("a", "Le pape prie pour la paix de Noël"), ("b", "Trump décidera d'une intervention contre Cuba")
REDITE = ("d", "Le pape espère la paix pour Noël")


class ControleEcransTest(unittest.TestCase):
    def test_ecrans_d_accord(self):
        self.assertEqual(c.controler(accueil(A, B), fil(A, B), CLIMAT), [])

    def test_chaque_desaccord_est_signale(self):
        for attendu, args in (("même histoire deux fois", (accueil(A, REDITE), fil(A, REDITE), CLIMAT)),
                              ("il manque une actualité", (accueil(A, B), fil(A, B, lecteur=[A]), CLIMAT)),
                              ("pas dans le même ordre", (accueil(A, B), fil(B, A), CLIMAT)),
                              ("absente du fil", (accueil(A, B), fil(A), CLIMAT)),
                              ("Note du jour différente", (accueil(A, B, note="4"), fil(A, B), CLIMAT))):
            self.assertTrue(any(attendu in x for x in c.controler(*args)), attendu)

    def test_un_lieu_compose_ne_fait_pas_une_repetition(self):
        self.assertEqual(c.repetitions(["Seine-Saint-Denis : trois structures dissoutes", "Un homme retrouvé en Seine-Saint-Denis"]), [])


if __name__ == "__main__":
    unittest.main()
