from datetime import datetime, timedelta
from database import obtener_conexion
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt

console = Console()

# Horario del gimnasio
HORA_APERTURA = 5  # 5:00
HORA_CIERRE = 22  # 22:00


# -----------------------------------------------------------------------------
# Utilidades de fecha/hora
# -----------------------------------------------------------------------------
def _str_a_datetime(fecha_hora_str: str) -> datetime:
    """Convierte 'YYYY-MM-DD HH:MM' a objeto datetime."""
    return datetime.strptime(fecha_hora_str, "%Y-%m-%d %H:%M")


def _datetime_a_str(dt: datetime) -> str:
    """Convierte datetime a 'YYYY-MM-DD HH:MM'."""
    return dt.strftime("%Y-%m-%d %H:%M")


def _fin_sesion_str(inicio_str: str, duracion_min: int) -> str:
    """Calcula la hora de fin en formato string."""
    inicio = _str_a_datetime(inicio_str)
    fin = inicio + timedelta(minutes=duracion_min)
    return _datetime_a_str(fin)


# -----------------------------------------------------------------------------
# Validaciones
# -----------------------------------------------------------------------------
def _validar_horario(inicio_str: str, duracion_min: int) -> tuple[bool, str]:
    """Comprueba que la sesión esté dentro del horario del gimnasio y no en el pasado."""
    inicio = _str_a_datetime(inicio_str)
    if inicio < datetime.now():
        return False, "No puedes reservar en el pasado."
    if inicio.hour < HORA_APERTURA:
        return False, f"El gimnasio abre a las {HORA_APERTURA}:00."
    fin = inicio + timedelta(minutes=duracion_min)
    if fin.hour > HORA_CIERRE or (fin.hour == HORA_CIERRE and fin.minute > 0):
        return False, f"La sesión debe terminar antes de las {HORA_CIERRE}:00."
    return True, ""


