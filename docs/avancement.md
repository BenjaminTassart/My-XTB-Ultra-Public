# My XTB Ultra — suivi du 29 décembre 2026

| Étape | État du code | Référence |
|---|---|---|
| 1. Analyse quantitative | Intégrée | #57 |
| 2. Backtesting | Quatre stratégies, frais et comparaison | #58 |
| 3. Classement | Actions américaines en cache, sélections suivies face à SPY | #59 |
| 4. Graphiques | Vue interactive, volumes, journal, export | #60 |
| 5. Cône de probabilité | Quantiles et mesure de couverture | #61 |
| 6. Alertes graphiques | Déplacement confirmé des seuils actifs | #62 |
| 7. Analyse multi-rôles | Facultative, données publiques en cache | #66 |
| 8. Discord et ntfy | Canaux facultatifs à configurer | #67 |
| 9. WebSocket | [Étude](etude-websocket.md) terminée, flux IEX facultatif sur instance strictement personnelle, à valider avec le compte Paper | #68 |
| 10. Démonstration | Marché et portefeuille locaux | Cette version |
| 11. TypeScript | Migration de frontend/src terminée | Cette version |

## Essayer la démo

Ouvrir /#demo directement, ou choisir « Essayer la démo » à la connexion ou dans Paramètres.
La page utilise trois actifs fictifs et une série reproductible de jours ouvrés sans calendrier de jours fériés.
Elle fonctionne hors ligne une fois chargée. Les seuils comptent les franchissements observés entre clôtures.
Le classement simplifié mesure la variation sur 21 séances. Les cinq scénarios incluent une panne et un trou de 20 séances.
L'analyse, le cône et le backtesting réutilisent les moteurs de l'application. Quitter la démo réinitialise les essais et revient à l'application avec contrôle de session.
La démo ne contacte ni API, ni compte de courtage, ni service de notification.

## TypeScript et qualité des données

Tout le code applicatif de frontend/src est en TypeScript strict. Les tests Node, les outils de construction et le service worker statique restent en JavaScript. Avec Node 24, exécuter `npm ci`, `npm test` et `npm run build` dans frontend. La compilation inclut `npm run typecheck`.

Voir [l’audit de fiabilité financière](audit-fiabilite-financiere.md) pour les corrections, les tests et les rapprochements à effectuer.
