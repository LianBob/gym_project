from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, IntPrompt
from rich.table import Table
from datetime import datetime, timedelta
import calendar
import entrenador_ia
import auth
import ui
import sesiones
import database

console = Console()

# ------------------------------------------------------------
# Formateo de fechas legibles en español
# ------------------------------------------------------------
_DIAS_SEMANA = [
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
]
_MESES = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]


def formatear_fecha_legible(fecha_str: str) -> str:
    """Convierte 'YYYY-MM-DD HH:MM' en 'día, DD de mes de YYYY, HH:MM'."""
    dt = datetime.strptime(fecha_str, "%Y-%m-%d %H:%M")
    dia_semana = _DIAS_SEMANA[dt.weekday()]
    nombre_mes = _MESES[dt.month - 1]
    return (
        f"{dia_semana}, {dt.day} de {nombre_mes} de {dt.year}, {dt.strftime('%H:%M')}"
    )


# ------------------------------------------------------------
# Menús
# ------------------------------------------------------------
def menu_principal():
    console.clear()
    console.print(
        Panel.fit(
            "[bold cyan]GIMNASIO APP[/bold cyan]",
            subtitle="Gestión de sesiones de entrenamiento",
        )
    )
    console.print("1. Registrarse")
    console.print("2. Iniciar sesión")
    console.print("3. Salir")
    return Prompt.ask("Elige una opción", choices=["1", "2", "3"])


def menu_usuario(nombre: str):
    console.clear()
    console.print(Panel.fit(f"[bold green]Sesión iniciada como: {nombre}[/bold green]"))
    console.print("1. Crear nueva sesión de entrenamiento")
    console.print("2. Ver mis sesiones")
    console.print("3. Plan con entrenador IA")
    console.print("4. Cerrar sesión")
    return Prompt.ask("Elige una opción", choices=["1", "2", "3", "4"])


# ------------------------------------------------------------
# Entrada de fecha/hora con UX mejorada
# ------------------------------------------------------------
def solicitar_fecha_hora(duracion_min: int):
    """
    Pide al usuario año, mes, día, hora y minutos por separado.
    Valida que la fecha sea futura y que la sesión quepa en el horario del gimnasio.
    Retorna un string 'YYYY-MM-DD HH:MM' válido.
    """
    HORA_APERTURA = 5
    HORA_CIERRE = 22
    ahora = datetime.now()

    while True:
        console.print(
            Panel.fit("[bold cyan]Ingresa la fecha y hora de inicio[/bold cyan]")
        )
        console.print(f"[dim]Hora actual: {ahora.strftime('%Y-%m-%d %H:%M')}[/dim]")
        console.print(f"[dim]Duración de la sesión: {duracion_min} min[/dim]")
        console.print(
            f"[dim]Horario del gimnasio: {HORA_APERTURA}:00 - {HORA_CIERRE}:00[/dim]\n"
        )

        try:
            anio = IntPrompt.ask("Año", default=ahora.year)
            mes = IntPrompt.ask("Mes", default=ahora.month)
            dia = IntPrompt.ask("Día", default=ahora.day)
            hora = IntPrompt.ask("Hora (0-23)", default=ahora.hour)
            minuto = IntPrompt.ask("Minuto (0-59)", default=0)
            inicio_dt = datetime(anio, mes, dia, hora, minuto)
        except ValueError as e:
            console.print(f"[red]Fecha/hora no válida: {e}[/red]")
            continue

        if inicio_dt < ahora:
            console.print("[red]No puedes reservar en el pasado.[/red]")
            continue

        if inicio_dt.hour < HORA_APERTURA:
            console.print(f"[red]El gimnasio abre a las {HORA_APERTURA}:00.[/red]")
            continue

        fin_dt = inicio_dt + timedelta(minutes=duracion_min)
        if fin_dt.hour > HORA_CIERRE or (
            fin_dt.hour == HORA_CIERRE and fin_dt.minute > 0
        ):
            console.print(
                f"[red]La sesión debe terminar antes de las {HORA_CIERRE}:00. (Terminaría a las {fin_dt.strftime('%H:%M')})[/red]"
            )
            continue

        return inicio_dt.strftime("%Y-%m-%d %H:%M")