def _recursos_superan_total(recursos_solicitados: dict) -> tuple[bool, str]:
    """Verifica que las cantidades solicitadas no superen el total físico del gimnasio."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    for id_rec, cant in recursos_solicitados.items():
        cursor.execute("SELECT cantidad_total FROM recursos WHERE id = ?", (id_rec,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return True, f"El recurso #{id_rec} no existe."
        if cant > row["cantidad_total"]:
            conn.close()
            return True, f"No hay suficientes unidades del recurso #{id_rec}."
    conn.close()
    return False, ""


# -----------------------------------------------------------------------------
# Consulta de sesiones solapadas (base para disponibilidad y búsqueda)
# -----------------------------------------------------------------------------
def _obtener_reservas_solapadas(inicio_str: str, fin_str: str, recursos_ids: list[int]):
    """
    Obtiene todas las reservas (sesiones) que se solapan con el intervalo [inicio_str, fin_str]
    y que involucran al menos uno de los recursos indicados.
    Devuelve una lista de diccionarios con:
        sesion_id, recurso_id, cantidad, fecha_hora (inicio), duracion_minutos
    """
    conn = obtener_conexion()
    cursor = conn.cursor()
    # La consulta busca sesiones cuyo intervalo [fecha_hora, fecha_hora+duracion_minutos] se solape
    # con [inicio_str, fin_str]. Solape = s.fecha_hora < fin_str AND s.fecha_hora+duracion > inicio_str
    cursor.execute(
        """
        SELECT s.id AS sesion_id, rs.recurso_id, rs.cantidad,
               s.fecha_hora, s.duracion_minutos
        FROM sesiones s
        JOIN recursos_sesion rs ON s.id = rs.sesion_id
        WHERE rs.recurso_id IN ({})
          AND s.fecha_hora < ?
          AND datetime(s.fecha_hora, '+' || s.duracion_minutos || ' minutes') > ?
    """.format(",".join("?" for _ in recursos_ids)),
        recursos_ids + [fin_str, inicio_str],
    )
    reservas = cursor.fetchall()
    conn.close()
    return reservas


# -----------------------------------------------------------------------------
# Verificación de disponibilidad exacta
# -----------------------------------------------------------------------------
def verificar_disponibilidad(
    inicio_str: str, duracion_min: int, recursos_solicitados: dict
) -> tuple[bool, str]:
    """
    Comprueba si los recursos solicitados están disponibles en la franja horaria exacta.
    Retorna (True, "") si hay disponibilidad, o (False, mensaje) si hay conflicto.
    """
    fin_str = _fin_sesion_str(inicio_str, duracion_min)
    recursos_ids = list(recursos_solicitados.keys())
    reservas = _obtener_reservas_solapadas(inicio_str, fin_str, recursos_ids)

    # Sumar cantidades reservadas por recurso
    from collections import defaultdict

    reservado_por_recurso = defaultdict(int)
    for r in reservas:
        reservado_por_recurso[r["recurso_id"]] += r["cantidad"]

    # Capacidad total de cada recurso
    conn = obtener_conexion()
    cursor = conn.cursor()
    for id_rec, cant_solicitada in recursos_solicitados.items():
        cursor.execute("SELECT cantidad_total FROM recursos WHERE id = ?", (id_rec,))
        total = cursor.fetchone()["cantidad_total"]
        if reservado_por_recurso[id_rec] + cant_solicitada > total:
            conn.close()
            return (
                False,
                f"No hay suficientes unidades del recurso #{id_rec} en ese horario.",
            )
    conn.close()
    return True, ""


# -----------------------------------------------------------------------------
# Búsqueda inteligente de sugerencias (adelante / atrás)
# -----------------------------------------------------------------------------
def _buscar_siguiente_adelante(
    inicio_original: datetime,
    duracion_min: int,
    recursos_solicitados: dict,
    dias_ventana: int,
) -> datetime | None:
    """
    Busca el primer momento (>= inicio_original) dentro de los próximos 'dias_ventana'
    en que los recursos estén disponibles. Utiliza la técnica de saltar al final de la
    sesión bloqueante más cercana.
    Retorna el datetime de inicio disponible o None si no se encuentra.
    """
    candidate = inicio_original
    limite = inicio_original + timedelta(days=dias_ventana)
    recursos_ids = list(recursos_solicitados.keys())

    while candidate <= limite:
        candidate_str = _datetime_a_str(candidate)
        disponible, _ = verificar_disponibilidad(
            candidate_str, duracion_min, recursos_solicitados
        )
        if disponible:
            return candidate

        # Obtener sesiones que se solapan en este candidate
        fin_str = _fin_sesion_str(candidate_str, duracion_min)
        reservas = _obtener_reservas_solapadas(candidate_str, fin_str, recursos_ids)

        if not reservas:
            # Teóricamente no debería pasar, pero salimos por seguridad
            return None

        # Determinar qué recursos están bloqueados (reservado + solicitado > total)
        conn = obtener_conexion()
        cursor = conn.cursor()
        # Primero calcular reservado por recurso
        from collections import defaultdict

        reservado_por_recurso = defaultdict(int)
        for r in reservas:
            reservado_por_recurso[r["recurso_id"]] += r["cantidad"]
        # Comprobar cuáles están excedidos
        bloqueados = set()
        for id_rec, cant in recursos_solicitados.items():
            cursor.execute(
                "SELECT cantidad_total FROM recursos WHERE id = ?", (id_rec,)
            )
            total = cursor.fetchone()["cantidad_total"]
            if reservado_por_recurso[id_rec] + cant > total:
                bloqueados.add(id_rec)
        conn.close()

        if not bloqueados:
            # Si no hay recursos bloqueados (raro, pero disponible hubiera sido True)
            return None

        # Entre las reservas bloqueantes, encontrar la mínima hora de finalización
        min_end = None
        for r in reservas:
            if r["recurso_id"] in bloqueados:
                inicio_ses = _str_a_datetime(r["fecha_hora"])
                fin_ses = inicio_ses + timedelta(minutes=r["duracion_minutos"])
                if min_end is None or fin_ses < min_end:
                    min_end = fin_ses

        # El próximo candidato será justo cuando termina esa sesión (puede iniciarse ahí)
        if min_end is None:
            return None
        # Asegurar que candidate avance
        if min_end <= candidate:
            # Si la sesión termina antes o igual que candidate, no debería pasar,
            # pero para evitar bucle, avanzamos al menos un minuto
            candidate = candidate + timedelta(minutes=1)
        else:
            candidate = min_end

    return None


def _buscar_anterior_atras(
    inicio_original: datetime,
    duracion_min: int,
    recursos_solicitados: dict,
    dias_ventana: int,
) -> datetime | None:
    """
    Busca el último momento (<= inicio_original) dentro de los 'dias_ventana' hacia atrás
    en que los recursos estén disponibles. Utiliza los inicios de las sesiones bloqueantes
    para retroceder inteligentemente.
    Retorna el datetime de inicio disponible o None.
    """
    candidate = inicio_original
    limite_inferior = inicio_original - timedelta(days=dias_ventana)
    recursos_ids = list(recursos_solicitados.keys())

    while candidate >= limite_inferior:
        candidate_str = _datetime_a_str(candidate)
        disponible, _ = verificar_disponibilidad(
            candidate_str, duracion_min, recursos_solicitados
        )
        if disponible:
            return candidate

        fin_str = _fin_sesion_str(candidate_str, duracion_min)
        reservas = _obtener_reservas_solapadas(candidate_str, fin_str, recursos_ids)

        if not reservas:
            return None

        # Identificar recursos bloqueados
        conn = obtener_conexion()
        cursor = conn.cursor()
        from collections import defaultdict

        reservado_por_recurso = defaultdict(int)
        for r in reservas:
            reservado_por_recurso[r["recurso_id"]] += r["cantidad"]
        bloqueados = set()
        for id_rec, cant in recursos_solicitados.items():
            cursor.execute(
                "SELECT cantidad_total FROM recursos WHERE id = ?", (id_rec,)
            )
            total = cursor.fetchone()["cantidad_total"]
            if reservado_por_recurso[id_rec] + cant > total:
                bloqueados.add(id_rec)
        conn.close()

        if not bloqueados:
            return None

        # Para ir hacia atrás, necesitamos movernos antes del inicio de la sesión bloqueante
        # más temprana (la que empieza antes). Para evitar todas las bloqueantes simultáneamente,
        # el nuevo candidato será el mínimo entre (inicio_sesion - duracion) de todas las bloqueantes.
        nueva_candidatura = None
        for r in reservas:
            if r["recurso_id"] in bloqueados:
                inicio_ses = _str_a_datetime(r["fecha_hora"])
                # Para no solaparse, debemos terminar antes de que empiece esta sesión:
                # candidate + duracion <= inicio_ses  => candidate <= inicio_ses - duracion
                limite_superior = inicio_ses - timedelta(minutes=duracion_min)
                if nueva_candidatura is None or limite_superior < nueva_candidatura:
                    nueva_candidatura = limite_superior

        if nueva_candidatura is None:
            return None

        # Asegurar que candidate retroceda (al menos un minuto si no cambia)
        if nueva_candidatura >= candidate:
            candidate = candidate - timedelta(minutes=1)
        else:
            candidate = nueva_candidatura

    return None


def buscar_sugerencias(
    inicio_str: str, duracion_min: int, recursos_solicitados: dict, dias_ventana=7
):
    """
    Busca sugerencias de horarios disponibles aplicando búsqueda inteligente hacia adelante
    y hacia atrás (sin iterar ciegamente). Retorna una lista con los inicios disponibles
    (strings), ordenados por cercanía a la hora original solicitada.
    """
    referencia = _str_a_datetime(inicio_str)
    sugerencias = []

    # Buscar hacia adelante
    slot_adelante = _buscar_siguiente_adelante(
        referencia, duracion_min, recursos_solicitados, dias_ventana
    )
    if slot_adelante:
        sugerencias.append(_datetime_a_str(slot_adelante))

    # Buscar hacia atrás (excepto si la hora original ya era válida, no haría falta)
    slot_atras = _buscar_anterior_atras(
        referencia, duracion_min, recursos_solicitados, dias_ventana
    )
    if slot_atras:
        sugerencias.append(_datetime_a_str(slot_atras))

    # Ordenar por proximidad a la referencia
    sugerencias.sort(key=lambda s: abs(_str_a_datetime(s) - referencia))
    return sugerencias


# -----------------------------------------------------------------------------
# Creación y confirmación de sesiones
# -----------------------------------------------------------------------------
# def crear_sesion(
#     usuario_id: int,
#     inicio_str: str,
#     duracion_min: int,
#     recursos_solicitados: dict,
#     recurrencia=None,
# ):  # ← preparado para futura recurrencia
#     """
#     Intenta crear una sesión. Si no hay disponibilidad exacta, busca sugerencias
#     inteligentes en ±dias_ventana (por defecto 7) y las retorna.
#     Parámetro recurrencia: None por ahora, en el futuro podrá ser 'diaria', 'semanal', etc.
#     Retorna un dict: {"exito": bool, "mensaje": str, "sugerencias": list|None}
#     """
#     # Validaciones previas
#     valido, msg = _validar_horario(inicio_str, duracion_min)
#     if not valido:
#         return {"exito": False, "mensaje": msg, "sugerencias": None}

