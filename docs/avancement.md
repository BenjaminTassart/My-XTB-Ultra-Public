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
| 11. TypeScript | Migration progressive en cours | Cette version |

## Essayer la démo

Ouvrir /#demo directement, ou choisir « Essayer la démo » à la connexion ou dans Paramètres.
La page utilise trois actifs fictifs et une série reproductible de jours ouvrés sans calendrier de jours fériés.
Elle fonctionne hors ligne une fois chargée. Les seuils comptent les franchissements observés entre clôtures.
Le classement simplifié mesure la variation sur 21 séances. Les cinq scénarios incluent une panne et un trou de 20 séances.
L'analyse, le cône et le backtesting réutilisent les moteurs de l'application. Quitter la démo réinitialise les essais et revient à l'application avec contrôle de session.
La démo ne contacte ni API, ni compte de courtage, ni service de notification.

## Migration progressive

Utiliser Node 24, npm ci, npm test et npm run build dans frontend. La compilation lance npm run typecheck.
Les modules TypeScript stricts couvrent les quatre pages principales, le change, le suivi IEX, les indicateurs, les séries de clôture, le risque, les alertes graphiques, le backtesting et la démonstration.
Les entrées de séries restent contrôlées à l'exécution. Les fichiers JavaScript et JSX restants ne sont pas vérifiés par tsc.
Poursuivre avec les réponses API et les composants secondaires des opérations.
Aucune nouvelle bibliothèque de cache ou d'état n'est nécessaire pour cette tranche.
