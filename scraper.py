import requests
from bs4 import BeautifulSoup
import sqlite3
import time
import logging
import sys

BASE_URL = "https://leyesydecretostucuman.gob.ar/leyes/search"
DB_PATH = "leyes_tucuman.db"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS normas (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo                TEXT,
            numero              TEXT,
            nro_expte           TEXT,
            fecha_sancion       TEXT,
            fecha_promulgacion  TEXT,
            boletin_oficial     TEXT,
            tema                TEXT,
            pdf_url             TEXT,
            UNIQUE(tipo, numero)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tipo ON normas(tipo)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tema ON normas(tema)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_fecha ON normas(fecha_promulgacion)")
    conn.commit()
    conn.close()
    logging.info("DB inicializada: %s", DB_PATH)


def parse_page(html):
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.select("table tbody tr")
    results = []
    for row in rows:
        cols = row.find_all("td")
        if len(cols) < 7:
            continue
        pdf_link = row.find("a", href=lambda h: h and ".pdf" in h.lower())
        pdf_url = pdf_link["href"] if pdf_link else None
        results.append({
            "tipo":               cols[0].get_text(strip=True),
            "numero":             cols[1].get_text(strip=True),
            "nro_expte":          cols[2].get_text(strip=True),
            "fecha_sancion":      cols[3].get_text(strip=True),
            "fecha_promulgacion": cols[4].get_text(strip=True),
            "boletin_oficial":    cols[5].get_text(strip=True),
            "tema":               cols[6].get_text(strip=True),
            "pdf_url":            pdf_url,
        })
    return results


def save_normas(conn, normas):
    inserted = 0
    for n in normas:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO normas
                    (tipo, numero, nro_expte, fecha_sancion, fecha_promulgacion,
                     boletin_oficial, tema, pdf_url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                n["tipo"], n["numero"], n["nro_expte"], n["fecha_sancion"],
                n["fecha_promulgacion"], n["boletin_oficial"], n["tema"], n["pdf_url"],
            ))
            if conn.execute("SELECT changes()").fetchone()[0]:
                inserted += 1
        except Exception as e:
            logging.warning("Error insertando '%s': %s", n.get("numero"), e)
    conn.commit()
    return inserted


def scrape(tipo="", incremental=False, delay=1.0):
    """
    tipo:        valor del selector (vacío = todos, 'LEY', 'DECRETO', etc.)
    incremental: para cuando encuentra una página sin registros nuevos
    delay:       segundos entre requests
    """
    conn = sqlite3.connect(DB_PATH)
    page = 1
    total_inserted = 0
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; leyes-scraper/1.0)"})

    try:
        while True:
            params = {"page": page}
            if tipo:
                params["tipo"] = tipo

            logging.info("Fetching tipo='%s' page=%d", tipo or "todos", page)

            try:
                r = session.get(BASE_URL, params=params, timeout=15)
                r.raise_for_status()
            except requests.RequestException as e:
                logging.error("Request error en page %d: %s — reintentando en 10s", page, e)
                time.sleep(10)
                continue

            normas = parse_page(r.text)
            if not normas:
                logging.info("Sin resultados en page %d — fin.", page)
                break

            inserted = save_normas(conn, normas)
            total_inserted += inserted
            logging.info("  Page %d: %d/%d nuevas", page, inserted, len(normas))

            if incremental and inserted == 0:
                logging.info("Modo incremental: sin novedades — deteniendo.")
                break

            page += 1
            time.sleep(delay)

    finally:
        conn.close()

    return total_inserted


def get_stats():
    conn = sqlite3.connect(DB_PATH)
    total = conn.execute("SELECT COUNT(*) FROM normas").fetchone()[0]
    by_type = conn.execute(
        "SELECT tipo, COUNT(*) as n FROM normas GROUP BY tipo ORDER BY n DESC"
    ).fetchall()
    conn.close()
    return total, by_type


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Scraper leyes Tucumán")
    parser.add_argument("--tipo", default="", help="Filtrar por tipo de norma")
    parser.add_argument("--incremental", action="store_true", help="Parar al encontrar duplicados")
    parser.add_argument("--delay", type=float, default=1.0, help="Segundos entre requests")
    parser.add_argument("--stats", action="store_true", help="Solo mostrar estadísticas de la DB")
    args = parser.parse_args()

    init_db()

    if args.stats:
        total, by_type = get_stats()
        print(f"\nTotal registros: {total}")
        for t, n in by_type:
            print(f"  {t or '(sin tipo)'}: {n}")
        sys.exit(0)

    inserted = scrape(tipo=args.tipo, incremental=args.incremental, delay=args.delay)
    logging.info("=== Fin. Total insertados: %d ===", inserted)

    total, by_type = get_stats()
    logging.info("Total en DB: %d", total)
    for t, n in by_type:
        logging.info("  %s: %d", t or "(sin tipo)", n)