#     excede, msg = _recursos_superan_total(recursos_solicitados)
#     if excede:
#         return {"exito": False, "mensaje": msg, "sugerencias": None}

#     # Verificar disponibilidad exacta
#     disponible, msg = verificar_disponibilidad(
#         inicio_str, duracion_min, recursos_solicitados
#     )
#     if not disponible:
#         sugerencias = buscar_sugerencias(inicio_str, duracion_min, recursos_solicitados)
#         if not sugerencias:
#             return {
#                 "exito": False,
#                 "mensaje": "No hay disponibilidad en ese horario ni en los próximos 7 días.",
#                 "sugerencias": None,
#             }
#         return {
#             "exito": False,
#             "mensaje": "No hay disponibilidad en ese horario.",
#             "sugerencias": sugerencias,
#         }

#     # Crear la sesión (y sus reservas) en una transacción
#     conn = obtener_conexion()
#     try:
#         cursor = conn.cursor()
#         cursor.execute(
#             "INSERT INTO sesiones (usuario_id, fecha_hora, duracion_minutos) VALUES (?, ?, ?)",
#             (usuario_id, inicio_str, duracion_min),
#         )
#         sesion_id = cursor.lastrowid
#         for id_rec, cant in recursos_solicitados.items():
#             cursor.execute(
#                 "INSERT INTO recursos_sesion (sesion_id, recurso_id, cantidad) VALUES (?, ?, ?)",
#                 (sesion_id, id_rec, cant),
#             )
#         conn.commit()
#         return {
#             "exito": True,
#             "mensaje": f"Sesión creada con éxito el {inicio_str}.",
#             "sugerencias": None,
#         }
#     except Exception as e:
#         conn.rollback()
#         return {
#             "exito": False,
#             "mensaje": f"Error al crear la sesión: {e}",
#             "sugerencias": None,
#         }
#     finally:
#         conn.close()


