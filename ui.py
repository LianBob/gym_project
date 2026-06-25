from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt, IntPrompt
from database import obtener_conexion

console = Console()

def mostrar_recursos_disponibles():
    """Muestra una tabla con todos los recursos y sus cantidades totales."""
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT id, nombre, cantidad_total FROM recursos ORDER BY id")
    recursos = cursor.fetchall()
    conn.close()

    if not recursos:
        console.print("[yellow]No hay recursos disponibles en el gimnasio.[/yellow]")
        return []

    tabla = Table(title="Recursos del Gimnasio", show_header=True, header_style="bold cyan")
    tabla.add_column("#", style="dim", width=4)
    tabla.add_column("Recurso", style="bold")
    tabla.add_column("Disponibles", justify="right")

    for r in recursos:
        tabla.add_row(str(r["id"]), r["nombre"], str(r["cantidad_total"]))

    console.print(tabla)
    return recursos  # devuelve lista para posible uso

def seleccionar_recursos():
    """
    Permite al usuario elegir recursos y cantidades mediante un menú interactivo.
    Retorna un diccionario {recurso_id: cantidad} o None si cancela.
    """
    # Mostrar la tabla primero
    mostrar_recursos_disponibles()

    console.print(Panel.fit("[bold cyan]Selecciona los recursos que necesitas para tu sesión[/bold cyan]"))
    console.print("Ingresa el [bold]# del recurso[/bold] y luego la cantidad.")
    console.print("Escribe [bold]0[/bold] para terminar la selección.\n")

    seleccion = {}  # id_recurso -> cantidad

    while True:
        try:
            num = IntPrompt.ask("Número de recurso (0 para terminar)")
        except ValueError:
            console.print("[red]Introduce un número válido.[/red]")
            continue

        if num == 0:
            break

        # Verificar que el recurso existe
        conn = obtener_conexion()
        cursor = conn.cursor()
        cursor.execute("SELECT id, nombre, cantidad_total FROM recursos WHERE id = ?", (num,))
        recurso = cursor.fetchone()
        conn.close()

        if not recurso:
            console.print(f"[red]El recurso #{num} no existe.[/red]")
            continue

        # Si ya estaba seleccionado, sumaremos la cantidad adicional
        if num in seleccion:
            console.print(f"[yellow]Ya has seleccionado {seleccion[num]} de '{recurso['nombre']}'.[/yellow]")
            try:
                cantidad = IntPrompt.ask(f"Cantidad adicional de '{recurso['nombre']}'")
            except ValueError:
                console.print("[red]Cantidad inválida.[/red]")
                continue
            nueva_cantidad = seleccion[num] + cantidad
        else:
            try:
                cantidad = IntPrompt.ask(f"Cantidad de '{recurso['nombre']}'")
            except ValueError:
                console.print("[red]Cantidad inválida.[/red]")
                continue
            nueva_cantidad = cantidad

        if nueva_cantidad <= 0:
            console.print("[red]La cantidad debe ser positiva.[/red]")
            continue

        if nueva_cantidad > recurso["cantidad_total"]:
            console.print(f"[red]Solo hay {recurso['cantidad_total']} unidades de '{recurso['nombre']}'. No puedes solicitar más.[/red]")
            continue

        seleccion[num] = nueva_cantidad

        # Mostrar resumen actual
        resumen = Table(title="Selección actual", show_header=True, header_style="bold magenta")
        resumen.add_column("#", style="dim")
        resumen.add_column("Recurso")
        resumen.add_column("Cantidad", justify="right")
        for id_rec, cant in seleccion.items():
            # Obtener nombre de nuevo o usar cache? Haremos otra consulta, simple
            conn = obtener_conexion()
            cur = conn.cursor()
            cur.execute("SELECT nombre FROM recursos WHERE id=?", (id_rec,))
            nombre_rec = cur.fetchone()["nombre"]
            conn.close()
            resumen.add_row(str(id_rec), nombre_rec, str(cant))
        console.print(resumen)

    if not seleccion:
        console.print("[yellow]No seleccionaste ningún recurso.[/yellow]")
        return None

    return seleccion