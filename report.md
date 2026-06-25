
# 🏋️ Gimnasio App – Sistema de Gestión de Sesiones de Entrenamiento con Asistente Inteligente

![Versión](https://img.shields.io/badge/versión-1.0.0-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-green)
![Estado](https://img.shields.io/badge/estado-estable-brightgreen)

> Aplicación de escritorio en Python para gestionar reservas de recursos en un gimnasio, con sugerencias automáticas de horarios y un entrenador virtual basado en IA (Groq).

---

## 📑 Índice

- [Resumen](#resumen)
- [Motivación y objetivos](#motivación-y-objetivos)
- [Diseño e implementación](#diseño-e-implementación)
  - [Arquitectura modular](#arquitectura-modular)
  - [Base de datos](#base-de-datos)
  - [Lógica de disponibilidad y sugerencias](#lógica-de-disponibilidad-y-sugerencias)
  - [Recurrencia](#recurrencia)
  - [Entrenador IA](#entrenador-ia)
  - [Interfaz de usuario](#interfaz-de-usuario)
- [Aprendizajes](#aprendizajes)
- [Instrucciones de uso](#instrucciones-de-uso)
  - [Requisitos](#requisitos)
  - [Ejecución](#ejecución)
  - [Flujo típico](#flujo-típico)
- [Dificultades encontradas y soluciones](#dificultades-encontradas-y-soluciones)
- [Conclusiones](#conclusiones)
- [Referencias](#referencias)

---

## Resumen

**Gimnasio App** es una aplicación de escritorio desarrollada en Python que permite gestionar sesiones de entrenamiento en un gimnasio. Los usuarios pueden registrarse, iniciar sesión y reservar recursos (mancuernas, máquinas, bancas, etc.) en franjas horarias concretas. El sistema verifica la disponibilidad en tiempo real y, en caso de conflicto, sugiere automáticamente horarios alternativos en un intervalo de ±7 días. Además, incluye un módulo de inteligencia artificial que actúa como entrenador personal: analiza el perfil del usuario y los recursos disponibles, y mediante una conversación en lenguaje natural diseña un plan de entrenamiento personalizado. La aplicación cuenta con dos interfaces: una gráfica (Tkinter) y otra de consola interactiva (Rich), ambas respaldadas por una base de datos SQLite. Este proyecto integra conceptos de programación estructurada, persistencia de datos, interfaces de usuario, consumo de APIs y control de versiones.

---

## Motivación y objetivos

El objetivo principal fue poner en práctica los conocimientos adquiridos en la asignatura Programación I: estructuras de control, funciones, manejo de archivos, persistencia en bases de datos y modularidad. Se eligió el dominio de un gimnasio porque presenta un problema realista de reserva de recursos limitados, con la complejidad añadida de solapamientos horarios y planificación periódica. Además, se buscó explorar la integración de servicios externos de inteligencia artificial para enriquecer la experiencia del usuario, adelantándose a tendencias actuales en el desarrollo de software. La meta era construir una herramienta funcional, extensible y con una experiencia de usuario cuidada, demostrando la capacidad de diseñar e implementar un sistema completo desde cero.

---

## Diseño e implementación

### Arquitectura modular

El código se organizó en módulos independientes, cada uno con una responsabilidad bien definida:

- **`database.py`** : maneja la conexión con SQLite, crea las tablas necesarias y precarga los recursos iniciales del gimnasio. También contiene índices para optimizar las consultas más frecuentes.
- **`auth.py`** : implementa el registro y la autenticación de usuarios. Las contraseñas se almacenan de forma segura utilizando el algoritmo SHA‑256 combinado con una sal aleatoria generada para cada usuario.
- **`sesiones.py`** : contiene la lógica central del negocio: verificación de disponibilidad, creación de sesiones, búsqueda inteligente de sugerencias y gestión de recurrencia.
- **`ui.py`** : funciones auxiliares para la interfaz de consola, como la tabla de recursos y el selector interactivo de recursos con Rich.
- **`entrenador_ia.py`** : cliente para la API de Groq y funciones para extraer el plan de entrenamiento en formato JSON desde la respuesta del modelo.
- **`main.py`** : interfaz gráfica de usuario desarrollada con Tkinter, organizada en pestañas.
- **`consola.py`** : versión alternativa de consola que utiliza Rich para paneles, tablas y prompts.

Esta separación permitió desarrollar, probar y modificar cada componente de forma aislada, y facilitó la reutilización de la lógica de negocio en ambas interfaces (gráfica y consola).

### Base de datos

Se diseñó un esquema relacional con cinco tablas:

1. **`usuarios`** : almacena el nombre de usuario, el hash de la contraseña, la sal, y los datos del perfil físico (peso, edad, sexo y nivel de actividad).
2. **`recursos`** : representa el equipamiento del gimnasio (nombre y cantidad total disponible).
3. **`sesiones`** : cada reserva realizada, con fecha y hora de inicio, duración en minutos, estado (siempre "confirmada" en esta versión), y una referencia opcional a un grupo de recurrencia.
4. **`recursos_sesion`** : tabla asociativa que relaciona una sesión con los recursos que utiliza y la cantidad exacta reservada de cada uno. Su clave primaria es compuesta (sesion_id, recurso_id) para evitar duplicados.
5. **`grupos_recurrencia`** : guarda la configuración de las sesiones recurrentes: frecuencia (diaria, semanal, etc.) y la fecha/hora base de la primera ocurrencia.

Se crearon índices sobre las columnas más utilizadas en las consultas: `fecha_hora` de la sesión, `usuario_id`, `recurso_id` y `grupo_id`. Estos índices aceleran notablemente las verificaciones de solapamiento, que son la operación más crítica del sistema.

### Lógica de disponibilidad y sugerencias

La verificación de disponibilidad se basa en detectar solapamientos temporales entre la nueva sesión y las ya existentes. Para cada recurso solicitado, se ejecuta una consulta SQL que suma las cantidades reservadas en las sesiones cuyo intervalo [fecha_hora, fecha_hora + duracion_minutos] se cruza con el intervalo de la nueva sesión. La condición de solapamiento utilizada es:

```sql
s.fecha_hora < fin_solicitada 
AND datetime(s.fecha_hora, '+' || s.duracion_minutos || ' minutes') > inicio_solicitada
```

Si la suma de lo ya reservado más la cantidad solicitada supera la cantidad total de ese recurso, se deniega la sesión.

Cuando no hay disponibilidad, en lugar de iterar sobre decenas de franjas horarias (lo que sería ineficiente), el algoritmo implementa una **búsqueda inteligente**. Identifica los recursos que causaron el conflicto, localiza las sesiones bloqueantes y calcula el instante exacto en que finaliza la reserva más restrictiva. Luego avanza hasta ese momento e intenta nuevamente. Este proceso se repite hacia adelante (hasta 7 días) y también hacia atrás, generando una lista de sugerencias ordenadas por cercanía a la hora original solicitada. Este enfoque redujo drásticamente la cantidad de comprobaciones y fue uno de los aspectos más gratificantes del desarrollo.

### Recurrencia

El sistema permite crear sesiones recurrentes con frecuencias diaria, semanal, cada dos semanas o mensual. Al activar la recurrencia, se crea un registro en la tabla `grupos_recurrencia` y se asocia un `grupo_id` tanto a la sesión ya creada como a las futuras ocurrencias generadas automáticamente. En la interfaz, las sesiones recurrentes se agrupan bajo un único encabezado que muestra la frecuencia y la hora base, evitando saturar la vista con decenas de entradas. El usuario puede desplegar las instancias de un grupo para ver todos los detalles.

### Entrenador IA

Se integró un asistente virtual utilizando la **API gratuita de Groq** con el modelo **LLaMA 3.3 70B**. Antes de la conversación, se construye un mensaje de sistema que incluye el perfil completo del usuario (peso, edad, sexo, nivel de actividad) y la lista de recursos del gimnasio con sus identificadores. El modelo recibe este contexto y entabla una conversación en lenguaje natural, haciendo preguntas sobre los objetivos del usuario, los días y horarios preferidos, y la duración deseada.

Cuando el usuario y el entrenador llegan a un acuerdo, el modelo debe responder con un objeto JSON que contiene las sesiones propuestas. Para ello se implementó un **extractor de JSON robusto**, capaz de encontrar tanto bloques de código delimitados por triple backtick como objetos JSON balanceados dentro del texto, ya que en ocasiones el modelo añadía comentarios antes o después del JSON. Una vez extraído el plan, la aplicación lo procesa y crea las sesiones automáticamente, incluyendo la posibilidad de recurrencia.

Esta funcionalidad fue la más desafiante del proyecto. Se enfrentaron problemas como el bloqueo regional de algunas APIs (DeepSeek no funcionó en Cuba), la gestión de créditos limitados y la necesidad de manejar respuestas semi‑estructuradas. Finalmente se optó por Groq, que ofreció buena disponibilidad y rendimiento.

### Interfaz de usuario

Se desarrollaron dos interfaces completamente funcionales:

1. **Consola interactiva con Rich** (`consola.py`): utiliza tablas, paneles y prompts para ofrecer una experiencia agradable en la terminal. Fue la primera versión implementada y sirvió como base para probar la lógica de negocio.

2. **Interfaz gráfica con Tkinter** (`main.py`): organizada en pestañas (Mis Sesiones, Crear Sesión, Entrenador IA). Incluye un selector de fecha con Spinboxes, un diálogo de selección de recursos con cantidades ajustables mediante controles numéricos, y un chat integrado para el entrenador IA. La comunicación con la API de Groq se realiza en hilos secundarios para evitar que la interfaz se congele.

Ambas versiones comparten los mismos módulos de lógica, lo que demuestra una clara separación entre la capa de presentación y la capa de negocio.

---

## Aprendizajes

Durante el desarrollo de este proyecto se adquirieron y reforzaron múltiples conocimientos:

- **Persistencia de datos con SQLite**: diseño de un esquema relacional normalizado, uso de claves foráneas, índices para optimizar consultas y transacciones para garantizar la integridad de los datos.
- **Algoritmos de disponibilidad temporal**: modelado de intervalos de tiempo y solapamientos mediante SQL, y optimización de la búsqueda de alternativas para evitar barridos innecesarios.
- **Consumo de APIs de inteligencia artificial**: manejo del cliente de Groq, diseño de prompts efectivos y procesamiento de respuestas semi‑estructuradas (extracción de JSON).
- **Interfaces gráficas con Tkinter**: disposición de widgets, manejo de eventos, diálogos modales y uso de hilos (`threading`) para tareas bloqueantes sin afectar la experiencia de usuario.
- **Buenas prácticas de programación**: modularización, nombres descriptivos, control de errores, separación de responsabilidades y uso de Git para el control de versiones con commits atómicos y mensajes claros.

---

## Instrucciones de uso

### Requisitos

- Python 3.10 o superior.
- Librerías externas: `rich` y `groq` (instalables con `pip install -r requirements.txt`).
- (Opcional) Clave API de Groq para el entrenador IA. El resto de la aplicación funciona sin conexión ni clave.

### Ejecución

- Interfaz gráfica (principal):
  ```bash
  python main.py
  ```
- Interfaz de consola (alternativa):
  ```bash
  python consola.py
  ```

### Flujo típico

1. Registrarse o iniciar sesión.
2. En la pestaña “Crear Sesión”, elegir duración, fecha/hora (con selector visual) y los recursos necesarios.
3. Si el horario está ocupado, aparecerá una ventana con sugerencias alternativas.
4. Opcionalmente, activar la recurrencia para repetir la sesión periódicamente.
5. Consultar las sesiones en la pestaña “Mis Sesiones”, donde se agrupan las normales y las recurrentes.
6. Usar la pestaña “Entrenador IA” para recibir un plan personalizado mediante una conversación con el asistente virtual.

---

## Dificultades encontradas y soluciones

- **Bloqueo de la GUI al llamar a la API**: inicialmente, la ventana se congelaba mientras se esperaba la respuesta de Groq. Se solucionó ejecutando las peticiones en hilos secundarios y actualizando la interfaz con el método `after()` de Tkinter.
- **Formato de fechas**: los usuarios podían introducir fechas inválidas o en el pasado. Se reemplazó la entrada de texto por un diálogo con Spinboxes y validación inmediata del horario del gimnasio (5:00 a 22:00).
- **Extracción del JSON del modelo**: el LLM a veces añadía texto introductorio. Se implementó un extractor que busca primero bloques de código y, si no, localiza el primer objeto JSON balanceado usando un contador de llaves.
- **Restricciones geográficas de APIs**: la API de DeepSeek no funcionó en Cuba por bloqueos regionales. Se migró a Groq, que operó sin problemas.
- **Manejo de concurrencia**: para evitar condiciones de carrera, las comprobaciones de disponibilidad y la inserción de la sesión se realizan dentro de una misma transacción.

---

## Conclusiones

Este proyecto ha sido una experiencia integral de desarrollo de software. Se integraron múltiples conceptos vistos en clase —estructuras de control, funciones, manejo de archivos y bases de datos— con otros aprendidos de forma autónoma, como el consumo de APIs de inteligencia artificial y la creación de interfaces gráficas. La aplicación resultante es funcional, extensible y demuestra la capacidad de construir un sistema completo, desde la capa de persistencia hasta la experiencia de usuario final. El uso de Git y GitHub permitió gestionar el versionado y facilitará la futura ampliación con nuevas funcionalidades.

---

## Referencias

- Documentación de Python: https://docs.python.org/3/
- Tkinter: https://docs.python.org/3/library/tkinter.html
- Rich: https://rich.readthedocs.io/
- Groq Cloud: https://console.groq.com/docs
- SQLite: https://www.sqlite.org/docs.html
