import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from datetime import datetime, timedelta
import threading
import calendar
import hashlib
import os

from database import crear_tablas, precargar_recursos, obtener_conexion
from sesiones import (
    crear_sesion_intento,
    buscar_sugerencias,
    confirmar_sugerencia,
    crear_grupo_recurrencia,
    _str_a_datetime,
    _datetime_a_str,
)
from entrenador_ia import (
    client as ia_client,
    _recursos_a_texto,
    _extraer_json_plan,
)

# ----------------------------------------------------------------------------
# Colores y estilos
# ----------------------------------------------------------------------------
BG_COLOR = "#f0f4f8"
HEADER_COLOR = "#2c3e50"
ACCENT_COLOR = "#3498db"
DANGER_COLOR = "#e74c3c"

fuente_titulo = ("Segoe UI", 12, "bold")
fuente_normal = ("Segoe UI", 10)


class GymApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Gimnasio App - Escritorio")
        self.geometry("900x650")
        self.configure(bg=BG_COLOR)
        self.style = ttk.Style()
        self.style.theme_use("clam")
        self._configurar_estilos()

        self.usuario_id: int | None = None
        self.usuario_nombre = ""

        crear_tablas()
        precargar_recursos()

        self.mostrar_login()

    def _configurar_estilos(self):
        self.style.configure(".", font=fuente_normal)
        self.style.configure("Title.TLabel", font=fuente_titulo, background=BG_COLOR)
        self.style.configure(
            "Header.TLabel",
            font=("Segoe UI", 14, "bold"),
            background=HEADER_COLOR,
            foreground="white",
        )
        self.style.configure("TNotebook.Tab", padding=[10, 5], font=fuente_normal)
        self.style.map("TNotebook.Tab", background=[("selected", ACCENT_COLOR)])
        self.style.configure("TButton", padding=6, font=fuente_normal)

    def limpiar_ventana(self):
        for widget in self.winfo_children():
            widget.destroy()

    # -------------------------------------------------------------------------
    #  Pantalla de Login / Registro
    # -------------------------------------------------------------------------
    def mostrar_login(self):
        self.limpiar_ventana()
        frame = tk.Frame(self, bg=BG_COLOR)
        frame.pack(expand=True, fill=tk.BOTH, padx=40, pady=40)

        tk.Label(
            frame,
            text="Gimnasio App",
            font=("Segoe UI", 22, "bold"),
            fg=HEADER_COLOR,
            bg=BG_COLOR,
        ).pack(pady=20)
        tk.Label(frame, text="Inicia sesión o regístrate", font=fuente_titulo, bg=BG_COLOR).pack(pady=10)

        # Formulario de login
        login_frame = tk.Frame(frame, bg=BG_COLOR)
        login_frame.pack(pady=20)

        tk.Label(login_frame, text="Usuario:", bg=BG_COLOR).grid(row=0, column=0, sticky="e", padx=5, pady=5)
        self.login_usuario = tk.Entry(login_frame, width=25)
        self.login_usuario.grid(row=0, column=1, pady=5)

        tk.Label(login_frame, text="Contraseña:", bg=BG_COLOR).grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.login_password = tk.Entry(login_frame, show="*", width=25)
        self.login_password.grid(row=1, column=1, pady=5)

        tk.Button(
            login_frame,
            text="Entrar",
            bg=ACCENT_COLOR,
            fg="white",
            width=20,
            command=self.hacer_login,
        ).grid(row=2, column=0, columnspan=2, pady=15)

        tk.Label(frame, text="¿No tienes cuenta?", bg=BG_COLOR).pack()
        tk.Button(
            frame,
            text="Registrarse",
            bg="white",
            fg=ACCENT_COLOR,
            command=self.mostrar_registro,
        ).pack(pady=10)

    def mostrar_registro(self):
        ventana = tk.Toplevel(self)
        ventana.title("Registro")
        ventana.geometry("400x500")
        ventana.configure(bg=BG_COLOR)
        ventana.grab_set()

        tk.Label(ventana, text="Nuevo Usuario", font=("Segoe UI", 16, "bold"), bg=BG_COLOR).pack(pady=10)

        campos = ["Usuario", "Contraseña", "Peso (kg)", "Edad"]
        entries = []
        for campo in campos:
            f = tk.Frame(ventana, bg=BG_COLOR)
            f.pack(pady=5, padx=20, fill=tk.X)
            tk.Label(f, text=campo + ":", bg=BG_COLOR, width=12, anchor="e").pack(side=tk.LEFT, padx=5)
            show = "*" if "Contraseña" in campo else ""
            e = tk.Entry(f, show=show)
            e.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=5)
            entries.append(e)

        sexo_var = tk.StringVar(value="M")
        tk.Label(ventana, text="Sexo:", bg=BG_COLOR).pack(pady=5)
        sexo_frame = tk.Frame(ventana, bg=BG_COLOR)
        sexo_frame.pack()
        for s in ["M", "F", "Otro"]:
            tk.Radiobutton(sexo_frame, text=s, variable=sexo_var, value=s, bg=BG_COLOR).pack(side=tk.LEFT, padx=5)

        nivel_var = tk.StringVar(value="sedentario")
        tk.Label(ventana, text="Nivel de actividad:", bg=BG_COLOR).pack(pady=5)
        niveles = ["sedentario", "ligero", "moderado", "activo", "muy_activo"]
        ttk.Combobox(ventana, textvariable=nivel_var, values=niveles, state="readonly").pack(pady=5)

        def registrar():
            nombre = entries[0].get().strip()
            password = entries[1].get().strip()
            try:
                peso = float(entries[2].get())
                edad = int(entries[3].get())
            except ValueError:
                messagebox.showerror("Error", "Peso y edad deben ser números", parent=ventana)
                return
            sexo = sexo_var.get()
            nivel = nivel_var.get()

            conn = obtener_conexion()
            cur = conn.cursor()
            cur.execute("SELECT id FROM usuarios WHERE nombre_usuario=?", (nombre,))
            if cur.fetchone():
                messagebox.showerror("Error", "Usuario ya existe", parent=ventana)
                conn.close()
                return

            salt = os.urandom(16).hex()
            hash_pw = hashlib.sha256((salt + password).encode()).hexdigest()
            cur.execute(
                "INSERT INTO usuarios (nombre_usuario,password_hash,salt,peso_kg,edad,sexo,nivel_actividad) VALUES (?,?,?,?,?,?,?)",
                (nombre, hash_pw, salt, peso, edad, sexo, nivel),
            )
            conn.commit()
            conn.close()
            messagebox.showinfo("Éxito", "Usuario registrado", parent=ventana)
            ventana.destroy()

        tk.Button(ventana, text="Crear cuenta", bg=ACCENT_COLOR, fg="white", command=registrar).pack(pady=20)

    def hacer_login(self):
        nombre = self.login_usuario.get().strip()
        password = self.login_password.get().strip()
        conn = obtener_conexion()
        cur = conn.cursor()
        cur.execute("SELECT id, password_hash, salt FROM usuarios WHERE nombre_usuario=?", (nombre,))
        row = cur.fetchone()
        if row:
            hash_calculado = hashlib.sha256((row["salt"] + password).encode()).hexdigest()
            if hash_calculado == row["password_hash"]:
                self.usuario_id = row["id"]
                self.usuario_nombre = nombre
                conn.close()
                self.mostrar_panel_principal()
                return
        conn.close()
        messagebox.showerror("Error", "Credenciales incorrectas")

    # -------------------------------------------------------------------------
    #  Panel principal con pestañas
    # -------------------------------------------------------------------------
    def mostrar_panel_principal(self):
        self.limpiar_ventana()

        # Barra superior
        header = tk.Frame(self, bg=HEADER_COLOR, height=50)
        header.pack(fill=tk.X)
        tk.Label(
            header,
            text=f"Bienvenido/a, {self.usuario_nombre}",
            fg="white",
            bg=HEADER_COLOR,
            font=("Segoe UI", 14, "bold"),
        ).pack(side=tk.LEFT, padx=20)
        tk.Button(
            header,
            text="Cerrar sesión",
            bg=DANGER_COLOR,
            fg="white",
            command=self.cerrar_sesion,
        ).pack(side=tk.RIGHT, padx=20, pady=8)

        # Notebook (pestañas)
        notebook = ttk.Notebook(self)
        notebook.pack(expand=True, fill=tk.BOTH, padx=20, pady=20)

        tab_sesiones = tk.Frame(notebook, bg=BG_COLOR)
        tab_crear = tk.Frame(notebook, bg=BG_COLOR)
        tab_ia = tk.Frame(notebook, bg=BG_COLOR)

        notebook.add(tab_sesiones, text="Mis Sesiones")
        notebook.add(tab_crear, text="Crear Sesión")
        notebook.add(tab_ia, text="Entrenador IA")

        self._construir_tab_sesiones(tab_sesiones)
        self._construir_tab_crear(tab_crear)
        self._construir_tab_ia(tab_ia)

    def cerrar_sesion(self):
        self.usuario_id = None
        self.mostrar_login()

    # -------------------------------------------------------------------------
    #  Tab "Mis Sesiones"
    # -------------------------------------------------------------------------
    def _construir_tab_sesiones(self, parent):
        # Sesiones normales
        tk.Label(parent, text="Sesiones Normales", font=fuente_titulo, bg=BG_COLOR).pack(anchor="w", pady=(10, 5))
        columnas = ("ID", "Fecha y hora", "Duración (min)", "Estado")
        self.tree_norm = ttk.Treeview(parent, columns=columnas, show="headings", height=5)
        for col in columnas:
            self.tree_norm.heading(col, text=col)
            self.tree_norm.column(col, width=120)
        self.tree_norm.pack(fill=tk.X, padx=20, pady=5)

        # Grupos recurrentes
        tk.Label(parent, text="Sesiones Recurrentes", font=fuente_titulo, bg=BG_COLOR).pack(anchor="w", pady=(20, 5))
        columnas_grupo = ("ID Grupo", "Frecuencia", "Día/Hora base", "Total sesiones")
        self.tree_grupos = ttk.Treeview(parent, columns=columnas_grupo, show="headings", height=4)
        for col in columnas_grupo:
            self.tree_grupos.heading(col, text=col)
            self.tree_grupos.column(col, width=120)
        self.tree_grupos.pack(fill=tk.X, padx=20, pady=5)
        self.tree_grupos.bind("<<TreeviewSelect>>", self._mostrar_detalle_grupo)

        # Detalle de un grupo (oculto inicialmente)
        self.tree_detalle = ttk.Treeview(
            parent, columns=("ID Sesión", "Fecha y hora", "Estado"), show="headings", height=0
        )
        self.tree_detalle.heading("ID Sesión", text="ID Sesión")
        self.tree_detalle.heading("Fecha y hora", text="Fecha y hora")
        self.tree_detalle.heading("Estado", text="Estado")
        self.tree_detalle.pack(fill=tk.X, padx=30, pady=5)
        self.tree_detalle.pack_forget()

        self._cargar_sesiones()

    def _cargar_sesiones(self):
        if not self.usuario_id:
            return
        conn = obtener_conexion()
        cur = conn.cursor()

        # Limpiar árboles
        for tree in (self.tree_norm, self.tree_grupos, self.tree_detalle):
            for row in tree.get_children():
                tree.delete(row)

        # Sesiones normales
        cur.execute(
            "SELECT id, fecha_hora, duracion_minutos, estado FROM sesiones WHERE usuario_id=? AND grupo_id IS NULL ORDER BY fecha_hora DESC",
            (self.usuario_id,),
        )
        for s in cur.fetchall():
            self.tree_norm.insert("", tk.END, values=(s["id"], s["fecha_hora"], s["duracion_minutos"], s["estado"]))

        # Grupos recurrentes
        cur.execute(
            """
            SELECT g.id, g.frecuencia, g.hora_base, COUNT(s.id) as total
            FROM grupos_recurrencia g
            LEFT JOIN sesiones s ON s.grupo_id = g.id
            WHERE g.usuario_id = ?
            GROUP BY g.id ORDER BY g.hora_base DESC
            """,
            (self.usuario_id,),
        )
        self.grupos_data = {}
        for g in cur.fetchall():
            dt = datetime.strptime(g["hora_base"], "%Y-%m-%d %H:%M")
            dia_sem = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"][dt.weekday()]
            dia_hora = f"{dia_sem} {dt.strftime('%H:%M')}"
            self.tree_grupos.insert("", tk.END, iid=str(g["id"]), values=(g["id"], g["frecuencia"], dia_hora, g["total"]))
            self.grupos_data[g["id"]] = g
        conn.close()

    def _mostrar_detalle_grupo(self, event):
        sel = self.tree_grupos.selection()
        if not sel:
            self.tree_detalle.pack_forget()
            return
        grupo_id = int(sel[0])
        conn = obtener_conexion()
        cur = conn.cursor()
        for row in self.tree_detalle.get_children():
            self.tree_detalle.delete(row)
        cur.execute(
            "SELECT id, fecha_hora, estado FROM sesiones WHERE grupo_id=? AND usuario_id=? ORDER BY fecha_hora",
            (grupo_id, self.usuario_id),
        )
        sesiones = cur.fetchall()
        for s in sesiones:
            self.tree_detalle.insert("", tk.END, values=(s["id"], s["fecha_hora"], s["estado"]))
        conn.close()
        if sesiones:
            self.tree_detalle.pack(fill=tk.X, padx=30, pady=5)
        else:
            self.tree_detalle.pack_forget()

    # -------------------------------------------------------------------------
    #  Tab "Crear Sesión"
    # -------------------------------------------------------------------------
    def _construir_tab_crear(self, parent):
        self.crear_frame = tk.Frame(parent, bg=BG_COLOR)
        self.crear_frame.pack(expand=True, fill=tk.BOTH, padx=20, pady=20)

        # Duración
        tk.Label(self.crear_frame, text="Duración (min):", bg=BG_COLOR).grid(row=0, column=0, sticky="e", padx=5, pady=5)
        self.duracion_var = tk.StringVar(value="60")
        tk.Entry(self.crear_frame, textvariable=self.duracion_var, width=10).grid(row=0, column=1, sticky="w")

        # Fecha y hora
        self.fecha_hora_str = tk.StringVar()
        tk.Label(self.crear_frame, text="Inicio:", bg=BG_COLOR).grid(row=1, column=0, sticky="e", padx=5, pady=5)
        tk.Entry(self.crear_frame, textvariable=self.fecha_hora_str, state="readonly", width=25).grid(row=1, column=1, sticky="w", padx=5)
        tk.Button(self.crear_frame, text="Seleccionar", command=self._seleccionar_fecha).grid(row=1, column=2, padx=5)

        # Recursos
        self.recursos_seleccionados = {}
        tk.Label(self.crear_frame, text="Recursos:", bg=BG_COLOR).grid(row=2, column=0, sticky="e", padx=5, pady=5)
        self.recursos_label = tk.Label(self.crear_frame, text="Ninguno seleccionado", bg=BG_COLOR, fg="gray")
        self.recursos_label.grid(row=2, column=1, sticky="w", padx=5)
        tk.Button(self.crear_frame, text="Elegir", command=self._seleccionar_recursos).grid(row=2, column=2, padx=5)

        # Crear sesión
        tk.Button(
            self.crear_frame,
            text="Crear Sesión",
            bg=ACCENT_COLOR,
            fg="white",
            command=self._crear_sesion_desde_gui,
        ).grid(row=3, column=0, columnspan=3, pady=20)

        self.msg_label = tk.Label(self.crear_frame, text="", bg=BG_COLOR, fg=DANGER_COLOR)
        self.msg_label.grid(row=4, column=0, columnspan=3)

    def _seleccionar_fecha(self):
        ventana = tk.Toplevel(self)
        ventana.title("Seleccionar fecha y hora")
        ventana.geometry("300x250")
        ventana.configure(bg=BG_COLOR)
        ventana.grab_set()

        ahora = datetime.now()
        tk.Label(ventana, text="Fecha y hora de inicio", font=fuente_titulo, bg=BG_COLOR).pack(pady=10)

        f = tk.Frame(ventana, bg=BG_COLOR)
        f.pack()

        tk.Label(f, text="Año:", bg=BG_COLOR).grid(row=0, column=0, sticky="e")
        anio_var = tk.IntVar(value=ahora.year)
        tk.Spinbox(f, from_=2024, to=2030, textvariable=anio_var, width=6).grid(row=0, column=1)

        tk.Label(f, text="Mes:", bg=BG_COLOR).grid(row=1, column=0, sticky="e")
        mes_var = tk.IntVar(value=ahora.month)
        tk.Spinbox(f, from_=1, to=12, textvariable=mes_var, width=6).grid(row=1, column=1)

        tk.Label(f, text="Día:", bg=BG_COLOR).grid(row=2, column=0, sticky="e")
        dia_var = tk.IntVar(value=ahora.day)
        tk.Spinbox(f, from_=1, to=31, textvariable=dia_var, width=6).grid(row=2, column=1)

        tk.Label(f, text="Hora:", bg=BG_COLOR).grid(row=3, column=0, sticky="e")
        hora_var = tk.IntVar(value=ahora.hour)
        tk.Spinbox(f, from_=0, to=23, textvariable=hora_var, width=6).grid(row=3, column=1)

        tk.Label(f, text="Minuto:", bg=BG_COLOR).grid(row=4, column=0, sticky="e")
        min_var = tk.IntVar(value=0)
        tk.Spinbox(f, from_=0, to=59, textvariable=min_var, width=6).grid(row=4, column=1)

        def confirmar():
            try:
                dt = datetime(anio_var.get(), mes_var.get(), dia_var.get(), hora_var.get(), min_var.get())
            except ValueError:
                messagebox.showerror("Error", "Fecha no válida", parent=ventana)
                return
            duracion = int(self.duracion_var.get())
            if dt < datetime.now():
                messagebox.showerror("Error", "Fecha en el pasado", parent=ventana)
                return
            if dt.hour < 5:
                messagebox.showerror("Error", "El gimnasio abre a las 5:00", parent=ventana)
                return
            fin = dt + timedelta(minutes=duracion)
            if fin.hour > 22 or (fin.hour == 22 and fin.minute > 0):
                messagebox.showerror("Error", "La sesión debe terminar antes de las 22:00", parent=ventana)
                return
            self.fecha_hora_str.set(dt.strftime("%Y-%m-%d %H:%M"))
            ventana.destroy()

        tk.Button(ventana, text="Aceptar", bg=ACCENT_COLOR, fg="white", command=confirmar).pack(pady=15)

    def _seleccionar_recursos(self):
        ventana = tk.Toplevel(self)
        ventana.title("Elegir recursos")
        ventana.geometry("500x400")
        ventana.configure(bg=BG_COLOR)
        ventana.grab_set()

        conn = obtener_conexion()
        cur = conn.cursor()
        cur.execute("SELECT id, nombre, cantidad_total FROM recursos")
        recursos = cur.fetchall()
        conn.close()

        canvas = tk.Canvas(ventana, bg=BG_COLOR)
        scroll = tk.Scrollbar(ventana, orient="vertical", command=canvas.yview)
        frame_rec = tk.Frame(canvas, bg=BG_COLOR)
        canvas.create_window((0, 0), window=frame_rec, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)

        entries = []
        for rec in recursos:
            fila = tk.Frame(frame_rec, bg=BG_COLOR)
            fila.pack(fill=tk.X, pady=2)
            tk.Label(
                fila,
                text=f"{rec['nombre']} (disp: {rec['cantidad_total']})",
                bg=BG_COLOR,
                width=30,
                anchor="w",
            ).pack(side=tk.LEFT)
            cant_var = tk.IntVar(value=0)
            tk.Spinbox(fila, from_=0, to=rec["cantidad_total"], textvariable=cant_var, width=5).pack(side=tk.RIGHT)
            entries.append((rec["id"], rec["nombre"], cant_var))

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

        def guardar():
            self.recursos_seleccionados.clear()
            for id_rec, nombre, var in entries:
                cantidad = var.get()
                if cantidad > 0:
                    self.recursos_seleccionados[id_rec] = cantidad
            texto = ", ".join(f"{nombre}({var.get()})" for _, nombre, var in entries if var.get() > 0) or "Ninguno"
            self.recursos_label.config(text=texto)
            ventana.destroy()

        tk.Button(ventana, text="Aceptar", bg=ACCENT_COLOR, fg="white", command=guardar).pack(pady=10)

    def _crear_sesion_desde_gui(self):
        duracion = int(self.duracion_var.get())
        fecha = self.fecha_hora_str.get()
        if not fecha:
            messagebox.showerror("Error", "Selecciona fecha y hora")
            return
        if not self.recursos_seleccionados:
            messagebox.showerror("Error", "Selecciona al menos un recurso")
            return

        exito, mensaje = crear_sesion_intento(self.usuario_id, fecha, duracion, self.recursos_seleccionados)
        if not exito:
            sugerencias = buscar_sugerencias(fecha, duracion, self.recursos_seleccionados)
            if sugerencias:
                self._mostrar_sugerencias(sugerencias, duracion, self.recursos_seleccionados)
            else:
                messagebox.showerror("Error", mensaje)
            return

        self._preguntar_recurrencia(fecha, duracion, self.recursos_seleccionados)
        messagebox.showinfo("Éxito", mensaje)
        self._cargar_sesiones()

    def _mostrar_sugerencias(self, sugerencias, duracion, recursos):
        ventana = tk.Toplevel(self)
        ventana.title("Sugerencias")
        ventana.geometry("600x400")
        ventana.configure(bg=BG_COLOR)
        ventana.grab_set()

        tk.Label(
            ventana,
            text="No hay disponibilidad en ese horario. Escoge una sugerencia:",
            font=fuente_titulo,
            bg=BG_COLOR,
        ).pack(pady=10)

        listbox = tk.Listbox(ventana, width=80, height=10)
        listbox.pack(padx=20, pady=10, fill=tk.BOTH, expand=True)

        for s in sugerencias:
            dt = _str_a_datetime(s)
            dia = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"][dt.weekday()]
            mes = [
                "enero", "febrero", "marzo", "abril", "mayo", "junio",
                "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
            ][dt.month - 1]
            texto = f"{dia}, {dt.day} de {mes} de {dt.year}, {dt.strftime('%H:%M')}"
            listbox.insert(tk.END, f"{s}  →  {texto}")

        def confirmar():
            sel = listbox.curselection()
            if not sel:
                messagebox.showerror("Error", "Selecciona una sugerencia")
                return
            sugerencia_str = sugerencias[sel[0]]
            exito, msg = confirmar_sugerencia(self.usuario_id, sugerencia_str, duracion, recursos)
            if exito:
                messagebox.showinfo("Éxito", msg)
                self._preguntar_recurrencia(sugerencia_str, duracion, recursos)
                self._cargar_sesiones()
            else:
                messagebox.showerror("Error", msg)
            ventana.destroy()

        tk.Button(ventana, text="Seleccionar", bg=ACCENT_COLOR, fg="white", command=confirmar).pack(pady=10)

    def _preguntar_recurrencia(self, fecha_hora, duracion, recursos):
        if not messagebox.askyesno("Recurrencia", "¿Deseas hacerla recurrente?"):
            return
        frecuencia = simpledialog.askstring("Frecuencia", "Elige: diaria, semanal, cada 2 semanas, mensual")
        if frecuencia not in ["diaria", "semanal", "cada 2 semanas", "mensual"]:
            messagebox.showwarning("No válida", "No se creó recurrencia")
            return
        rep = simpledialog.askinteger("Repeticiones", "Número de repeticiones adicionales", minvalue=1, maxvalue=52)
        if not rep:
            return

        grupo_id = crear_grupo_recurrencia(self.usuario_id, frecuencia, fecha_hora)
        conn = obtener_conexion()
        cur = conn.cursor()
        cur.execute(
            "UPDATE sesiones SET grupo_id=? WHERE usuario_id=? AND fecha_hora=? AND grupo_id IS NULL",
            (grupo_id, self.usuario_id, fecha_hora),
        )
        conn.commit()
        conn.close()

        dt_inicio = _str_a_datetime(fecha_hora)
        ocurrencias = []
        if frecuencia == "diaria":
            delta = timedelta(days=1)
            ocurrencias = [_datetime_a_str(dt_inicio + delta * i) for i in range(1, rep + 1)]
        elif frecuencia == "semanal":
            delta = timedelta(weeks=1)
            ocurrencias = [_datetime_a_str(dt_inicio + delta * i) for i in range(1, rep + 1)]
        elif frecuencia == "cada 2 semanas":
            delta = timedelta(weeks=2)
            ocurrencias = [_datetime_a_str(dt_inicio + delta * i) for i in range(1, rep + 1)]
        elif frecuencia == "mensual":
            for i in range(1, rep + 1):
                mes_total = dt_inicio.month - 1 + i
                año = dt_inicio.year + mes_total // 12
                mes = (mes_total % 12) + 1
                dia = min(dt_inicio.day, calendar.monthrange(año, mes)[1])
                ocurrencias.append(datetime(año, mes, dia, dt_inicio.hour, dt_inicio.minute).strftime("%Y-%m-%d %H:%M"))

        creadas = 0
        for fecha in ocurrencias:
            ok, _ = crear_sesion_intento(self.usuario_id, fecha, duracion, recursos, grupo_id)
            if ok:
                creadas += 1
        messagebox.showinfo("Recurrencia", f"Creadas {creadas} de {len(ocurrencias)} sesiones adicionales")

    # -------------------------------------------------------------------------
    #  Tab "Entrenador IA"
    # -------------------------------------------------------------------------
    def _construir_tab_ia(self, parent):
        self.ia_chat = tk.Text(parent, state=tk.DISABLED, wrap=tk.WORD, bg="white", font=fuente_normal)
        self.ia_chat.pack(expand=True, fill=tk.BOTH, padx=20, pady=10)

        entrada_frame = tk.Frame(parent, bg=BG_COLOR)
        entrada_frame.pack(fill=tk.X, padx=20, pady=10)
        self.ia_entry = tk.Entry(entrada_frame, font=fuente_normal)
        self.ia_entry.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 10))
        tk.Button(entrada_frame, text="Enviar", bg=ACCENT_COLOR, fg="white", command=self._enviar_mensaje_ia).pack(side=tk.RIGHT)

        self.ia_messages = []
        self._iniciar_chat_ia()

    def _iniciar_chat_ia(self):
        conn = obtener_conexion()
        cur = conn.cursor()
        cur.execute("SELECT peso_kg, edad, sexo, nivel_actividad FROM usuarios WHERE id=?", (self.usuario_id,))
        perfil = cur.fetchone()
        cur.execute("SELECT * FROM recursos")
        recursos = [dict(r) for r in cur.fetchall()]
        conn.close()

        perfil_txt = (
            f"Peso: {perfil['peso_kg']} kg\n"
            f"Edad: {perfil['edad']}\n"
            f"Sexo: {perfil['sexo']}\n"
            f"Nivel: {perfil['nivel_actividad']}"
        )
        recursos_txt = _recursos_a_texto(recursos)

        system_prompt = (
            "Eres un entrenador profesional. Ayuda al usuario a crear un plan de entrenamiento "
            "usando los recursos del gimnasio. Al final, entrega un JSON con sesiones.\n"
            f"PERFIL:\n{perfil_txt}\nRECURSOS:\n{recursos_txt}"
        )
        self.ia_messages = [{"role": "system", "content": system_prompt}]

        self._actualizar_chat("Entrenador está pensando...\n")
        threading.Thread(target=self._obtener_respuesta_inicial_ia, daemon=True).start()

    def _obtener_respuesta_inicial_ia(self):
        try:
            resp = ia_client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=self.ia_messages,  # type: ignore
                temperature=0.8,
            )
            msg = resp.choices[0].message.content or ""
            self.ia_messages.append({"role": "assistant", "content": msg})
            self._actualizar_chat(msg)
        except Exception as e:
            self._actualizar_chat(f"Error: {e}")

    def _enviar_mensaje_ia(self):
        texto = self.ia_entry.get().strip()
        if not texto:
            return
        self.ia_entry.delete(0, tk.END)
        self.ia_messages.append({"role": "user", "content": texto})
        self._actualizar_chat(f"Tú: {texto}\n")
        threading.Thread(target=self._procesar_respuesta_ia, daemon=True).start()

    def _procesar_respuesta_ia(self):
        try:
            resp = ia_client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=self.ia_messages,  # type: ignore
                temperature=0.8,
            )
            msg = resp.choices[0].message.content or ""
            self.ia_messages.append({"role": "assistant", "content": msg})
            self._actualizar_chat(msg)

            plan = _extraer_json_plan(msg)
            if plan and "sesiones" in plan:
                self.after(0, self._procesar_plan_ia, plan)
        except Exception as e:
            self._actualizar_chat(f"Error: {e}")

    def _actualizar_chat(self, mensaje: str):
        def update():
            self.ia_chat.config(state=tk.NORMAL)
            self.ia_chat.insert(tk.END, mensaje + "\n\n")
            self.ia_chat.see(tk.END)
            self.ia_chat.config(state=tk.DISABLED)
        self.after(0, update)

    def _procesar_plan_ia(self, plan):
        if not messagebox.askyesno("Plan detectado", "El entrenador propuso un plan. ¿Quieres crearlo?"):
            return

        sesiones = plan["sesiones"]
        recurrencia = plan.get("recurrencia")

        for s in sesiones:
            s["recursos"] = {int(k): v for k, v in s["recursos"].items()}

        grupo_id = None
        if recurrencia:
            if isinstance(recurrencia, str):
                frec = recurrencia
                rep = simpledialog.askinteger("Repeticiones", f"¿Cuántas repeticiones para '{frec}'?", minvalue=1, maxvalue=52)
                rep = rep or 0
            else:
                frec = recurrencia.get("frecuencia")
                rep = recurrencia.get("repeticiones", 0)
            if frec and rep:
                grupo_id = crear_grupo_recurrencia(self.usuario_id, frec, sesiones[0]["fecha_hora"])

        creadas = 0
        for i, s in enumerate(sesiones):
            ok, _ = crear_sesion_intento(
                self.usuario_id,
                s["fecha_hora"],
                s["duracion_minutos"],
                s["recursos"],
                grupo_id if i == 0 and grupo_id else None,
            )
            if ok:
                creadas += 1

        messagebox.showinfo("Resultado", f"Sesiones creadas: {creadas} de {len(sesiones)}")
        self._cargar_sesiones()


if __name__ == "__main__":
    app = GymApp()
    app.mainloop()