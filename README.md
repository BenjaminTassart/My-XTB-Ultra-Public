# My XTB Ultra

Application web installable de suivi de portefeuille. Elle propose une liste de favoris,
des graphiques, des résultats financiers, des alertes de prix et une recherche par filtres.
Le serveur FastAPI sert aussi l’interface React en production. Un seul code donne accès à
l’ensemble du portefeuille. Chaque personne qui le connaît peut exporter ou supprimer les données.

[Audit de fiabilité des données financières](docs/audit-fiabilite-financiere.md)

## Se repérer dans l’application

- **Portefeuille** affiche la valeur consolidée puis les positions. **Bilan** réunit le rendement, les résultats par titre, les risques et les simulations de baisse. Ouvrir un lot pour retrouver son journal. Le bouton **Ajouter** regroupe les positions, alertes et imports. **Activité** rassemble les relevés, les liquidités et les dividendes.
- **Recherche** permet de saisir un nom, un symbole ou un ISIN. La fiche regroupe le graphique, les lots ouverts et les alertes dans **Aperçu**. Les données comptables et les ratios ont leurs propres onglets.
- **Paramètres** propose le thème de l’appareil, les notifications, l’export et la suppression. Ouvrir **Avancé** pour consulter les compteurs ou actualiser la sélection de titres.

Le navigateur charge les logos depuis `images.financialmodelingprep.com` lorsque les titres approchent de la zone visible. Le serveur d’images reçoit l’adresse IP et le symbole utilisé pour le logo, sans clé API, montant ni URL de la page. Pour certains ETF, le logo est celui de l’émetteur. Les initiales restent visibles si l’image est indisponible.

Après une première visite, si le navigateur a conservé l’interface publique, celle-ci peut s’afficher à l’ouverture de la page d’accueil pendant le réveil du serveur. L’accès aux données attend toujours la vérification de la session. Le service worker ne conserve aucune réponse de l’API.

## Backtesting de stratégies

Dans **Recherche → Aperçu**, charger le graphique et ouvrir **Backtesting de stratégies**.
Le calcul utilise les clôtures quotidiennes déjà chargées, même si le graphique affiche
des semaines ou une conversion de devise. La période se termine à la dernière clôture.
Pour comparer plusieurs règles entre elles, choisir le même nombre de séances.
Le maximum disponible varie selon les données nécessaires avant la première exécution.

| Règle | Clôtures préalables | Achat | Vente |
|---|---:|---|---|
| Buy and Hold | 1 | Première exécution | Aucune |
| Tendance | 50 | Clôture supérieure à la MM50 | Sinon |
| Momentum | 22 | Variation strictement positive sur 21 séances | Sinon |
| RSI de Wilder | 15 minimum | RSI 14 ≤ 30 | RSI 14 ≥ 70 |

Le RSI est initialisé depuis le début de l’historique chargé. Chaque simulation démarre
en liquidités à la date du premier signal. L’ordre est exécuté à la clôture suivante.
Un achat investit tout le capital disponible après frais fixes en parts fractionnaires.
Une vente liquide la position et déduit les mêmes frais. Les positions encore ouvertes
sont valorisées au dernier cours, sans frais de sortie hypothétiques. La référence suit
exactement les mêmes dates, le même capital et les mêmes frais par ordre.

Le rendement net compare le capital final au capital initial. Dès 365 jours, le taux
annualisé utilise la croissance composée sur une base de 365 jours calendaires.
La volatilité est l’écart-type d’échantillon des variations relatives du capital
multiplié par √252. La baisse maximale part du plus haut atteint, capital initial inclus.
L’exposition compte les intervalles entre clôtures passés en position, y compris
celui qui se termine par une vente. Le taux de réussite exclut les positions ouvertes.

Deux intervalles minimum sont nécessaires. Les dates désordonnées, les clôtures
invalides et les interruptions de plus de sept jours dans les données utilisées
bloquent le calcul. Les lacunes plus courtes peuvent rester invisibles. Aucun ajustement
supplémentaire des dividendes ou divisions, change, intérêts, fiscalité ou glissement.
Les résultats historiques ne préjugent pas des performances futures. Aucun ordre réel.

## Screener intelligent

Ouvrir **Recherche → Screener intelligent** sans filtre actif. Le panneau lit
`GET /api/screener/ranking` à l’ouverture. Les changements de profil sont locaux.
Les 1 000 titres restent accessibles à la recherche classique. La méthode US-1
retient les actions américaines du catalogue en USD avec données admissibles.
La date des ratios FMP correspond à la collecte et non à la publication comptable.
Après 24 h, ces ratios sont écartés. Les cours FMP ou Twelve Data doivent couvrir
la dernière séance américaine terminée, avec une collecte postérieure à sa clôture.
Les fenêtres exigent des séances consécutives du calendrier connu.

Les notes descriptives sont bornées entre 0 et 100. Les seuils sont des choix de
méthode et n’ont pas été optimisés sur les performances historiques.

| Dimension | Calcul US-1 |
|---|---|
| Valorisation | 100 − 1,25 × PER − 25 × cours/actif net ÷ 3 |
| Croissance | 50 − 12,5 × PEG + min(50, 125 × ROE). Indicateur indirect, aucune croissance réalisée déduite |
| Momentum | 50 + 250 × rendement sur 21 séances |
| Risque | 100 × volatilité des 20 variations quotidiennes, annualisée sur 252 séances |
| Liquidité | 20 × log10(1 + moyenne sur 20 séances du produit clôture × volume en USD ÷ 10 000) |
| Qualité | 20 points par dimension disponible, mesure de couverture uniquement |

Les ratios doivent être positifs. Rendements et ROE sont exprimés en fractions.
La décote/croissance combine à parts égales les deux premières notes.
La tendance exige une MM20 croissante sous le cours et vaut 50 + 500 × (cours/MM20 − 1).
La compression mesure la baisse relative de volatilité entre deux blocs de 20 variations.
Le volume inhabituel vaut 25 fois le rapport du volume à la moyenne des 20 séances précédentes,
à partir de 1,5. Le rebond vaut 500 fois la somme de la hausse du jour et de l’amplitude
de la baisse préalable depuis le sommet des 20 séances précédentes (au moins 5 %).

La première rotation en séance avec candidats enregistre les trois meilleurs scores
de tendance admissibles, départagés par symbole, un par secteur connu, hors favoris.
Les classes Alphabet, Fox et News Corp sont regroupées. Le classement, ses chiffres,
le cours observé et la version sont figés par jour de New York dans la table persistante
`cache` sous `research:selection:`, incluse dans les sauvegardes complètes.

La performance démarre à la clôture du jour de sélection, postérieure au classement.
Le comparateur est SPY, ETF en USD. Un résultat à 1, 5 ou 21 séances exige toutes
les clôtures des deux séries aux mêmes dates. La rotation reprend les mesures
manquantes des 90 dernières sélections et conserve les résultats déjà enregistrés.
Le taux de réussite compare les rendements strictement supérieurs à SPY aux seuls
cas mesurés. Les cours peuvent subir des divisions ou distributions non ajustées.
La couverture dépend des historiques consultés, y compris SPY, ce qui introduit
un biais de sélection. Le budget supplémentaire est de zéro appel fournisseur.
Il peut donc ne pas y avoir de classement ou de résultat pour une séance donnée.

## Graphique interactif

Sur une fiche, ouvrir **Aperçu → Graphique interactif**. Le graphique classique
reste le choix initial et prend le relais si le module ne peut pas se charger.
Les deux vues partagent l’historique, les périodes et le calcul des indicateurs.
La bibliothèque est servie par l’application à la demande. Le zoom, le déplacement
et l’export ne déclenchent aucune requête de marché.

- Utiliser la molette, le pincement ou les boutons de zoom. Faire glisser pour se
  déplacer et choisir **Recadrer** pour retrouver la période complète.
- Survoler ou toucher une séance pour lire ses valeurs sous le graphique.
  Les flèches gauche et droite, Début et Fin parcourent les séances au clavier.
- **Options du graphique** contrôle les chandeliers, les MM50 et MM200 et le RSI 14.
  Les moyennes et le RSI restent calculés sur les clôtures quotidiennes.
- Les volumes ne sont pas convertis en devise. En vue hebdomadaire, la somme
  est omise si une des séances fournies ne renseigne pas son volume.
- Le journal regroupe tous les portefeuilles, y compris les lots soldés.
  Les flèches indiquent achats et ventes, les points les dividendes. Un événement
  sans date ou sans séance correspondante est omis. Les dates réelles restent
  visibles dans le détail d’une semaine. Désactiver **Journal** avant un export
  PNG si les marqueurs d’opérations doivent rester privés.