# ------------------------------------------------------------
# Recurrencia (helpers)
# ------------------------------------------------------------
def _sumar_meses(dt: datetime, meses: int) -> datetime:
    """Suma meses a un datetime, ajustando el día si es necesario."""
    mes_total = dt.month - 1 + meses
    año_nuevo = dt.year + mes_total // 12
    mes_nuevo = (mes_total % 12) + 1
    ultimo_dia_mes = calendar.monthrange(año_nuevo, mes_nuevo)[1]
    dia_nuevo = min(dt.day, ultimo_dia_mes)
    return datetime(año_nuevo, mes_nuevo, dia_nuevo, dt.hour, dt.minute)


def generar_ocurrencias_futuras(
    inicio_str: str, frecuencia: str, repeticiones: int
) -> list[str]:
    """
    Genera 'repeticiones' fechas posteriores a la fecha de inicio según la frecuencia.
    No incluye la original.
    """
    dt_inicio = datetime.strptime(inicio_str, "%Y-%m-%d %H:%M")
    ocurrencias = []
    if frecuencia == "diaria":
        delta = timedelta(days=1)
        for i in range(1, repeticiones + 1):
            nuevo = dt_inicio + delta * i
            ocurrencias.append(nuevo.strftime("%Y-%m-%d %H:%M"))
    elif frecuencia == "semanal":
        delta = timedelta(weeks=1)
        for i in range(1, repeticiones + 1):
            nuevo = dt_inicio + delta * i
            ocurrencias.append(nuevo.strftime("%Y-%m-%d %H:%M"))
    elif frecuencia == "cada 2 semanas":
        delta = timedelta(weeks=2)
        for i in range(1, repeticiones + 1):
            nuevo = dt_inicio + delta * i
            ocurrencias.append(nuevo.strftime("%Y-%m-%d %H:%M"))
    elif frecuencia == "mensual":
        for i in range(1, repeticiones + 1):
            nuevo = _sumar_meses(dt_inicio, i)
            ocurrencias.append(nuevo.strftime("%Y-%m-%d %H:%M"))
    return ocurrencias