# def confirmar_sugerencia(
#     usuario_id: int, inicio_str: str, duracion_min: int, recursos_solicitados: dict
# ):
#     """Crea una sesión a partir de una sugerencia ya verificada."""
#     disponible, msg = verificar_disponibilidad(
#         inicio_str, duracion_min, recursos_solicitados
#     )
#     if not disponible:
#         return False, "Esa sugerencia ya no está disponible."
#     conn = obtener_conexion()
#     try:
#         cursor = conn.cursor()
#         cursor.execute(
#             "INSERT INTO sesiones (usuario_id, fecha_hora, duracion_minutos) VALUES (?, ?, ?)",
#             (usuario_id, inicio_str, duracion_min),
#         )
#         sesion_id = cursor.lastrowid
#         for id_rec, cant in recursos_solicitados.items():
#             cursor.execute(
#                 "INSERT INTO recursos_sesion (sesion_id, recurso_id, cantidad) VALUES (?, ?, ?)",
#                 (sesion_id, id_rec, cant),
#             )
#         conn.commit()
#         return True, f"Sesión confirmada para el {inicio_str}."
#     except Exception as e:
#         conn.rollback()
#         return False, f"Error: {e}"
#     finally:
#         conn.close()


# -----------------------------------------------------------------------------
# Listado de sesiones del usuario
# -----------------------------------------------------------------------------
def listar_sesiones_usuario(usuario_id: int):
    conn = obtener_conexion()
    cursor = conn.cursor()

    # 1. Sesiones normales (sin grupo)
    cursor.execute(
        """
        SELECT id, fecha_hora, duracion_minutos, estado
        FROM sesiones
        WHERE usuario_id = ? AND grupo_id IS NULL
        ORDER BY fecha_hora DESC
    """,
        (usuario_id,),
    )
    normales = cursor.fetchall()

    console.print(Panel.fit("[bold cyan]Sesiones normales[/bold cyan]"))
    if normales:
        tabla_normal = Table(show_header=True, header_style="bold green")
        tabla_normal.add_column("ID", style="dim")
        tabla_normal.add_column("Fecha y hora")
        tabla_normal.add_column("Duración (min)")
        tabla_normal.add_column("Estado")
        for s in normales:
            tabla_normal.add_row(
                str(s["id"]), s["fecha_hora"], str(s["duracion_minutos"]), s["estado"]
            )
        console.print(tabla_normal)
    else:
        console.print("[yellow]No tienes sesiones normales.[/yellow]")

    # 2. Grupos de recurrencia
    cursor.execute(
        """
        SELECT g.id, g.frecuencia, g.hora_base,
               COUNT(s.id) as total_creadas,
               MIN(s.fecha_hora) as primera_fecha
        FROM grupos_recurrencia g
        LEFT JOIN sesiones s ON s.grupo_id = g.id
        WHERE g.usuario_id = ?
        GROUP BY g.id
        ORDER BY primera_fecha DESC
    """,
        (usuario_id,),
    )
    grupos = cursor.fetchall()

    console.print(Panel.fit("[bold cyan]Sesiones recurrentes[/bold cyan]"))
    if grupos:
        tabla_grupos = Table(show_header=True, header_style="bold magenta")
        tabla_grupos.add_column("Grupo ID", style="dim")
        tabla_grupos.add_column("Frecuencia")
        tabla_grupos.add_column("Día/Hora base")
        tabla_grupos.add_column("Total sesiones")
        for g in grupos:
            # 'hora_base' la guardamos en formato 'YYYY-MM-DD HH:MM' (la primera)
            # Mostramos día de la semana y hora
            from datetime import datetime

            dt_base = datetime.strptime(g["hora_base"], "%Y-%m-%d %H:%M")
            dia_semana = [
                "lunes",
                "martes",
                "miércoles",
                "jueves",
                "viernes",
                "sábado",
                "domingo",
            ][dt_base.weekday()]
            hora_str = dt_base.strftime("%H:%M")
            dia_hora = f"{dia_semana} a las {hora_str}"
            tabla_grupos.add_row(
                str(g["id"]), g["frecuencia"], dia_hora, str(g["total_creadas"])
            )
        console.print(tabla_grupos)

        # Opción para ver todas las sesiones de un grupo
        opcion = Prompt.ask(
            "¿Ver sesiones de algún grupo recurrente? (ID o 0 para volver)", default="0"
        )
        if opcion != "0":
            try:
                grupo_id = int(opcion)
                cursor.execute(
                    """
                    SELECT id, fecha_hora, duracion_minutos, estado
                    FROM sesiones
                    WHERE grupo_id = ? AND usuario_id = ?
                    ORDER BY fecha_hora
                """,
                    (grupo_id, usuario_id),
                )
                instancias = cursor.fetchall()
                if instancias:
                    detalle = Table(title=f"Sesiones del grupo {grupo_id}")
                    detalle.add_column("ID")
                    detalle.add_column("Fecha y hora")
                    detalle.add_column("Duración (min)")
                    detalle.add_column("Estado")
                    for ins in instancias:
                        detalle.add_row(
                            str(ins["id"]),
                            ins["fecha_hora"],
                            str(ins["duracion_minutos"]),
                            ins["estado"],
                        )
                    console.print(detalle)
                else:
                    console.print("[red]Grupo no encontrado o sin sesiones.[/red]")
            except ValueError:
                console.print("[red]Entrada no válida.[/red]")
    else:
        console.print("[yellow]No tienes sesiones recurrentes.[/yellow]")

    conn.close()


