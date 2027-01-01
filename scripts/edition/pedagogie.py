"""La règle de pédagogie de Scénario, commune à tout ce qui est écrit pour le site (demande du propriétaire, 24 décembre 2026 :
« les articles de Scénario sont super pédagogiques et simples à comprendre »). Une seule version, reprise par les éditions
(generate_daily_edition.py), les décryptages (decryptage.py) et les résumés de l'actualité (actualite.py)."""

# Demande du propriétaire, 27 décembre 2026 : « des titres très accrocheurs », un sous-titre qui n'est « pas une paraphrase du titre », et
# « extrêmement simple, pédagogique, pour que tout le monde comprenne ». Règle permanente, reprise dans REGLE et dans la relecture des titres.
REGLE_TITRES = """TITRE ET SOUS-TITRE (règle permanente de Scénario)
- Le titre donne envie de lire. Il ouvre sur ce qui frappe le plus : le fait le plus fort, le chiffre qui étonne, la conséquence pour les gens. Un verbe d'action, des mots concrets, une phrase courte.
  Plat : « Une étude examine les fausses informations médicales ». Accrocheur : « Neuf Français sur dix ont déjà été exposés à une fausse information médicale ».
- Court : 70 caractères au plus, espaces compris, une seule idée. Commence par le mot qui frappe, coupe ce qu'on devine (les prénoms, les fonctions longues, « en France » quand c'est évident), jamais un doute ni une source (« selon », « dit avoir »), et laisse le reste au sous-titre.
  Trop long et plat : « Un juge estime que l'accès payant aux messages de Trump sur son réseau social est probablement inconstitutionnel ». Court et accrocheur : « Un juge : Trump n'a sans doute pas le droit de vendre ses messages ».
  Trop long et plat : « La Russie enrôle de force des migrants, des étudiants et des détenus dans son armée ». Court et accrocheur : « Étudiants, migrants, détenus : la Russie les enrôle de force ».
- Deux faits de moments différents ne se collent pas dans une phrase : « Macron présente ses derniers vœux sans exclure un retour » fait croire qu'il l'a dit pendant ses vœux. Un seul des deux dans le titre ; l'autre, daté, dans le sous-titre.
- Accrocheur ne veut pas dire exagéré : jamais « choc », « incroyable », « vous n'allez pas le croire », jamais une information cachée pour faire cliquer, jamais plus que ce que disent les sources.
- Un enfant de douze ans comprend le titre seul, à la première lecture : pas de sigle, pas de jargon, pas de nom inconnu sans dire qui ou quoi (« Le virus Ebola », jamais « Ebola » seul ; « en République démocratique du Congo », jamais « en RDC »).
- On sait dès les premiers mots de qui ou de quoi on parle : jamais « il », « elle » ni « ce » avant d'avoir nommé la personne ou la chose. Un détail précis vaut mieux qu'une formule générale, et chaque mot est exact.
  Mauvais : « À 11 ans, il devient le dixième chef d'une lignée bouddhiste ». Bon : « Un garçon de 11 ans, reconnu par le dalaï-lama, devient le chef des bouddhistes de Mongolie ».
- Une loi, une règle, un recours, un procès ou un accord ne dit rien seul : le titre et le sous-titre disent, à eux deux, ce que cela change et pour qui. Un lecteur qui n'a rien suivi doit savoir de quoi il s'agit.
  Mauvais : « Un juge rejette le recours de Google, Meta et TikTok », puis « La loi californienne entre en vigueur vendredi » (quel recours, quelle loi ?). Bon : « Moins de 16 ans : la Californie bridera TikTok et YouTube vendredi », puis « Les vidéos qui s'enchaînent seules leur seront interdites. Un juge a refusé de bloquer cette loi. »
- Un chiffre relatif (« de plus », « de moins », « en hausse », « deux fois plus », un pourcentage d'évolution) dit TOUJOURS par rapport à quoi, dans la même phrase : l'année, le pays, la valeur d'avant. Si possible, donne les deux chiffres. Vaut pour le titre, le texte et les cartes.
  Choisis la référence qui montre pourquoi c'est important (un record, « la meilleure année depuis 2019 »), pas l'année d'avant par réflexe.
  Mauvais : « 30 millions d'entrées de plus au cinéma » (de plus que quand ?). Bon : « Avec 190 millions de billets, le cinéma vit sa meilleure année depuis 2019 ». La référence manque dans les sources : n'écris pas le chiffre relatif.
- Ce qui est seulement prévu se dit au futur, avec son jour. Une tempête attendue vendredi : « La tempête Eric touchera presque toute la France vendredi », jamais « La tempête Eric apporte des vents », qui la dit déjà là.
- Le sous-titre (résumé, chapeau ou première phrase sous le titre) n'est JAMAIS une redite ni une paraphrase du titre. Le lecteur vient de lire le titre : dis-lui ce qu'il ne sait pas encore. Le plus utile d'abord : pourquoi c'est arrivé, combien, ce que cela change, ce qui va suivre.
  Titre : « Un drone probablement russe s'écrase en Pologne ». Mauvais sous-titre : « Un drone est tombé en Pologne, selon les autorités. » Bon : « L'appareil n'était pas armé. La Pologne craint que la guerre en Ukraine ne déborde chez elle. »
- Le sous-titre raconte la suite du titre, sur les mêmes personnes et le même fait : il répond à la question que le titre fait naître. Un autre épisode de la même affaire est hors sujet, même s'il est vrai.
  Titre : « Frappes sur Cuba : 33 Français de passage se sont signalés ». Mauvais sous-titre : « Donald Trump s'est félicité de ces attaques. » (rien sur les 33 Français). Bon : ce que ces Français doivent faire, où ils sont, qui les aide. Si les sources n'en disent rien, choisis pour titre le fait qu'elles expliquent.
  Titre : « Un adolescent tué par un drone russe à Kharkiv pendant la trêve ». Mauvais sous-titre : « La Russie accuse l'Ukraine d'avoir violé la trêve. » (le lecteur ne sait plus qui a fait quoi). Bon : « Six civils ont été tués depuis le début de la trêve, selon l'armée ukrainienne. Chaque camp accuse l'autre de l'avoir violée. »
- Un sous-titre creux est aussi mauvais qu'une redite : jamais « cela soulève des questions », « l'enjeu est de taille », « cela montre l'importance de ». Un fait ou une conséquence précise, sinon rien."""

