"""
Actualización incremental diaria.
Ejecutar con el Programador de Tareas de Windows o Task Scheduler.
Comando: python C:\Users\agollan\leyes-api\cron_update.py
"""
import logging
import sys
from scraper import init_db, scrape, get_stats

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

if __name__ == "__main__":
    init_db()
    # Para en cuanto encuentra una página sin novedades
    inserted = scrape(tipo="", incremental=True, delay=1.0)
    total, by_type = get_stats()
    logging.info("Actualización completa. Nuevos: %d — Total en DB: %d", inserted, total)