La vue utilise [TradingView Lightweight Charts™ 5.4.0](https://tradingview.github.io/lightweight-charts/docs)
([Apache 2.0](frontend/public/lightweight-charts-license.txt)) et Fancy Canvas
([MIT](frontend/public/fancy-canvas-license.txt)). L’attribution et les liens vers les
licences figurent sous la vue interactive.

## Cône de probabilité

Sur la fiche, ouvrir **Aperçu → Cône de probabilité**. Le calcul se fait dans
le navigateur sur les 64 dernières clôtures quotidiennes chargées, en devise
de cotation, indépendamment de la période et du change du graphique principal.
Le point de départ est la dernière clôture datée, pas la cotation en séance.

Le modèle utilise l’écart-type d’échantillon σ des 63 rendements logarithmiques
`ln(C_t / C_{t−1})`. Il suppose des rendements logarithmiques indépendants,
normaux, de moyenne nulle et de volatilité constante. À h séances, le quantile
d’ordre p vaut `C × exp(σ × √h × Φ⁻¹(p))`, où C est la dernière clôture et Φ⁻¹
le quantile normal standard. La [loi lognormale décrite par le NIST](https://www.itl.nist.gov/div898/handbook/eda/section3/eda3669.htm)
donne ici une médiane constante. La moyenne arithmétique du prix peut varier.

Les repères à 5, 21 et 63 séances donnent les quantiles 5, 16, 50, 84 et 95 %.
Les bandes sont ponctuelles pour chaque horizon, sans garantie que le trajet
complet reste à l’intérieur. Une volatilité inférieure à 10⁻¹⁴ est assimilée à zéro
pour éviter une dispersion créée par l’arrondi. Les dates incohérentes, les
clôtures non positives, une fenêtre insuffisante, une interruption supérieure
à sept jours dans la fenêtre ou une borne non représentable bloquent le tracé.
Les lacunes courtes et les opérations sur titres non ajustées peuvent fausser
le résultat.

Le contrôle historique avance par blocs de h séances à partir de la 64ᵉ clôture.
Chaque estimation utilise uniquement les informations disponibles à son origine.
Les fenêtres incomplètes ou trouées sont écartées. Les résultats sont reconstitués
à partir de la série disponible, sans écriture de prévisions ni optimisation.
Ils peuvent changer si le fournisseur révise ou raccourcit la série. Ce contrôle
des fréquences observées ne valide pas les probabilités futures.

## Alertes sur le graphique

Sur la fiche titre, les deux graphiques montrent les seuils de prix compris dans
la plage visible. Les tirets longs signalent une alerte active, le trait plein une
alerte récurrente déclenchée qui attend le retour du cours de l’autre côté du seuil,
les pointillés une alerte unique désactivée après déclenchement. La liste sous le
graphique interactif indique aussi les prix hors champ et leur état.

1. Dans **Graphique interactif**, choisir une séance au clavier, au toucher ou
   avec la souris, puis **Alerte à la clôture sélectionnée**. Pour modifier un
   seuil actif, choisir **Déplacer** dans la liste.
2. Toucher ou faire glisser le pointeur dans le panneau des prix pour placer
   la ligne de prévisualisation. Le champ numérique permet la même opération.
   Le graphique applique le taux d’affichage. La saisie et la confirmation
   restent dans la devise de cotation. Si le taux de conversion est périmé,
   revenir à la devise d’origine.
3. Choisir **Vérifier le seuil**, puis **Enregistrer le seuil**. Annuler la
   confirmation revient à l’aperçu. Annuler l’aperçu abandonne la modification.
   Après une erreur réseau, recharger les alertes pour vérifier l’état enregistré.

Les variations journalières restent gérées dans **Portefeuille → Alertes**.
Un pourcentage du prix d’achat est converti en prix fixe lors de la création
du seuil. Le journal des alertes ne conserve que ce prix. Le réarmement manuel
reste réservé à la gestion des alertes du portefeuille.

La création passe par la validation habituelle. Le déplacement utilise la route
authentifiée `PATCH /api/alerts/{ident}/threshold`. Elle vérifie l’ancien seuil,
le titre, la devise, le sens, la récurrence et l’état actif avant d’écrire
uniquement le nouveau prix. Elle ne modifie ni l’historique ni la dernière
observation. Les contrôles programmés et les notifications restent indépendants.
Avant de partager un PNG, masquer les lignes et désactiver le journal si nécessaire.

## Analyse IA multi-rôles

Dans **Recherche → Aperçu**, ouvrir **Analyse IA multi-rôles**. Cette lecture
authentifiée consulte le cache du serveur et les archives locales. Elle peut
afficher une analyse déjà enregistrée, même sans clé active. **Relire les sources**
ne contacte ni Gemini ni les fournisseurs de marché.

- **Technique** reprend les mesures du moteur quantitatif du navigateur. Le
  serveur vérifie la provenance, la dernière date, la clôture et la longueur
  de la série en cache. Il ne recalcule pas les indicateurs. Un historique
  périmé, incomplet ou dont la dernière séance dépasse sept jours est écarté.
- **Fondamentaux** utilise au maximum deux exercices des archives disponibles
  ou des comptes annuels FMP ou Alpha Vantage déjà chargés et les ratios FMP
  collectés depuis moins de 24 heures. Les dates de collecte sont distinctes
  de celles des exercices. Les comptes archivés peuvent être anciens.
- **Actualités** s’appuie sur quatre titres au maximum issus de la recherche
  Google Actualités du symbole en cache sur sept jours. Le dossier indique
  les éditeurs, dates et liens. Seuls des thèmes issus d’un vocabulaire fermé
  et les dates entrent dans la génération. Une mention ne prouve pas qu’un
  événement concerne l’émetteur. Le contenu des articles n’est pas lu.
- **Contradiction et synthèse** confrontent les éléments disponibles et
  séparent les observations, les hypothèses et les incertitudes. Les numéros
  indiquent les sources mises à disposition de chaque rôle. Les commentaires
  peuvent être erronés et doivent être vérifiés.

**Générer avec Gemini** utilise au plus un appel pour tous les rôles. Le quota
quotidien est partagé avec les résumés existants. La requête contient uniquement
des mesures publiques, devises, dates, catégories et thèmes. Aucun texte de
document, titre brut, nom de portefeuille, position ou alerte n’est transmis.
La réponse JSON est bornée à 2 048 jetons et 350 caractères par rubrique.
Le serveur rejette les rubriques manquantes ou inattendues, les chiffres et
diverses formulations de conseil. Ces filtres ne garantissent pas la justesse
du texte. Aucun ordre ni contrôle d’alerte n’est associé à cette fonctionnalité.

L’empreinte porte sur les sources, le symbole, la version de méthode et le
modèle. Une modification des sources entre lecture et génération impose une
nouvelle lecture. Les résultats valides sont inclus dans les résumés de
l’export et de la suppression des données personnelles. Il n’y a ni relance
automatique ni appel par rôle. Les tests utilisent des réponses simulées.

**Option locale étudiée** — Ollama n’est pas activé. Le serveur Render n’a pas
accès au service local du poste. Une future intégration nécessiterait un
backend local et la vérification des ressources et du modèle installé.
Aucun port du poste n’a besoin d’être ouvert pour la version actuelle.

## Démarrer en local

Utiliser Python 3.12 et Node 24. Depuis la racine du dépôt, ouvrir deux terminaux.
Les commandes suivantes utilisent PowerShell. Sous Linux, remplacer
`.venv/Scripts/python` par `.venv/bin/python`.

**Serveur**

```powershell
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Interface**

```powershell
cd frontend
npm ci
npm run dev
```

Ouvrir [l’interface locale](http://localhost:5173). Sans configuration, SQLite utilise
`backend/local.db`. Le serveur lit les variables de son environnement. Le fichier
`.env.example` est un modèle, il ne se charge pas automatiquement. Définir les variables
dans le terminal avant de lancer Uvicorn, par exemple `$env:FMP_API_KEY = '…'` en PowerShell.
Sans clé, les fonctions correspondantes restent indisponibles. Ne jamais publier les secrets.

## Déploiement sur Render

1. Créer une base PostgreSQL persistante. Pour Supabase, récupérer l’URL du Session pooler
   avec son mot de passe correctement encodé. Le compte doit pouvoir créer les tables initiales.
2. Importer `render.yaml` comme Blueprint ou utiliser le Dockerfile, avec un seul processus
   et une seule instance. Renseigner les variables dans Environment avant le déploiement.
   Vérifier les valeurs personnalisées si le service existe déjà.
3. Définir un `ACCESS_CODE` unique et aléatoire de 16 caractères minimum. Le démarrage
   échoue si ce seuil n’est pas atteint avec `STATIC_DIR` renseigné ou `RENDER=true`.
4. Vérifier en HTTPS que `GET /api/health` renvoie 200. Un échec SQL renvoie 503.
   Vérifier l’accès privé, les favoris après redémarrage et la déconnexion.
5. Pour installer la PWA sur téléphone, ouvrir le site en HTTPS et utiliser l’option
   d’ajout à l’écran d’accueil. Activer les notifications dans Paramètres.

| Variables | Utilisation |
| --- | --- |
| `DATABASE_URL`, `ACCESS_CODE` | Persistance et protection du portefeuille en production |
| `FMP_API_KEY`, `FMP_DAILY_LIMIT` | Données principales, plafond local par défaut de 250 appels |
| `ALPHAVANTAGE_API_KEY`, `ALPHAVANTAGE_DAILY_LIMIT` | Cours de certaines places étrangères et secours, 25 appels |
| `TWELVEDATA_API_KEY`, `TWELVEDATA_DAILY_LIMIT` | Secours américain, 800 crédits et 8 appels par minute au maximum localement |
| `FMP_COVERS_WORLD` | Garder false sauf si le contrat couvre les marchés concernés |
| `SEC_USER_AGENT` | Nom de l’application et adresse de contact pour les comptes SEC |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_DAILY_LIMIT` | Résumés et analyses multi-rôles à la demande, 10 appels partagés par défaut. Choisir un modèle compatible avec les [sorties structurées Gemini](https://ai.google.dev/gemini-api/docs/structured-output) |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | Paire de clés Web Push et contact de type mailto |
| `CRON_SECRET` | Facultatif pour GitHub OIDC. Pour les autres planificateurs, secret aléatoire distinct du code d’accès, identique sur Render et le planificateur |
| `SCREENER_EXTRA_SYMBOLS` | Symboles américains supplémentaires séparés par des virgules, par exemple AMD,INTC |

Le navigateur reçoit un cookie HttpOnly, SameSite Strict et Secure en production, valable
au plus sept jours. La déconnexion le révoque. Les clients API peuvent envoyer
`X-Access-Code`. Après cinq erreurs consécutives, les tentatives sont suspendues 15 minutes.
Une réponse 429 indique le délai dans `Retry-After`. Les compteurs de connexion et les sessions
sont en mémoire et disparaissent au redémarrage. Vérifier depuis deux réseaux que le proxy
ne regroupe pas les clients sous une seule adresse vue par Uvicorn.

### Protection des tables PostgreSQL

À la création de chaque table gérée par l’application, SQLAlchemy active la sécurité
par ligne (RLS) dans la même transaction. Le serveur doit se connecter comme propriétaire
des tables. Aucune politique de lecture ou d’écriture directe n’est créée pour les rôles
clients Supabase. Les tables déjà présentes conservent leurs règles. Vérifier séparément
leur protection dans Supabase avant la mise en service. SQLite reste inchangé.

## Fraîcheur des cours

Le suivi utilise les cotations REST mises en cache. Les cours peuvent être différés. La fiche du titre indique la source et la date disponibles. L’[étude WebSocket](docs/etude-websocket.md) présente les offres, les mesures locales et les conditions nécessaires pour activer un flux continu. Aucune connexion au marché n’est ouverte par le banc de test.

## Ajouter Discord ou ntfy aux alertes

Les deux canaux sont facultatifs et désactivés par défaut. Dans les variables secrètes du serveur Render, ajouter uniquement les destinations souhaitées.

- Pour [Discord](https://docs.discord.com/developers/resources/webhook), enregistrer l’URL complète du webhook dans `DISCORD_WEBHOOK_URL`. Seul le format HTTPS de discord.com sans paramètres est accepté.
- Pour [ntfy](https://docs.ntfy.sh/publish/), renseigner `NTFY_TOPIC` avec le nom du sujet sur ntfy.sh (1 à 64 lettres ASCII, chiffres, tirets ou traits de soulignement). Ajouter `NTFY_TOKEN` si nécessaire. Choisir un sujet à accès contrôlé ou un nom aléatoire difficile à deviner. Un jeton de publication ne garantit pas la confidentialité des lectures.

Après redémarrage, ouvrir **Paramètres → Avancé → Discord et ntfy**, activer le canal puis choisir **Tester** pour envoyer un message générique. « Accepté » confirme la réponse du service. Vérifier la réception sur l’appareil. Les réglages sont communs à toute l’installation. Un changement de destination nécessite une nouvelle activation. La suppression des données personnelles efface les préférences, les secrets restent à gérer sur Render.

Par défaut le message signale un seuil atteint. L’option de détail ajoute le symbole et le cours avec sa devise. Les positions, quantités et soldes restent privés. Désactiver un canal abandonne ses envois en attente. L’activation ne rejoue pas l’historique.

Les vérifications traitent au plus 20 événements par canal et par lot, dans la limite de l’historique conservé. Chaque canal mémorise la date et l’identifiant du dernier événement traité. Une tentative toutes les 30 secondes au maximum, tests inclus. Délai réseau de 3 secondes par opération, sans redirection. Après une réponse 429 ou 5xx, les alertes ont droit à un seul nouvel essai lors d’un prochain contrôle après au moins une minute. Les tests et les livraisons incertaines après une erreur réseau ne sont pas répétés automatiquement.

## Vérifier les notifications sur un appareil

Dans **Paramètres → Notifications**, activer les notifications sur l’appareil, puis choisir **Tester les notifications**. Laisser la page ouverte pendant l’essai. Le serveur contacte uniquement l’inscription correspondante et ne transmet aucune donnée du portefeuille. Une tentative par minute est autorisée par appareil sur le processus en cours. Les contrôles de prix, l’historique des alertes et les quotas de marché restent inchangés.

Le message « Envoi accepté » indique que le service de notification a pris en charge le test. La confirmation apparaît lorsque le navigateur a reçu le message correspondant et a terminé la demande d’affichage. Elle ne prouve pas qu’une bannière était visible. Si la réception reste sans confirmation, vérifier les autorisations de l’appareil et du navigateur. Sur iPhone, ouvrir l’application depuis l’écran d’accueil.

## Vérifier la version déployée

Dans les variables GitHub Actions, définir `XTB_BASE_URL` avec l’origine HTTPS du site.
À chaque mise à jour de `main`, le workflow Vérification Render attend que `/api/health`
indique le même commit que GitHub via `RENDER_GIT_COMMIT`. Il contrôle aussi la réponse
401 sans session et le chargement de la page principale. Il fonctionne sans code d’accès.
La vérification peut aussi être lancée manuellement depuis Actions sur `main`.
Sur le dépôt d’origine, le contrôle public utilise par défaut https://my-xtb-ultra.onrender.com.
Sur les forks, il faut définir l’URL. Le contrôle ne déclenche aucun déploiement.
Le job configuration signale les prérequis absents dans le résumé GitHub Actions.
Il ne vérifie ni la validité des secrets ni la réception des notifications.

## Tâches planifiées

Sur le dépôt d’origine, les tâches sont actives par défaut sur `main`. Pour les suspendre,
définir la variable GitHub Actions `XTB_TASKS_ENABLED` à `false`. Le workflow attend que
`my-xtb-ultra.onrender.com` serve le commit attendu avant de demander un jeton GitHub
OIDC à durée limitée, propre à chaque route. Le serveur vérifie la signature, le dépôt,
son propriétaire, le workflow autorisé pour la route, la branche et le commit déployé. Ce mode est
limité à cette adresse Render et ne requiert aucun secret dans GitHub.

Le suivi des [comptes annuels](#actualiser-les-archives) utilise son propre workflow `annual-accounts.yml`. Il accepte uniquement l’identité GitHub du dépôt d’origine. Les trois traitements ci-dessous utilisent `tasks.yml`.

Dans Actions → Tâches planifiées, choisir `main` et le traitement à lancer. Pour vérifier
les trois traitements ensemble après une modification de `tasks.yml` sur le dépôt
d’origine, inclure `[run-tasks]` dans le message du commit qui arrive sur `main`.
Pour rattraper seulement une recherche en retard, sélectionner `recover-screener` dans Actions.
Après une modification de `tasks.yml`, le marqueur `[recover-screener]` sur `main` lance ce même contrôle seul, avec priorité sur `[run-tasks]`.
Un passage manuel ou automatique depuis le dernier créneau échu depuis au moins 90 minutes évite un doublon. Le rattrapage traite un seul lot et partage les limites de la recherche habituelle.
Ces exécutions sont réelles et utilisent les quotas habituels. Consulter **Paramètres → Avancé →
Santé des traitements** pour vérifier l’heure et le résultat de chaque passage.

Sur une copie du dépôt, définir `XTB_BASE_URL` avec l’origine HTTPS sans chemin, puis
configurer le même `CRON_SECRET` sur le serveur et dans les secrets GitHub Actions.
Définir ensuite `XTB_TASKS_ENABLED` à `true`. Le workflow utilise alors l’en-tête
`X-Cron-Secret`.

| Requête POST | Fréquence prévue en UTC |
| --- | --- |
| `/api/tasks/check-alerts` | Du lundi au vendredi, aux minutes 07 et 37 de 7 h à 21 h incluses |
| `/api/tasks/refresh-screener` | Du lundi au vendredi à 15 h 19 et 18 h 19 |
| `/api/tasks/valuation` | Tous les jours à 22 h 17 |

La recherche abandonne les cours périmés et les capitalisations inutilisables avant de demander les ratios. Elle réserve le secours Twelve Data aux autres fonctionnalités.

Les deux passages de recherche visent la séance américaine. Chaque lot réserve au maximum deux places aux favoris et positions, puis une à un titre dont les données sont déjà en partie chargées. En l’absence de cache utilisable, cette place sert à maintenir une fiche déjà classée. Le reste suit l’ordre de dernière tentative. Les refus explicites de l’offre gratuite suspendent les appels de recherche pour ce titre pendant 30 jours. Une fiche complète en cache peut revenir dès le prochain cycle éligible. La consultation directe reste possible. La couverture sur 24 h est distincte du nombre de titres disponibles. Quand il reste moins de quatre appels, la recherche privilégie les titres dont les données en cache permettent de terminer le traitement. Quand le solde de recherche est nul ou que la réserve FMP est atteinte, seuls les titres entièrement en cache peuvent encore être actualisés, sous les mêmes contrôles de fraîcheur. Si aucun ne convient, le contrôle distingue le report au prochain budget de recherche du blocage par FMP, sans décaler la rotation des titres. Les lignes de recherche illisibles sont isolées et comptées en échec. Un échec fournisseur sans mise à jour reste une erreur GitHub. Les paramètres distinguent le dernier traitement, toutes origines confondues, du dernier appel via le point d’entrée planifié (y compris un lancement depuis GitHub Actions).

Les heures GitHub restent fixes en UTC. Les passages de recherche, y compris les demandes manuelles et les rattrapages, utilisent la séance ordinaire de New York (9 h 30 à 16 h, ou 13 h les jours écourtés). Les autres fonctions conservent leurs horaires. Les fermetures 2026–2028 suivent le [calendrier du NYSE](https://www.nyse.com/trade/hours-calendars). Au-delà, les horaires de semaine sont indicatifs. Compléter le calendrier dans `backend/app/us_session.py` lorsque les dates suivantes seront publiées.

Hors séance, la recherche ne consomme aucun appel et conserve les données précédentes. Les paramètres affichent la prochaine ouverture dans le fuseau de l’appareil. Un passage automatique hors séance est signalé séparément du dernier traitement effectif. Pendant la séance, un lot sans réussite s’arrête après deux cours anciens ou sans date vérifiable. Les titres non tentés gardent leur place dans la rotation.
Ajuster la fréquence aux quotas. Une réponse HTTP 200 peut comporter des avertissements.
Les alertes vérifient le dernier cours admissible. Un franchissement entre deux contrôles
peut passer inaperçu. Les cours périmés et les devises incohérentes suspendent le contrôle.
Un cours daté à la journée peut être accepté pour la journée UTC en cours.

## Couverture et quotas

Le catalogue contient 900 actions et 100 ETF. Les 600 actions cotées aux États-Unis entrent progressivement dans la rotation automatique des capitalisations en dollars, avec les éventuels ajouts locaux. La couverture dépend des cours et des droits chez le fournisseur. Les paramètres indiquent combien d’actions sont classées et combien l’ont été dans les dernières 24 heures. Le pays du siège provient de ce classement.

**Recherche → Filtrer** combine les critères de secteur, place, type, variation et ratios. Les cinq places utilisent les dernières cotations datées enregistrées. Une hausse ou une baisse correspond à la variation communiquée pour la séance affichée, qui peut différer d’un titre à l’autre. Les cours anciens sont signalés. À Londres, seule la variation est affichée dans la liste.

Les ratios FMP des fiches consultées rejoignent les filtres même si la capitalisation manque. Un seul jeu de ratios est retenu par titre. En l’absence de ratios du fournisseur, les archives fournissent la marge nette et, quand les deux bilans le permettent, le ROE du même exercice. La base du résultat est précisée. Le filtre de moins de 24 h porte sur les ratios, ou sur le classement en leur absence, et exclut les exercices archivés. Les ETF restent hors des critères d’entreprise.

La consultation de `GET /api/screener?compact=true&full=true` réunit le classement et les chiffres enregistrés du catalogue. Les autres requêtes de classement restent paginées par lots de 50. La consultation, les filtres et la pagination de la liste ne consomment aucun appel de marché.

**Recherche → Charger des cours** permet de choisir jusqu’à cinq symboles distincts sur la page en cours pendant la séance américaine. Le chargement via `POST /api/screener/quotes` utilise le cache puis au plus un appel par titre. Il ne modifie ni la date du dernier traitement automatique ni l’ordre de rotation des fiches. Chaque refus et chaque cours ancien ou sans date sont signalés.

| Fournisseur | Budget quotidien de recherche | Réserve pour les autres usages |
| --- | --- | --- |
| FMP | 40 appels partagés entre les classements et les cours sur demande | 50 appels |
| Alpha Vantage | 5 appels de cours sur demande | 20 appels |

Le suivi des budgets se fait en UTC. Les réservations sont vérifiées dans la même transaction que le compteur fournisseur. Twelve Data reste réservé aux autres usages. Pour le classement, chaque lot vise cinq réussites avec dix tentatives et vingt appels FMP au maximum. Un refus lié au titre laisse sa place au suivant. Une erreur réseau, de clé ou de quota interrompt le lot. L’actualisation manuelle du classement se trouve dans **Paramètres → Avancé → Données de recherche**.

Pour .PA, .L, .DE et .TO, la fiche propose le cours et un graphique sur demande.
Le premier chargement du graphique utilise un appel Alpha Vantage, puis le cache dure 12 h.
La série quotidienne compacte contient au maximum 100 séances non ajustées.
La disponibilité dépend du titre et du compte. Aucun profil ou ratio n’est déduit du graphique.
Voir [la documentation Alpha Vantage](https://www.alphavantage.co/documentation/#daily). Les positions .L restent désactivées en raison des unités
livres/pence. Les estimations SEC restent limitées aux émetteurs référencés.
Les graphiques convertis utilisent un taux constant. Les quotas affichés mesurent les
appels locaux et ne garantissent pas la disponibilité chez le fournisseur.

### Lecture du graphique d’un titre

Les périodes se comptent en mois ou années calendaires depuis la dernière séance disponible. Seules les durées couvertes par l’historique sont proposées. Le bouton « Tout » donne accès aux séances restantes lorsque la série est plus courte que cinq ans. Changer de période ou parcourir les séances avec les flèches ne consomme aucun appel supplémentaire.

Sur cinq ans ou sur une série complète de plus de 300 séances, les cours sont regroupés par semaine civile. La variation se calcule entre les clôtures de la première et de la dernière séance de la période. La fourchette inclut tous les plus hauts et plus bas journaliers. Les moyennes mobiles et le RSI restent calculés sur les données quotidiennes.

## Sauvegarde et restauration

L’export de Paramètres contient les données personnelles. La sauvegarde complète inclut
aussi les abonnements push, caches et compteurs. Conserver ce fichier dans un emplacement
privé hors du dépôt. Depuis `backend`, avec l’environnement Python activé et
`DATABASE_URL` défini pour la source, exécuter `python backup_database.py CHEMIN_PRIVE.json`.

Chaque création relit le JSON, le compare à la lecture initiale et effectue une restauration en mémoire avant de rendre la copie disponible. Les données restent en clair dans le JSON. Utiliser un dossier privé, en dehors du dépôt, sur un volume acceptant les liens physiques (NTFS ou ext4 par exemple). Le programme refuse de remplacer un fichier existant. En PostgreSQL, une politique qui limiterait les lignes visibles fait échouer la sauvegarde. Les règles de sécurité des tables restent inchangées.

Pour une copie JSON horodatée, passer le chemin d’un dossier privé existant à la place du nom du fichier. Sous Windows, privilégier la copie chiffrée ci-dessous pour l’usage quotidien.

Pour tester une copie téléchargée, exécuter `python restore_database.py CHEMIN_PRIVE.json --verify-only`. Ce mode utilise une base SQLite en mémoire indépendante et ne nécessite aucune connexion à la base de production.

Pour restaurer réellement, arrêter le serveur cible et définir explicitement
`DATABASE_URL` vers une **autre base vide**. Vérifier la destination avant de lancer
`python restore_database.py CHEMIN_PRIVE.json --confirm RESTAURER`. Le script refuse
une base contenant déjà des lignes. Comparer les favoris, positions et alertes à la source.

### Sauvegarde sur un PC Windows sans service de stockage supplémentaire

Depuis la racine du dépôt, exécuter `python scripts/windows/package.py ../My-XTB-Ultra-Sauvegarde-Windows-v8.zip` avec un chemin de sortie libre. Extraire le ZIP sur le PC, ouvrir `Installer.cmd` et suivre le [guide Windows](scripts/windows/LIRE-MOI.txt). Il faut Python 3.12 à 3.14 x64, un disque NTFS, l’URI Session pooler du projet Supabase et son certificat racine SSL.

L’outil vérifie une première copie chiffrée avant d’activer la tâche de 21 h dans la session Windows. Le Planificateur prévoit de rattraper une échéance manquée. La connexion et la phrase de sauvegarde sont protégées localement par Windows. Garder la phrase ailleurs pour pouvoir ouvrir les fichiers sur un autre PC. Les copies et le journal se trouvent dans `%LOCALAPPDATA%\MyXtbUltra\Sauvegarde`. Surveiller la place disponible et conserver aussi une archive hors du PC.

`Verifier.cmd` teste une archive hors ligne, `Extraire.cmd` crée sur demande un nouveau JSON en clair et `Desactiver.cmd` arrête la planification sans supprimer les copies. La restauration dans une base vide reste une opération séparée. Le paquet v8 prend en charge les anciennes copies et la répartition des soldes. Si la v7 est déjà installée, relancer le nouvel `Installer.cmd` puis appuyer sur Entrée pour conserver les paramètres et la tâche existants.

### Sauvegarde quotidienne facultative sur S3

Le workflow `backup.yml` est désactivé par défaut. Il nécessite un compartiment S3 privé
avec blocage de l’accès public. Le stockage peut être facturé. Définir une règle de rétention.
Le compte AWS utilisé doit seulement pouvoir écrire sous le préfixe `xtb/`.

- Secrets GitHub Actions à définir : `XTB_BACKUP_DATABASE_URL` (compte en lecture seule),
  `XTB_BACKUP_ACCESS_KEY_ID` et `XTB_BACKUP_SECRET_ACCESS_KEY`.
- Variables à définir : `XTB_BACKUP_BUCKET`, `XTB_BACKUP_OWNER` (identifiant AWS à 12 chiffres)
  et `XTB_BACKUP_REGION`.
- Régler `XTB_BACKUP_ENABLED` sur `true` puis lancer une première exécution manuelle sur main.
  Vérifier la présence de l’objet et tester une restauration depuis la copie distante.

Chaque jour à 03 h 41 UTC, le workflow produit le JSON, teste sa restauration dans SQLite
puis compare toutes les lignes avant validation et envoi de la copie avec chiffrement côté serveur. Aucun fichier de sauvegarde n’est publié
dans les artefacts GitHub. Les copies temporaires sont supprimées à la fin de la tâche.

## Tests et maintenance

Depuis `backend`, utiliser `python -m pytest -q`. Depuis `frontend`, lancer
`npm ci`, `npm test`, `npm run build` et `npm audit`. La CI exécute aussi un audit Python
et vérifie que le conteneur démarre sans privilèges et sert l’interface.
Les tests des fournisseurs utilisent des réponses simulées.

Après modification des fichiers de dépendances .in, depuis backend sous Linux avec Python 3.12 :

```sh
uv pip compile requirements.in -o requirements.txt --upgrade --no-header --no-annotate
uv pip compile requirements-dev.in -c requirements.txt -o requirements-dev.txt --upgrade --no-header --no-annotate
uvx pip-audit -r requirements.txt --no-deps --disable-pip
```

Voir [l’historique des changements](CHANGELOG.md).

Après la compilation, le test navigateur vérifie la connexion, la navigation et la fiche
action aux largeurs 320, 390 et 1280 pixels avec une API simulée. Depuis `frontend`,
dans un environnement Python de test, lancer `python -m pip install playwright==1.62.0`,
`python -m playwright install chromium`, puis `python e2e/mobile.py`.
Le scénario simule aussi une connexion lente, les confirmations de suppression et les
imports CSV et XTB. Les vérifications visuelles couvrent 320, 390, 768 et 1440 pixels
dans les thèmes sombre, clair et système. Définir `VISUAL_DIR` pour enregistrer les captures.

## Étape 8 — Appels API et performances

Dans Paramètres → Avancé, ouvrir **Performances depuis le démarrage du serveur** pour lire les temps HTTP moyens, les erreurs réseau et HTTP et les accès au cache. Ces compteurs agrégés sont réinitialisés au redémarrage. Les quotas quotidiens restent enregistrés en base.

- Les lots de favoris, de cours du portefeuille, d’alertes et d’actualités partagent quatre threads. Les plafonds par fournisseur sont propres au processus. Une réponse déjà mise en cache peut être légèrement plus rapide en série sur SQLite local.
- Pour les cours et historiques américains, Twelve Data prend le relais de FMP en cas de quota, panne réseau, restriction payante ou symbole inconnu si sa clé est renseignée. Les restrictions payantes sont retenues six heures par symbole et type de donnée. Le secours consomme son propre quota. Les titres des places étrangères reconnues sont exclus de ce basculement.
- Le screener réserve 50 appels FMP aux autres usages et compte ses propres réservations. Les profils américains contenant un symbole concordant et un CIK valide permettent un complément annuel SEC sur la fiche en USD si SEC_USER_AGENT est configuré. Les profils précédemment mis en cache peuvent prendre sept jours à se renouveler.
- Le planificateur externe reste nécessaire. Avec ADAPTIVE_ALERTS=true, les contrôles planifiés réutilisent le cache récent et peuvent différer les téléchargements selon la distance au seuil. Jusqu’à 1 % le délai minimal est de 15 minutes, puis 30 minutes jusqu’à 5 %, une heure jusqu’à 15 % et quatre heures au-delà. Le seuil le plus proche ou déjà atteint a priorité. Les vérifications manuelles ignorent cet espacement et respectent le cache normal. Un mouvement bref peut passer inaperçu. Ce mode est désactivé par défaut.
- Pour reproduire la mesure hors ligne, exécuter `cd backend` puis `python benchmark_favorites.py`. Huit favoris, délai simulé de 75 ms par appel et trois essais par mode. Les chronos ne prédisent pas ceux du déploiement.

## Étape 9 — Journal du portefeuille

Chaque achat constitue un lot distinct. Les positions antérieures sont conservées sans date supposée et avec zéro frais renseignés. Les deux tables supplémentaires `ledger` et `valuations` sont créées au démarrage via SQLAlchemy, sans réécriture des positions. Avant déploiement, conserver une sauvegarde complète. Le script de restauration accepte les sauvegardes de versions 1, 2 et 3.

- Saisir les frais dans la devise de cotation. Les frais d’achat se répartissent au prorata des titres vendus et détenus. Le gain réalisé correspond au produit des ventes après frais diminué du coût des titres vendus. Le gain latent est rapporté au coût restant, sauf si celui-ci est nul. Les dividendes sont affichés séparément après les frais saisis. Ces calculs par lot excluent la fiscalité et la performance de change.
- Pour corriger une vente ou un dividende, le retirer du journal puis le ressaisir. La modification de l’achat initial est verrouillée tant qu’il existe des opérations. Supprimer un lot efface aussi son journal. Les valorisations passées sont conservées sauf suppression globale des positions ou des données personnelles.
- Portefeuille → Ajouter → Importer des achats CSV accepte jusqu’à 50 achats par fichier en devise de cotation, au format ci-dessous. Les achats identiques importés sont dédupliqués, y compris après correction dans le portefeuille et réimport des valeurs corrigées. Une correction faite uniquement dans le fichier CSV reste un nouvel achat. Deux achats identiques réellement distincts doivent être saisis manuellement. Un import invalide n’ajoute aucun lot, mais la vérification des titres peut consommer du quota.

```csv
date;symbol;quantity;price;currency;fees
2025-01-02;AAPL;10;100;USD;10
```

La série des titres seuls inclut les achats et ventes. La reconstruction des jours passés se lance depuis Bilan ou Activité.

## Étape 10 — Recherche et comparaison

Le [catalogue local](backend/app/catalog.csv) contient par défaut 1 000 titres avec un ISIN distinct pour chacun. Les 118 fiches d’origine sont conservées.

| Place de cotation | Actions | ETF | Total |
| --- | ---: | ---: | ---: |
| États-Unis | 600 | 35 | 635 |
| Paris | 150 | 40 | 190 |
| XETRA | 100 | 25 | 125 |
| Toronto | 30 | 0 | 30 |
| Londres | 20 | 0 | 20 |
| **Total** | **900** | **100** | **1 000** |

La recherche présente 20 résultats par page avec un accès direct à chaque plage. Les recherches partielles par ISIN commencent à quatre caractères. La saisie directe d’un symbole reste disponible. Parcourir, filtrer ou changer de page ne demande aucun cours. Les symboles supplémentaires configurés dans `SCREENER_EXTRA_SYMBOLS` apparaissent aussi dans le catalogue. La présence d’un instrument ne garantit ni sa couverture par un fournisseur ni son éligibilité à un plan d’épargne.

Les noms, symboles, secteurs et identifiants sont maintenus dans le CSV chargé au démarrage. La sélection s’appuie sur [FinanceDatabase](https://github.com/JerBouma/FinanceDatabase/tree/b7b8cdb6ed7d5d3391babd85e349eaaab924eef0/database) ([licence MIT](backend/app/LICENSE-FinanceDatabase)). Les symboles américains ont été recoupés avec [Nasdaq Trader](https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt), les cotations parisiennes avec les listes d’[actions](https://live.euronext.com/en/markets/paris/equities/list) et d’[ETF](https://live.euronext.com/en/markets/paris/etfs/list) d’Euronext et les cotations allemandes avec [Xetra](https://www.cashmarket.deutsche-boerse.com/cash-en/trading/Tradable-Instruments-Xetra/xetra).

- Dans Recherche, saisir un nom, un symbole ou un ISIN renseigné. Ouvrir « Filtrer » pour choisir la place ou le type de titre. Activer « Comparer », sélectionner deux à quatre lignes, puis appuyer sur « Comparer » dans la sélection pour charger les fiches avec les quotas habituels. Une fiche indisponible ne bloque pas les autres.
- Comparer les historiques est facultatif. Le graphique utilise les seules dates de clôture communes aux séries disponibles, en base 100 sur une fenêtre maximale de 21, 63, 252 ou 1 260 variations. Il mesure le mouvement du cours dans la devise du titre, sans conversion ni réinvestissement des dividendes. Des fournisseurs différents peuvent appliquer des ajustements différents.
- Les ratios supplémentaires proviennent des deux réponses FMP déjà utilisées. Les caches précédents expirent naturellement sous 24 h. Les données absentes ne sont pas estimées. Les ETF du catalogue ne déclenchent pas de recherche de ratios ni de résultats d’entreprise.
- La comparaison sur un an des résultats trimestriels demande une seule période compatible, même devise, même libellé et écart de 340 à 390 jours. Une base nulle ne produit pas de pourcentage. Les résumés existants restent accessibles et la nouvelle consigne Gemini s’applique lors d’une génération explicite.

Références Euronext pour les ETF de Paris, vérifiées en décembre 2026 :
[WPEA](https://live.euronext.com/fr/product/etfs/IE0002XZSHO1-XPAR),
[CW8](https://live.euronext.com/fr/product/etfs/LU1681043599-XPAR),
[DCAM](https://live.euronext.com/fr/product/etfs/FR001400U5Q4-XPAR),
[ESE](https://live.euronext.com/fr/product/etfs/FR0011550185-XPAR),
[CAC](https://live.euronext.com/fr/product/etfs/FR0007052782-XPAR).

## Étape 12 — Liquidités et valorisation quotidienne

Quand le portefeuille est vide, la rubrique Positions propose d’importer un fichier Excel XTB, de saisir un achat ou de renseigner le solde initial. Dans Paramètres → Avancé, la dernière valorisation planifiée précise si un relevé global a été enregistré. Une exécution réussie sans aucun avoir ne crée aucun relevé.

Dans Portefeuille → Activité → Liquidités, saisir le solde de début de journée UTC avant les opérations du jour, pour chaque devise de chaque portefeuille à suivre. Un solde nul est accepté. Les achats datés à partir de cette date réduisent le solde. Les ventes et dividendes le créditent, frais déduits. Les achats sans date et les devises sans solde initial sont exclus du calcul des espèces. Les cotations en pence alimentent le solde en livres. Pour un change manuel, saisir un retrait et un dépôt dans les devises concernées. Les soldes négatifs sont signalés. Corriger une opération recalcule le solde actuel sans réécrire les jours passés.

### Clôture quotidienne

Sur le dépôt d’origine, GitHub demande chaque jour à 22 h 17 UTC un relevé en EUR et en USD. Le serveur rattache chaque exécution planifiée au dernier créneau échu. Un appel à 1 h 29 UTC calcule donc la veille avec les opérations de la veille ou antérieures. Le serveur écarte les opérations du lendemain. Dans **Paramètres → Avancé → Santé des traitements**, la date visée et l’origine du passage permettent de distinguer la journée valorisée de l’heure de traitement.

La clôture utilise les séries quotidiennes. Le serveur écarte les séries chargées avant 22 h UTC le jour de la séance visée. Sur les places couvertes par Alpha Vantage, il peut utiliser le cours journalier daté reçu après cette heure pour la séance du jour. Les contrôles des alertes restent indépendants. Une relance complète les devises et les portefeuilles manquants. Elle préserve les relevés déjà présents. Si un titre manque, les autres portefeuilles complets restent enregistrés.

Le bouton **Enregistrer la valeur du jour** et les lancements manuels dans Actions utilisent les cours actuels et la journée UTC en cours. Le bouton **Remplacer le relevé du jour** permet une correction manuelle, notamment après une opération tardive. Un premier relevé complet à capital positif permet de voir quand commence la journée UTC suivante, dans le fuseau de l’appareil.

### Reconstruire l’historique

1. Dans **Portefeuille → Ajouter**, importer les achats et opérations ou les saisir avec leurs dates. Inclure les titres vendus et les frais. Dans **Activité → Liquidités**, saisir le solde de début de journée de chaque devise et les versements et retraits.
2. Choisir le portefeuille et la devise d’affichage. Ouvrir **Bilan → Reconstruire l’historique** ou **Activité → Historique de valorisation**. Choisir 90 jours, un an ou cinq ans, puis une date de fin au plus tard la veille en UTC. La première date retenue dépend aussi du premier achat ou solde connu.
3. Vérifier le nombre de jours, puis sélectionner **Compléter**. La consultation seule ne lance aucune reconstruction. Le calcul utilise les quotas existants et enregistre uniquement les jours calculables de la sélection. Répéter pour une autre devise ou un autre portefeuille si nécessaire.

Le serveur rejoue les achats, ventes partielles et totales, frais, dividendes nets et mouvements de liquidités jusqu’à chaque date incluse. Une date d’achat absente bloque la reconstruction de la sélection. Sans solde initial, l’historique peut montrer la valeur des titres seuls. Le rendement demande des soldes complets. Les taux de référence [Frankfurter](https://frankfurter.dev/v1/) sont chargés par période, avec une ancienneté maximale de sept jours, sans utiliser un taux futur.

Les jours de fermeture connus reprennent la clôture de la dernière séance. Pour les actions américaines, le calendrier couvre 2022 à 2028 ([NYSE](https://www.nyse.com/trade/hours-calendars), [archives 2022–2024](https://ir.theice.com/press/news-details/2021/NYSE-Group-Announces-2022-2023-and-2024-Holiday-and-Early-Closings-Calendar/default.aspx), [2025–2027](https://ir.theice.com/press/news-details/2024/NYSE-Group-Announces-2025-2026-and-2027-Holiday-and-Early-Closings-Calendar/default.aspx)). Pour [Paris](https://live.euronext.com/en/resources/trading-hours-holidays), [Xetra](https://www.cashmarket.deutsche-boerse.com/cash-en/Trading-calendar-and-trading-hours-22048) et [Toronto](https://www.tsx.com/en/trading/calendars-and-trading-hours/calendar), il couvre 2026 et 2027. En dehors de ces calendriers, le report se limite au week-end. Un jour ouvré sans clôture ou une conversion impossible laisse un trou signalé dans le compte rendu. La profondeur réelle dépend du fournisseur, par exemple 100 séances au maximum avec le format compact Alpha Vantage. Les cours ajustés pour fractionnements et les différences de change avec le courtier peuvent entraîner un écart.

Les lignes reconstituées sont identifiées dans **Activité** et comptées dans **Bilan**. Les corrections rétroactives invalident les relevés concernés. Relancer le calcul pour remplacer les seules reconstitutions invalidées dont les données sont complètes. Les relevés d’origine restent visibles. Le serveur vérifie le journal à nouveau avant toute écriture. Les informations de provenance figurent dans l’export personnel et la sauvegarde complète v8. Aucune modification du schéma des tables du portefeuille n’est nécessaire.

### Secours Supabase des valorisations

Les contrôles de secours de 22 h 37 et 23 h 37 UTC utilisent les extensions Cron et pg_net de la base d’origine. Un portefeuille vide ou un passage complet déjà confirmé évite un appel à Render. Le serveur vérifie les dates et les relevés avant de charger les cours. Les autorisations sont éphémères, spécifiques à la valorisation et distinctes des alertes. Le service ne renvoie aucune donnée financière à pg_net.

1. Après déploiement, vérifier les droits et la protection par ligne des tables de l’application. Installer [la fonction privée](scripts/supabase/valuation_fallback.sql) avec le rôle propriétaire.
2. Lancer `select xtb_scheduler.dispatch_valuation(true)` et vérifier la réponse HTTP 204 et le nouvel horodatage de `scheduler:valuation:tested` dans le cache. Cette sonde ne lance aucune valorisation.
3. Installer [la planification](scripts/supabase/enable_valuation_fallback.sql) après ce contrôle. Vérifier les passages dans `cron.job_run_details`. Pour arrêter uniquement ce secours, exécuter `select cron.unschedule('xtb-valuation-fallback')`. La variable GitHub `XTB_TASKS_ENABLED` agit uniquement sur GitHub.

La courbe avec liquidités commence au premier relevé qui en contient. Les versements et retraits modifient le total, qui ne mesure donc pas le rendement. Les nouveaux enregistrements utilisent les tables cash et cash_values, créées au démarrage et incluses dans la sauvegarde complète v3. Les sauvegardes v1 et v2 restent restaurables.

## Étape 13 — Première version des rendements

Dans l’historique, le calcul commence au premier relevé complet depuis la dernière initialisation d’une devise. Les montants des relevés doivent intégrer toutes les opérations de leur journée. Chaque nouveau relevé conserve une empreinte du journal à sa date. Après une correction rétroactive, les relevés concernés restent visibles et sont signalés. Les rendements reprennent après le dernier relevé modifié ou non vérifiable. Les reconstitutions utilisent les cours historiques disponibles. Les flux du premier jour sont déjà compris dans le capital de départ. Le TWR enchaîne les rapports (valeur finale + retraits) / (valeur initiale + dépôts). Le XIRR utilise les jours réels sur une base de 365 jours. Il est masqué pour les flux à plusieurs changements de signe ou en dehors de la plage de résolution.

La simulation par lot demande le taux d’achat exprimé dans la devise affichée. Elle compare la valeur actuelle à la même position au taux d’achat. Ce taux est temporaire. À l’ouverture de l’historique, les dépôts et retraits étrangers sont convertis avec les taux historiques de référence Frankfurter. Le dernier taux disponible à la date du flux est accepté dans une limite de sept jours. Toute donnée absente ou périmée bloque le calcul. Le taux de référence d’un achat daté peut aussi être chargé et remplacé par le taux réel du courtier.

## Étape 14 — Comparaison du rendement

Dans Portefeuille → Activité → Historique de valorisation, la comparaison apparaît avec le rendement lorsque deux relevés vérifiables avec liquidités existent. Choisir la référence, puis charger ses clôtures. En EUR, les ETF proposés sont CW8.PA (MSCI World), ESE.PA (S&P 500) et CAC.PA (CAC 40). En USD, URTH et SPY couvrent les deux premiers. Ces cours approchent les indices. Les frais, distributions, ajustements du fournisseur et heures de clôture peuvent créer des écarts. La couverture dépend des fournisseurs et du quota.

Pour utiliser les valeurs de l’indice directement, importer un CSV local de 500 Ko maximum en devise d’affichage, avec des dates uniques et des clôtures positives. Exemple fictif en EUR :

```csv
date;close;currency
2026-01-05;100;EUR
2026-01-06;101,5;EUR
```

La courbe du portefeuille enchaîne les rendements avant de retenir les dates communes. Un apport pendant une fermeture du marché reste donc pris en compte. Dans Activité, les fenêtres se terminent à la dernière date commune. Dans Bilan, la comparaison suit la période du graphique principal. Chaque série démarre à 100 à la première date commune retenue. Le fichier reste en mémoire dans le navigateur.

Dans **Comparer à un indice**, choisir une date pour comparer les rendements et les baisses maximales observées jusqu’à cette date. Chaque série a son propre sommet et son propre creux. Les deux calculs utilisent les mêmes dates, ce qui peut écarter un creux visible dans le bilan complet. Les écarts sont exprimés en points de pourcentage.

## Étape 15 — Import du relevé XTB

Dans Portefeuille → Ajouter → Importer un relevé XTB, choisir la devise du compte (EUR ou USD) puis un historique xStation au format .xlsx de 3 Mo maximum. La lecture se fait dans le navigateur. Vérifier les lignes proposées, cocher jusqu’à 50 lots ou mouvements et confirmer. Seules les données sélectionnées sont transmises à l’API. Le serveur dérive des clés stables des références sans conserver les identifiants bruts. Les références XTB sont dédupliquées dans toute l’application. Le classement en portefeuilles ne sépare pas les références de plusieurs comptes de courtage.

- Les colonnes des positions sont Position, Symbol, Type, Volume, Open time, Open price et Commission, plus Close time et Close price pour les clôtures. Plusieurs libellés français sont acceptés. Les dates conservent le jour du relevé. Les suffixes US, FR, DE, NL, IT et ES sont convertis en symboles du portefeuille.
- Ne sélectionner que les actions et ETF au comptant. Un CFD sans swap peut ressembler à un achat de titres. La commission totale est imputée à l’achat. Si les frais ne sont pas nuls, la devise du compte doit correspondre à celle du titre.
- Pour les ventes partielles, exporter la période complète avec le reliquat ouvert. Les volumes partageant une référence, un symbole, une date et un cours d’achat sont additionnés uniquement sans commission et avec au plus une ligne ouverte. Les ventes identiques ambiguës et les références incohérentes sont exclues. Vérifier le volume initial reconstitué.
- Dans la feuille de trésorerie, les colonnes ID, Time, Type et Amount permettent de sélectionner les dépôts positifs et retraits négatifs. Initialiser le solde de la devise avant ces flux. Les achats et ventes de cette feuille sont exclus pour éviter les doublons.
- Pour un dividende, fournir aussi Symbol. Une retenue négative unique du même jour sur le même titre est déduite dans le champ des frais. Vérifier le net, en particulier si le prélèvement est décalé. Le journal doit contenir un seul lot compatible à cette date, en devise du compte. Les autres cas nécessitent une saisie manuelle.
- Un réimport identique est ignoré. Une incohérence côté serveur annule toute la sélection. Vérifier les écritures anciennes saisies à la main. Les essais portent sur des relevés fictifs et ne couvrent pas toutes les variantes de xStation.

## Étape 16 — Risques et concentration

Ouvrir **Portefeuille → Bilan** (`/?tab=portfolio&view=bilan`). Choisir le portefeuille et la devise d’affichage. La rubrique reprend les relevés de cette sélection dans **Activité**. Elle ne modifie aucun avoir. Deux relevés complets à des dates distinctes sont nécessaires pour le rendement. Si le compte a été ouvert à zéro, la première valorisation positive sert de départ. Une perte totale ultérieure reste comptée.

Les fenêtres de 7, 30, 90 et 365 jours calendaires se terminent au dernier relevé disponible. Seules les fenêtres distinctes qui contiennent au moins deux dates sont proposées en plus de « Tout ». La première date observée dans la fenêtre sert de base au gain hors apports, au TWR, au XIRR et à la baisse maximale. Les taux historiques des mouvements en devises sont chargés si nécessaire. La comparaison à un indice reste sur demande.

Ouvrir **Comprendre la variation** pour passer de la valeur initiale à la valeur finale en ajoutant les dépôts et le gain et en déduisant les retraits. Par exemple, pour une valeur qui passe de 1 000 € à 1 250 € avec un dépôt de 300 €, le gain est de −50 €. Si un relevé manque le jour d’un dépôt ou d’un retrait, Bilan et Activité indiquent la date concernée. Le calcul reprend avec deux relevés complets après le dernier mouvement sans relevé. Les valeurs manquantes ne sont pas estimées.

**Résultat par titre** fonctionne dès le premier achat, même sans suivi des liquidités. Choisir la devise de cotation, puis ouvrir un titre pour consulter le gain latent, le gain réalisé et les dividendes nets. Les montants intègrent les frais du journal. Les lots clôturés restent inclus. Les cinq résultats les plus importants en valeur absolue apparaissent en premier. Un cours manquant ou périmé masque le gain latent et les totaux concernés.

Cette rubrique couvre tous les achats du portefeuille sélectionné, quelle que soit la période du graphique. Les montants restent séparés par devise, sans effet de change. Les pence sont convertis en livres. Le total par devise peut donc différer du gain de la période.

Sélectionner **Rendement cumulé** ou **Drawdown maximal** puis toucher la courbe ou utiliser les flèches pour lire chaque date. Les pointillés indiquent des jours sans relevé. Le délai de récupération compte les jours du creux au premier retour observé au sommet. Le rebond nécessaire au dernier relevé vaut le rapport entre le sommet de la période et le dernier niveau de la courbe TWR, diminué de un. Il est indéfini après une perte totale. Les baisses observées peuvent sous-estimer les pertes futures.

La **concentration actuelle** reste disponible même sans historique. Dans Bilan et dans Positions → Répartition par titre, elle regroupe les lots identiques, hors liquidités. Le nombre équivalent de titres de même poids est l’inverse de la somme des poids au carré. La simulation applique la baisse choisie à une ligne ou à tous les titres, à change constant. Elle inclut les liquidités dans le résultat si leur suivi est complet et à jour. Sinon elle présente l’impact sur les titres seuls. Les devises sont celles des cotations, sans décomposition des ETF. Aucun indicateur de concentration n’est calculé sur des cours incomplets ou périmés.

Dans Historique de valorisation → Risques, la baisse maximale utilise la courbe de rendement TWR, corrigée des apports et retraits. Chaque point est comparé au plus haut observé jusque-là. Les relevés manquants peuvent masquer des baisses. Les dates indiquent le sommet, le creux et le premier retour au niveau du sommet lorsqu’il existe.

La volatilité et le ratio de Sharpe utilisent la dernière série ininterrompue d’au moins 30 variations quotidiennes UTC, week-ends compris. La volatilité correspond à l’écart-type d’échantillon des rendements simples multiplié par la racine de 365. Le ratio prend la moyenne des rendements moins le taux journalier équivalent au taux annuel saisi, divisée par l’écart-type quotidien, puis multipliée par la racine de 365. Il reste indéfini si la volatilité est nulle. Le taux de 0 % par défaut est une hypothèse modifiable et non enregistrée. L’annualisation est une estimation, sensible à la durée et à l’autocorrélation des rendements.

## Étape 17 — Dividendes prévisionnels

Dans Portefeuille → Activité, la prévision de dividendes présente les douze prochains mois par devise. Elle reprend chaque versement du journal des douze derniers mois, mois en cours inclus, en le décalant d’un an. Le dernier mois projeté repose donc sur un mois incomplet. Les versements exceptionnels et les changements de calendrier peuvent fausser les estimations. Les montants ne sont pas des annonces des sociétés.

Pour chaque lot encore ouvert, le montant après frais et retenues saisis est multiplié par le rapport entre le nombre actuel de titres et la quantité détenue le jour du paiement. Un achat non daté ou une vente ce même jour rend la projection correspondante incertaine et l’exclut. Le calendrier indique les lots couverts. Le rendement sur coût rapporte la projection aux coûts restants des lots couverts, frais d’achat inclus. Les devises restent séparées.

La variation annuelle des encaissements compare les montants nets du journal pour deux années civiles terminées consécutives, y compris les lots clôturés. Une année absente ou une base nulle ne donne pas de taux. Le calcul ne modifie ni le solde ni l’historique et ne consomme aucun quota fournisseur.

Le volet « Paiements annoncés selon FMP » consulte un titre détenu uniquement sur demande. Le cache dure 24 h, y compris pour un refus de l’offre gratuite. Seules les dates de paiement du jour ou futures avec une date de déclaration déjà passée ou du jour sont affichées. Ces informations ne confirment pas l’éligibilité du détenteur et ne sont jamais ajoutées au journal ou aux prévisions.

Dans Paramètres → Avancé → Santé des traitements, les créneaux UTC suivent `.github/workflows/tasks.yml` avec 90 minutes de marge. Le signal de retard compare le dernier appel enregistré au dernier créneau échu. Un lancement manuel via GitHub Actions compte aussi. Ce contrôle ne détecte pas un créneau manqué si un appel plus récent est passé.

## Étape 18 — Alertes en pourcentage

Depuis un lot ouvert, choisir « Alerte en % », puis une hausse ou une baisse par rapport au prix d’achat unitaire hors frais. Par exemple, une baisse de 10 % sur 600 EUR fixe le seuil à 540 EUR. Le seuil est arrondi à huit décimales dans la devise du titre. Le serveur conserve ce prix fixe indépendamment des ventes ou corrections du lot. Les contrôles et les notifications suivent les mêmes règles que pour un seuil manuel.

### Étape 18.2 — Réarmement automatique

Le réglage « Une seule fois » reste le choix par défaut. Avec « À chaque franchissement », le premier cours admissible qui atteint ou dépasse le seuil dans le sens choisi déclenche une notification. Une alerte de hausse à 100 reste déclenchée à 101 puis à 100. Un cours plus récent de 99 la réarme, puis un retour à 100 déclenche un nouveau cycle. Pour une baisse, les comparaisons sont inversées.

Un cours périmé, non daté, de devise incompatible ou déjà examiné ne fait pas évoluer le cycle. Pour les cours journaliers, une même date ne compte qu’une fois. Un mouvement entre deux contrôles peut passer inaperçu. Le réarmement clôt les tentatives de notification du cycle précédent. Modifier l’alerte la réarme manuellement.

Au démarrage, la base ajoute les colonnes recurring et observed_at à la table alerts si nécessaire. Les anciennes alertes restent à usage unique et conservent leur état. Les sauvegardes complètes utilisent le format 4. La restauration accepte aussi les versions 1 à 3.

### Étape 18.3 — Historique des déclenchements

Dans Portefeuille → Alertes, ouvrir « Historique des déclenchements » sous une alerte. Les 50 derniers déclenchements par alerte sont classés du plus récent au plus ancien. Chaque ligne conserve le symbole, la condition, le seuil, le prix observé, la devise et les dates du contrôle et de la cotation. Les données commencent à la mise en service de cette fonction. Une notification réessayée ne crée aucune ligne supplémentaire.

Une modification ou un réarmement conserve les événements. Supprimer une alerte supprime son historique. L’export personnel et la sauvegarde complète v5 incluent la table alert_events. Les sauvegardes antérieures restent restaurables avec un historique vide.

### Étape 18.4 — Variations journalières

Dans Portefeuille → Ajouter → Créer une alerte, choisir « Variation journalière », le sens et une amplitude positive. Une baisse de 3 % correspond à une variation inférieure ou égale à −3 %. Une hausse de 3 % correspond à une variation supérieure ou égale à +3 %. Le pourcentage vient du champ changePercent du fournisseur de cotation. Il est indépendant du prix d’achat du lot.

Le contrôle utilise les règles de fraîcheur habituelles. Une variation absente ou invalide suspend le contrôle. En mode récurrent, le réarmement nécessite une nouvelle observation qui ne satisfait plus la condition. Le changement de date seul ne réarme pas l’alerte. L’historique conserve le cours et la variation observée. Le mode économique ne compare pas une variation à un prix et vérifie ces alertes à chaque passage, avec le cache habituel.

Les anciennes alertes restent à seuil fixe. Le format de sauvegarde v6 ajoute daily et daily_change aux alertes et à leur historique. Les versions antérieures sont restaurées avec des seuils fixes.

## Étapes 19.1 et 19.2 — Classement des lots et choix du portefeuille

Les lots antérieurs à la première migration sont classés dans « Principal ». Chaque nouvel achat, fichier CSV ou relevé XTB propose le portefeuille sélectionné, ou « Principal » si aucun filtre n’est actif. Choisir un autre nom ou en créer un avant la confirmation. Pour déplacer un achat déjà enregistré, ouvrir le détail du lot dans Positions et choisir « Portefeuille ». Un portefeuille sans lot disparaît de la liste.

- L’aperçu CSV affiche les achats et signale les lignes répétées avant l’envoi. Le serveur vérifie aussi les achats déjà enregistrés, tous portefeuilles confondus. Changer la destination ne duplique pas un achat.
- L’import XTB refuse toute la sélection si un lot du relevé est déjà rattaché à un autre portefeuille. Pour les dividendes, seul un lot compatible de la destination choisie peut recevoir le mouvement. Les dépôts et retraits suivent le portefeuille choisi et nécessitent un solde initial dans la devise du compte.
- Le sélecteur au-dessus du total s’applique aussi à la répartition des titres et aux dividendes. La répartition par titre exclut les liquidités. Une valorisation manquante rend le sous-total indisponible.

Le classement est partagé entre appareils et figure dans les exports et sauvegardes depuis la v7.

## Étape 19.3 — Liquidités, historique et rendement par portefeuille

Dans Portefeuille, choisir un nom au-dessus du total. Les montants, l’historique, les dividendes, la comparaison et le risque suivent ce choix. L’accueil et les alertes restent communs. Un portefeuille avec des liquidités seules ou un historique sans titres reste accessible.

- Dans Activité → Liquidités, choisir le portefeuille de destination, la devise et le solde de début de journée. Un dépôt ou un retrait doit suivre son solde initial. Les achats, les ventes, les frais et les dividendes sont comptés uniquement dans le portefeuille du lot. Déplacer un lot peut donc modifier les soldes. Les dépôts et retraits ne suivent pas le lot.
- Les anciens soldes restent communs à leur devise jusqu’au choix explicite de la répartition. Utiliser « Répartir les liquidités », distribuer le montant initial et attribuer chaque flux à une destination. Le serveur vérifie la somme exacte, la liste des opérations et la couverture de chaque portefeuille concerné avant de valider la répartition en une seule transaction. Les montants globaux sont conservés.
- Les anciens relevés globaux ne sont pas ventilés rétroactivement. Les relevés individuels peuvent être reconstitués à partir du journal de chaque portefeuille. Une saisie manuelle dans un portefeuille actualise uniquement ce dernier. La tâche quotidienne enregistre les portefeuilles complets et récents même si un autre ne peut pas être valorisé. Les rendements nécessitent au moins deux relevés vérifiés avec liquidités, toutes les dates d’achat et les soldes des devises concernées.
- La migration ajoute une colonne facultative à `cash` et crée `portfolio_values`. Les sauvegardes v8 contiennent les 14 tables. Les copies v1 à v7 restent lisibles. Mettre à jour le paquet Windows avant la prochaine copie afin d’enregistrer aussi les affectations et les relevés individuels.

## Résultats financiers sur la fiche d’une action

Ouvrir Résultats puis choisir Trimestres ou Années. Le graphique utilise jusqu’à huit publications déjà chargées. Le menu propose les mesures ayant au moins deux valeurs utilisables. Toucher une barre pour consulter sa date et son montant ou utiliser les flèches du clavier, Début et Fin. Les périodes sans donnée exploitable sont indiquées par un tiret.

Le graphique des montants reste dans la devise de publication la plus récente, même si les détails sont affichés dans une autre devise. Les montants publiés dans une devise différente sont exclus du graphique. La marge nette est calculée sur le résultat net et un chiffre d’affaires strictement positif. Sa variation est exprimée en points de pourcentage. Pour les trimestres, la comparaison privilégie la même période de l’année précédente lorsqu’elle est identifiée. Le choix de la mesure et la navigation entre les barres ne demandent aucun nouvel appel au fournisseur.

## Suivi et rattrapage des alertes

Dans Portefeuille → Alertes, le dernier contrôle planifié est affiché séparément d’une vérification manuelle ou demandée par l’appareil. Un créneau attendu depuis plus de 90 minutes sans passage est signalé si des alertes sont actives.

L’option « Rattraper les contrôles à l’ouverture » est désactivée par défaut et se règle sur chaque appareil. Une fois activée, elle demande une vérification à l’ouverture ou au retour au premier plan en session authentifiée. Le serveur l’accepte du lundi au vendredi de 7 h 07 à 21 h 37 UTC, seulement si le passage automatique est absent ou en retard, si aucun contrôle n’a été enregistré depuis 30 minutes et si une alerte est active. Les limites des fournisseurs, le mode économique et les règles de notification habituelles s’appliquent.

Ce rattrapage vérifie le dernier cours admissible. Il ne reconstitue pas les franchissements passés entre deux relevés et ne remplace pas l’heure du dernier passage GitHub. Fermer l’application arrête les demandes de cet appareil.

## Comptes annuels sans cotation

Dans **Recherche → Comptes annuels**, saisir un nom, un symbole ou un ISIN dans la recherche, puis choisir le titre dans la liste des archives. **Filtrer → Avec comptes annuels archivés** se combine avec le secteur et la place de cotation. La lecture directe ne demande ni cotation, ni conversion, ni appel à un fournisseur de marché. Si la cotation échoue, la fiche propose aussi un accès direct aux comptes disponibles.

L’archive fournie contient 1 915 exercices pour 677 titres du catalogue, dont 550 cotés aux États-Unis, 114 à Paris, 9 à Londres et 4 sur XETRA. Plusieurs classes d’actions peuvent partager les comptes du même émetteur. Chaque fiche présente deux ou trois exercices, la source et un lien vers la publication. La date de clôture des données SEC est affichée au mois, car les fichiers trimestriels normalisent les dates. Il peut exister des publications plus récentes.

Les montants conservent la devise publiée. Pour comparer des marges, vérifier le résultat retenu sur chaque fiche (part du groupe, part des actionnaires ordinaires ou résultat consolidé incluant les minoritaires). Le bénéfice dilué par action peut être absent ou se rapporter à une action ordinaire de l’émetteur plutôt qu’au certificat coté. Les trimestres, bénéfices manquants et consensus ne sont jamais extrapolés.

L’onglet **Résultats** conserve les sources habituelles pour les marchés couverts. Une demande annuelle peut basculer sur l’archive si les fournisseurs sont indisponibles. L’option **Archives** utilise directement les données locales. L’API protégée accepte `?period=annual&archive=true` pour la consultation et le résumé. La génération du résumé est facultative et conserve la source affichée. Les archives ne servent ni aux cours, ni aux alertes, ni à la valorisation du portefeuille.

### Lire le bilan, les flux et la comparaison sectorielle

Dans **Recherche → Comptes annuels**, ouvrir un titre puis choisir **Secteur**, **Bilan** ou **Flux**. Le raccourci de l’onglet **Indicateurs** ouvre aussi cette analyse quand le titre possède une archive. Aucun cours ni taux de change n’est nécessaire.

- **Secteur** compare les ratios du dernier exercice avec la médiane ou avec l’entreprise choisie. Seules les clôtures de la même année civile sont retenues. Les mois peuvent différer. Chaque émetteur compte une seule fois. La médiane exclut le titre étudié et toutes ses autres classes d’actions. Elle requiert au moins trois autres sociétés par ratio. Le nombre retenu est indiqué sous chaque mesure.
- **Bilan** présente les montants dans leur devise publiée. Les emprunts nets déduisent la trésorerie et ses équivalents de la somme des emprunts courants et non courants. Si un poste manque, le calcul reste vide. La seule échéance courante d’une dette longue ne suffit pas. Le total des passifs inclut des dettes non financières. En IFRS, il peut être calculé par différence entre actif et capitaux propres totaux, minoritaires inclus.
- **Flux** compare l’exploitation, l’investissement et le financement. Les barres partagent une échelle centrée sur zéro. Le flux disponible simplifié retranche du flux d’exploitation les décaissements pour achats d’immobilisations corporelles. Les achats regroupant plusieurs types d’actifs sont exclus. Cette définition peut différer de celle de l’émetteur.
- **ROE** rapporte le résultat net aux capitaux propres moyens de début et fin d’exercice, tous deux strictement positifs. Le calcul associe la part du groupe aux capitaux propres du groupe et le résultat consolidé aux capitaux totaux. Les bénéfices réservés aux actionnaires ordinaires ne sont pas divisés par les capitaux du groupe. Les comparaisons de marge et de ROE exigent le même périmètre de résultat.

Un tiret indique une valeur absente, ambiguë ou non comparable. Sur les 677 titres de l’archive initiale, 566 disposent d’un ROE, 656 d’un flux d’exploitation, 402 d’un flux disponible simplifié et 100 de tous les postes nécessaires au calcul des emprunts nets. Les chiffres de bilan et de flux sont propres à chaque dépôt. Une publication ultérieure incomplète ne reprend aucun montant de la précédente.

### Comprendre la note fondamentale sur 100

Dans **Recherche → Comptes annuels**, choisir **Notes décroissantes** pour trier les notes complètes ou **Notes incomplètes** pour voir les critères disponibles. Ouvrir un titre puis déplier chaque critère pour voir le ratio, le sens de comparaison, la médiane lorsqu’elle est disponible et le nombre de sociétés comparables. Les filtres de recherche et le choix d’un autre titre dans le tableau ne changent pas le groupe de référence.

La méthode F1 utilise le dernier exercice archivé du titre. Chaque critère pèse 25 %.

| Critère | Calcul | Sens favorable dans la note |
| --- | --- | --- |
| Rentabilité | Résultat net / chiffre d’affaires, à périmètre de résultat identique | Plus élevé |
| Croissance | Variation du chiffre d’affaires entre deux exercices consécutifs de la même publication | Plus élevée |
| Endettement au sens large | Total des passifs / actif, y compris les dettes fournisseurs et les provisions | Plus faible |
| Trésorerie | Flux de trésorerie d’exploitation / chiffre d’affaires | Plus élevé |

Pour chaque critère, la comparaison exige au moins cinq autres émetteurs du même secteur, avec une valeur comparable et une clôture dans la même année civile. Chaque société compte une fois, même si plusieurs classes d’actions sont cotées. L’émetteur évalué est exclu. Les pourcentages sont arrondis au centième de point avant comparaison.

La note d’un critère vaut `100 × (nombre de ratios moins favorables + 0,5 × nombre d’égalités) / nombre de sociétés comparables`. Une marge supérieure à celle de sept sociétés et égale à celle de deux autres sur dix donne 80/100. Les notes sont arrondies à l’entier le plus proche, les demis vers le haut. La note globale est la moyenne arrondie des quatre notes affichées. Si un seul calcul est impossible, le total reste vide. Un vrai zéro est conservé.

Dans l’archive livrée, 493 titres sur 677 ont une note complète, 181 ont un à trois critères et 3 n’en ont aucun. Ces nombres évoluent avec les publications. Les notes sont recalculées à partir des comptes disponibles, indépendamment des cours et des ratios glissants. Ce classement relatif décrit les comptes passés. Les calendriers, les normes et les modèles économiques peuvent varier au sein d’un secteur. Même une marge négative peut obtenir une note élevée. La note ne mesure ni la valorisation boursière ni le potentiel de rendement.

### Estimer la juste valeur d’une action

Ouvrir **Recherche → Comptes annuels**, choisir une action et descendre sous la note fondamentale. La même estimation figure dans **Résultats → Archives** de la fiche titre. **Modifier les hypothèses** permet de saisir trois PER croissants, une marge de sécurité et, si nécessaire, un prix simulé dans la devise des comptes. Le bouton de réinitialisation remet les hypothèses de départ et efface le prix simulé. Ces saisies restent dans la fiche ouverte. Elles ne déclenchent aucun ordre ni aucune alerte.

| Mesure | Calcul | Exemple avec un BPA de 5 €, un PER de 20 et un prix de 80 € |
| --- | --- | --- |
| Valeur estimée | Bénéfice dilué par action (BPA) du dernier exercice archivé × PER retenu | 100 € |
| Marge au prix comparé | (Valeur estimée − prix) / valeur estimée | +20 % |
| Seuil pour une marge souhaitée de 25 % | Valeur estimée × (1 − 0,25) | 75 € |

Une marge négative signifie que le prix dépasse l’estimation. Le prix déplace le repère sur les barres et modifie la marge observée. La marge souhaitée, fixée à 20 % au départ, modifie uniquement le seuil. Les valeurs sont arrondies à l’affichage.

- **Prudent, central, optimiste.** Les PER proposés correspondent au premier quartile, à la médiane et au troisième quartile des PER annuels disponibles. L’échantillon exige au moins cinq autres sociétés du même secteur, de la même place du catalogue, de la même année de clôture et de la même devise de comptes. Chaque PER utilise un cours récent dans la devise du BPA. La fiche d’aide détaille les titres et les dates. Les quartiles utilisent l’interpolation inclusive, puis un arrondi à deux décimales.
- **PER d’exemple.** Si l’échantillon est trop petit ou si les trois quartiles ne sont pas strictement croissants entre 0 exclu et 1 000 inclus, les multiples modifiables de 10, 15 et 20 illustrent le calcul. Ces hypothèses ne proviennent ni du secteur ni d’un consensus. Les sociétés en cache peuvent représenter une partie seulement du secteur.
- **Données nécessaires.** Le résultat net et le BPA du dernier exercice doivent être positifs. Une clôture de plus de 550 jours, une date incohérente, plusieurs classes du même émetteur dans l’archive, une cotation londonienne à l’unité incertaine ou un titre américain sans formulaire 10-K ou 10-K/A empêchent l’estimation. Seuls les comptes en EUR et USD sont pris en charge. La note fondamentale ne participe pas au calcul.
- **Prix de comparaison.** L’archive lit les caches en une requête groupée, sans appel de marché. Le cours doit avoir été chargé depuis moins de 15 minutes et correspondre à un horodatage de moins de 30 minutes ou à la journée UTC en cours pour une cotation quotidienne. Si la devise du titre diffère, le serveur utilise un taux Frankfurter valide en cache depuis moins de 6 heures, direct ou inverse. Le prix est alors converti dans la devise des comptes. À défaut de cours ou de change utilisable, les marges observées sont masquées. Un prix saisi est toujours identifié comme simulé.

Cette simulation de valorisation relative dépend du bénéfice d’un seul exercice. Les éléments exceptionnels, les différences de croissance, les divisions et les attributions d’actions ultérieures peuvent fausser les résultats. Vérifier la publication avant toute interprétation. La simulation ne prédit pas le cours et ne constitue pas un conseil d’investissement.

Pour approfondir, consulter la [valorisation par multiples du CFA Institute](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/market-based-valuation-price-enterprise-value-multiples) et la [définition du rapport cours sur juste valeur de Morningstar](https://www.morningstar.com/investing-definitions/price-fair-value-ratio).

### Actualiser les archives

Le workflow **Comptes annuels** vérifie les nouveaux exercices les 10 et 24 de chaque mois à 6 h 43 UTC. On peut aussi le lancer depuis Actions sur `main`. Il s’exécute après une modification de ses scripts de collecte, de sa configuration ou des archives CSV sur `main`. La variable `XTB_TASKS_ENABLED` à `false` le suspend avec les autres tâches GitHub.

Le suivi automatique couvre 673 titres. Les fiches indiquent le dernier contrôle de la source et distinguent la date du dépôt de la clôture de l’exercice.

- Pour 110 titres cotés à Paris, `scripts/refresh_annual.py` interroge les [dépôts AMF diffusés par la DILA](https://www.data.gouv.fr/dataservices/api-info-financiere). L’ISIN du catalogue et le LEI de l’émetteur dans le rapport doivent correspondre. `scripts/build_amf_archive.py` extrait les données IFRS consolidées des documents ESEF. Les liens AMF téléchargent des fichiers ZIP ou XBRI qui peuvent être volumineux.
- Pour 563 titres, le script consulte les [jeux de données financières de la SEC](https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets). À chaque passage, il traite au maximum un trimestre clos après le dernier intégré, initialement le troisième trimestre 2026. Pour personnaliser l’identification du collecteur auprès de la SEC, définir le secret GitHub Actions `SEC_USER_AGENT` avec le nom de l’application et un contact. Cette option est indépendante du réglage sur Render.
- Sept fiches suivies par l’AMF conservent le lien direct de l’émetteur jusqu’au prochain exercice accepté. TotalEnergies, SAP, adidas et BASF restent en suivi manuel dans `backend/app/annual_reports.py`.

Une publication doit conserver l’émetteur, la devise et les rubriques du chiffre d’affaires et du résultat. Elle doit inclure l’exercice précédent et au moins un nouvel exercice consécutif. Les modifications d’un exercice déjà archivé et les séries non comparables exigent une vérification manuelle. Les journaux GitHub signalent les dossiers écartés. Un échec de téléchargement conserve les données précédentes et signale le passage en échec, même si d’autres dossiers valides ont pu être intégrés.

Le workflow attend la version déployée puis utilise `GET` et `POST /api/tasks/annual-accounts` avec une identité GitHub OIDC dédiée. Il ne consulte ni les positions ni les clés des fournisseurs de marché. Le serveur valide le lot et l’enregistre en une transaction dans `public.cache` sous la clé `public-reports:v1`. Les fichiers livrés avec l’application restent disponibles si le cache est absent ou illisible. Le workflow ne modifie aucun fichier du dépôt.

### Reproduire la sélection initiale de la SEC

Utiliser Python 3.11 ou plus récent, le [répertoire de cotations SEC](https://www.sec.gov/files/company_tickers_exchange.json) et les quatre ZIP du dernier trimestre 2025 au troisième trimestre 2026. Depuis la racine du dépôt, lancer la commande suivante.

```sh
python scripts/build_sec_archive.py company_tickers_exchange.json 2025q4.zip 2026q1.zip 2026q2.zip 2026q3.zip > annual.csv
```

Le script travaille hors ligne. Il rapproche le symbole complet de l’identifiant SEC (CIK), conserve l’ISIN du catalogue et vérifie séparément les correspondances européennes. Il sélectionne les données annuelles non segmentées d’un même compte de résultat et d’une même devise. Avant de remplacer `backend/app/sec_annual.csv` ou `backend/app/amf_annual.csv`, contrôler les changements d’émetteur, les rubriques de revenus et de bénéfice, les unités et les dates dans les publications. Les données structurées sont déclarées par les émetteurs et peuvent comporter des erreurs. Relancer les tests après chaque mise à jour.

### Relire les rapports français

Pour reproduire les chiffres du fichier AMF, rassembler les documents publics indiqués par la colonne `path` sous `https://fr.ftp.opendatasoft.com/datadila/INFOFI/`. Dans le dossier local `rapports`, nommer chaque archive d’après le symbole complet, par exemple `CAP.PA.zip`, y compris pour un paquet XBRI. Depuis la racine du dépôt, exécuter la commande suivante.

```sh
python scripts/build_amf_archive.py backend/app/amf_annual.csv rapports > amf.csv
```

Le collecteur contrôle le LEI du rapport, la devise et la période. Il sépare les soldes de clôture des flux cumulés sur l’exercice et écarte les données segmentées. Comparer le résultat à l’archive livrée avant toute mise à jour. Pour les sept communiqués complétés par l’AMF, la date de clôture et le périmètre de résultat doivent correspondre. L’écart admis pour les chiffres arrondis au million est de 500 000 unités au maximum. Les quatre compléments manuels figurent dans `backend/app/fundamentals.py`.

## Secours Supabase des contrôles d’alertes

La tâche principale reste sur GitHub. Le secours facultatif vérifie les créneaux à 17 et 47 minutes de chaque heure, de 7 h à 21 h UTC du lundi au vendredi. Un passage sans alerte active ou précédé d’un contrôle dans les 20 dernières minutes ne contacte pas Render. L’application relit l’état après son réveil. Un passage GitHub dans les 15 minutes suivant une vérification par le secours est ignoré. Les contrôles utilisent les mêmes cours, quotas, règles de fraîcheur et notifications. Un franchissement entre deux cours peut toujours passer inaperçu.

Le secours fonctionne uniquement avec la base de l’application et le service Render d’origine. La fonction privée enregistre une autorisation à usage unique et transmet sa référence à une seule adresse HTTPS fixe. Aucun code d’accès, jeton durable, symbole ou montant ne transite dans la file réseau. Les références expirent en cinq minutes. Le serveur ne renvoie aucune donnée à la file. Les essais ont une autorisation distincte et ne lancent jamais le traitement. Les journaux du secours sont indépendants des derniers contrôles GitHub et manuels.

1. Après déploiement, vérifier les droits sur la base de l’application. Les tables `public.alerts` et `public.cache` doivent être protégées et inaccessibles aux clients. Activer les extensions Supabase `pg_cron` et `pg_net`, puis installer une seule fois `scripts/supabase/alert_fallback.sql` avec le rôle propriétaire.
2. Exécuter `select xtb_scheduler.dispatch_alerts(true)` puis vérifier une réponse 204 et un nouvel horodatage de `scheduler:alerts:tested` dans le cache. Un test ne modifie pas le dernier passage effectif.
3. Activer la planification avec `scripts/supabase/enable_alert_fallback.sql`. Consulter Portefeuille → Alertes. Une réponse manquante après cinq minutes est signalée. Le contrôle suivant peut reprendre le relais.
4. Pour désactiver le secours, exécuter `select cron.unschedule('xtb-alerts-fallback')`. La variable GitHub `XTB_TASKS_ENABLED` agit uniquement sur GitHub. La planification Supabase doit être réinstallée après un changement de projet.

## Analyse quantitative des titres

Dans la fiche d'un titre, ouvrir **Analyse quantitative** sous le graphique.
Le moteur réutilise les clôtures quotidiennes existantes, sans requête supplémentaire.
Il présente les variations des cours sur 5, 21, 63 et 252 séances observées,
la volatilité annualisée (échantillon, 252 séances) sur 20 et 252 variations,
le drawdown maximal sur 63 et 252 variations, le RSI de Wilder 14 et les écarts
aux moyennes mobiles 50/200. La tendance décrit uniquement l'ordre entre le
cours et ces deux moyennes. Aucun historique insuffisant n'est extrapolé.
Une interruption de plus de sept jours bloque la volatilité de la fenêtre
concernée ; les interruptions plus courtes ne sont pas nécessairement détectées.
Les mesures sont en devise de cotation, sans retraitement supplémentaire des
dividendes ou divisions, ni effet de change ou frais. Elles ne constituent
ni un signal de transaction ni une prévision. Le cache et la date sont signalés.

## Transactions Alpaca IEX sur une instance personnelle

Alpaca [interdit la redistribution des données](https://alpaca.markets/support/redistribute-alpaca-api). Laisser la fonctionnalité désactivée sur toute instance partagée. Le code d’accès du site est commun à ses utilisateurs. Toute personne connectée pourrait consulter le même flux. Utiliser uniquement sur une instance réservée au titulaire du compte et dans le respect de ses droits.

Dans les variables serveur de Render, saisir les clés **Paper Trading** dans `APCA_API_KEY_ID` et `APCA_API_SECRET_KEY`, puis `ALPACA_PERSONAL_ONLY=true`. Conserver `ACCESS_CODE` privé. Enregistrer et redéployer. Ne jamais utiliser de préfixe VITE, déposer les clés dans Git ou les transmettre par message. Pour désactiver, passer le drapeau à false et supprimer les deux clés du service.

Se connecter normalement et ouvrir Recherche → AAPL → Aperçu → Suivre sur IEX pendant 5 min. Une connexion WebSocket côté serveur est réservée au titre choisi. Le navigateur reçoit les transactions via un flux SSE authentifié, au maximum une fois par seconde. La configuration cible utilise un seul processus Uvicorn. Éviter de lancer le lecteur local en parallèle avec les mêmes identifiants.

Le bouton concerne les symboles américains simples du catalogue en USD. Le prix séparé provient d’IEX uniquement. Il disparaît après 30 secondes sans transaction récente. Hors séance ou sur un titre peu échangé, le flux peut rester en attente. Le serveur ne passe aucun ordre et ne modifie ni les calculs, ni les alertes, ni les valorisations. Le suivi s'arrête après cinq minutes ou à la fermeture de la fiche. En cas de coupure, le navigateur tente jusqu'à trois reconnexions successives. Après un refus explicite, vérifier les identifiants et les droits avant de relancer.

### Comparaison automatique des cours américains

À l’ouverture d’une fiche américaine du catalogue avec cours FMP récent en USD et clé Twelve Data configurée, l’interface demande une seconde observation via `GET /api/stock/{symbol}/peer`. Cette route protégée relit le cours principal en cache sans relancer FMP. La fiche reste utilisable pendant la vérification. Les recherches groupées, les alertes et les tâches de valorisation ne font aucun appel de comparaison.

Le détail de l’écart présente les deux prix natifs en USD et leurs heures locales pour le lecteur. L’écart signé vaut `100 × (second cours − cours principal) / cours principal`. Un écart absolu d’au moins 1 % invite à vérifier les horaires et les marchés. Les deux observations doivent porter sur le même titre et la même date à New York, dater de 30 minutes maximum et être espacées de cinq minutes au plus. Une date sans heure ou un décalage excessif empêche le calcul. Un écart ne désigne pas le fournisseur fautif.

La comparaison dispose d’un cache séparé de 15 minutes lié à l’horodatage FMP, refus compris. Son plafond quotidien vaut 10 % du plafond local Twelve Data arrondi à l’entier inférieur, soit 80 appels pour 800 crédits. Elle s’arrête aussi dès que 90 % du quota global est utilisé ou que quatre appels Twelve Data ont déjà eu lieu dans la dernière minute. Le secours conserve ses limites habituelles.

Si le suivi personnel Alpaca IEX est activé par l’utilisateur, chaque transaction reçue est également comparée au cours principal FMP ou Twelve Data selon les mêmes critères. Aucune connexion IEX automatique, aucune substitution du prix et aucun effet sur les alertes ou le portefeuille.
