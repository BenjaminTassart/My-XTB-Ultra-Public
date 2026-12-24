-- Exécuter uniquement après vérification de la livraison d’essai.
select cron.schedule('xtb-alerts-fallback', '17,47 7-21 * * 1-5',
                     'select xtb_scheduler.dispatch_alerts();');
