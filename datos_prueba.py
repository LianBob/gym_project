import sqlite3
import os
from datetime import datetime, timedelta
import hashlib


# Uso las mismas funciones de encriptación que auth.py
def _generar_salt():
    return os.urandom(16).hex()


def _encriptar_password(password: str, salt: str) -> str:
    combinado = (salt + password).encode("utf-8")
    return hashlib.sha256(combinado).hexdigest()


# Conexión a la BD
def get_conn():
    conn = sqlite3.connect("gym_app.db")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# ========== INSERTAR USUARIOS ==========
usuarios = [
    ("Pepe", "1234", 50, 20, "M", "sedentario"),
    ("María", "abcd", 65, 28, "F", "moderado"),
    ("StrongMan", "pesas", 90, 35, "M", "muy_activo"),
]

conn = get_conn()
for nombre, passw, peso, edad, sexo, nivel in usuarios:
    salt = _generar_salt()
    hash_pw = _encriptar_password(passw, salt)
    try:
        conn.execute(
            "INSERT INTO usuarios (nombre_usuario, password_hash, salt, peso_kg, edad, sexo, nivel_actividad) VALUES (?,?,?,?,?,?,?)",
            (nombre, hash_pw, salt, peso, edad, sexo, nivel),
        )
    except sqlite3.IntegrityError:
        pass  # ya existe
conn.commit()
conn.close()
print("Usuarios insertados (si no existían).")

# ========== INSERTAR SESIONES DE PRUEBA ==========
from sesiones import crear_sesion_intento, crear_grupo_recurrencia, _insertar_sesion

# Trabajo con mañana y días siguientes
hoy = datetime.now()
mañana = hoy + timedelta(days=1)
día = lambda n: mañana + timedelta(days=n)

# Horas base: 7:00, 9:00, 17:00
hora1 = "07:00"
hora2 = "09:00"
hora3 = "17:00"


def fstr(dt, hora):
    return dt.strftime("%Y-%m-%d") + " " + hora


# Recursos (ID de la precarga)
manc5 = 1
manc10 = 2
manc20 = 3
banca = 8
cinta = 9
jaula = 12

# Obtengo IDs de usuario
conn = get_conn()
cur = conn.cursor()
cur.execute("SELECT id, nombre_usuario FROM usuarios")
users = {row[1]: row[0] for row in cur.fetchall()}
conn.close()

id_pepe = users["Pepe"]
id_maria = users["María"]
id_strong = users["StrongMan"]

# --- Sesiones normales (sin grupo) ---
# Pepe: mañana y pasado a las 9:00
recursos_pepe = {manc5: 2, banca: 1}  # Mancuernas 5kg (2) y banca (1)
ok, msg = crear_sesion_intento(id_pepe, fstr(día(0), hora2), 60, recursos_pepe)
if not ok:
    print(f"Error Pepe1: {msg}")

# María: mañana a las 7:00 y 9:00 (esta segunda puede conflictuar si hay pocas mancuernas)
recursos_maria = {manc10: 2, cinta: 1}
ok, msg = crear_sesion_intento(id_maria, fstr(día(0), hora1), 45, recursos_maria)
if not ok:
    print(f"Error María1: {msg}")

# María: pasado mañana a las 17:00 (sin conflicto)
ok, msg = crear_sesion_intento(id_maria, fstr(día(1), hora3), 30, {cinta: 1})
if not ok:
    print(f"Error María2: {msg}")

# StrongMan: quiere mucha carga para mañana a las 9:00 (probable conflicto con recursos limitados)
recursos_strong = {
    manc20: 5,
    jaula: 2,
    banca: 3,
}  # supera totales quizá, para probar sugerencias
ok, msg = crear_sesion_intento(id_strong, fstr(día(0), hora2), 90, recursos_strong)
if not ok:
    print(f"Error StrongMan (esperado conflicto): {msg}")

# --- Sesiones recurrentes ---
# Pepe tiene un grupo de recurrencia semanal: cada lunes a las 9:00 (duración 60 min, recursos manc5 y banca)
# Usamos la fecha del próximo lunes
dias_hasta_lunes = (7 - hoy.weekday()) % 7
if dias_hasta_lunes == 0:
    dias_hasta_lunes = 7  # el próximo lunes
prox_lunes = hoy + timedelta(days=dias_hasta_lunes)
fecha_lunes = prox_lunes.strftime("%Y-%m-%d") + " 09:00"

grupo_pepe = crear_grupo_recurrencia(id_pepe, "semanal", fecha_lunes)
# Insertar la primera sesión del grupo
ok, msg = _insertar_sesion(id_pepe, fecha_lunes, 60, recursos_pepe, grupo_pepe)
if not ok:
    print(f"Error grupo Pepe: {msg}")

# Generar las siguientes 3 repeticiones (siguientes lunes)
for i in range(1, 4):
    sig_lunes = prox_lunes + timedelta(weeks=i)
    fecha = sig_lunes.strftime("%Y-%m-%d") + " 09:00"
    ok, msg = _insertar_sesion(id_pepe, fecha, 60, recursos_pepe, grupo_pepe)
    if not ok:
        print(f"Error grupo Pepe {i}: {msg}")

print("¡Datos de prueba insertados correctamente!")
print("Usuarios:")
for nombre, passw, *_ in usuarios:
    print(f"  {nombre} / contraseña: {passw}")
print("\nSesiones creadas. Puedes iniciar sesión y probar las funcionalidades.")
