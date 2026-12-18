import json
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# --- AUTOINSTALACIÓN SILENCIOSA DE GRAPHVIZ ---
try:
  import graphviz
except ImportError:
  graphviz = None


def verificar_e_instalar_graphviz():
  global graphviz

  # 1. Rutas estándar donde suele instalarse Graphviz en Windows
  rutas_posibles = [
      r"C:\Program Files\Graphviz\bin",
      r"C:\Program Files (x86)\Graphviz\bin",
      os.path.expanduser(r"~\AppData\Local\Programs\Graphviz\bin"),
  ]

  encontrado = False
  for r in rutas_posibles:
    if os.path.exists(r):
      os.environ["PATH"] += os.pathsep + r
      encontrado = True
      break

  # 2. Si no está en el sistema, intentamos instalarlo de forma desatendida
  if not encontrado:
    # Detectar si estamos ejecutando dentro del .exe compilado por PyInstaller o en modo script
    if hasattr(sys, "_MEIPASS"):
      ruta_instalador = os.path.join(
          sys._MEIPASS,
          "windows_10_cmake_Release_graphviz-install-16.1.0-win32.exe",
      )
    else:
      ruta_instalador = (
          "windows_10_cmake_Release_graphviz-install-16.1.0-win32.exe"
      )

    if os.path.exists(ruta_instalador):
      try:
        # Los instaladores basados en CMake/NSIS suelen aceptar /S para instalación silenciosa
        subprocess.run([ruta_instalador, "/S"], check=True)

        # Volver a verificar las rutas e integrarlas al PATH tras la instalación
        for r in rutas_posibles:
          if os.path.exists(r):
            os.environ["PATH"] += os.pathsep + r
            break
      except Exception:
        pass

  # 3. Reintentar importar graphviz por si se acaba de instalar o ya estaba accesible
  try:
    import graphviz
  except ImportError:
    graphviz = None


# Ejecutar la verificación e instalación antes de levantar la interfaz
verificar_e_instalar_graphviz()


