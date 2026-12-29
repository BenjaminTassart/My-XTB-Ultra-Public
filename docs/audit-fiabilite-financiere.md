# Fiabilité des données financières — 29 décembre 2026

## Conclusion

Les tests confirment que les anomalies reproduites ci-dessous sont désormais bloquées ou signalées comme indisponibles. Une donnée plausible mais fausse peut encore passer les contrôles. La priorité suivante est de rapprocher les clôtures et les opérations sur titres avec une référence indépendante.

L’audit couvre le code, le cache et des réponses simulées. Il ne certifie ni la valeur réelle du portefeuille ni la justesse économique de chaque donnée fournisseur. Aucun relevé privé, ordre ou historique de production n’a été modifié dans le cadre de cet audit.

## Anomalies reproduites et corrigées

| Priorité | Cas reproduit avant correction | Comportement attendu et testé |
|---|---|---|
| Haute | Une cotation MC.PA en USD passait en cache malgré la devise EUR attendue | Relire la devise avant toute réutilisation, redemander le cours et refuser le mauvais secours en cas de panne |
| Haute | Deux lignes du 2 janvier 2024, clôtures 11 et 19, donnaient le dernier prix reçu | Rejeter la série contradictoire dans les deux ordres, y compris chez Twelve Data. Conserver un seul exemplaire des doublons identiques. Si seul le volume diverge, le laisser inconnu |
| Haute | Un historique en cache pouvait imposer un autre symbole ou manquer de champs | Revalider la provenance, le symbole fourni et les séances. Conserver la compatibilité des anciennes listes FMP |
| Haute | Le calcul de performance côté navigateur acceptait un taux positif hors période ou pour la mauvaise paire | Exiger la paire demandée et une date comprise entre J−7 et J, bornes incluses. Refuser un taux signalé périmé |
| Moyenne | Une réponse de change nulle déclenchait une erreur interne | Renvoyer une erreur fournisseur contrôlée, écarter les caches invalides et valider avant écriture |
| Moyenne | Un prix positif pouvait être affiché avec une baisse de 150 % | Conserver le cours valide et retirer la variation impossible. Préserver une variation de 0 % |
| Moyenne | La conversion numérique de true créait un dépôt de 1 | Interrompre le calcul et indiquer le mouvement à vérifier. Un dépôt valide de 1 sur un solde passant de 100 à 101 donne un gain de 0 |

## Contrôles et limites par domaine

- **Cours et alertes** — Le cache de cotation dure 15 minutes. La fraîcheur dépend aussi de la date de marché. Les alertes écartent un cours périmé, non daté ou dont la devise renseignée contredit le seuil. Une date du jour sans heure est admise comme donnée quotidienne. Elle ne prouve pas une cotation intrajournalière. Une devise absente reste une incertitude.
- **Graphiques et simulations** — Le navigateur vérifie le symbole, la source, les dates croissantes, les prix positifs, l’encadrement de l’ouverture et de la clôture par les extrêmes, et le volume. Le serveur peut écarter une ligne isolée invalide. Une série valide peut donc comporter des trous. Alpha Vantage fournit ici jusqu’à 100 séances et FMP jusqu’à 1 300. Twelve Data demande un ajustement des fractionnements. L’équivalence des ajustements et des dividendes entre sources reste à établir.
- **Valorisation et risque** — Le contrôle de sauvegarde vérifie la fraîcheur des titres et des liquidités et la présence de la valeur nette. Le calcul du risque sur les positions écarte les données incomplètes ou périmées. La performance exclut la partie de l’historique antérieure au dernier relevé explicitement invalidé, ainsi que ce relevé. Les anciens relevés dépourvus de statut restent utilisables. Aucune réévaluation rétroactive n’a été effectuée.
- **Fondamentaux** — Les tests des ratios SEC et des états financiers utilisent des exemples contrôlés. Les devises de publication, les exercices décalés et les retraitements des émetteurs nécessitent un rapprochement avec les rapports publiés.
- **Alpaca IEX** — Flux d’affichage séparé des valorisations et des alertes. Les tests simulés ne mesurent ni la latence ni la couverture réelle des transactions Apple et NVIDIA.

## Contrôles complémentaires recommandés, par ordre de priorité

1. Rapprocher 30 séances communes pour AAPL, NVDA et MC.PA avec un export de référence daté. Aligner place, fuseau, devise et politique d’ajustement avant de mesurer les écarts et les séances manquantes. Examiner chaque écart supérieur au pas de cotation.
2. Rejouer un relevé XTB anonymisé avec dépôt, retrait, vente partielle, fractionnement, dividende net, frais et change. Expliquer tout écart de liquidités supérieur à une unité minimale de la devise. Comparer les quantités avant toute correction historique.
3. Vérifier les chiffres d’affaires et résultats nets de deux exercices contre les publications des émetteurs, puis contrôler la disponibilité des données à la date des simulations.
4. Suivre en séance la fréquence des cours sans devise, des secours périmés et des alertes reportées. Vérifier séparément la réception et l’horodatage des transactions IEX sur AAPL et NVDA.

## Reproduire les contrôles

- Dans backend, exécuter `python -m pytest -q`. Les cas ajoutés figurent dans [test_financial_integrity.py](../backend/tests/test_financial_integrity.py). Voir aussi les tests de fiabilité, de change historique et de rapprochement des espèces.
- Dans frontend avec Node 24, exécuter `npm ci`, `npm test` puis `npm run build`. Voir [financialIntegrity.test.js](../frontend/tests/financialIntegrity.test.js). La compilation inclut TypeScript strict.
- Les tests du navigateur simulent les réponses de l’API. Le contrôle de déploiement vérifie la version servie indépendamment de la qualité des données financières.
