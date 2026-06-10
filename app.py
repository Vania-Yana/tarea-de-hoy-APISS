import sqlite3
import os
from flask import Flask, request, jsonify, g

app = Flask(__name__)
DB_PATH = os.path.join(os.path.dirname(__file__), 'peliculas.db')

# ─── DB HELPERS ──────────────────────────────────────────────────────────────

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
    return db

@app.teardown_appcontext
def close_db(exc):
    db = getattr(g, '_database', None)
    if db:
        db.close()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS generos (
            id     INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS peliculas (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo       TEXT    NOT NULL,
            genero_id    INTEGER NOT NULL REFERENCES generos(id),
            calificacion REAL    NOT NULL CHECK(calificacion BETWEEN 0 AND 10)
        );
    """)
    # seed data
    if conn.execute("SELECT COUNT(*) FROM generos").fetchone()[0] == 0:
        conn.executemany("INSERT INTO generos(nombre) VALUES(?)",
            [('Acción',), ('Comedia',), ('Drama',), ('Terror',), ('Ciencia Ficción',)])
        conn.executemany("INSERT INTO peliculas(titulo,genero_id,calificacion) VALUES(?,?,?)", [
            ('El Padrino',          3, 9.2),
            ('Avengers: Endgame',   1, 8.4),
            ('The Dark Knight',     1, 9.0),
            ('Interstellar',        5, 8.6),
            ('It',                  4, 7.3),
        ])
    conn.commit()
    conn.close()

# ─── GÉNEROS ─────────────────────────────────────────────────────────────────

@app.route('/generos', methods=['GET'])
def get_generos():
    rows = get_db().execute("SELECT * FROM generos ORDER BY id").fetchall()
    return jsonify([dict(r) for r in rows]), 200

@app.route('/generos/<int:id>', methods=['GET'])
def get_genero(id):
    row = get_db().execute("SELECT * FROM generos WHERE id=?", (id,)).fetchone()
    if not row:
        return jsonify({'error': f'Género {id} no encontrado'}), 404
    return jsonify(dict(row)), 200

@app.route('/generos', methods=['POST'])
def create_genero():
    data = request.get_json() or {}
    nombre = data.get('nombre', '').strip()
    if not nombre:
        return jsonify({'error': '"nombre" es obligatorio'}), 400
    db = get_db()
    if db.execute("SELECT id FROM generos WHERE nombre=?", (nombre,)).fetchone():
        return jsonify({'error': 'El género ya existe'}), 409
    cur = db.execute("INSERT INTO generos(nombre) VALUES(?)", (nombre,))
    db.commit()
    row = db.execute("SELECT * FROM generos WHERE id=?", (cur.lastrowid,)).fetchone()
    return jsonify(dict(row)), 201

@app.route('/generos/<int:id>', methods=['PUT'])
def update_genero(id):
    db = get_db()
    if not db.execute("SELECT id FROM generos WHERE id=?", (id,)).fetchone():
        return jsonify({'error': f'Género {id} no encontrado'}), 404
    data = request.get_json() or {}
    nombre = data.get('nombre', '').strip()
    if not nombre:
        return jsonify({'error': '"nombre" es obligatorio'}), 400
    db.execute("UPDATE generos SET nombre=? WHERE id=?", (nombre, id))
    db.commit()
    row = db.execute("SELECT * FROM generos WHERE id=?", (id,)).fetchone()
    return jsonify(dict(row)), 200

@app.route('/generos/<int:id>', methods=['DELETE'])
def delete_genero(id):
    db = get_db()
    if not db.execute("SELECT id FROM generos WHERE id=?", (id,)).fetchone():
        return jsonify({'error': f'Género {id} no encontrado'}), 404
    if db.execute("SELECT id FROM peliculas WHERE genero_id=?", (id,)).fetchone():
        return jsonify({'error': 'No se puede eliminar: tiene películas asociadas'}), 409
    db.execute("DELETE FROM generos WHERE id=?", (id,))
    db.commit()
    return jsonify({'mensaje': f'Género {id} eliminado'}), 200

# ─── PELÍCULAS ────────────────────────────────────────────────────────────────

def pelicula_row(row):
    db = get_db()
    d = dict(row)
    g_row = db.execute("SELECT nombre FROM generos WHERE id=?", (d['genero_id'],)).fetchone()
    d['genero'] = g_row['nombre'] if g_row else None
    return d

@app.route('/peliculas', methods=['GET'])
def get_peliculas():
    sql   = "SELECT * FROM peliculas WHERE 1=1"
    params = []
    gid = request.args.get('genero_id', type=int)
    min_cal = request.args.get('min_cal', type=float)
    if gid:
        sql += " AND genero_id=?"; params.append(gid)
    if min_cal is not None:
        sql += " AND calificacion>=?"; params.append(min_cal)
    rows = get_db().execute(sql, params).fetchall()
    return jsonify([pelicula_row(r) for r in rows]), 200

@app.route('/peliculas/<int:id>', methods=['GET'])
def get_pelicula(id):
    row = get_db().execute("SELECT * FROM peliculas WHERE id=?", (id,)).fetchone()
    if not row:
        return jsonify({'error': f'Película {id} no encontrada'}), 404
    return jsonify(pelicula_row(row)), 200

@app.route('/peliculas', methods=['POST'])
def create_pelicula():
    data = request.get_json() or {}
    errores = []
    titulo       = data.get('titulo', '').strip()
    genero_id    = data.get('genero_id')
    calificacion = data.get('calificacion')
    if not titulo:          errores.append('"titulo" es obligatorio')
    if genero_id is None:   errores.append('"genero_id" es obligatorio')
    if calificacion is None: errores.append('"calificacion" es obligatorio')
    if errores:
        return jsonify({'errores': errores}), 400
    cal = float(calificacion)
    if not (0 <= cal <= 10):
        return jsonify({'error': 'calificacion debe estar entre 0 y 10'}), 400
    db = get_db()
    if not db.execute("SELECT id FROM generos WHERE id=?", (genero_id,)).fetchone():
        return jsonify({'error': f'Género {genero_id} no existe'}), 404
    cur = db.execute(
        "INSERT INTO peliculas(titulo,genero_id,calificacion) VALUES(?,?,?)",
        (titulo, genero_id, cal))
    db.commit()
    row = db.execute("SELECT * FROM peliculas WHERE id=?", (cur.lastrowid,)).fetchone()
    return jsonify(pelicula_row(row)), 201

@app.route('/peliculas/<int:id>', methods=['PUT'])
def update_pelicula(id):
    db = get_db()
    row = db.execute("SELECT * FROM peliculas WHERE id=?", (id,)).fetchone()
    if not row:
        return jsonify({'error': f'Película {id} no encontrada'}), 404
    data = request.get_json() or {}
    titulo       = data.get('titulo', row['titulo']).strip()
    genero_id    = data.get('genero_id', row['genero_id'])
    calificacion = float(data.get('calificacion', row['calificacion']))
    if not (0 <= calificacion <= 10):
        return jsonify({'error': 'calificacion debe estar entre 0 y 10'}), 400
    if not db.execute("SELECT id FROM generos WHERE id=?", (genero_id,)).fetchone():
        return jsonify({'error': f'Género {genero_id} no existe'}), 404
    db.execute(
        "UPDATE peliculas SET titulo=?,genero_id=?,calificacion=? WHERE id=?",
        (titulo, genero_id, calificacion, id))
    db.commit()
    row = db.execute("SELECT * FROM peliculas WHERE id=?", (id,)).fetchone()
    return jsonify(pelicula_row(row)), 200

@app.route('/peliculas/<int:id>', methods=['DELETE'])
def delete_pelicula(id):
    db = get_db()
    if not db.execute("SELECT id FROM peliculas WHERE id=?", (id,)).fetchone():
        return jsonify({'error': f'Película {id} no encontrada'}), 404
    db.execute("DELETE FROM peliculas WHERE id=?", (id,))
    db.commit()
    return jsonify({'mensaje': f'Película {id} eliminada'}), 200

# ─── MAIN ────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
