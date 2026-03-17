from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import sqlite3
from typing import Optional

DB_PATH = "leyes_tucuman.db"

app = FastAPI(title="Leyes Tucumán API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

TIPOS_VALIDOS = {
    "LEY",
    "DECRETO NECESIDAD Y URGENCIA",
    "DECRETO ACUERDO",
    "DECRETO",
    "DECRETO LEY",
}


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.get("/normas/buscar")
def buscar_normas(
    tipo: Optional[str] = Query(None, description="Tipo de norma"),
    q: Optional[str] = Query(None, description="Palabra clave en tema"),
    nro_ley: Optional[str] = Query(None, description="Número de ley (solo para tipo=LEY)"),
    nro_decreto: Optional[str] = Query(None, description="Número de decreto"),
    nro_expte: Optional[str] = Query(None, description="Número de expediente"),
    anio: Optional[int] = Query(None, description="Año de promulgación"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
):
    if tipo and tipo.upper() not in TIPOS_VALIDOS:
        raise HTTPException(status_code=400, detail=f"Tipo inválido. Opciones: {sorted(TIPOS_VALIDOS)}")

    conditions = []
    params = []

    if tipo:
        conditions.append("tipo = ?")
        params.append(tipo.upper())

    if q:
        conditions.append("tema LIKE ?")
        params.append(f"%{q}%")

    # nro_ley y nro_decreto buscan en el campo numero (formato "9951 del 23/12/2025")
    nro = nro_ley or nro_decreto
    if nro:
        conditions.append("numero LIKE ?")
        params.append(f"{nro} del%")

    if nro_expte:
        conditions.append("nro_expte LIKE ?")
        params.append(f"%{nro_expte}%")

    if anio:
        conditions.append("fecha_promulgacion LIKE ?")
        params.append(f"%/{anio}%")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    base_sql = f"FROM normas {where}"
    count_sql = f"SELECT COUNT(*) {base_sql}"
    data_sql = (
        f"SELECT id, tipo, numero, nro_expte, fecha_sancion, "
        f"fecha_promulgacion, boletin_oficial, tema, pdf_url {base_sql} "
        f"ORDER BY fecha_promulgacion DESC "
        f"LIMIT ? OFFSET ?"
    )

    offset = (page - 1) * per_page

    conn = get_db()
    try:
        total = conn.execute(count_sql, params).fetchone()[0]
        rows = conn.execute(data_sql, params + [per_page, offset]).fetchall()
    finally:
        conn.close()

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": max(1, (total + per_page - 1) // per_page),
        "results": [dict(r) for r in rows],
    }


@app.get("/normas/tipos")
def listar_tipos():
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT tipo, COUNT(*) as total FROM normas GROUP BY tipo ORDER BY total DESC"
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


@app.get("/normas/{norma_id}")
def get_norma(norma_id: int):
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM normas WHERE id = ?", (norma_id,)).fetchone()
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Norma no encontrada")
    return dict(row)


@app.get("/health")
def health():
    conn = get_db()
    try:
        total = conn.execute("SELECT COUNT(*) FROM normas").fetchone()[0]
    finally:
        conn.close()
    return {"status": "ok", "total_normas": total}