# ------------------------------------------------------------
# Flujo de crear sesión (con sugerencias y recurrencia)
# ------------------------------------------------------------
def flujo_crear_sesion(usuario_id: int):
    console.clear()
    console.print(
        Panel.fit("[bold cyan]Crear nueva sesión de entrenamiento[/bold cyan]")
    )

    # 1. Duración
    while True:
        duracion_min = IntPrompt.ask("Duración de la sesión (minutos)")
        if duracion_min <= 0:
            console.print("[red]Debe ser positiva.[/red]")
            continue
        if duracion_min > 17 * 60:
            console.print("[red]Demasiado larga.[/red]")
            continue
        break

    # 2. Fecha / hora
    fecha_hora_str = solicitar_fecha_hora(duracion_min)

    # 3. Recursos
    recursos = ui.seleccionar_recursos()
    if not recursos:
        console.print("[yellow]Operación cancelada.[/yellow]")
        Prompt.ask("Presiona Enter para continuar")
        return

    # 4. Intentar crear la sesión (primero sin sugerencias)
    exito, mensaje = sesiones.crear_sesion_intento(
        usuario_id, fecha_hora_str, duracion_min, recursos
    )

    if not exito:
        console.print(f"[red]{mensaje}[/red]")
        sugerencias = sesiones.buscar_sugerencias(
            fecha_hora_str, duracion_min, recursos
        )
        if sugerencias:
            console.print("[cyan]Se encontraron las siguientes sugerencias:[/cyan]")
            tabla = Table(show_header=True, header_style="bold magenta")
            tabla.add_column("#", style="dim")
            tabla.add_column("Fecha y hora propuesta")
            for i, s in enumerate(sugerencias, 1):
                tabla.add_row(str(i), formatear_fecha_legible(s))
            console.print(tabla)

            opcion = Prompt.ask("Selecciona una sugerencia (#) o 0 para cancelar")
            if opcion == "0":
                console.print("[yellow]Sesión no creada.[/yellow]")
                Prompt.ask("Presiona Enter para continuar")
                return

            try:
                indice = int(opcion) - 1
                if 0 <= indice < len(sugerencias):
                    sugerencia_str = sugerencias[indice]
                    exito, mensaje = sesiones.confirmar_sugerencia(
                        usuario_id, sugerencia_str, duracion_min, recursos
                    )
                    if exito:
                        fecha_hora_str = sugerencia_str  # actualizar para recurrencia
                    else:
                        console.print(f"[red]{mensaje}[/red]")
                        Prompt.ask("Presiona Enter para continuar")
                        return
                else:
                    console.print("[red]Selección inválida.[/red]")
                    Prompt.ask("Presiona Enter para continuar")
                    return
            except ValueError:
                console.print("[red]Entrada no válida.[/red]")
                Prompt.ask("Presiona Enter para continuar")
                return
        else:
            console.print("[red]No hay disponibilidad en los próximos 7 días.[/red]")
            Prompt.ask("Presiona Enter para continuar")
            return

    # Aquí la sesión ya está creada (exito = True)
    console.print(Panel.fit(f"[green]{mensaje}[/green]"))

    # Preguntar por recurrencia
    if (
        Prompt.ask("¿Quieres que esta sesión sea recurrente?", choices=["sí", "no"])
        == "sí"
    ):
        console.print("\n[bold]Configuración de recurrencia[/bold]")
        frecuencia = Prompt.ask(
            "Frecuencia", choices=["diaria", "semanal", "cada 2 semanas", "mensual"]
        )
        repeticiones = IntPrompt.ask(
            "Número de repeticiones adicionales (máx. 52)", default=12
        )
        repeticiones = min(repeticiones, 52)

        # Crear grupo de recurrencia usando la primera fecha como hora_base
        grupo_id = sesiones.crear_grupo_recurrencia(
            usuario_id, frecuencia, fecha_hora_str
        )

        # Asignar el grupo_id a la sesión ya creada (la primera)
        conn = database.obtener_conexion()
        cur = conn.cursor()
        cur.execute(
            "UPDATE sesiones SET grupo_id = ? WHERE usuario_id = ? AND fecha_hora = ? AND grupo_id IS NULL",
            (grupo_id, usuario_id, fecha_hora_str),
        )
        conn.commit()
        conn.close()

        # Generar ocurrencias futuras (sin incluir la primera)
        ocurrencias = generar_ocurrencias_futuras(
            fecha_hora_str, frecuencia, repeticiones
        )

        console.print(
            f"\n[cyan]Creando {len(ocurrencias)} sesiones recurrentes...[/cyan]"
        )
        tabla_resultados = Table(title="Resultado de la recurrencia", show_header=True)
        tabla_resultados.add_column("Fecha", style="dim")
        tabla_resultados.add_column("Resultado")
        exitos = 0
        fallos = 0
        for fecha in ocurrencias:
            ok, msg = sesiones.crear_sesion_intento(
                usuario_id, fecha, duracion_min, recursos, grupo_id
            )
            if ok:
                tabla_resultados.add_row(
                    formatear_fecha_legible(fecha), "[green]Creada[/green]"
                )
                exitos += 1
            else:
                tabla_resultados.add_row(
                    formatear_fecha_legible(fecha), f"[red]{msg}[/red]"
                )
                fallos += 1
        console.print(tabla_resultados)
        console.print(f"[bold]Creadas: {exitos}, Fallidas: {fallos}[/bold]")

    Prompt.ask("\nPresiona Enter para continuar")


