import sqlite3

DB_NAME = "gym_app.db"


def obtener_conexion():
    """Devuelve una conexión a la base de datos con soporte para foreign keys."""
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row  # Para acceder a columnas por nombre
    return conn


def crear_tablas():
    """Crea las tablas e índices si no existen."""
    conn = obtener_conexion()
    cursor = conn.cursor()

    # Tabla de usuarios
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_usuario TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            peso_kg REAL,
            edad INTEGER,
            sexo TEXT CHECK(sexo IN ('M','F','Otro')),
            nivel_actividad TEXT CHECK(nivel_actividad IN ('sedentario','ligero','moderado','activo','muy_activo'))
        )
    """)

    # Tabla de recursos (equipamiento del gimnasio)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recursos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL,
            cantidad_total INTEGER NOT NULL
        )
    """)

    # Tabla de sesiones de entrenamiento
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sesiones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            fecha_hora TEXT NOT NULL,
            duracion_minutos INTEGER NOT NULL,
            estado TEXT DEFAULT 'confirmada',
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
        )
    """)

    # Tabla asociativa: recursos reservados en cada sesión
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recursos_sesion (
            sesion_id INTEGER NOT NULL,
            recurso_id INTEGER NOT NULL,
            cantidad INTEGER NOT NULL,
            PRIMARY KEY (sesion_id, recurso_id),
            FOREIGN KEY (sesion_id) REFERENCES sesiones(id) ON DELETE CASCADE,
            FOREIGN KEY (recurso_id) REFERENCES recursos(id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS grupos_recurrencia (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            frecuencia TEXT NOT NULL CHECK(frecuencia IN ('diaria','semanal','cada 2 semanas','mensual')),
            hora_base TEXT NOT NULL,
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
        )
    """)
    try:
        cursor.execute(
            "ALTER TABLE sesiones ADD COLUMN grupo_id INTEGER REFERENCES grupos_recurrencia(id)"
        )
    except sqlite3.OperationalError:
        pass  # la columna ya existe
    # Índices para acelerar las consultas de disponibilidad
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_sesiones_fecha ON sesiones(fecha_hora)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_sesiones_usuario ON sesiones(usuario_id)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_recursos_sesion_sesion ON recursos_sesion(sesion_id)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_recursos_sesion_recurso ON recursos_sesion(recurso_id)
    """)
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_sesiones_grupo ON sesiones(grupo_id)
""")
    conn.commit()
    conn.close()


def precargar_recursos():
    """Inserta recursos típicos de un gimnasio si la tabla está vacía."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM recursos")
    if cursor.fetchone()[0] == 0:
        recursos_iniciales = [
            ("Mancuernas 5 kg", 10),
            ("Mancuernas 10 kg", 8),
            ("Mancuernas 20 kg", 5),
            ("Barra olímpica", 4),
            ("Discos 5 kg", 20),
            ("Discos 10 kg", 15),
            ("Discos 20 kg", 10),
            ("Banca de pecho", 6),
            ("Cinta de correr", 4),
            ("Bicicleta estática", 5),
            ("Máquina de polea", 3),
            ("Jaula de sentadillas", 2),
        ]
        cursor.executemany(
            "INSERT INTO recursos (nombre, cantidad_total) VALUES (?, ?)",
            recursos_iniciales,
        )
        conn.commit()
    conn.close()
