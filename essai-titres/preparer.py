import copy,json,os,sys
sys.path.insert(0,'scripts/edition')
import actualite as a
d=json.load(open('data/actualite.json'));choix=[];vus=[]
for j in ('2026-12-29','2026-12-28'):
    n=0
    for i in d['jours'][j]:
        if n==5 or (i.get('note') or 0)<3 or not i.get('en_clair') or not i.get('titre_fr') or not i.get('titre_court') or not i.get('extraits') or i.get('doublon_de') or i.get('incoherent') or i.get('titre_a_revoir'): continue
        m=a.mots_cles(i['titre_fr'])
        if any(m&v for v in vus): continue
        vus.append(m);choix.append(i);n+=1
CL=('titre_fr','titre_court','en_clair')
avant={i['id']:{c:i[c] for c in CL} for i in choix}
fiches=copy.deepcopy(choix)
for f in fiches:
    for c in CL+('titre_relu','sans_fait'): f.pop(c,None)
dd={'genere_le':d['genere_le'],'jours':{d['genere_le']:fiches}}
a.expliquer(dd)
json.dump({'donnees':dd,'avant':avant},open('essai-titres/fiches.json','w'),ensure_ascii=False,indent=1)
for f in fiches: print('-',f.get('titre_fr'),'||',avant[f['id']]['titre_fr'])
