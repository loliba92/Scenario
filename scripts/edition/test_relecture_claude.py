import datetime as dt
import os
import unittest
from unittest import mock

import relecture_claude as rc


def c(chemin, ancien, nouveau):
    return {"chemin": chemin, "ancien": ancien, "nouveau": nouveau, "raison": "r"}


class TestRelectureClaude(unittest.TestCase):
    def test_correction_au_bon_endroit(self):
        d = {"cards": {"stable": {"why": ["un", "Trente-deux bombes sont tombées."]}}}
        faites, refus = rc.appliquer(d, [c("cards.stable.why[1]", "Trente-deux bombes", "Des bombes")])
        self.assertEqual((len(faites), refus, d["cards"]["stable"]["why"][1]), (1, [], "Des bombes sont tombées."))

    def test_ce_qui_est_refuse(self):
        d = {"dek": ["a a", "Un fait."], "reponse": {"mot": "non", "pct": 80}, "question_text": "Q ?"}
        demandes = [c("dek[0]", "a", "b"), c("dek[9]", "a", "b"), c("reponse.mot", "non", "oui"), c("reponse.pct", "80", "20"), c("question_text", "Q", "R"),
                    c("dek[1]", "Un fait.", ""), c("dek[1]", "Un fait", "<script>x</script>"), c("dek[1]", "Un fait", "Voir https://exemple.fr"), c("dek[1]", "fait", "x" * 400)]
        avant = repr(d)
        faites, refus = rc.appliquer(d, demandes)
        self.assertEqual((faites, len(refus), repr(d)), ([], len(demandes), avant))

    def test_passage_au_secours(self):
        mardi = dt.datetime(2026, 12, 29, 13, 30, tzinfo=rc.dossier.PARIS)
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "x"}):
            with mock.patch.object(rc, "claude", side_effect=RuntimeError("Invalid auth token")):
                self.assertEqual(rc.par_claude("", mardi)[::2], (None, True))         # jeton refusé : le propriétaire est prévenu
            entame = [{"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {"seven_day": {"utilization": .97}, "five_hour": {"utilization": .1}}}}]
            with mock.patch.object(rc, "claude", return_value=entame) as appel:
                self.assertEqual(rc.par_claude("", mardi), (None, "le forfait est à préserver", False))
                self.assertEqual(appel.call_count, 1)

    def test_part_du_forfait(self):
        e = {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {"seven_day": {"utilization": .12}, "five_hour": {"utilization": .28}}}}
        self.assertEqual([round(x) for x in rc.fenetres([{"type": "system"}, e])], [12, 28])
        self.assertEqual(rc.fenetres([]), (None, None))


if __name__ == "__main__":
    unittest.main()
