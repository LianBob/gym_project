# Proyecto de Programación 2025-2026: Gimnasio App

## Resumen

Gimnasio App es una aplicación de escritorio para gestionar sesiones de entrenamiento en un gimnasio. Permite a los usuarios registrarse, iniciar sesión, reservar máquinas y pesas en horarios específicos, y recibir sugerencias automáticas cuando hay conflictos de disponibilidad. Incluye un módulo de inteligencia artificial que actúa como entrenador personal, analizando el perfil del usuario y los recursos disponibles para diseñar planes de entrenamiento. Desarrollada en Python, con interfaz de consola interactiva (Rich) y una versión con GUI (Tkinter), utiliza SQLite como base de datos.

## Motivación y objetivos

El objetivo principal fue poner en práctica los conceptos de programación estructurada, manejo de bases de datos, interfaces de usuario y consumo de APIs. Quería crear una herramienta útil y realista, inspirada en sistemas de reserva de gimnasios, pero con un giro: que un asistente inteligente ayudara a planificar las rutinas.

## Diseño e implementación

### Arquitectura modular

El proyecto se dividió en módulos independientes para facilitar el mantenimiento y la escalabilidad:

- `database.py`: conexión a SQLite, creación de tablas e índices, precarga de datos.
- `auth.py`: registro e inicio de sesión con hash SHA-256 y salt.
- `sesiones.py`: lógica de disponibilidad, búsqueda inteligente de sugerencias, creación de sesiones y recurrencia.
- `ui.py`: funciones de interfaz con Rich para seleccionar recursos y mostrar tablas.
- `entrenador_ia.py`: cliente de Groq (modelo LLaMA 3.3) para conversar con el usuario y generar planes JSON.
- `main.py`: flujo principal de consola.
- `gui.py`: aplicación Tkinter con pestañas y diálogos.

### Base de datos

Se diseñaron cinco tablas: `usuarios`, `recursos`, `sesiones`, `recursos_sesion` y `grupos_recurrencia`. Se añadieron índices en las columnas más consultadas (fecha, usuario, recursos) para acelerar las consultas de solapamiento. La clave primaria de `recursos_sesion` es compuesta (sesión_id, recurso_id) para evitar duplicados.

### Lógica de disponibilidad

Para verificar si un recurso está libre en una franja horaria, se usa una consulta SQL que suma las cantidades reservadas en sesiones que se solapan con la nueva. El solapamiento se define como: `s.fecha_hora < fin_solicitada AND datetime(s.fecha_hora, '+' || s.duracion_minutos || ' minutes') > inicio_solicitada`. Si la suma de reservado más la cantidad solicitada supera el total, no hay disponibilidad.

Cuando no hay disponibilidad, en lugar de iterar sobre cientos de franjas, el algoritmo busca directamente la próxima sesión bloqueante: identifica los recursos que fallan, encuentra el final de la sesión que los bloquea más cercana, y avanza hasta ese momento. Este enfoque reduce drásticamente las comprobaciones y fue uno de los aspectos más interesantes del desarrollo.

### Recurrencia

Se permite crear sesiones recurrentes (diaria, semanal, cada 2 semanas, mensual). Se genera un grupo en la tabla `grupos_recurrencia` y se insertan las sesiones futuras con ese `grupo_id`. El listado agrupa las sesiones recurrentes mostrando la frecuencia y hora base, y permite desglosar las instancias.

### Entrenador IA

Se utiliza la API gratuita de Groq (modelo LLaMA 3.3 70B). El sistema envía el perfil del usuario y la lista de recursos del gimnasio como contexto. El modelo conversa con el usuario, hace preguntas sobre objetivos, frecuencia y duración, y al final devuelve un objeto JSON con las sesiones propuestas. Se implementó un extractor de JSON que busca tanto bloques de código como objetos balanceados en el texto, porque a veces el modelo añade comentarios adicionales.

Esta funcionalidad fue la más desafiante, porque hubo que manejar los problemas de conexión (restricciones geográficas, créditos agotados) y el parseo de respuestas variables. Se probaron DeepSeek y Groq, optando finalmente por Groq por su disponibilidad.

### Interfaz de usuario

Se desarrollaron dos versiones:

1. **Consola con Rich:** tablas, paneles y prompts interactivos que ofrecen una experiencia agradable en terminal.
2. **GUI con Tkinter:** ventanas, pestañas, selección de fecha con Spinboxes y un chat integrado para el entrenador IA. Se implementó un sistema de pestañas (Notebook) con tres secciones: Mis Sesiones, Crear Sesión y Entrenador IA.

Ambas versiones comparten la misma lógica de negocio, demostrando la separación entre presentación y modelo.

## Aprendizajes

- **Persistencia de datos:** diseñar un esquema relacional y manejar transacciones para evitar inconsistencias.
- **Algoritmos de disponibilidad:** cómo modelar el solapamiento de intervalos con SQL.
- **IA conversacional:** uso de APIs de LLM, importancia del prompt engineering y manejo de respuestas no estructuradas.
- **Interfaces gráficas con Tkinter:** organización de widgets, manejo de eventos y threading para no bloquear la UI al hacer peticiones a la API.
- **Buenas prácticas con Git:** commits atómicos, mensajes descriptivos, ramas para features.

## Instrucciones de uso

### Requisitos
- Python 3.10 o superior
- Librerías: `rich`, `groq` (instalar con `pip install -r requirements.txt`)
- Clave API de Groq (gratuita) para el entrenador IA

### Ejecución

**Versión consola:**
```bash
python main.py