# Al final de sesiones.py, reemplaza la sección de creación con esto:


def _insertar_sesion(
    usuario_id: int,
    inicio_str: str,
    duracion_min: int,
    recursos_solicitados: dict,
    grupo_id: int | None = None,
) -> tuple[bool, str]:
    conn = obtener_conexion()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO sesiones (usuario_id, fecha_hora, duracion_minutos, grupo_id) VALUES (?, ?, ?, ?)",
            (usuario_id, inicio_str, duracion_min, grupo_id),
        )
        sesion_id = cursor.lastrowid
        for id_rec, cant in recursos_solicitados.items():
            cursor.execute(
                "INSERT INTO recursos_sesion (sesion_id, recurso_id, cantidad) VALUES (?, ?, ?)",
                (sesion_id, id_rec, cant),
            )
        conn.commit()
        return True, f"Sesión creada para el {inicio_str}."
    except Exception as e:
        conn.rollback()
        return False, f"Error: {e}"
    finally:
        conn.close()


def crear_sesion_intento(
    usuario_id: int,
    inicio_str: str,
    duracion_min: int,
    recursos_solicitados: dict,
    grupo_id: int | None = None,
) -> tuple[bool, str]:
    valido, msg = _validar_horario(inicio_str, duracion_min)
    if not valido:
        return False, msg
    excede, msg = _recursos_superan_total(recursos_solicitados)
    if excede:
        return False, msg
    disponible, msg = verificar_disponibilidad(
        inicio_str, duracion_min, recursos_solicitados
    )
    if not disponible:
        return False, msg
    return _insertar_sesion(
        usuario_id, inicio_str, duracion_min, recursos_solicitados, grupo_id
    )


