"""Sources de la veille par flux : un flux par ligne, avec sa famille, ses registres, sa langue et son pays.

Fichier de données (généré à partir de tests réels le 30 novembre 2026) : ajouter ou retirer une
ligne suffit. Écartés après essai : Les Échos, TechCrunch, Reuters, Reddit, La Croix, L'Équipe,
Eurostat/INSEE/AIE/FMI/OCDE (blocage ou erreur), Bruegel (flux figé depuis 100 jours).
"""

SOURCES_TEXTE = r'''
# nom | url | famille | registres | langue | pays
# familles : actu (titres du jour), fond (analyses, idées, think tanks), recherche (science, institutions)
# registres : T=tous (généraliste) G=géopolitique F=france E=économie S=sciences C=culture P=sport U=grand futur
Le Monde — une|https://www.lemonde.fr/rss/une.xml|actu|T|fr|FR
Le Monde — politique|https://www.lemonde.fr/politique/rss_full.xml|actu|F|fr|FR
Le Monde — société|https://www.lemonde.fr/societe/rss_full.xml|actu|F|fr|FR
Le Monde — éducation|https://www.lemonde.fr/education/rss_full.xml|actu|F|fr|FR
Le Monde — économie française|https://www.lemonde.fr/economie-francaise/rss_full.xml|actu|FE|fr|FR
Le Monde — économie|https://www.lemonde.fr/economie/rss_full.xml|actu|E|fr|FR
Le Monde — entreprises|https://www.lemonde.fr/entreprises/rss_full.xml|actu|E|fr|FR
Le Monde — international|https://www.lemonde.fr/international/rss_full.xml|actu|G|fr|FR
Le Monde — Europe|https://www.lemonde.fr/europe/rss_full.xml|actu|GE|fr|FR
Le Monde — Proche-Orient|https://www.lemonde.fr/proche-orient/rss_full.xml|actu|G|fr|FR
Le Monde — Afrique|https://www.lemonde.fr/afrique/rss_full.xml|actu|G|fr|FR
Le Monde — Amériques|https://www.lemonde.fr/ameriques/rss_full.xml|actu|G|fr|FR
Le Monde — Asie-Pacifique|https://www.lemonde.fr/asie-pacifique/rss_full.xml|actu|G|fr|FR
Le Monde — planète|https://www.lemonde.fr/planete/rss_full.xml|actu|SU|fr|FR
Le Monde — énergies|https://www.lemonde.fr/energies/rss_full.xml|actu|SUE|fr|FR
Le Monde — santé|https://www.lemonde.fr/sante/rss_full.xml|actu|S|fr|FR
Le Monde — culture|https://www.lemonde.fr/culture/rss_full.xml|actu|C|fr|FR
Le Monde — cinéma|https://www.lemonde.fr/cinema/rss_full.xml|actu|C|fr|FR
Le Monde — musiques|https://www.lemonde.fr/musiques/rss_full.xml|actu|C|fr|FR
Le Monde — livres|https://www.lemonde.fr/livres/rss_full.xml|actu|C|fr|FR
Le Monde — sport|https://www.lemonde.fr/sport/rss_full.xml|actu|P|fr|FR
Le Monde — football|https://www.lemonde.fr/football/rss_full.xml|actu|P|fr|FR
Le Monde — rugby|https://www.lemonde.fr/rugby/rss_full.xml|actu|P|fr|FR
Le Monde — pixels|https://www.lemonde.fr/pixels/rss_full.xml|actu|SU|fr|FR
Le Monde — sciences|https://www.lemonde.fr/sciences/rss_full.xml|fond|SU|fr|FR
Le Monde — idées|https://www.lemonde.fr/idees/rss_full.xml|fond|UFE|fr|FR
Le Monde — Décodeurs|https://www.lemonde.fr/les-decodeurs/rss_full.xml|fond|F|fr|FR
Le Figaro — à la une|https://www.lefigaro.fr/rss/figaro_actualites-a-la-une.xml|actu|T|fr|FR
Le Figaro — international|https://www.lefigaro.fr/rss/figaro_international.xml|actu|G|fr|FR
Le Figaro — économie|https://www.lefigaro.fr/rss/figaro_economie.xml|actu|E|fr|FR
Le Figaro — sciences|https://www.lefigaro.fr/rss/figaro_sciences.xml|actu|S|fr|FR
Libération|https://www.liberation.fr/arc/outboundfeeds/rss-all/|actu|T|fr|FR
Libération — économie|https://www.liberation.fr/arc/outboundfeeds/rss/category/economie/|actu|E|fr|FR
Libération — international|https://www.liberation.fr/arc/outboundfeeds/rss/category/international/|actu|G|fr|FR
Libération — politique|https://www.liberation.fr/arc/outboundfeeds/rss/category/politique/|actu|F|fr|FR
Libération — sciences|https://www.liberation.fr/arc/outboundfeeds/rss/category/sciences/|actu|S|fr|FR
France Info|https://www.francetvinfo.fr/titres.rss|actu|T|fr|FR
France Info — monde|https://www.francetvinfo.fr/monde.rss|actu|G|fr|FR
France Info — économie|https://www.francetvinfo.fr/economie.rss|actu|E|fr|FR
France Info — politique|https://www.francetvinfo.fr/politique.rss|actu|F|fr|FR
France Info — sciences|https://www.francetvinfo.fr/sciences.rss|actu|S|fr|FR
France Info — culture|https://www.francetvinfo.fr/culture.rss|actu|C|fr|FR
France Info — sports|https://www.francetvinfo.fr/sports.rss|actu|P|fr|FR
France 24|https://www.france24.com/fr/rss|actu|T|fr|FR
France 24 — économie|https://www.france24.com/fr/economie/rss|actu|E|fr|FR
France 24 — Europe|https://www.france24.com/fr/europe/rss|actu|G|fr|FR
France 24 — Moyen-Orient|https://www.france24.com/fr/moyen-orient/rss|actu|G|fr|FR
France 24 — Asie-Pacifique|https://www.france24.com/fr/asie-pacifique/rss|actu|G|fr|FR
France 24 — Afrique|https://www.france24.com/fr/afrique/rss|actu|G|fr|FR
RFI|https://www.rfi.fr/fr/rss|actu|T|fr|FR
RFI — économie|https://www.rfi.fr/fr/economie/rss|actu|E|fr|FR
RFI — Afrique|https://www.rfi.fr/fr/afrique/rss|actu|G|fr|FR
RFI — Moyen-Orient|https://www.rfi.fr/fr/moyen-orient/rss|actu|G|fr|FR
20 Minutes|https://www.20minutes.fr/feeds/rss-une.xml|actu|T|fr|FR
Ouest-France|https://www.ouest-france.fr/rss/une|actu|TF|fr|FR
L'Express|https://www.lexpress.fr/rss/alaune.xml|actu|TF|fr|FR
Le Nouvel Obs|https://www.nouvelobs.com/a-la-une/rss.xml|actu|TF|fr|FR
BFM TV|https://www.bfmtv.com/rss/news-24-7/|actu|T|fr|FR
BFM — économie|https://www.bfmtv.com/rss/economie/|actu|E|fr|FR
RMC Sport|https://rmcsport.bfmtv.com/rss/fil-sport/|actu|P|fr|FR
Rugbyrama|https://www.rugbyrama.fr/rss.xml|actu|P|fr|FR
La Tribune|https://www.latribune.fr/rss/rubriques/actualite.html|actu|E|fr|FR
Challenges|https://www.challenges.fr/rss.xml|actu|E|fr|FR
Mediapart|https://www.mediapart.fr/articles/feed|actu|F|fr|FR
Courrier international|https://www.courrierinternational.com/feed/all/rss.xml|actu|GC|fr|FR
Euractiv France|https://www.euractiv.fr/feed/|actu|GE|fr|EU
Toute l'Europe|https://www.touteleurope.eu/feed/|fond|GE|fr|EU
Euronews|https://www.euronews.com/rss?level=theme&name=news|actu|TG|en|EU
Télérama|https://www.telerama.fr/rss/une.xml|actu|C|fr|FR
Allociné|https://www.allocine.fr/rss/news.xml|actu|C|fr|FR
France Culture|https://www.radiofrance.fr/franceculture/rss|fond|CU|fr|FR
Connaissance des arts|https://www.connaissancedesarts.com/feed/|actu|C|fr|FR
Numerama|https://www.numerama.com/feed/|actu|SU|fr|FR
Clubic|https://www.clubic.com/feed/news.rss|actu|SU|fr|FR
ZDNet France|https://www.zdnet.fr/feeds/rss/actualites/|actu|SU|fr|FR
Le Monde Informatique|https://www.lemondeinformatique.fr/rss/|actu|SU|fr|FR
Futura Sciences|https://www.futura-sciences.com/rss/actualites.xml|actu|SU|fr|FR
Sciences et Avenir|https://www.sciencesetavenir.fr/rss.xml|actu|SU|fr|FR
Reporterre|https://reporterre.net/spip.php?page=backend|actu|SU|fr|FR
Inserm|https://www.inserm.fr/feed/|recherche|S|fr|FR
The Conversation France|https://theconversation.com/fr/articles.atom|fond|UFSEG|fr|FR
The Conversation — économie|https://theconversation.com/fr/economie.atom|fond|UE|fr|FR
The Conversation Europe|https://theconversation.com/europe/articles.atom|fond|UGE|en|EU
IRIS|https://www.iris-france.org/feed/|fond|G|fr|FR
Nations unies (fr)|https://news.un.org/feed/subscribe/fr/news/all/rss.xml|recherche|GU|fr|INT
BBC News|https://feeds.bbci.co.uk/news/rss.xml|actu|T|en|GB
BBC World|https://feeds.bbci.co.uk/news/world/rss.xml|actu|G|en|GB
BBC — Moyen-Orient|https://feeds.bbci.co.uk/news/world/middle_east/rss.xml|actu|G|en|GB
BBC — Asie|https://feeds.bbci.co.uk/news/world/asia/rss.xml|actu|G|en|GB
BBC — Afrique|https://feeds.bbci.co.uk/news/world/africa/rss.xml|actu|G|en|GB
BBC — économie|https://feeds.bbci.co.uk/news/business/rss.xml|actu|E|en|GB
BBC — science|https://feeds.bbci.co.uk/news/science_and_environment/rss.xml|actu|SU|en|GB
BBC — technologie|https://feeds.bbci.co.uk/news/technology/rss.xml|actu|SU|en|GB
The Guardian — monde|https://www.theguardian.com/world/rss|actu|G|en|GB
The Guardian — économie|https://www.theguardian.com/business/rss|actu|E|en|GB
The Guardian — science|https://www.theguardian.com/science/rss|actu|SU|en|GB
The Guardian — environnement|https://www.theguardian.com/environment/rss|actu|SU|en|GB
The Guardian — technologie|https://www.theguardian.com/technology/rss|actu|SU|en|GB
New York Times — monde|https://rss.nytimes.com/services/xml/rss/nyt/World.xml|actu|G|en|US
New York Times — économie|https://rss.nytimes.com/services/xml/rss/nyt/Business.xml|actu|E|en|US
New York Times — science|https://rss.nytimes.com/services/xml/rss/nyt/Science.xml|actu|SU|en|US
New York Times — technologie|https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml|actu|SU|en|US
Washington Post — monde|https://feeds.washingtonpost.com/rss/world|actu|G|en|US
NPR|https://feeds.npr.org/1004/rss.xml|actu|G|en|US
Al Jazeera|https://www.aljazeera.com/xml/rss/all.xml|actu|G|en|QA
Deutsche Welle|https://rss.dw.com/rdf/rss-en-all|actu|GE|en|DE
South China Morning Post|https://www.scmp.com/rss/91/feed|actu|G|en|HK
Japan Times|https://www.japantimes.co.jp/feed/|actu|G|en|JP
Straits Times|https://www.straitstimes.com/news/world/rss.xml|actu|G|en|SG
The Hindu — international|https://www.thehindu.com/news/international/feeder/default.rss|actu|G|en|IN
Financial Times|https://www.ft.com/rss/home/international|actu|EG|en|GB
The Economist — international|https://www.economist.com/international/rss.xml|fond|GU|en|GB
The Economist — économie|https://www.economist.com/finance-and-economics/rss.xml|fond|E|en|GB
The Economist — science|https://www.economist.com/science-and-technology/rss.xml|fond|SU|en|GB
MarketWatch|https://feeds.marketwatch.com/marketwatch/topstories/|actu|E|en|US
Investing.com|https://www.investing.com/rss/news.rss|actu|E|en|US
Banque centrale européenne|https://www.ecb.europa.eu/rss/press.html|recherche|E|en|EU
Réserve fédérale|https://www.federalreserve.gov/feeds/press_all.xml|recherche|E|en|US
Banque des règlements internationaux|https://www.bis.org/doclist/bis_fsi_publs.rss|recherche|E|en|INT
Project Syndicate|https://www.project-syndicate.org/rss|fond|UEG|en|INT
Foreign Affairs|https://www.foreignaffairs.com/rss.xml|fond|G|en|US
Foreign Policy|https://foreignpolicy.com/feed/|fond|G|en|US
War on the Rocks|https://warontherocks.com/feed/|fond|G|en|US
The Interpreter (Lowy)|https://www.lowyinstitute.org/the-interpreter/rss.xml|fond|G|en|AU
Nations unies (en)|https://news.un.org/feed/subscribe/en/news/all/rss.xml|recherche|GU|en|INT
Organisation mondiale de la santé|https://www.who.int/rss-feeds/news-english.xml|recherche|S|en|INT
GIEC|https://www.ipcc.ch/feed/|recherche|SU|en|INT
Our World in Data|https://ourworldindata.org/atom.xml|recherche|UES|en|INT
Nature|https://www.nature.com/nature.rss|recherche|SU|en|GB
Science|https://www.science.org/rss/news_current.xml|recherche|SU|en|US
Phys.org|https://phys.org/rss-feed/|recherche|SU|en|US
ScienceDaily|https://www.sciencedaily.com/rss/all.xml|recherche|SU|en|US
New Scientist|https://www.newscientist.com/feed/home/|recherche|SU|en|GB
Quanta Magazine|https://www.quantamagazine.org/feed/|recherche|SU|en|US
Scientific American|https://www.scientificamerican.com/platform/syndication/rss/|recherche|SU|en|US
MIT Technology Review|https://www.technologyreview.com/feed/|fond|SU|en|US
NASA|https://www.nasa.gov/feed/|recherche|SU|en|US
Carbon Brief|https://www.carbonbrief.org/feed/|fond|SU|en|GB
Ars Technica|https://arstechnica.com/feed/|actu|SU|en|US
Wired|https://www.wired.com/feed/rss|actu|SU|en|US
The Verge|https://www.theverge.com/rss/index.xml|actu|SU|en|US
Hacker News|https://hnrss.org/frontpage|actu|U|en|US
Noema|https://www.noemamag.com/feed/|fond|U|en|US
Aeon|https://aeon.co/feed.rss|fond|UC|en|GB
ESPN|https://www.espn.com/espn/rss/news|actu|P|en|US
Variety|https://variety.com/feed/|actu|C|en|US
The Hollywood Reporter|https://www.hollywoodreporter.com/feed/|actu|C|en|US
Rolling Stone|https://www.rollingstone.com/feed/|actu|C|en|US
Pitchfork|https://pitchfork.com/feed/feed-news/rss|actu|C|en|US
# --- Ajout du 10 décembre 2026 : blogs d'opinion et d'analyse (liste du propriétaire, flux testés) ---
Les Crises|https://feeds.feedburner.com/les-crises-fr|fond|GE|fr|FR
Slate.fr|https://www.slate.fr/rss.xml|actu|T|fr|FR
Eurotopics (revue de presse européenne)|https://www.eurotopics.net/export/fr/rss.xml|fond|GE|fr|EU
Blogs du Monde diplomatique|https://blog.mondediplo.net/spip.php?page=backend|fond|G|fr|FR
# --- Ajouts du 9 décembre 2026 : liste du propriétaire (tech, numérique, économie), flux testés ---
Le Monde — en continu|https://www.lemonde.fr/rss/en_continu.xml|actu|T|fr|FR
Next (ex-Next INpact)|https://next.ink/feed|actu|SU|fr|FR
Korben|https://korben.info/feed|actu|SU|fr|FR
Frandroid|https://www.frandroid.com/feed|actu|SU|fr|FR
Journal du Geek|https://www.journaldugeek.com/feed|actu|SU|fr|FR
01net|https://www.01net.com/feed|actu|SU|fr|FR
Presse-Citron|https://www.presse-citron.net/feed|actu|SUE|fr|FR
PhonAndroid|https://www.phonandroid.com/feed|actu|SU|fr|FR
Be Geek|https://www.begeek.fr/feed|actu|SU|fr|FR
FrenchWeb|https://www.frenchweb.fr/feed|actu|SE|fr|FR
TechCrunch|https://techcrunch.com/feed/|actu|SUE|en|US
Engadget|https://www.engadget.com/rss.xml|actu|SU|en|US
TechRadar|https://www.techradar.com/rss|actu|SU|en|GB
Gizmodo|https://gizmodo.com/rss|actu|SU|en|US
9to5Google|https://9to5google.com/feed/|actu|SU|en|US
The Hacker News (cybersécurité)|https://feeds.feedburner.com/TheHackersNews|actu|SU|en|US
OpenAI News|https://openai.com/news/rss.xml|recherche|SU|en|US
Blog de Claude (Anthropic)|https://claude.com/blog/rss.xml|actu|SU|en|US
Nature Communications|https://feeds.nature.com/ncomms/rss/current|recherche|S|en|GB
New York Times — une|https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml|actu|T|en|US
Wall Street Journal — monde|https://feeds.content.dowjones.io/public/rss/RSSWorldNews|actu|G|en|US
Wall Street Journal — marchés|https://feeds.content.dowjones.io/public/rss/RSSMarketsMain|actu|E|en|US
Business Insider|https://www.businessinsider.com/rss|actu|E|en|US
Axios|https://api.axios.com/feed/top/|actu|T|en|US
# --- Ajout du 10 décembre 2026 : économie, politiques publiques, politique et idées (liste du propriétaire, flux testés) ---
Alternatives Économiques|https://www.alternatives-economiques.fr/rss.xml|actu|E|fr|FR
Le Monde diplomatique|https://www.monde-diplomatique.fr/rss/|fond|G|fr|FR
Vie-publique — actualités|https://www.vie-publique.fr/actualites-feeds.xml|fond|F|fr|FR
Vie-publique — lois|https://www.vie-publique.fr/lois-feeds.xml|fond|F|fr|FR
Politis|https://www.politis.fr/flux-rss/|actu|F|fr|FR
Regards|https://regards.fr/feed/|fond|F|fr|FR
Usbek & Rica|https://usbeketrica.com/rss|fond|U|fr|FR
Public Sénat|https://www.publicsenat.fr/feed|actu|F|fr|FR
LCP (La Chaîne parlementaire)|https://lcp.fr/rss-actualites.xml|actu|F|fr|FR
The Intercept|https://theintercept.com/feed/?rss|actu|G|en|US
Jacobin|https://jacobin.com/feed/|fond|EG|en|US
# --- Ajouts du 9 décembre 2026 : Europe, Asie, Océanie, Afrique, Amérique du Nord (flux testés, lus par l'analyseur réel) ---
Euractiv|https://www.euractiv.com/feed/|actu|GE|en|EU
Euronews (fr)|https://fr.euronews.com/rss?format=mrss|actu|TG|fr|EU
The Telegraph|https://www.telegraph.co.uk/rss.xml|actu|T|en|GB
Sky News — monde|https://feeds.skynews.com/feeds/rss/world.xml|actu|G|en|GB
Politico Europe|https://www.politico.eu/feed/|actu|GE|en|EU
RTE (Irlande)|https://www.rte.ie/feeds/rss/?index=/news/|actu|T|en|IE
DutchNews (Pays-Bas)|https://www.dutchnews.nl/feed/|actu|G|en|NL
ANSA (Italie, en anglais)|https://www.ansa.it/english/news/english_nr_rss.xml|actu|T|en|IT
El País (Espagne, en anglais)|https://feeds.elpais.com/mrss-s/pages/ep/site/english.elpais.com/portada|actu|T|en|ES
Notes from Poland|https://notesfrompoland.com/feed/|actu|G|en|PL
Kyiv Independent|https://kyivindependent.com/feed/rss/|actu|G|en|UA
RTBF (Belgique)|https://rss.rtbf.be/article/rss/highlight_rtbf_info.xml|actu|T|fr|BE
La Libre (Belgique)|https://www.lalibre.be/arc/outboundfeeds/rss/?outputType=xml|actu|T|fr|BE
RTS (Suisse)|https://www.rts.ch/info/monde/?format=rss/news|actu|G|fr|CH
Yonhap (Corée du Sud)|https://en.yna.co.kr/RSS/news.xml|actu|G|en|KR
Korea Times|https://www.koreatimes.co.kr/www/rss/world.xml|actu|G|en|KR
Channel NewsAsia (Singapour)|https://www.channelnewsasia.com/rssfeeds/8395986|actu|G|en|SG
Times of India|https://timesofindia.indiatimes.com/rssfeedstopstories.cms|actu|T|en|IN
Hindustan Times — monde|https://www.hindustantimes.com/feeds/rss/world-news/rssfeed.xml|actu|G|en|IN
NDTV (Inde)|https://feeds.feedburner.com/ndtvnews-top-stories|actu|T|en|IN
Dawn (Pakistan)|https://www.dawn.com/feeds/home|actu|G|en|PK
Bangkok Post (Thaïlande)|https://www.bangkokpost.com/rss/data/topstories.xml|actu|G|en|TH
Rappler (Philippines)|https://www.rappler.com/feed/|actu|G|en|PH
The Diplomat|https://thediplomat.com/feed/|fond|G|en|US
Asia Times|https://asiatimes.com/feed/|fond|G|en|HK
ABC Australie|https://www.abc.net.au/news/feed/51120/rss.xml|actu|T|en|AU
Sydney Morning Herald|https://www.smh.com.au/rss/feed.xml|actu|T|en|AU
Stuff (Nouvelle-Zélande)|https://www.stuff.co.nz/rss|actu|T|en|NZ
Haaretz (Israël)|https://www.haaretz.com/srv/haaretz-latest-headlines|actu|G|en|IL
Daily Maverick (Afrique du Sud)|https://www.dailymaverick.co.za/dmrss/|actu|G|en|ZA
Jeune Afrique|https://www.jeuneafrique.com/feed/|actu|G|fr|FR
Le Devoir (Québec)|https://www.ledevoir.com/rss/manchettes.xml|actu|T|fr|CA
Radio-Canada|https://ici.radio-canada.ca/rss/4159|actu|T|fr|CA
The Globe and Mail (Canada)|https://www.theglobeandmail.com/arc/outboundfeeds/rss/category/world/|actu|G|en|CA
Buenos Aires Times|https://www.batimes.com.ar/feed|actu|G|en|AR
# --- Ajout du 10 décembre 2026 : presse d'enquête, critique des médias, tech et libertés (liste du propriétaire, flux testés) ---
Disclose|https://disclose.ngo/feed/|fond|F|fr|FR
Blast|https://api.blast-info.fr/rss.xml|actu|F|fr|FR
Reflets.info|https://reflets.info/feeds/public|fond|FU|fr|FR
StreetPress|https://www.streetpress.com/rss.xml|actu|F|fr|FR
Les Jours|https://lesjours.fr/rss.xml|fond|F|fr|FR
Basta!|https://basta.media/spip.php?page=backend|actu|FS|fr|FR
Acrimed|https://www.acrimed.org/spip.php?page=backend|fond|F|fr|FR
Arrêt sur images|https://api.arretsurimages.net/api/public/rss/all-content|fond|F|fr|FR
La Quadrature du Net|https://www.laquadrature.net/feed/|fond|SU|fr|FR
Blog de Stéphane Bortzmeyer|https://www.bortzmeyer.org/feed-full.atom|fond|SU|fr|FR
Ploum.net|https://ploum.net/feed/|fond|U|fr|BE
# Retiré le 21 décembre 2026 : blog de liens personnels, rattaché à des sujets sans rapport.
# Liens en vrac de Sebsauvage|https://sebsauvage.net/links/?do=rss|fond|SU|fr|FR
ProPublica|http://feeds.propublica.org/propublica/main|actu|G|en|US
404 Media|https://www.404media.co/rss/|actu|SU|en|US
Schneier on Security|https://www.schneier.com/blog/atom.xml|fond|SU|en|US
# --- Ajout du 31 décembre 2026 : sites spécialisés pour « Monde & Culture » (demande du propriétaire, flux testés). Écartés après essai :
# GEO, National Geographic, Les Inrocks, ActuaLitté, Olyrix, La Vie, Akadem, Hyperallergic (plus de flux) ; Historia, Inrap, Pan African Music,
# Songlines, ActuaBD, Gallica, Slate (refusent les robots) ; Le Journal des Arts (sans date) ; Positivr (jardinage).
Beaux Arts|https://www.beauxarts.com/feed/|actu|C|fr|FR
La Tribune de l'Art|https://www.latribunedelart.com/spip.php?page=backend|actu|C|fr|FR
Le Monde — arts|https://www.lemonde.fr/arts/rss_full.xml|actu|C|fr|FR
Le Monde — histoire|https://www.lemonde.fr/histoire/rss_full.xml|actu|C|fr|FR
Le Monde — religions|https://www.lemonde.fr/le-monde-des-religions/rss_full.xml|actu|C|fr|FR
Le Monde — disparitions|https://www.lemonde.fr/disparitions/rss_full.xml|actu|C|fr|FR
Le Figaro — culture|https://www.lefigaro.fr/rss/figaro_culture.xml|actu|C|fr|FR
Le Figaro — musique|https://www.lefigaro.fr/rss/figaro_musique.xml|actu|C|fr|FR
Libération — culture|https://www.liberation.fr/arc/outboundfeeds/rss/category/culture/|actu|C|fr|FR
Livres Hebdo|https://www.livreshebdo.fr/rss.xml|actu|C|fr|FR
France Musique|https://www.radiofrance.fr/francemusique/rss|actu|C|fr|FR
Diapason|https://www.diapasonmag.fr/feed|actu|C|fr|FR
ResMusica|https://www.resmusica.com/feed/|actu|C|fr|FR
Rolling Stone France|https://www.rollingstone.fr/feed/|actu|C|fr|FR
Tsugi|https://www.tsugi.fr/feed/|actu|C|fr|FR
Sceneweb|https://sceneweb.fr/feed/|actu|C|fr|FR
Sciences Humaines|https://www.scienceshumaines.com/rss|actu|C|fr|FR
Usbek & Rica|https://usbeketrica.com/fr/rss|actu|C|fr|FR
Vatican News|https://www.vaticannews.va/fr.rss.xml|actu|C|fr|VA
Réforme|https://www.reforme.net/feed/|actu|C|fr|FR
Saphirnews|https://www.saphirnews.com/xml/syndication.rss|actu|C|fr|FR
Bouddha News|https://bouddhanews.fr/feed/|actu|C|fr|FR
K. La revue|https://k-larevue.com/feed/|actu|C|fr|FR
Nippon.com|https://www.nippon.com/fr/feed/|actu|C|fr|JP
Euronews — culture|https://fr.euronews.com/rss?level=vertical&name=culture|actu|C|fr|EU
RTS — culture|https://www.rts.ch/info/culture/?format=rss/news|actu|C|fr|CH
Le Devoir — culture|https://www.ledevoir.com/rss/section/culture.xml|actu|C|fr|CA
BBC — arts|https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml|actu|C|en|GB
The Art Newspaper|https://www.theartnewspaper.com/rss.xml|actu|C|en|GB
ARTnews|https://www.artnews.com/feed/|actu|C|en|US
Smithsonian|https://www.smithsonianmag.com/rss/smart-news/|actu|C|en|US
Archaeology Magazine|https://www.archaeology.org/feed|actu|C|en|US
Archaeology News|https://archaeologymag.com/feed/|actu|C|en|US
NPR — musique|https://feeds.npr.org/1039/rss.xml|actu|C|en|US
Google News — à la une|https://news.google.com/rss?hl=fr&gl=FR&ceid=FR:fr|actu|T|fr|FR
Google News — sport|https://news.google.com/rss/search?q=sport&hl=fr&gl=FR&ceid=FR:fr|actu|P|fr|FR
Google News — divertissement|https://news.google.com/rss/headlines/section/topic/ENTERTAINMENT?hl=fr&gl=FR&ceid=FR:fr|actu|C|fr|FR
Google News — économie|https://news.google.com/rss/search?q=%C3%A9conomie+finance+march%C3%A9s&hl=fr&gl=FR&ceid=FR:fr|actu|E|fr|FR
Google News — science|https://news.google.com/rss/headlines/section/topic/SCIENCE?hl=fr&gl=FR&ceid=FR:fr|actu|SU|fr|FR
Google News — monde|https://news.google.com/rss/headlines/section/topic/WORLD?hl=fr&gl=FR&ceid=FR:fr|actu|G|fr|FR
Google News — France|https://news.google.com/rss/headlines/section/topic/NATION?hl=fr&gl=FR&ceid=FR:fr|actu|F|fr|FR
Google News — technologie|https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=fr&gl=FR&ceid=FR:fr|actu|SU|fr|FR
# Flux proposés par le propriétaire le 2 janvier 2027 : ce qui répond et peut intéresser un lecteur francophone.
France Inter|https://www.radiofrance.fr/franceinter/rss|actu|T|fr|FR
L'Humanité|https://www.humanite.fr/rss/actu.rss|actu|T|fr|FR
TV5 Monde|https://information.tv5monde.com/rss.xml|actu|TG|fr|FR
RFI — monde|https://www.rfi.fr/fr/monde/rss|actu|G|fr|FR
RFI — culture|https://www.rfi.fr/fr/culture/rss|actu|C|fr|FR
Télérama — cinéma|https://www.telerama.fr/rss/cinema.xml|actu|C|fr|FR
Le Nouvel Obs — culture|https://www.nouvelobs.com/culture/rss.xml|actu|C|fr|FR
Konbini|https://www.konbini.com/fr/feed/|actu|C|fr|FR
La Presse — arts|https://www.lapresse.ca/arts/rss|actu|C|fr|CA
L'Express — idées|https://www.lexpress.fr/rss/idees-et-debats.xml|fond|UF|fr|FR
Le Figaro — tribunes|https://www.lefigaro.fr/rss/figaro_vox.xml|fond|UF|fr|FR
Le Nouvel Obs — idées|https://www.nouvelobs.com/idees/rss.xml|fond|UF|fr|FR
Libération — idées|https://www.liberation.fr/arc/outboundfeeds/rss/category/idees-et-debats/|fond|UF|fr|FR
AOC|https://aoc.media/feed/|fond|UFC|fr|FR
LVSL|https://lvsl.fr/feed/|fond|UFE|fr|FR
Contretemps|https://www.contretemps.eu/feed/|fond|UF|fr|FR
En attendant Nadeau|https://www.en-attendant-nadeau.fr/feed/|fond|C|fr|FR
Diacritik|https://diacritik.com/feed/|fond|C|fr|FR
L'ADN|https://www.ladn.eu/feed/|fond|SU|fr|FR
Madmoizelle|https://www.madmoizelle.com/feed|fond|F|fr|FR
Global Voices|https://fr.globalvoices.org/feed/|fond|G|fr|INT
BBC — culture|https://www.bbc.com/culture/feed.rss|actu|C|en|GB
The Guardian — culture|https://www.theguardian.com/culture/rss|actu|C|en|GB
Atlas Obscura|https://www.atlasobscura.com/feeds/latest|actu|C|en|US
Smithsonian — histoire|https://www.smithsonianmag.com/rss/history/|actu|C|en|US
Smithsonian — arts et culture|https://www.smithsonianmag.com/rss/arts-culture/|actu|C|en|US
Artforum|https://www.artforum.com/feed/|actu|C|en|US
'''
