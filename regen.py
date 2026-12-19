import json, sys
sys.path.insert(0,'/home/user/Scenario/scripts/edition')
import actualite as a
d=json.loads(a.HISTORIQUE.read_text(encoding='utf-8'))
a.rattacher_scenarios(d); a.toujours_un_resume(d)
hist,reg=a.classer_themes(d, avec_modele=False, ecrire=False)
a.SORTIE.write_text(a.rendre_page(d,hist,reg),encoding='utf-8')