def crear_sesion(
    usuario_id: int,
    inicio_str: str,
    duracion_min: int,
    recursos_solicitados: dict,
    dias_ventana=7,
) -> dict:
    """
    Intenta crear la sesión. Si no puede, retorna sugerencias.
    Devuelve dict con claves: exito, mensaje, sugerencias.
    """
    exito, mensaje = crear_sesion_intento(
        usuario_id, inicio_str, duracion_min, recursos_solicitados
    )
    if exito:
        return {"exito": True, "mensaje": mensaje, "sugerencias": None}
    # Si falla, buscar sugerencias
    sugerencias = buscar_sugerencias(
        inicio_str, duracion_min, recursos_solicitados, dias_ventana
    )
    if not sugerencias:
        return {
            "exito": False,
            "mensaje": mensaje + " No hay disponibilidad en los próximos 7 días.",
            "sugerencias": None,
        }
    return {"exito": False, "mensaje": mensaje, "sugerencias": sugerencias}


def confirmar_sugerencia(
    usuario_id: int, inicio_str: str, duracion_min: int, recursos_solicitados: dict
) -> tuple[bool, str]:
    """Confirma una sugerencia, verificando disponibilidad nuevamente."""
    return crear_sesion_intento(
        usuario_id, inicio_str, duracion_min, recursos_solicitados
    )


def crear_grupo_recurrencia(
    usuario_id: int, frecuencia: str, hora_base: str
) -> int | None:
    """Crea un grupo de recurrencia y devuelve su ID."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO grupos_recurrencia (usuario_id, frecuencia, hora_base) VALUES (?, ?, ?)",
        (usuario_id, frecuencia, hora_base),
    )
    grupo_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return grupo_id