class GrampsGenealogiaApp:

  def __init__(self, root):
    self.root = root
    self.root.title(
        "Árbol Genealógico - Enrique Bao 2026"
      
    )
    self.root.state("zoomed")
    self.root.config(bg="#f8f9fa")

    self.familia = {}  # Diccionario de personas
    self.familias_conyugales = {}  # Diccionario de familias/parejas
    self.contador_id = 1
    self.contador_fam_id = 1

    # --- ESTILOS GLOBALES ---
    estilo = ttk.Style()
    estilo.theme_use("clam")
    estilo.configure(
        "TButton", font=("Segoe UI", 9), padding=5, background="#e9ecef"
    )
    estilo.configure("TLabel", background="#f8f9fa", font=("Segoe UI", 9))
    estilo.configure(
        "Heading.TLabel",
        font=("Segoe UI", 11, "bold"),
        foreground="#212529",
        background="#f8f9fa",
    )

    # --- MENÚ SUPERIOR ---
    menu_barra = tk.Menu(root)
    root.config(menu=menu_barra)

    menu_archivo = tk.Menu(menu_barra, tearoff=0)
    menu_barra.add_cascade(label="Archivo", menu=menu_archivo)
    menu_archivo.add_command(
        label="💾 Guardar Proyecto...", command=self.guardar_archivo
    )
    menu_archivo.add_command(
        label="📂 Cargar Proyecto...", command=self.cargar_archivo
    )
    menu_archivo.add_separator()
    menu_archivo.add_command(label="Salir", command=root.quit)

    menu_herramientas = tk.Menu(menu_barra, tearoff=0)
    menu_barra.add_cascade(label="Herramientas", menu=menu_herramientas)
    menu_herramientas.add_command(
        label="🌳 Generar Árbol Gráfico (Graphviz)",
        command=self.generar_arbol_grafico,
    )

    # --- CONTENEDOR PRINCIPAL ---
    self.paned_main = ttk.PanedWindow(root, orient="horizontal")
    self.paned_main.pack(fill="both", expand=True, padx=5, pady=5)

    # 1. BARRA LATERAL IZQUIERDA
    self.frame_sidebar = tk.Frame(self.paned_main, bg="#212529", width=160)
    self.paned_main.add(self.frame_sidebar, weight=0)

    lbl_side_titulo = tk.Label(
        self.frame_sidebar,
        text="Vistas",
        bg="#212529",
        fg="#adb5bd",
        font=("Segoe UI", 10, "bold"),
    )
    lbl_side_titulo.pack(anchor="w", padx=10, pady=(10, 5))

    vistas = [
        ("👤 Personas", self.mostrar_vista_personas),
        ("🌳 Relaciones", self.mostrar_vista_relaciones),
        ("👨‍👩‍👧 Familias", self.mostrar_vista_familias),
        ("📊 Gráficos", self.generar_arbol_grafico),
        ("📍 Lugares", self.vista_no_disponible),
        ("📁 Medios / Fotos", self.vista_no_disponible),
    ]

    for texto, comando in vistas:
      btn = tk.Button(
          self.frame_sidebar,
          text=texto,
          anchor="w",
          bg="#212529",
          fg="#f8f9fa",
          activebackground="#343a40",
          activeforeground="#ffffff",
          bd=0,
          font=("Segoe UI", 9),
          padx=10,
          pady=8,
          command=comando,
          cursor="hand2",
      )
      btn.pack(fill="x", pady=1)

    # 2. PANEL DERECHO
    self.frame_contenido_principal = ttk.Frame(self.paned_main)
    self.paned_main.add(self.frame_contenido_principal, weight=4)

    self.mostrar_vista_personas()

  def limpiar_panel_derecho(self):
    for widget in self.frame_contenido_principal.winfo_children():
      widget.destroy()

  def obtener_nombre_completo(self, datos):
    partes = [
        datos.get("nombre", ""),
        datos.get("apellido1", ""),
        datos.get("apellido2", ""),
    ]
    return " ".join([p.strip() for p in partes if p and p.strip()])

  def vista_no_disponible(self):
    messagebox.showinfo(
        "Gramps Estilo", "Esta sección complementaria estará disponible pronto."
    )

  # ==========================================
  # VISTA 1: PERSONAS
  # ==========================================
  def mostrar_vista_personas(self):
    self.limpiar_panel_derecho()

    self.paned_vertical = ttk.PanedWindow(
        self.frame_contenido_principal, orient="vertical"
    )
    self.paned_vertical.pack(fill="both", expand=True)

    frame_tabla_contenedor = ttk.Frame(self.paned_vertical)
    self.paned_vertical.add(frame_tabla_contenedor, weight=3)

    frame_toolbar = ttk.Frame(frame_tabla_contenedor)
    frame_toolbar.pack(fill="x", padx=2, pady=2)

    tk.Button(
        frame_toolbar,
        text="➕ Añadir Persona",
        bg="#198754",
        fg="white",
        font=("Segoe UI", 8, "bold"),
        relief="flat",
        padx=8,
        command=lambda: self.abrir_dialogo_persona(None),
        cursor="hand2",
    ).pack(side="left", padx=2)
    tk.Button(
        frame_toolbar,
        text="✏️ Editar",
        bg="#ffc107",
        fg="black",
        font=("Segoe UI", 8, "bold"),
        relief="flat",
        padx=8,
        command=self.editar_seleccionado_persona,
        cursor="hand2",
    ).pack(side="left", padx=2)
    tk.Button(
        frame_toolbar,
        text="🗑️ Eliminar",
        bg="#dc3545",
        fg="white",
        font=("Segoe UI", 8, "bold"),
        relief="flat",
        padx=8,
        command=self.eliminar_familiar,
        cursor="hand2",
    ).pack(side="left", padx=2)

    columnas = (
        "nombre",
        "sexo",
        "padre",
        "madre",
        "nacimiento",
        "fallecimiento",
        "foto",
    )
    self.tree_familia = ttk.Treeview(
        frame_tabla_contenedor, columns=columnas, show="headings", height=10
    )

    self.tree_familia.heading("nombre", text="Nombre y Apellidos")
    self.tree_familia.heading("sexo", text="Sexo")
    self.tree_familia.heading("padre", text="Padre")
    self.tree_familia.heading("madre", text="Madre")
    self.tree_familia.heading("nacimiento", text="Nacimiento")
    self.tree_familia.heading("fallecimiento", text="Fallecimiento")
    self.tree_familia.heading("foto", text="Foto")

    self.tree_familia.column("nombre", width=200, anchor="w")
    self.tree_familia.column("sexo", width=80, anchor="center")
    self.tree_familia.column("padre", width=150, anchor="w")
    self.tree_familia.column("madre", width=150, anchor="w")
    self.tree_familia.column("nacimiento", width=80, anchor="center")
    self.tree_familia.column("fallecimiento", width=80, anchor="center")
    self.tree_familia.column("foto", width=50, anchor="center")

    self.tree_familia.pack(
        side="left", fill="both", expand=True, padx=2, pady=2
    )
    self.tree_familia.bind(
        "<<TreeviewSelect>>", lambda e: self.actualizar_pestanas_inferiores()
    )

    scroll_t = ttk.Scrollbar(
        frame_tabla_contenedor,
        orient="vertical",
        command=self.tree_familia.yview,
    )
    scroll_t.pack(side="right", fill="y")
    self.tree_familia.config(yscrollcommand=scroll_t.set)

    self.notebook_inferior = ttk.Notebook(self.paned_vertical)
    self.paned_vertical.add(self.notebook_inferior, weight=2)

    self.tab_detalles = ttk.Frame(self.notebook_inferior)
    self.notebook_inferior.add(self.tab_detalles, text="  Detalles  ")
    self.frame_det_layout = ttk.Frame(self.tab_detalles, padding=10)
    self.frame_det_layout.pack(fill="both", expand=True)

    self.lbl_foto_preview = tk.Label(
        self.frame_det_layout,
        text="Sin\nImagen",
        bg="#ced4da",
        fg="#495057",
        font=("Segoe UI", 9, "bold"),
        width=14,
        height=6,
        relief="groove",
    )
    self.lbl_foto_preview.pack(
        side="left", padx=(0, 15), pady=5, anchor="n"
    )

    self.lbl_info_detalle = ttk.Label(
        self.frame_det_layout,
        text=(
            "Selecciona un registro en la tabla superior para ver su ficha"
            " detallada."
        ),
        font=("Segoe UI", 10),
    )
    self.lbl_info_detalle.pack(side="left", fill="both", expand=True, anchor="n")

    self.tab_galeria = ttk.Frame(self.notebook_inferior)
    self.notebook_inferior.add(self.tab_galeria, text="  Galería  ")
    ttk.Label(
        self.tab_galeria,
        text="Archivos multimedia asociados aparecerán aquí.",
        padding=15,
    ).pack(anchor="nw")

    self.tab_eventos = ttk.Frame(self.notebook_inferior)
    self.notebook_inferior.add(self.tab_eventos, text="  Eventos  ")
    ttk.Label(
        self.tab_eventos, text="Historial de eventos vitales.", padding=15
    ).pack(anchor="nw")

    self.tab_hijos = ttk.Frame(self.notebook_inferior)
    self.notebook_inferior.add(self.tab_hijos, text="  Hijos  ")
    ttk.Label(
        self.tab_hijos, text="Relaciones filiales registradas.", padding=15
    ).pack(anchor="nw")

    self.actualizar_lista_visual_personas()

  def actualizar_lista_visual_personas(self):
    for item in self.tree_familia.get_children():
      self.tree_familia.delete(item)

    for id_p, datos in self.familia.items():
      padre_nombre = ""
      madre_nombre = ""
      for p_id in datos["padres"]:
        if p_id in self.familia:
          p_datos = self.familia[p_id]
          p_comp = self.obtener_nombre_completo(p_datos)
          if p_datos["sexo"] == "Hombre":
            padre_nombre = p_comp
          elif p_datos["sexo"] == "Mujer":
            madre_nombre = p_comp

      tiene_foto = (
          "Sí" if datos.get("foto") and os.path.exists(datos["foto"]) else "No"
      )
      nombre_completo = self.obtener_nombre_completo(datos)

      self.tree_familia.insert(
          "",
          tk.END,
          iid=id_p,
          values=(
              nombre_completo,
              datos["sexo"],
              padre_nombre,
              madre_nombre,
              datos["nacimiento"],
              datos["fallecimiento"],
              tiene_foto,
          ),
      )

  def actualizar_pestanas_inferiores(self):
    seleccion = self.tree_familia.selection()
    if not seleccion:
      return
    id_persona = seleccion[0]
    datos = self.familia[id_persona]

    nombre_completo = self.obtener_nombre_completo(datos)
    sexo = datos.get("sexo", "")
    nac = datos.get("nacimiento", "Desconocido")
    fall = datos.get("fallecimiento", "Desconocido")
    lugar = datos.get("lugar", "No especificado")

    padres_nombres = []
    for p_id in datos["padres"]:
      if p_id in self.familia:
        padres_nombres.append(
            self.obtener_nombre_completo(self.familia[p_id])
        )
    str_padres = (
        ", ".join(padres_nombres) if padres_nombres else "No registrados"
    )

    texto_ficha = (
        f"👤  Ficha de: {nombre_completo}\n"
        f"⚥   Sexo: {sexo}\n"
        f"📅  Nacimiento: {nac}  |  Fallecimiento: {fall}\n"
        f"📍  Lugar de Nacimiento: {lugar}\n"
        f"👥  Progenitores: {str_padres}"
    )
    self.lbl_info_detalle.config(text=texto_ficha)

    if datos.get("foto") and os.path.exists(datos["foto"]):
      self.lbl_foto_preview.config(text="[Foto\nCargada]", bg="#d1e7dd")
    else:
      self.lbl_foto_preview.config(text="Sin\nImagen", bg="#ced4da")

  # ==========================================
  # VISTA 2: RELACIONES
  # ==========================================
  def mostrar_vista_relaciones(self):
    self.limpiar_panel_derecho()

    frame_rel = ttk.Frame(self.frame_contenido_principal, padding=10)
    frame_rel.pack(fill="both", expand=True)

    ttk.Label(
        frame_rel,
        text="Vista de Relaciones Activas (Estilo Gramps)",
        style="Heading.TLabel",
    ).pack(anchor="w", pady=(0, 10))

    f_selector = ttk.Frame(frame_rel)
    f_selector.pack(fill="x", pady=5)
    ttk.Label(f_selector, text="Seleccionar Persona Activa:").pack(
        side="left", padx=(0, 5)
    )

    nombres_pers = [
        (pid, self.obtener_nombre_completo(d)) for pid, d in self.familia.items()
    ]
    self.combo_persona_activa = ttk.Combobox(
        f_selector,
        values=[n[1] for n in nombres_pers],
        state="readonly",
        width=40,
    )
    self.combo_persona_activa.pack(side="left", padx=5)

    def al_cambiar_persona(event):
      seleccion_txt = self.combo_pers_activa_val.get()
      for pid, d in self.familia.items():
        if self.obtener_nombre_completo(d) == seleccion_txt:
          self.cargar_datos_relacion(pid)
          break

    self.map_nombres_ids = {n[1]: n[0] for n in nombres_pers}
    self.combo_pers_activa_val = tk.StringVar()
    self.combo_persona_activa.config(textvariable=self.combo_pers_activa_val)
    self.combo_persona_activa.bind("<<ComboboxSelected>>", al_cambiar_persona)

    if nombres_pers:
      self.combo_persona_activa.current(0)
      self.map_pid_actual = nombres_pers[0][0]
    else:
      self.map_pid_actual = None

    self.frame_info_rel = ttk.LabelFrame(
        frame_rel, text=" Detalle de la Familia Inmediata ", padding=15
    )
    self.frame_info_rel.pack(fill="both", expand=True, pady=10)

    self.lbl_rel_contenido = ttk.Label(
        self.frame_info_rel,
        text="Selecciona una persona arriba para visualizar sus relaciones.",
        font=("Segoe UI", 10),
    )
    self.lbl_rel_contenido.pack(anchor="nw", fill="both", expand=True)

    if self.map_pid_actual:
      self.combo_pers_activa_val.set(
          self.obtener_nombre_completo(self.familia[self.map_pid_actual])
      )
      self.cargar_datos_relacion(self.map_pid_actual)

  def cargar_datos_relacion(self, pid):
    self.map_pid_actual = pid
    datos = self.familia[pid]
    nombre_c = self.obtener_nombre_completo(datos)

    padres_str = []
    for p_id in datos["padres"]:
      if p_id in self.familia:
        padres_str.append(self.obtener_nombre_completo(self.familia[p_id]))
    txt_padres = ", ".join(padres_str) if padres_str else "Ninguno registrado"

    parejas_str = []
    hijos_str = []
    for fid, fdat in self.familias_conyugales.items():
      if pid in fdat["padres"]:
        otra_pareja = [
            p for p in fdat["padres"] if p != pid and p in self.familia
        ]
        if otra_pareja:
          parejas_str.append(
              self.obtener_nombre_completo(self.familia[otra_pareja[0]])
          )
        for hid in fdat["hijos"]:
          if hid in self.familia:
            hijos_str.append(self.obtener_nombre_completo(self.familia[hid]))

    txt_parejas = (
        ", ".join(parejas_str) if parejas_str else "Sin pareja registrada"
    )
    txt_hijos = ", ".join(hijos_str) if hijos_str else "Sin hijos registrados"

    texto = (
        f"👤  Persona Activa: {nombre_c} ({datos.get('sexo', '')})\n\n"
        f"⬆️  Padres: {txt_padres}\n\n"
        f"💍  Parejas / Cónyuges: {txt_parejas}\n\n"
        f"⬇️  Hijos: {txt_hijos}"
    )
    self.lbl_rel_contenido.config(text=texto)

  # ==========================================
  # VISTA 3: FAMILIAS
  # ==========================================
  def mostrar_vista_familias(self):
    self.limpiar_panel_derecho()

    frame_fam = ttk.Frame(self.frame_contenido_principal, padding=10)
    frame_fam.pack(fill="both", expand=True)

    ttk.Label(
        frame_fam,
        text="Gestión de Familias y Parejas",
        style="Heading.TLabel",
    ).pack(anchor="w", pady=(0, 5))

    f_toolbar = ttk.Frame(frame_fam)
    f_toolbar.pack(fill="x", pady=5)

    tk.Button(
        f_toolbar,
        text="➕ Crear Nueva Familia (Pareja)",
        bg="#0d6efd",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        command=self.abrir_dialogo_crear_familia,
        cursor="hand2",
    ).pack(side="left")

    tk.Button(
        f_toolbar,
        text="🗑️ Eliminar Familia Seleccionada",
        bg="#dc3545",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        command=self.eliminar_familia_conyugal,
        cursor="hand2",
    ).pack(side="left", padx=5)

    columnas_f = ("fam_id", "progenitor1", "progenitor2", "hijos_count")
    self.tree_familias = ttk.Treeview(
        frame_fam, columns=columnas_f, show="headings", height=12
    )

    self.tree_familias.heading("fam_id", text="ID Familia")
    self.tree_familias.heading("progenitor1", text="Progenitor 1")
    self.tree_familias.heading("progenitor2", text="Progenitor 2")
    self.tree_familias.heading("hijos_count", text="Nº de Hijos")

    self.tree_familias.column("fam_id", width=80, anchor="center")
    self.tree_familias.column("progenitor1", width=220, anchor="w")
    self.tree_familias.column("progenitor2", width=220, anchor="w")
    self.tree_familias.column("hijos_count", width=90, anchor="center")

    self.tree_familias.pack(
        side="left", fill="both", expand=True, padx=2, pady=5
    )

    scroll_f = ttk.Scrollbar(
        frame_fam, orient="vertical", command=self.tree_familias.yview
    )
    scroll_f.pack(side="right", fill="y")
    self.tree_familias.config(yscrollcommand=scroll_f.set)

    self.actualizar_tabla_familias()

  def actualizar_tabla_familias(self):
    if not hasattr(self, "tree_familias"):
      return
    for item in self.tree_familias.get_children():
      self.tree_familias.delete(item)

    for fid, fdat in self.familias_conyugales.items():
      p_nombres = []
      for pid in fdat["padres"]:
        if pid in self.familia:
          p_nombres.append(self.obtener_nombre_completo(self.familia[pid]))

      p1 = p_nombres[0] if len(p_nombres) > 0 else "Desconocido"
      p2 = p_nombres[1] if len(p_nombres) > 1 else "(Ninguno)"
      h_count = str(len(fdat["hijos"]))

      self.tree_familias.insert(
          "", tk.END, iid=fid, values=(fid, p1, p2, h_count)
      )

  def abrir_dialogo_crear_familia(self):
    if len(self.familia) < 2:
      messagebox.showwarning(
          "Aviso",
          "Necesitas registrar al menos 2 personas para crear una familia.",
      )
      return

    top = tk.Toplevel(self.root)
    top.title("Crear Nueva Familia / Pareja")
    top.geometry("400x300")
    top.config(bg="#f8f9fa")
    top.grab_set()

    ttk.Label(top, text="Unión Conyugal", style="Heading.TLabel").pack(pady=10)

    f_form = ttk.Frame(top, padding=15)
    f_form.pack(fill="both", expand=True)

    nombres_disp = [
        (pid, self.obtener_nombre_completo(d)) for pid, d in self.familia.items()
    ]

    ttk.Label(f_form, text="Progenitor 1:").pack(anchor="w")
    combo_p1 = ttk.Combobox(
        f_form, values=[n[1] for n in nombres_disp], state="readonly"
    )
    combo_p1.pack(fill="x", pady=(0, 10))

    ttk.Label(f_form, text="Progenitor 2 (Opcional):").pack(anchor="w")
    combo_p2 = ttk.Combobox(
        f_form,
        values=["(Ninguno)"] + [n[1] for n in nombres_disp],
        state="readonly",
    )
    combo_p2.pack(fill="x", pady=(0, 10))
    combo_p2.set("(Ninguno)")

    def guardar_fam():
      n1 = combo_p1.get()
      n2 = combo_p2.get()
      if not n1:
        messagebox.showwarning("Aviso", "Selecciona al menos el Progenitor 1.")
        return

      padres_sel = []
      for pid, d in self.familia.items():
        comp = self.obtener_nombre_completo(d)
        if comp == n1 or (n2 != "(Ninguno)" and comp == n2):
          padres_sel.append(pid)

      if len(padres_sel) == 0:
        return

      fid = f"fam_{self.contador_fam_id}"
      self.contador_fam_id += 1

      self.familias_conyugales[fid] = {"padres": padres_sel, "hijos": []}

      self.actualizar_tabla_familias()
      top.destroy()
      messagebox.showinfo("Éxito", "Familia creada correctamente.")

    tk.Button(
        f_form,
        text="💾 Guardar Familia",
        bg="#0d6efd",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        command=guardar_fam,
    ).pack(fill="x", pady=10)

  def eliminar_familia_conyugal(self):
    seleccion = self.tree_familias.selection()
    if not seleccion:
      messagebox.showwarning(
          "Selección vacía", "Selecciona una familia de la tabla para eliminar."
      )
      return
    fid = seleccion[0]
    if messagebox.askyesno("Confirmar", "¿Eliminar esta familia conyugal?"):
      del self.familias_conyugales[fid]
      self.actualizar_tabla_familias()

  # ==========================================
  # DIÁLOGO DE PERSONA
  # ==========================================
  def abrir_dialogo_persona(self, persona_id=None):
    top = tk.Toplevel(self.root)
    top.title(
        "Editar Persona" if persona_id else "Añadir Nueva Persona a la Base"
    )
    top.geometry("450x520")
    top.config(bg="#f8f9fa")
    top.grab_set()

    datos_actuales = self.familia.get(persona_id, {}) if persona_id else {}

    ttk.Label(
        top,
        text=(
            "Modificar Datos Biográficos"
            if persona_id
            else "Registrar Nueva Persona"
        ),
        style="Heading.TLabel",
    ).pack(pady=10)

    frame_form = ttk.Frame(top, padding=15)
    frame_form.pack(fill="both", expand=True)

    ttk.Label(frame_form, text="Nombre:").pack(anchor="w")
    txt_nombre = ttk.Entry(frame_form, font=("Segoe UI", 9))
    txt_nombre.pack(fill="x", pady=(0, 5))
    txt_nombre.insert(0, datos_actuales.get("nombre", ""))

    ttk.Label(frame_form, text="Primer Apellido:").pack(anchor="w")
    txt_ap1 = ttk.Entry(frame_form, font=("Segoe UI", 9))
    txt_ap1.pack(fill="x", pady=(0, 5))
    txt_ap1.insert(0, datos_actuales.get("apellido1", ""))

    ttk.Label(frame_form, text="Segundo Apellido:").pack(anchor="w")
    txt_ap2 = ttk.Entry(frame_form, font=("Segoe UI", 9))
    txt_ap2.pack(fill="x", pady=(0, 5))
    txt_ap2.insert(0, datos_actuales.get("apellido2", ""))

    ttk.Label(frame_form, text="Sexo:").pack(anchor="w")
    combo_sexo = ttk.Combobox(
        frame_form, values=["Hombre", "Mujer"], state="readonly"
    )
    combo_sexo.pack(fill="x", pady=(0, 5))
    combo_sexo.set(datos_actuales.get("sexo", "Hombre"))

    f_anos = ttk.Frame(frame_form)
    f_anos.pack(fill="x", pady=(0, 5))

    f_n = ttk.Frame(f_anos)
    f_n.pack(side="left", fill="x", expand=True, padx=(0, 5))
    ttk.Label(f_n, text="Año Nacimiento:").pack(anchor="w")
    txt_nac = ttk.Entry(f_n)
    txt_nac.pack(fill="x")
    txt_nac.insert(0, datos_actuales.get("nacimiento", ""))

    f_f = ttk.Frame(f_anos)
    f_f.pack(side="right", fill="x", expand=True, padx=(5, 0))
    ttk.Label(f_f, text="Año Fallecimiento:").pack(anchor="w")
    txt_fal = ttk.Entry(f_f)
    txt_fal.pack(fill="x")
    txt_fal.insert(0, datos_actuales.get("fallecimiento", ""))

    ttk.Label(frame_form, text="Lugar de Nacimiento:").pack(anchor="w")
    txt_lugar = ttk.Entry(frame_form)
    txt_lugar.pack(fill="x", pady=(0, 5))
    txt_lugar.insert(0, datos_actuales.get("lugar", ""))

    ruta_foto_var = tk.StringVar(value=datos_actuales.get("foto", ""))
    ttk.Label(frame_form, text="Fotografía:").pack(anchor="w")
    f_foto = ttk.Frame(frame_form)
    f_foto.pack(fill="x", pady=(0, 5))

    lbl_f_path = ttk.Label(
        f_foto,
        text=(
            os.path.basename(ruta_foto_var.get())
            if ruta_foto_var.get()
            else "Ninguna"
        ),
        foreground="#6c757d",
    )
    lbl_f_path.pack(side="left", fill="x", expand=True)

    def buscar_foto():
      archivo = filedialog.askopenfilename(
          title="Seleccionar Foto",
          filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.gif")],
      )
      if archivo:
        ruta_foto_var.set(archivo)
        lbl_f_path.config(
            text=os.path.basename(archivo), foreground="#198754"
        )

    tk.Button(
        f_foto,
        text="📁 Explorar...",
        command=buscar_foto,
        font=("Segoe UI", 8),
    ).pack(side="right")

    nombres_disponibles = ["(Ninguno)"] + [
        self.obtener_nombre_completo(d)
        for pid, d in self.familia.items()
        if pid != persona_id
    ]

    ttk.Label(frame_form, text="Primer Progenitor:").pack(anchor="w")
    combo_p1 = ttk.Combobox(
        frame_form, values=nombres_disponibles, state="readonly"
    )
    combo_p1.pack(fill="x", pady=(0, 5))
    combo_p1.set("(Ninguno)")

    ttk.Label(frame_form, text="Segundo Progenitor:").pack(anchor="w")
    combo_p2 = ttk.Combobox(
        frame_form, values=nombres_disponibles, state="readonly"
    )
    combo_p2.pack(fill="x", pady=(0, 10))
    combo_p2.set("(Ninguno)")

    if persona_id and datos_actuales.get("padres"):
      p_list = datos_actuales["padres"]
      if len(p_list) > 0 and p_list[0] in self.familia:
        combo_p1.set(self.obtener_nombre_completo(self.familia[p_list[0]]))
      if len(p_list) > 1 and p_list[1] in self.familia:
        combo_p2.set(self.obtener_nombre_completo(self.familia[p_list[1]]))

    def guardar_datos():
      nombre = txt_nombre.get().strip()
      if not nombre:
        messagebox.showwarning(
            "Aviso", "El campo Nombre es obligatorio.", parent=top
        )
        return

      padres_ids = []
      p1_nom = combo_p1.get()
      p2_nom = combo_p2.get()
      for pid, d in self.familia.items():
        comp = self.obtener_nombre_completo(d)
        if (
            (comp == p1_nom and p1_nom != "(Ninguno)")
            or (comp == p2_nom and p2_nom != "(Ninguno)")
        ) and pid != persona_id:
          padres_ids.append(pid)

      info = {
          "nombre": nombre,
          "apellido1": txt_ap1.get().strip(),
          "apellido2": txt_ap2.get().strip(),
          "sexo": combo_sexo.get(),
          "nacimiento": txt_nac.get().strip(),
          "fallecimiento": txt_fal.get().strip(),
          "lugar": txt_lugar.get().strip(),
          "foto": ruta_foto_var.get(),
          "padres": list(set(padres_ids)),
      }

      if persona_id:
        pid_final = persona_id
        self.familia[pid_final] = info
      else:
        pid_final = f"persona_{self.contador_id}"
        self.contador_id += 1
        self.familia[pid_final] = info

      if padres_ids:
        familia_encontrada = None
        for fid, fdat in self.familias_conyugales.items():
          if set(fdat["padres"]) == set(padres_ids):
            familia_encontrada = fid
            break

        if familia_encontrada:
          if pid_final not in self.familias_conyugales[familia_encontrada]["hijos"]:
            self.familias_conyugales[familia_encontrada]["hijos"].append(
                pid_final
            )
        else:
          fid = f"fam_{self.contador_fam_id}"
          self.contador_fam_id += 1
          self.familias_conyugales[fid] = {
              "padres": padres_ids,
              "hijos": [pid_final],
          }

      self.mostrar_vista_personas()
      top.destroy()
      messagebox.showinfo(
          "Éxito", "Registro guardado correctamente.", parent=self.root
      )

    tk.Button(
        frame_form,
        text="💾 Guardar Cambios",
        bg="#0d6efd",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        command=guardar_datos,
        cursor="hand2",
    ).pack(fill="x", pady=5)

  def editar_seleccionado_persona(self):
    seleccion = self.tree_familia.selection()
    if not seleccion:
      messagebox.showwarning(
          "Selección vacía",
          "Por favor, selecciona una persona de la tabla para editar.",
      )
      return
    self.abrir_dialogo_persona(seleccion[0])

  def eliminar_familiar(self):
    seleccion = self.tree_familia.selection()
    if not seleccion:
      messagebox.showwarning(
          "Selección vacía",
          "Por favor, selecciona una persona de la tabla para eliminar.",
      )
      return

    id_a_borrar = seleccion[0]
    dependientes = [
        self.obtener_nombre_completo(d)
        for d in self.familia.values()
        if id_a_borrar in d["padres"]
    ]
    if dependientes:
      messagebox.showerror(
          "Imposible eliminar",
          f"No se puede eliminar a esta persona porque figura como progenitor"
          f" de: {', '.join(dependientes)}.",
      )
      return

    if messagebox.askyesno(
        "Confirmar",
        "¿Estás seguro de eliminar este registro familiar?",
        parent=self.root,
    ):
      for fdat in self.familias_conyugales.values():
        if id_a_borrar in fdat["padres"]:
          fdat["padres"].remove(id_a_borrar)
        if id_a_borrar in fdat["hijos"]:
          fdat["hijos"].remove(id_a_borrar)

      del self.familia[id_a_borrar]
      self.actualizar_lista_visual_personas()

  def guardar_archivo(self):
    if not self.familia:
      messagebox.showwarning("Vacío", "No hay registros familiares para guardar.")
      return

    archivo = filedialog.asksaveasfilename(
        defaultextension=".json",
        filetypes=[("Archivo JSON", "*.json")],
        title="Guardar Proyecto",
    )
    if archivo:
      try:
        data = {
            "contador_id": self.contador_id,
            "contador_fam_id": self.contador_fam_id,
            "familia": self.familia,
            "familias_conyugales": self.familias_conyugales,
        }
        with open(archivo, "w", encoding="utf-8") as f:
          json.dump(data, f, ensure_ascii=False, indent=4)
        messagebox.showinfo("Éxito", "Proyecto guardado con éxito.")
      except Exception as e:
        messagebox.showerror("Error", f"No se pudo guardar: {e}")

  def cargar_archivo(self):
    archivo = filedialog.askopenfilename(
        filetypes=[("Archivo JSON", "*.json")], title="Cargar Proyecto"
    )
    if archivo:
      try:
        with open(archivo, "r", encoding="utf-8") as f:
          contenido = json.load(f)
          self.contador_id = contenido.get("contador_id", 1)
          self.contador_fam_id = contenido.get("contador_fam_id", 1)
          self.familia = contenido.get("familia", {})
          self.familias_conyugales = contenido.get("familias_conyugales", {})
        self.mostrar_vista_personas()
        messagebox.showinfo("Éxito", "Proyecto cargado con éxito.")
      except Exception as e:
        messagebox.showerror("Error", f"No se pudo cargar: {e}")

  def generar_arbol_grafico(self):
    if not self.familia:
      messagebox.showwarning(
          "Árbol vacío", "Añade al menos una persona para generar el gráfico."
      )
      return

    if graphviz is None:
      messagebox.showerror(
          "Graphviz requerido",
          "La librería 'graphviz' no está disponible o instalada en el"
          " sistema.",
      )
      return

    try:
      dot = graphviz.Digraph(comment="Árbol Genealógico", format="png")
      dot.attr(rankdir="TB", size="12,12")

      for id_p, datos in self.familia.items():
        color_fondo = "#e3f2fd" if datos["sexo"] == "Hombre" else "#fce4ec"
        color_borde = "#90caf9" if datos["sexo"] == "Hombre" else "#f48fb1"
        nombre_c = self.obtener_nombre_completo(datos)
        etiqueta = (
            f"{nombre_c}\n({datos.get('nacimiento', '??')} -"
            f" {datos.get('fallecimiento', '')})"
        )

        kwargs = {
            "shape": "box",
            "style": "rounded,filled",
            "fillcolor": color_fondo,
            "color": color_borde,
            "fontname": "Segoe UI",
            "fontsize": "10",
        }
        if datos.get("foto") and os.path.exists(datos["foto"]):
          kwargs["image"] = datos["foto"]
          kwargs["labelloc"] = "b"

        dot.node(id_p, etiqueta, **kwargs)

      for id_p, datos in self.familia.items():
        for padre_id in datos["padres"]:
          dot.edge(padre_id, id_p, color="#6c757d", penwidth="1.5")

      escritorio = os.path.join(os.path.expanduser("~"), "Desktop")
      nombre_archivo = os.path.join(escritorio, "arbol_genealogico_gramps")
      dot.render(nombre_archivo, view=True)
      messagebox.showinfo(
          "Generado",
          "¡Árbol gráfico generado con éxito y abierto en tu Escritorio!",
      )
    except Exception as e:
      messagebox.showerror("Error", f"No se pudo compilar el gráfico: {e}")


if __name__ == "__main__":
  root = tk.Tk()
  app = GrampsGenealogiaApp(root)
  root.mainloop()