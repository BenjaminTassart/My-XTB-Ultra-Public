# Suivi des cours par WebSocket

**Mise à jour** — Un suivi personnel facultatif est disponible sur la fiche des titres américains. Voir les [conditions et le mode d’emploi](../README.md#transactions-alpaca-iex-sur-une-instance-personnelle). Il est désactivé par défaut. Les essais suivants documentent la décision initiale.

## Décision du 29 décembre 2026

Conserver le cache REST, les vérifications planifiées, le secours Supabase et la valorisation existante. Aucune souscription automatique, aucune clé supplémentaire et aucun trafic fournisseur lié à cette étude. La fiche du titre continue d’afficher la source et la date disponibles. Une date de séance ou un cours récent ne prouve pas une diffusion en temps réel.

Les trois fournisseurs configurés sur Render sont FMP, Alpha Vantage et Twelve Data. La présence de leurs variables ne renseigne ni sur le contrat ni sur les places autorisées. Aucun droit de diffusion continue vérifiable pour les favoris de cette installation n’a été établi. La simulation ci-dessous ne permet pas de trancher cette question.

## Offres examinées

Prix indicatifs en dollars américains, hors options de marché. Vérifier les droits du compte et les tarifs avant toute utilisation.

| Source | Couverture, fraîcheur et coût | Conséquence pour cette installation |
|---|---|---|
| [FMP](https://site.financialmodelingprep.com/developer/docs/pricing) | Basic gratuit, 250 appels par jour, sans temps réel garanti. Starter annonce des données temps réel à partir de 19 $ par mois avec facturation annuelle sur la grille consultée. | La grille mentionne un accord spécifique pour l’affichage ou la redistribution. Aucun droit WebSocket déduit du tarif REST. |
| [Alpha Vantage](https://www.alphavantage.co/documentation/#latestprice) | GLOBAL_QUOTE est mis à jour en fin de séance par défaut. Les cours US en temps réel ou différés de 15 minutes demandent des [droits premium](https://www.alphavantage.co/premium/). | Un rafraîchissement REST plus fréquent consommerait des appels sans garantir de nouvelle cotation. |
| [Twelve Data](https://twelvedata.com/pricing) | Basic gratuit et Grow proposent huit crédits WS [d’essai](https://support.twelvedata.com/en/articles/5335783-trial) sur des instruments sélectionnés. [Accès complet](https://support.twelvedata.com/en/articles/5194610-websocket-faq) individuel à partir de Pro, 99 $ par mois en facturation mensuelle, 500 crédits WS. | Un crédit par symbole souscrit sur le flux de prix, indépendant du budget REST. Vérifier les places et les éventuels suppléments, ainsi que l’usage personnel ou interne. L’essai ne garantit pas la couverture des favoris. |
| [Alpaca](https://docs.alpaca.markets/us/docs/about-market-data-api) | Basic gratuit, 30 symboles WS pour les actions US, temps réel limité à [IEX](https://docs.alpaca.markets/us/docs/market-data-faq). Couverture de toutes les places US affichée à 99 $ par mois. | Piste pour un affichage personnel limité aux titres américains. Aucun compte configuré ici. Le dernier échange sur IEX peut différer du dernier échange consolidé. Ne pas substituer ce cours aux seuils ou aux valorisations. |

Les données payantes, l’ouverture d’un compte et la diffusion à d’autres utilisateurs demandent une décision distincte. Un flux restreint à une place devrait afficher explicitement cette place, le fournisseur et l’heure du dernier échange.

## Hébergement

Le service utilise [Render Free](https://render.com/docs/free). Après 15 minutes sans trafic entrant, y compris les messages WebSocket entrants, le service peut se mettre en veille. Le réveil prend environ une minute. Un redémarrage ou un déploiement peut interrompre les [connexions](https://render.com/docs/websocket). Prévoir des sessions limitées à l’écran visible, sans maintenir artificiellement le service éveillé. Les contrôles d’alertes doivent fonctionner même sans navigateur connecté.

## Mesures reproductibles

Depuis la racine du dépôt, avec les dépendances backend installées, exécuter `python scripts/bench_websocket.py --seconds 15`. Le script utilise uniquement 127.0.0.1, une source synthétique et deux lecteurs WebSocket simultanés. Il conserve le dernier cours valide de chaque titre par groupe d’une seconde simulée. La source émet à cadence fixe. Aucun symbole du portefeuille ni aucune clé ne sont lus.

| Titres | Messages/s par titre | Messages reçus | Octets entrants | Octets par lecteur | Secondes CPU | Pic Python (Kio) | Crédits WS théoriques Twelve Data |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 15 | 1 288 | 1 318 | 0,016 | 504 | 1 |
| 3 | 5 | 225 | 19 326 | 3 960 | 0,062 | 484 | 3 |
| 5 | 20 | 1 500 | 128 850 | 6 600 | 0,078 | 482 | 5 |

Chaque ligne correspond à 15 secondes sur le poste Windows local. Les octets mesurent les corps JSON, hors négociation et en-têtes WebSocket, TCP et TLS. À cinq titres, les deux lecteurs reçoivent ensemble 13 200 octets. Les chiffres CPU et les pics d’allocations Python mesurés par tracemalloc couvrent la source, le relais et les lecteurs dans un seul processus. Ils ne mesurent ni la mémoire totale du service ni la charge de Render. Consommation fournisseur réelle de l’essai local égale à zéro.

## Conditions de reprise

1. Confirmer le fournisseur, le tarif, les droits d’affichage, la place et le délai contractuel pour quelques symboles choisis explicitement. Comparer les horodatages de marché et de réception pendant une séance réelle.
2. Limiter les abonnements authentifiés et mutualiser les titres communs. Vérifier l’origine, l’expiration de session et la fermeture du dernier lecteur. Prévoir une reconnexion progressive avec temporisation aléatoire et retour à REST pendant toute interruption.
3. Vérifier sur le flux réel les valeurs aberrantes, les cotations anciennes, les changements de séance et la reprise après coupure. Garder les alertes et valorisations sur leur source validée.
4. Tester la charge et les quotas sur l’hébergement cible avant d’activer l’interface. Le banc local vérifie les lecteurs concurrents, le regroupement, la fermeture normale et le rejet de prix invalides ou d’horodatages incohérents. Il ne valide pas l’authentification, les reconnexions ou la fraîcheur d’un fournisseur réel.

## Essai personnel avec Alpaca IEX

Depuis le dossier frontend, avec Node 24 récent et les variables d’environnement locales `APCA_API_KEY_ID` et `APCA_API_SECRET_KEY` d’un compte autorisé, lancer `node tools/iex.mjs AAPL MSFT`. Préférer un compte de simulation. Ne jamais placer ces valeurs dans le code, la ligne de commande, une variable VITE ou les paramètres du site. Arrêter avec Ctrl+C.

Ce lecteur local ouvre une seule connexion vers le [flux IEX](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data) en suivant le [protocole Alpaca](https://docs.alpaca.markets/us/docs/streaming-market-data). Il accepte au maximum 30 symboles distincts, sans joker, et affiche en JSON la source, le symbole, le prix en USD et l’heure du marché. Les transactions IEX ne représentent pas toutes les places américaines. Une absence de transaction ne signale pas forcément une panne. Le lecteur ignore les prix non positifs, les horaires de plus de 30 secondes, les avances de plus de deux secondes et les doublons ou régressions à la milliseconde. Plusieurs transactions dans la même milliseconde ne sont donc pas toutes affichées.

Après une coupure, cinq tentatives espacées de 1 à 16 secondes avec une marge aléatoire sont prévues, jusqu’à réception d’une transaction valide. Un refus explicite arrête le lecteur. Les tests de protocole utilisent des messages simulés. Aucune séance réelle ni autorisation de redistribution sur Render n’a été validée. Ce lecteur reste séparé du site et du moteur d’alertes. Le site conserve REST.
