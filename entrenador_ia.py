import json
import os
import re
from groq import Groq
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.markdown import Markdown

console = Console()

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")

client = Groq(api_key=GROQ_API_KEY)


def _recursos_a_texto(recursos: list[dict]) -> str:
    lineas = []
    for r in recursos:
        lineas.append(
            f"- ID {r['id']}: {r['nombre']} (disponibles: {r['cantidad_total']})"
        )
    return "\n".join(lineas)


def _extraer_json_plan(texto: str) -> dict | None:
    # Buscar bloque ```json ... ```
    match = re.search(r"```json\s*([\s\S]*?)\s*```", texto)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    # Buscar primer objeto JSON balanceado
    inicio = texto.find("{")
    if inicio != -1:
        contador = 0
        for i, char in enumerate(texto[inicio:], start=inicio):
            if char == "{":
                contador += 1
            elif char == "}":
                contador -= 1
                if contador == 0:
                    candidato = texto[inicio : i + 1]
                    try:
                        return json.loads(candidato)
                    except json.JSONDecodeError:
                        break
    return None


def iniciar_chat_entrenador(
    perfil_usuario: dict, recursos_disponibles: list
) -> dict | None:
    recursos_txt = _recursos_a_texto(recursos_disponibles)

    perfil_txt = (
        f"Peso: {perfil_usuario['peso_kg']} kg\n"
        f"Edad: {perfil_usuario['edad']}\n"
        f"Sexo: {perfil_usuario['sexo']}\n"
        f"Nivel de actividad: {perfil_usuario['nivel_actividad']}"
    )

    system_prompt = (
        "Eres un entrenador profesional de gimnasio. Tu tarea es ayudar al usuario a diseñar "
        "un plan de entrenamiento (una o varias sesiones) basándote en su perfil y en los recursos "
        "disponibles del gimnasio que se indican más abajo.\n\n"
        "Debes mantener una conversación amigable. Haz preguntas para entender sus objetivos, "
        "días y horarios preferidos, y la duración deseada de las sesiones. Luego sugiere un plan "
        "concreto con fecha, hora, duración y los recursos a utilizar (indicando el ID del recurso y la cantidad).\n\n"
        "Cuando el usuario y tú estéis de acuerdo con el plan final, debes responder ÚNICAMENTE con un "
        "objeto JSON en el siguiente formato, SIN TEXTO ADICIONAL:\n\n"
        "```json\n"
        "{\n"
        '  "sesiones": [\n'
        "    {\n"
        '      "fecha_hora": "YYYY-MM-DD HH:MM",\n'
        '      "duracion_minutos": 60,\n'
        '      "recursos": {"id_recurso": cantidad, ...}\n'
        "    }\n"
        "  ],\n"
        '  "recurrencia": null\n'
        "}\n"
        "```\n\n"
        f"PERFIL DEL USUARIO:\n{perfil_txt}\n\n"
        f"RECURSOS DISPONIBLES (con sus IDs):\n{recursos_txt}\n\n"
        "Recuerda: cuando el plan esté cerrado, solo envía el JSON, sin más comentarios."
        "Todas las fechas deben ser futuras (a partir del día de hoy). Si no sabes la fecha actual, asume que hoy es 2026-06-24 y trabaja a partir de ahí."
    )

    messages = [{"role": "system", "content": system_prompt}]

    console.print(
        Panel.fit(
            "[bold cyan]Entrenador IA Profesional (Groq)[/bold cyan]",
            subtitle="Diseña tu plan de entrenamiento",
        )
    )
    console.print(
        "[dim]Escribe 'cancelar' en cualquier momento para salir sin guardar.[/dim]\n"
    )

    # Saludo inicial
    try:
        chat_completion = client.chat.completions.create(
            messages=messages,
            model="llama-3.3-70b-versatile",  # modelo gratuito y bueno
            temperature=0.8,
        )
        assistant_msg = chat_completion.choices[0].message.content or ""
        messages.append({"role": "assistant", "content": assistant_msg})
        console.print(
            Panel(Markdown(assistant_msg), title="Entrenador", border_style="green")
        )
    except Exception as e:
        console.print(f"[red]Error al conectar con Groq: {e}[/red]")
        return None

    # Bucle de conversación
    while True:
        user_input = Prompt.ask("\n[bold]Tú[/bold]").strip()
        if user_input.lower() == "cancelar":
            console.print("[yellow]Plan cancelado.[/yellow]")
            return None

        messages.append({"role": "user", "content": user_input})

        try:
            chat_completion = client.chat.completions.create(
                messages=messages,
                model="llama-3.3-70b-versatile",
                temperature=0.8,
            )
            assistant_msg = chat_completion.choices[0].message.content or ""
            messages.append({"role": "assistant", "content": assistant_msg})

            plan = _extraer_json_plan(assistant_msg)
            if plan and "sesiones" in plan:
                console.print(
                    Panel(
                        Markdown(assistant_msg),
                        title="Entrenador",
                        border_style="green",
                    )
                )
                return plan

            console.print(
                Panel(Markdown(assistant_msg), title="Entrenador", border_style="green")
            )

        except Exception as e:
            console.print(f"[red]Error durante la conversación: {e}[/red]")
            return None