def flujo_plan_entrenador(usuario_id: int):
    try:
        # Obtener perfil del usuario
        conn = database.obtener_conexion()
        cur = conn.cursor()
        cur.execute(
            "SELECT peso_kg, edad, sexo, nivel_actividad FROM usuarios WHERE id=?",
            (usuario_id,),
        )
        perfil = cur.fetchone()
        # Obtener todos los recursos
        cur.execute("SELECT id, nombre, cantidad_total FROM recursos")
        recursos = [dict(r) for r in cur.fetchall()]
        conn.close()

        plan = entrenador_ia.iniciar_chat_entrenador(dict(perfil), recursos)
        if not plan:
            return

        sesiones_plan = plan.get("sesiones", [])
        recurrencia_raw = plan.get("recurrencia")

        if not sesiones_plan:
            console.print("[red]El plan no contiene sesiones válidas.[/red]")
            return

        console.print("\n[bold]Creando sesiones del plan...[/bold]")

        # Convertir recursos (con ID como string) a entero
        for sesion in sesiones_plan:
            nuevos_recursos = {int(k): v for k, v in sesion["recursos"].items()}
            sesion["recursos"] = nuevos_recursos

        # Normalizar recurrencia: puede ser None, un string o un dict
        repeticiones_recurrencia = None
        frecuencia_recurrencia = None
        if recurrencia_raw:
            if isinstance(recurrencia_raw, str):
                # La IA dio solo el nombre de la frecuencia, preguntamos repeticiones
                frecuencia_recurrencia = recurrencia_raw
                rep = Prompt.ask(
                    f"¿Cuántas repeticiones adicionales para '{frecuencia_recurrencia}'?",
                    default="4",
                )
                repeticiones_recurrencia = int(rep) if rep.isdigit() else 4
            elif isinstance(recurrencia_raw, dict):
                frecuencia_recurrencia = recurrencia_raw.get("frecuencia")
                repeticiones_recurrencia = recurrencia_raw.get("repeticiones", 4)
                if not frecuencia_recurrencia:
                    console.print(
                        "[red]La recurrencia no tiene 'frecuencia'. Se ignora.[/red]"
                    )
                    recurrencia_raw = None

        grupo_id = None
        if frecuencia_recurrencia and repeticiones_recurrencia:
            primera_sesion = sesiones_plan[0]
            grupo_id = sesiones.crear_grupo_recurrencia(
                usuario_id, frecuencia_recurrencia, primera_sesion["fecha_hora"]
            )

        exitos = 0
        fallos = 0
        for idx, sesion in enumerate(sesiones_plan):
            fecha = sesion["fecha_hora"]
            duracion = sesion["duracion_minutos"]
            recursos = sesion["recursos"]

            if idx == 0 and grupo_id is not None:
                # La primera sesión se crea con el grupo
                ok, msg = sesiones.crear_sesion_intento(
                    usuario_id, fecha, duracion, recursos, grupo_id
                )
            else:
                ok, msg = sesiones.crear_sesion_intento(
                    usuario_id, fecha, duracion, recursos
                )

            if ok:
                console.print(f"[green]✔ {fecha} creada[/green]")
                exitos += 1
            else:
                console.print(f"[red]✖ {fecha}: {msg}[/red]")
                # Si falla, podríamos buscar sugerencias pero lo mantenemos simple
                fallos += 1

        console.print(f"\n[bold]Resultado: {exitos} creadas, {fallos} fallidas.[/bold]")
        Prompt.ask("\nPresiona Enter para continuar")
    except Exception as e:
        console.print(f"[red]Error inesperado: {e}[/red]")
        import traceback

        traceback.print_exc()
        Prompt.ask("\nPresiona Enter para continuar")


# ------------------------------------------------------------
# Punto de entrada
# ------------------------------------------------------------
def main():
    database.crear_tablas()
    database.precargar_recursos()

    while True:
        opcion = menu_principal()

        if opcion == "1":
            auth.registrar_usuario()
            Prompt.ask("Presiona Enter para continuar")

        elif opcion == "2":
            usuario_id = auth.iniciar_sesion()
            if usuario_id is None:
                Prompt.ask("Presiona Enter para continuar")
                continue

            conn = database.obtener_conexion()
            cur = conn.cursor()
            cur.execute("SELECT nombre_usuario FROM usuarios WHERE id=?", (usuario_id,))
            nombre = cur.fetchone()["nombre_usuario"]
            conn.close()

            while True:
                opcion_usuario = menu_usuario(nombre)
                if opcion_usuario == "1":
                    flujo_crear_sesion(usuario_id)
                elif opcion_usuario == "2":
                    sesiones.listar_sesiones_usuario(usuario_id)
                    Prompt.ask("Presiona Enter para continuar")
                elif opcion_usuario == "3":
                    flujo_plan_entrenador(usuario_id)
                elif opcion_usuario == "4":
                    break
        elif opcion == "3":
            console.print("[bold]¡Hasta luego![/bold]")
            break


if __name__ == "__main__":
    main()
