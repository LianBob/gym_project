import hashlib
import os
from database import obtener_conexion
from rich.console import Console
from rich.prompt import Prompt
from rich.panel import Panel

console = Console()


def generar_salt():
    """Genera una salt aleatoria de 16 bytes."""
    return os.urandom(16).hex()


def encriptar_password(password: str, salt: str) -> str:
    """Devuelve el hash SHA-256 de salt + password."""
    combinado = (salt + password).encode("utf-8")
    return hashlib.sha256(combinado).hexdigest()


def registrar_usuario():
    """
    Registra un nuevo usuario pidiendo todos los datos.
    Retorna True si se registró correctamente, False si se cancela o error.
    """
    console.print(Panel.fit("[bold cyan]Registro de nuevo usuario[/bold cyan]"))

    nombre = Prompt.ask("Nombre de usuario").strip()
    if not nombre:
        console.print("[red]El nombre no puede estar vacío.[/red]")
        return False

    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM usuarios WHERE nombre_usuario = ?", (nombre,))
    if cursor.fetchone():
        console.print("[red]Ese nombre de usuario ya existe. Intenta con otro.[/red]")
        conn.close()
        return False

    password = Prompt.ask("Contraseña", password=True)
    if len(password) < 4:
        console.print("[red]La contraseña debe tener al menos 4 caracteres.[/red]")
        conn.close()
        return False

    # Datos de perfil
    try:
        peso = float(Prompt.ask("Peso (kg)"))
        edad = int(Prompt.ask("Edad"))
    except ValueError:
        console.print("[red]Peso y edad deben ser números.[/red]")
        conn.close()
        return False

    sexo = Prompt.ask("Sexo (M/F/Otro)", choices=["M", "F", "Otro"])
    nivel_actividad = Prompt.ask(
        "Nivel de actividad",
        choices=["sedentario", "ligero", "moderado", "activo", "muy_activo"],
    )

    salt = generar_salt()
    password_hash = encriptar_password(password, salt)

    try:
        cursor.execute(
            """
            INSERT INTO usuarios (nombre_usuario, password_hash, salt, peso_kg, edad, sexo, nivel_actividad)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
            (nombre, password_hash, salt, peso, edad, sexo, nivel_actividad),
        )
        conn.commit()
        console.print(
            Panel.fit(f"[green]¡Usuario '{nombre}' registrado con éxito![/green]")
        )
    except Exception as e:
        console.print(f"[red]Error al registrar: {e}[/red]")
        conn.close()
        return False

    conn.close()
    return True


def iniciar_sesion():
    """
    Solicita credenciales y las verifica.
    Retorna el id del usuario si es correcto, None en caso contrario.
    """
    console.print(Panel.fit("[bold cyan]Inicio de sesión[/bold cyan]"))
    nombre = Prompt.ask("Nombre de usuario").strip()
    password = Prompt.ask("Contraseña", password=True)

    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, password_hash, salt FROM usuarios WHERE nombre_usuario = ?",
        (nombre,),
    )
    usuario = cursor.fetchone()
    conn.close()

    if not usuario:
        console.print("[red]Usuario no encontrado.[/red]")
        return None

    hash_calculado = encriptar_password(password, usuario["salt"])
    if hash_calculado != usuario["password_hash"]:
        console.print("[red]Contraseña incorrecta.[/red]")
        return None

    console.print(f"[green]Bienvenido/a, {nombre}![/green]")
    return usuario["id"]
