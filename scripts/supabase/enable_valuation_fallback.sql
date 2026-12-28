-- Après validation de la sonde, en UTC. Sans avoir, aucun appel vers Render.
select cron.schedule('xtb-valuation-fallback', '37 22,23 * * *',
                     'select xtb_scheduler.dispatch_valuation();');
