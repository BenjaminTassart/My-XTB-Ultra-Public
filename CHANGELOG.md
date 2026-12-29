# Historique de My XTB Ultra

## Étude locale — Suivi par WebSocket

- [Comparaison des sources et mesures sur un flux simulé](docs/etude-websocket.md). Maintien du suivi REST en attendant la confirmation des droits et de la couverture.

## Notifications Discord et ntfy — déployées le 29 décembre 2026

[PR nº 67](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/pull/67) · [CI](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52509507381) · [Vérification Render de e951344](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52509781965) · 519 tests backend et 135 tests frontend réussis sur GitHub.

- Activation, test, confidentialité et suivi par canal dans les paramètres. Les secrets restent sur le serveur. Les deux canaux sont désactivés par défaut.

## Analyse IA multi-rôles — déployée le 29 décembre 2026

[PR nº 66](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/pull/66) · [CI](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52507311567) · [Vérification Render de 8c6d456](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52507658830) · 505 tests backend et 135 tests frontend réussis sur GitHub avec Gemini simulé.

- Dossier par titre avec sources consultables sans IA. Génération facultative en un appel Gemini, avec contrôle du budget, validation des rubriques et réutilisation des analyses enregistrées.

## 29 décembre 2026 — Juste valeur des actions

- Les comptes annuels proposent trois scénarios fondés sur le bénéfice dilué par action. Les PER du secteur et les hypothèses d’exemple sont distingués. Le prix simulé et la marge de sécurité sont modifiables sans appel aux fournisseurs.

## Alertes interactives — déployées le 29 décembre 2026 (heure de Paris)

[PR nº 62](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/pull/62) · [CI](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52410450335) · [Vérification Render de 1eb79ad](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52410762172) · 445 tests backend et 127 tests frontend réussis localement.

- Affichage des seuils sur les deux graphiques. Création et déplacement dans la vue interactive avec prévisualisation, validation explicite et contrôle de l’état côté serveur.

## Cône de probabilité — déployé le 29 décembre 2026 (heure de Paris)

[PR nº 61](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/pull/61) · [CI](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52407781001) · [Vérification Render de 7e756f7](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52408113890) · 123 tests frontend réussis localement.

- Scénarios lognormaux à 5, 21 et 63 séances, quantiles et contrôle historique sur les clôtures disponibles.

## Graphiques interactifs — déployés le 29 décembre 2026 (heure de Paris)

[PR nº 60](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/pull/60) · [CI](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52406629521) · [Vérification Render de fe82739](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52406911309) · 442 tests backend et 118 tests frontend réussis localement.

- Vue facultative avec zoom, déplacement, réticule et export PNG. Les volumes, les opérations datées et le détail de chaque séance accompagnent les indicateurs existants.

## Screener intelligent — déployé le 29 décembre 2026 (heure de Paris)

[PR nº 59](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/pull/59) · [CI](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52405200666) · [Vérification Render de e6676d8](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52405491488) · 442 tests backend et 115 tests frontend réussis localement.

- Cinq profils et six dimensions sur données disponibles, sélection quotidienne et comparaison à SPY à 1, 5 et 21 séances.

## Backtesting — déployé le 28 décembre 2026

[PR nº 58](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/pull/58) · [CI](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52402930831) · [Vérification Render de 0be7e8f](https://github.com/BenjaminTassart/My-XTB-Ultra-Public/actions/runs/52403193844) · 115 tests frontend réussis.

- La fiche titre compare une règle de tendance, de momentum ou de RSI à Buy and Hold sur l’historique déjà chargé. Les simulations incluent frais fixes, courbes de capital et journal des ordres virtuels.

## Étape 11 — Interface

- L’accueil regroupe valorisations enregistrées, alertes, favoris réorganisables sur cet appareil et actualités. Chaque bloc peut être rechargé en cas d’erreur.
- Le portefeuille regroupe les lots par titre pour la répartition et affiche les dividendes saisis dans le journal par mois et devise, frais déduits.
- La courbe relie les relevés manuels à partir de deux jours dans la même devise. Les achats et les ventes font varier la valeur affichée.
- Les fiches préremplissent les formulaires de position ou d’alerte. Les flèches du clavier permettent de parcourir les séances du graphique.
- Les onglets suivent l’historique de navigation du navigateur.

## Audit de décembre 2026

- **Accès** — Sessions révocables, limitation des essais, en-têtes HTTP et code obligatoire en production.
- **Qualité** — Dépendances figées, Vite 8, CI, conteneur non privilégié et contrôle SQL.
- **Fiabilité** — Écriture atomique du cache, verrous par clé et annulation de la sauvegarde des résumés après suppression. Retrait du diagnostic Alpha Vantage temporaire.
- **Exploitation** — Configuration Render, suivi des tâches, automatisations facultatives, filtre de marge nette et extension de la sélection.

## Étapes précédentes

| Étape | Fonctions introduites |
| --- | --- |
| 7 | Validation des données, contrôle de fraîcheur des cours, conversions et déduplication des notifications |
| 6 | Thèmes, gestion des notifications, export personnel, suppression confirmée et sauvegarde complète |
| 5 | Recherche locale par secteur, zone et profils prédéfinis avec budget quotidien |
| 4 | Résultats trimestriels et annuels, consensus et résumés Gemini à la demande |
| 3 | Portefeuille, seuils de prix et notifications Web Push |
| 2 | Historique, graphiques et conversions de devise |
| 1 | Application installable, favoris, actualités, fiches actions, cache et compteurs |