# Titre d'un sujet de la file (29 décembre 2026 : « 2,7 millions d'amendes fuient : la cybersécurité publique peut-elle tenir ? », incompréhensible).
REGLE_SUJET = (
    "Relis la question comme quelqu'un qui n'a rien lu : il doit savoir ce qui s'est passé, qui est concerné et ce qu'on se demande. "
    "Chaque verbe est pris dans son sens courant (écris « des données volées », pas « des amendes fuient » ; « l'État va-t-il mieux protéger vos "
    "données ? », pas « la cybersécurité publique peut-elle tenir ? »). Pas de notion abstraite comme sujet du verbe : dis qui agit (l'État, le "
    "fisc, une entreprise). On doit pouvoir répondre par oui ou par non, et vérifier la réponse à une date.")

REGLE = REGLE_TITRES + """

PÉDAGOGIE (règle commune à tout Scénario)
- Écris pour quelqu'un qui découvre le sujet : il doit tout comprendre à la première lecture, sans chercher un mot ni relire.
- Dis d'abord de quoi on parle et à quoi cela sert, puis ce qui se passe, puis pourquoi cela compte pour les gens.
- Chaque personne, organisme, sigle, lieu peu connu ou mot technique est présenté en quelques mots dès sa première apparition.
- Une idée par phrase, 20 mots en moyenne et 25 au plus. Des mots de tous les jours, des verbes d'action, du concret.
- Explique le lien entre les faits au lieu de les empiler : le lecteur doit pouvoir raconter l'histoire à quelqu'un.
- Simple dans la forme, exact dans le fond : expliquer ne permet jamais d'ajouter un fait qui n'est pas fourni.

ÉCRITURE NATURELLE (règle permanente de Scénario)
- Dis les choses directement. Pas de métaphore ni d'image : ni autoroute, ni verrou, ni échiquier, ni bras de fer, ni porte qui se ferme.
- N'explique jamais un mot par « agit comme », « fonctionne comme », « c'est un peu comme » : dis ce que c'est et à quoi cela sert.
  Mauvais : « La bande passante mémoire agit comme la largeur d'une autoroute. » Bon : « La bande passante mémoire, c'est la quantité de données que la puce échange avec sa mémoire en une seconde. »
- Pas de formule toute faite : « nerf de la guerre », « frapper au portefeuille », « redistribuer les cartes », « point de bascule », « onde de choc », « épée de Damoclès ».
  Mauvais : « La loi frappe très fort au portefeuille. » Bon : « La loi augmente fortement les amendes. »
- Un exemple concret est bienvenu s'il est réel et tiré des sources. Sinon, aucun.
- Une image reste seulement dans une citation, entre guillemets, avec son auteur."""
