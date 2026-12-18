import json
import os
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# --- AUTOINSTALACIÓN DE DEPENDENCIAS (PILLOW) ---
try:
  from PIL import Image, ImageDraw, ImageFont, ImageTk
except ImportError:
  Image = None
  ImageDraw = None
  ImageFont = None
  ImageTk = None


def verificar_e_instalar_dependencias():
  global Image, ImageDraw, ImageFont, ImageTk
  if Image is None or ImageTk is None:
    try:
      subprocess.run(
          [sys.executable, "-m", "pip", "install", "Pillow"],
          check=True,
          stdout=subprocess.PIPE,
          stderr=subprocess.PIPE,
      )
    except Exception:
      pass

  try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk
  except ImportError:
    Image = None
    ImageDraw = None
    ImageFont = None
    ImageTk = None


verificar_e_instalar_dependencias()


class GrampsGenealogiaApp:

  def __init__(self, root):
    self.root = root
    self.root.title("Árbol Genealógico - Gestor Profesional")
    self.root.state("zoomed")
    self.root.config(bg="#f4f6f9")

    self.familia = {}
    self.familias_conyugales = {}
    self.medios = {}

    self.contador_id = 1
    self.contador_fam_id = 1
    self.contador_medio_id = 1

    self.foto_referencia_actual = None
    self.imagen_arbol_temporal = None

    # --- ESTILOS GLOBALES MODERNOS ---
    estilo = ttk.Style()
    estilo.theme_use("clam")

    estilo.configure(".", font=("Segoe UI", 10), background="#f4f6f9")
    estilo.configure(
        "TButton",
        font=("Segoe UI", 9, "bold"),
        padding=6,
        background="#e2e8f0",
        borderwidth=1,
    )
    estilo.configure(
        "Heading.TLabel",
        font=("Segoe UI", 14, "bold"),
        foreground="#1e293b",
        background="#f4f6f9",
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
        label="📊 Generar Árbol Genealógico (Graphviz)",
        command=self.generar_arbol_graphviz,
    )

    menu_ayuda = tk.Menu(menu_barra, tearoff=0)
    menu_barra.add_cascade(label="Ayuda", menu=menu_ayuda)
    menu_ayuda.add_command(
        label="📖 Manual de Usuario", command=self.mostrar_manual_usuario
    )
    menu_ayuda.add_separator()
    menu_ayuda.add_command(label="Acerca de...", command=self.mostrar_acerca_de)

    # --- CONTENEDOR PRINCIPAL ---
    self.paned_main = ttk.PanedWindow(root, orient="horizontal")
    self.paned_main.pack(fill="both", expand=True, padx=10, pady=10)

    # 1. BARRA LATERAL IZQUIERDA
    self.frame_sidebar = tk.Frame(self.paned_main, bg="#1e293b", width=180)
    self.paned_main.add(self.frame_sidebar, weight=0)

    lbl_side_titulo = tk.Label(
        self.frame_sidebar,
        text="NAVEGACIÓN",
        bg="#1e293b",
        fg="#94a3b8",
        font=("Segoe UI", 9, "bold"),
    )
    lbl_side_titulo.pack(anchor="w", padx=15, pady=(15, 10))

    vistas = [
        ("👤 Personas", self.mostrar_vista_personas),
        ("🌳 Relaciones", self.mostrar_vista_relaciones),
        ("👨‍👩‍👧 Familias", self.mostrar_vista_familias),
        ("📊 Gráficos", self.generar_arbol_graphviz),
        ("📍 Lugares", self.mostrar_vista_lugares),
        ("📁 Medios", self.mostrar_vista_medios),
    ]

    for texto, comando in vistas:
      btn = tk.Button(
          self.frame_sidebar,
          text=texto,
          anchor="w",
          bg="#1e293b",
          fg="#f8fafc",
          activebackground="#334155",
          activeforeground="#ffffff",
          bd=0,
          font=("Segoe UI", 10),
          padx=15,
          pady=10,
          command=comando,
          cursor="hand2",
      )
      btn.pack(fill="x", pady=1)

    f_footer_sidebar = tk.Frame(self.frame_sidebar, bg="#1e293b")
    f_footer_sidebar.pack(side="bottom", fill="x", padx=15, pady=15)

    tk.Button(
        f_footer_sidebar,
        text="🚪 Salir",
        bg="#ef4444",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=6,
        command=root.quit,
        cursor="hand2",
    ).pack(fill="x", pady=(0, 10))

    lbl_ayuda_footer = tk.Label(
        f_footer_sidebar,
        text="Creado por\nEnrique Bao 2026",
        bg="#1e293b",
        fg="#94a3b8",
        font=("Segoe UI", 8),
        justify="left",
    )
    lbl_ayuda_footer.pack(anchor="w")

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

  def obtener_lugares_unicos(self):
    lugares_set = set()
    for d in self.familia.values():
      lugar = d.get("lugar", "").strip()
      if lugar and lugar.lower() not in ("(ninguno)", "ninguno", ""):
        lugares_set.add(lugar)
    return sorted(list(lugares_set))

  def sincronizar_todo_automaticamente(self):
    for pid, datos in self.familia.items():
      for cid in list(datos.get("conyuges", [])):
        if cid in self.familia:
          if pid not in self.familia[cid].setdefault("conyuges", []):
            self.familia[cid]["conyuges"].append(pid)

    for pid, datos in self.familia.items():
      for cid in datos.get("conyuges", []):
        if cid in self.familia:
          existe = False
          for fdat in self.familias_conyugales.values():
            if set(fdat["padres"]) == set([pid, cid]):
              existe = True
              break
          if not existe:
            fid = f"fam_{self.contador_fam_id}"
            self.contador_fam_id += 1
            self.familias_conyugales[fid] = {
                "padres": [pid, cid],
                "hijos": [],
            }

    for hid, hdat in self.familia.items():
      padres_h = hdat.get("padres", [])
      if padres_h:
        fam_encontrada = None
        for fid, fdat in self.familias_conyugales.items():
          if set(fdat["padres"]) == set(padres_h):
            fam_encontrada = fid
            break

        if fam_encontrada:
          if hid not in self.familias_conyugales[fam_encontrada]["hijos"]:
            self.familias_conyugales[fam_encontrada]["hijos"].append(hid)
        else:
          fid = f"fam_{self.contador_fam_id}"
          self.contador_fam_id += 1
          self.familias_conyugales[fid] = {
              "padres": padres_h,
              "hijos": [hid],
          }

  def mostrar_manual_usuario(self):
    top = tk.Toplevel(self.root)
    top.title("Manual de Usuario - Gestor Genealógico")
    top.geometry("650x550")
    top.config(bg="#f4f6f9")
    top.grab_set()

    ttk.Label(
        top, text="📖 Manual de Usuario y Guía Rápida", style="Heading.TLabel"
    ).pack(anchor="w", padx=20, pady=(15, 5))

    txt_frame = ttk.Frame(top, padding=10)
    txt_frame.pack(fill="both", expand=True, padx=10, pady=5)

    text_widget = tk.Text(
        txt_frame,
        wrap="word",
        font=("Segoe UI", 10),
        bg="#ffffff",
        fg="#1e293b",
        bd=1,
        relief="solid",
    )
    scroll_m = ttk.Scrollbar(
        txt_frame, orient="vertical", command=text_widget.yview
    )
    text_widget.config(yscrollcommand=scroll_m.set)

    text_widget.pack(side="left", fill="both", expand=True)
    scroll_m.pack(side="right", fill="y")

    contenido_manual = (
        "BIENVENIDO AL GESTOR GENEALÓGICO\n"
        "=====================================\n\n"
        "1. 👤 PERSONAS:\n"
        "• Añade registros biográficos pulsando en '➕ Añadir Persona'.\n"
        "• Introduce los datos personales, estado civil, fechas y lugar de"
        " nacimiento.\n"
        "• Todas las relaciones se actualizan automáticamente de forma global"
        " y bidireccional.\n\n"
        "2. 🌳 RELACIONES:\n"
        "• Permite seleccionar una persona activa para ver su núcleo familiar"
        " directo.\n\n"
        "3. 👨‍👩‍👧 FAMILIAS:\n"
        "• Administra las uniones conyugales y las familias de forma"
        " automatizada.\n\n"
        "4. 📊 GRÁFICOS (GRAPHVIZ):\n"
        "• Genera el árbol genealógico completo con líneas de unión limpias"
        " (sin flechas).\n"
        "• Te permite previsualizarlo y elegir exactamente dónde guardarlo.\n\n"
        "5. 📍 LUGARES:\n"
        "• Se alimenta automáticamente a partir de los lugares introducidos.\n\n"
        "6. 📁 MEDIOS:\n"
        "• Permite adjuntar archivos y documentos a las personas.\n\n"
        "7. 💾 ARCHIVO:\n"
        "• Guarda y carga todo tu proyecto genealógico en formato JSON."
    )

    text_widget.insert("1.0", contenido_manual)
    text_widget.config(state="disabled")

    tk.Button(
        top,
        text="Cerrar Manual",
        bg="#2563eb",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=15,
        pady=6,
        command=top.destroy,
        cursor="hand2",
    ).pack(pady=10)

  def mostrar_acerca_de(self):
    messagebox.showinfo(
        "Acerca de...",
        "Árbol Genealógico - Gestor Profesional\n\nDesarrollado por Enrique"
        " Bao\nVersión 3.1 (2026)",
    )

  # ==========================================
  # VISTA 1: PERSONAS
  # ==========================================
  def mostrar_vista_personas(self):
    self.sincronizar_todo_automaticamente()
    self.limpiar_panel_derecho()

    self.paned_vertical = ttk.PanedWindow(
        self.frame_contenido_principal, orient="vertical"
    )
    self.paned_vertical.pack(fill="both", expand=True)

    frame_tabla_contenedor = ttk.Frame(self.paned_vertical)
    self.paned_vertical.add(frame_tabla_contenedor, weight=3)

    frame_toolbar = ttk.Frame(frame_tabla_contenedor)
    frame_toolbar.pack(fill="x", padx=5, pady=8)

    tk.Button(
        frame_toolbar,
        text="➕ Añadir Persona",
        bg="#10b981",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=5,
        command=lambda: self.abrir_dialogo_persona(None),
        cursor="hand2",
    ).pack(side="left", padx=3)
    tk.Button(
        frame_toolbar,
        text="✏️ Editar",
        bg="#f59e0b",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=5,
        command=self.editar_seleccionado_persona,
        cursor="hand2",
    ).pack(side="left", padx=3)
    tk.Button(
        frame_toolbar,
        text="🗑 Eliminar",
        bg="#ef4444",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=5,
        command=self.eliminar_familiar,
        cursor="hand2",
    ).pack(side="left", padx=3)

    columnas = (
        "nombre",
        "sexo",
        "estado_civil",
        "padre",
        "madre",
        "nacimiento",
        "fallecimiento",
        "foto",
    )
    self.tree_familia = ttk.Treeview(
        frame_tabla_contenedor, columns=columnas, show="headings", height=12
    )

    self.tree_familia.heading("nombre", text="Nombre y Apellidos")
    self.tree_familia.heading("sexo", text="Sexo")
    self.tree_familia.heading("estado_civil", text="Estado Civil")
    self.tree_familia.heading("padre", text="Padre")
    self.tree_familia.heading("madre", text="Madre")
    self.tree_familia.heading("nacimiento", text="Nacimiento")
    self.tree_familia.heading("fallecimiento", text="Fallecimiento")
    self.tree_familia.heading("foto", text="Foto")

    self.tree_familia.column("nombre", width=200, anchor="w")
    self.tree_familia.column("sexo", width=80, anchor="center")
    self.tree_familia.column("estado_civil", width=100, anchor="center")
    self.tree_familia.column("padre", width=140, anchor="w")
    self.tree_familia.column("madre", width=140, anchor="w")
    self.tree_familia.column("nacimiento", width=90, anchor="center")
    self.tree_familia.column("fallecimiento", width=90, anchor="center")
    self.tree_familia.column("foto", width=60, anchor="center")

    self.tree_familia.pack(
        side="left", fill="both", expand=True, padx=5, pady=5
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
    self.notebook_inferior.add(self.tab_detalles, text="  Ficha Detallada  ")
    self.frame_det_layout = ttk.Frame(self.tab_detalles, padding=15)
    self.frame_det_layout.pack(fill="both", expand=True)

    self.lbl_foto_preview = tk.Label(
        self.frame_det_layout,
        text="Sin\nImagen",
        bg="#e2e8f0",
        fg="#64748b",
        font=("Segoe UI", 9, "bold"),
        width=16,
        height=7,
        relief="flat",
    )
    self.lbl_foto_preview.pack(
        side="left", padx=(0, 20), pady=5, anchor="n"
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

    self.actualizar_lista_visual_personas()

  def actualizar_lista_visual_personas(self):
    for item in self.tree_familia.get_children():
      self.tree_familia.delete(item)

    for id_p, datos in self.familia.items():
      padre_nombre = ""
      madre_nombre = ""
      for p_id in datos.get("padres", []):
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
      est_civil = datos.get("estado_civil", "Soltero/a")

      self.tree_familia.insert(
          "",
          tk.END,
          iid=id_p,
          values=(
              nombre_completo,
              datos["sexo"],
              est_civil,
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
    est_civil = datos.get("estado_civil", "Soltero/a")
    nac = datos.get("nacimiento", "Desconocido")
    fall = datos.get("fallecimiento", "Desconocido")
    lugar = datos.get("lugar", "No especificado")

    padres_nombres = []
    for p_id in datos.get("padres", []):
      if p_id in self.familia:
        padres_nombres.append(
            self.obtener_nombre_completo(self.familia[p_id])
        )
    str_padres = (
        ", ".join(padres_nombres) if padres_nombres else "No registrados"
    )

    conyuges_nombres = []
    for c_id in datos.get("conyuges", []):
      if c_id in self.familia:
        conyuges_nombres.append(
            self.obtener_nombre_completo(self.familia[c_id])
        )
    str_conyuges = (
        ", ".join(conyuges_nombres) if conyuges_nombres else "Ninguno"
    )

    texto_ficha = (
        f"👤  Ficha de: {nombre_completo}\n"
        f"⚥   Sexo: {sexo}  |  💍 Estado Civil: {est_civil}\n"
        f"💒  Cónyuge(s): {str_conyuges}\n"
        f"📅  Nacimiento: {nac}  |  Fallecimiento: {fall}\n"
        f"📍  Lugar de Nacimiento: {lugar}\n"
        f"👥  Progenitores: {str_padres}"
    )
    self.lbl_info_detalle.config(text=texto_ficha)

    ruta_f = datos.get("foto", "")
    if (
        ruta_f
        and os.path.exists(ruta_f)
        and Image is not None
        and ImageTk is not None
    ):
      try:
        img = Image.open(ruta_f)
        img.thumbnail((120, 130))
        self.foto_referencia_actual = ImageTk.PhotoImage(img)
        self.lbl_foto_preview.config(
            image=self.foto_referencia_actual,
            text="",
            bg="#ffffff",
            width=120,
            height=130,
        )
      except Exception:
        self.lbl_foto_preview.config(
            image="", text="Error\nImagen", bg="#e2e8f0", width=16, height=7
        )
        self.foto_referencia_actual = None
    else:
      self.lbl_foto_preview.config(
          image="", text="Sin\nImagen", bg="#e2e8f0", width=16, height=7
      )
      self.foto_referencia_actual = None

  # ==========================================
  # VISTA 2: RELACIONES
  # ==========================================
  def mostrar_vista_relaciones(self):
    self.sincronizar_todo_automaticamente()
    self.limpiar_panel_derecho()

    frame_rel = ttk.Frame(self.frame_contenido_principal, padding=15)
    frame_rel.pack(fill="both", expand=True)

    ttk.Label(
        frame_rel,
        text="Vista de Relaciones Activas",
        style="Heading.TLabel",
    ).pack(anchor="w", pady=(0, 15))

    f_selector = ttk.Frame(frame_rel)
    f_selector.pack(fill="x", pady=5)
    ttk.Label(f_selector, text="Persona Activa:").pack(
        side="left", padx=(0, 10)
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

    self.combo_pers_activa_val = tk.StringVar()
    self.combo_persona_activa.config(textvariable=self.combo_pers_activa_val)
    self.combo_persona_activa.bind("<<ComboboxSelected>>", al_cambiar_persona)

    if nombres_pers:
      self.combo_persona_activa.current(0)
      self.map_pid_actual = nombres_pers[0][0]
    else:
      self.map_pid_actual = None

    self.frame_info_rel = ttk.LabelFrame(
        frame_rel, text=" Núcleo Familiar Inmediato ", padding=20
    )
    self.frame_info_rel.pack(fill="both", expand=True, pady=15)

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
    for p_id in datos.get("padres", []):
      if p_id in self.familia:
        padres_str.append(self.obtener_nombre_completo(self.familia[p_id]))
    txt_padres = ", ".join(padres_str) if padres_str else "Ninguno registrado"

    hermanos_str = []
    mis_padres = set(datos.get("padres", []))
    if mis_padres:
      for otro_id, otro_dat in self.familia.items():
        if otro_id != pid:
          otros_padres = set(otro_dat.get("padres", []))
          if mis_padres.intersection(otros_padres):
            hermanos_str.append(self.obtener_nombre_completo(otro_dat))
    txt_hermanos = (
        ", ".join(hermanos_str) if hermanos_str else "Sin hermanos registrados"
    )

    parejas_str = []
    hijos_ids = set()

    for fid, fdat in self.familias_conyugales.items():
      if pid in fdat["padres"]:
        otra_pareja = [
            p for p in fdat["padres"] if p != pid and p in self.familia
        ]
        for op in otra_pareja:
          parejas_str.append(self.obtener_nombre_completo(self.familia[op]))
        for hid in fdat["hijos"]:
          if hid in self.familia:
            hijos_ids.add(hid)

    for hid, hdat in self.familia.items():
      if pid in hdat.get("padres", []):
        hijos_ids.add(hid)

    hijos_str = [
        self.obtener_nombre_completo(self.familia[hid])
        for hid in hijos_ids
        if hid in self.familia
    ]

    txt_parejas = (
        ", ".join(list(set(parejas_str)))
        if parejas_str
        else "Sin pareja registrada"
    )
    txt_hijos = ", ".join(hijos_str) if hijos_str else "Sin hijos registrados"

    texto = (
        f"👤  Persona Activa: {nombre_c} ({datos.get('sexo', '')})\n\n"
        f"⬆️  Padres: {txt_padres}\n\n"
        f"👫 Hermanos / Medio Hermanos: {txt_hermanos}\n\n"
        f"💍  Parejas / Cónyuges ({datos.get('estado_civil', 'Soltero/a')}):"
        f" {txt_parejas}\n\n"
        f"⬇️  Hijos: {txt_hijos}"
    )
    self.lbl_rel_contenido.config(text=texto)

  # ==========================================
  # VISTA 3: FAMILIAS
  # ==========================================
  def mostrar_vista_familias(self):
    self.sincronizar_todo_automaticamente()
    self.limpiar_panel_derecho()

    frame_fam = ttk.Frame(self.frame_contenido_principal, padding=15)
    frame_fam.pack(fill="both", expand=True)

    ttk.Label(
        frame_fam, text="Gestión de Familias y Núcleos", style="Heading.TLabel"
    ).pack(anchor="w", pady=(0, 10))

    f_toolbar = ttk.Frame(frame_fam)
    f_toolbar.pack(fill="x", pady=8)

    tk.Button(
        f_toolbar,
        text="➕ Crear Nueva Familia",
        bg="#2563eb",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=5,
        command=self.abrir_dialogo_crear_familia,
        cursor="hand2",
    ).pack(side="left")

    tk.Button(
        f_toolbar,
        text="🔍 Ver Ficha de Familia",
        bg="#0d9488",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=5,
        command=self.ver_ficha_familia_seleccionada,
        cursor="hand2",
    ).pack(side="left", padx=8)

    tk.Button(
        f_toolbar,
        text="🗑️ Eliminar Familia",
        bg="#ef4444",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=5,
        command=self.eliminar_familia_conyugal,
        cursor="hand2",
    ).pack(side="left", padx=0)

    columnas_f = (
        "fam_id",
        "progenitor1",
        "progenitor2",
        "hijos_count",
        "hermanos_lista",
    )
    self.tree_familias = ttk.Treeview(
        frame_fam, columns=columnas_f, show="headings", height=14
    )

    self.tree_familias.heading("fam_id", text="ID Familia")
    self.tree_familias.heading("progenitor1", text="Progenitor 1")
    self.tree_familias.heading("progenitor2", text="Progenitor 2")
    self.tree_familias.heading("hijos_count", text="Nº Hijos / Descendientes")
    self.tree_familias.heading("hermanos_lista", text="Hermanos en este Núcleo")

    self.tree_familias.column("fam_id", width=80, anchor="center")
    self.tree_familias.column("progenitor1", width=180, anchor="w")
    self.tree_familias.column("progenitor2", width=180, anchor="w")
    self.tree_familias.column("hijos_count", width=100, anchor="center")
    self.tree_familias.column("hermanos_lista", width=260, anchor="w")

    self.tree_familias.pack(
        side="left", fill="both", expand=True, padx=2, pady=5
    )
    self.tree_familias.bind(
        "<Double-1>", lambda e: self.ver_ficha_familia_seleccionada()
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

    self.sincronizar_todo_automaticamente()

    for fid, fdat in self.familias_conyugales.items():
      p_nombres = []
      for pid in fdat["padres"]:
        if pid in self.familia:
          p_nombres.append(self.obtener_nombre_completo(self.familia[pid]))

      p1 = p_nombres[0] if len(p_nombres) > 0 else "Desconocido"
      p2 = p_nombres[1] if len(p_nombres) > 1 else "(Ninguno)"

      hijos_ids_set = set(fdat.get("hijos", []))
      for hid, hdat in self.familia.items():
        if set(hdat.get("padres", [])) == set(fdat["padres"]):
          hijos_ids_set.add(hid)

      hijos_nombres = []
      for hid in hijos_ids_set:
        if hid in self.familia:
          hijos_nombres.append(self.obtener_nombre_completo(self.familia[hid]))

      h_count = str(len(hijos_nombres))
      str_hermanos = ", ".join(hijos_nombres) if hijos_nombres else "Ninguno"

      self.tree_familias.insert(
          "", tk.END, iid=fid, values=(fid, p1, p2, h_count, str_hermanos)
      )

  def ver_ficha_familia_seleccionada(self):
    seleccion = self.tree_familias.selection()
    if not seleccion:
      messagebox.showwarning(
          "Selección vacía", "Selecciona una familia de la tabla para ver sus datos."
      )
      return

    fid = seleccion[0]
    fdat = self.familias_conyugales.get(fid)
    if not fdat:
      return

    top = tk.Toplevel(self.root)
    top.title(f"Ficha del Núcleo Familiar - {fid}")
    top.geometry("500x420")
    top.config(bg="#f4f6f9")
    top.grab_set()

    ttk.Label(
        top, text=f"🏡 Datos de la Familia ({fid})", style="Heading.TLabel"
    ).pack(pady=(15, 10))

    frame_detalles = ttk.Frame(top, padding=20)
    frame_detalles.pack(fill="both", expand=True)

    progenitores_nombres = []
    for pid in fdat.get("padres", []):
      if pid in self.familia:
        p_info = self.familia[pid]
        progenitores_nombres.append(
            f"• {self.obtener_nombre_completo(p_info)} ({p_info.get('sexo', '')})"
        )
    str_progenitores = (
        "\n".join(progenitores_nombres)
        if progenitores_nombres
        else "Ninguno registrado"
    )

    hijos_ids_set = set(fdat.get("hijos", []))
    for hid, hdat in self.familia.items():
      if set(hdat.get("padres", [])) == set(fdat.get("padres", [])):
        hijos_ids_set.add(hid)

    hijos_detalles = []
    for hid in hijos_ids_set:
      if hid in self.familia:
        h_info = self.familia[hid]
        hijos_detalles.append(
            f"• {self.obtener_nombre_completo(h_info)} (Nac: {h_info.get('nacimiento', '??')})"
        )
    str_hijos = (
        "\n".join(hijos_detalles) if hijos_detalles else "Sin hijos registrados"
    )

    contenido_texto = (
        f"👨‍👩‍‍👦 PROGENITORES / CÓNYUGES:\n{str_progenitores}\n\n"
        f"👶 HIJOS / DESCENDIENTES EN ESTE NÚCLEO:\n{str_hijos}"
    )

    text_w = tk.Text(
        frame_detalles,
        wrap="word",
        font=("Segoe UI", 10),
        bg="#ffffff",
        fg="#1e293b",
        bd=1,
        relief="solid",
        padx=10,
        pady=10,
    )
    text_w.pack(fill="both", expand=True, pady=(0, 15))
    text_w.insert("1.0", contenido_texto)
    text_w.config(state="disabled")

    tk.Button(
        top,
        text="Cerrar",
        bg="#2563eb",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=20,
        pady=6,
        command=top.destroy,
        cursor="hand2",
    ).pack(pady=(0, 15))

  def abrir_dialogo_crear_familia(self):
    if len(self.familia) < 2:
      messagebox.showwarning(
          "Aviso",
          "Necesitas registrar al menos 2 personas para crear una familia.",
      )
      return

    top = tk.Toplevel(self.root)
    top.title("Crear Nueva Familia / Pareja")
    top.geometry("450x320")
    top.config(bg="#f4f6f9")
    top.grab_set()

    ttk.Label(top, text="Unión Conyugal", style="Heading.TLabel").pack(
        pady=(15, 5)
    )

    f_form = ttk.Frame(top, padding=20)
    f_form.pack(fill="both", expand=True)

    nombres_disp = [
        (pid, self.obtener_nombre_completo(d)) for pid, d in self.familia.items()
    ]

    ttk.Label(f_form, text="Progenitor 1:").pack(anchor="w")
    combo_p1 = ttk.Combobox(
        f_form, values=[n[1] for n in nombres_disp], state="readonly", width=40
    )
    combo_p1.pack(fill="x", pady=(2, 12))

    ttk.Label(f_form, text="Progenitor 2 (Opcional):").pack(anchor="w")
    combo_p2 = ttk.Combobox(
        f_form,
        values=["(Ninguno)"] + [n[1] for n in nombres_disp],
        state="readonly",
        width=40,
    )
    combo_p2.pack(fill="x", pady=(2, 15))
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

      if len(padres_sel) == 2:
        pA, pB = padres_sel[0], padres_sel[1]
        if pB not in self.familia[pA].setdefault("conyuges", []):
          self.familia[pA]["conyuges"].append(pB)
        if pA not in self.familia[pB].setdefault("conyuges", []):
          self.familia[pB]["conyuges"].append(pA)

      fid = f"fam_{self.contador_fam_id}"
      self.contador_fam_id += 1
      self.familias_conyugales[fid] = {"padres": padres_sel, "hijos": []}

      self.sincronizar_todo_automaticamente()
      self.actualizar_tabla_familias()
      top.destroy()
      messagebox.showinfo("Éxito", "Familia creada correctamente.")

    tk.Button(
        f_form,
        text="💾 Guardar Familia",
        bg="#2563eb",
        fg="white",
        font=("Segoe UI", 10, "bold"),
        relief="flat",
        pady=6,
        command=guardar_fam,
        cursor="hand2",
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
  # VISTA 4: LUGARES
  # ==========================================
  def mostrar_vista_lugares(self):
    self.limpiar_panel_derecho()

    paned_lugares = ttk.PanedWindow(
        self.frame_contenido_principal, orient="vertical"
    )
    paned_lugares.pack(fill="both", expand=True)

    frame_lug = ttk.Frame(paned_lugares, padding=10)
    paned_lugares.add(frame_lug, weight=3)

    ttk.Label(
        frame_lug,
        text="Lugares Registrados (Generados Automáticamente)",
        style="Heading.TLabel",
    ).pack(anchor="w", pady=(0, 5))

    ttk.Label(
        frame_lug,
        text=(
            "💡 Los lugares se añaden automáticamente al introducirlos en la"
            " ficha de cada persona."
        ),
        foreground="#64748b",
        font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(0, 10))

    columnas_l = ("lugar", "total_personas")
    self.tree_lugares = ttk.Treeview(
        frame_lug, columns=columnas_l, show="headings", height=12
    )

    self.tree_lugares.heading("lugar", text="Lugar / Localidad")
    self.tree_lugares.heading("total_personas", text="Personas Vinculadas")

    self.tree_lugares.column("lugar", width=350, anchor="w")
    self.tree_lugares.column("total_personas", width=180, anchor="center")

    self.tree_lugares.pack(
        side="left", fill="both", expand=True, padx=2, pady=5
    )
    self.tree_lugares.bind(
        "<<TreeviewSelect>>", lambda e: self.actualizar_relacion_lugar()
    )

    scroll_l = ttk.Scrollbar(
        frame_lug, orient="vertical", command=self.tree_lugares.yview
    )
    scroll_l.pack(side="right", fill="y")
    self.tree_lugares.config(yscrollcommand=scroll_l.set)

    self.frame_rel_lugar = ttk.LabelFrame(
        paned_lugares,
        text=" Personas asociadas a este Lugar ",
        padding=15,
    )
    paned_lugares.add(self.frame_rel_lugar, weight=2)

    self.lbl_info_lugar_rel = ttk.Label(
        self.frame_rel_lugar,
        text="Selecciona un lugar arriba para ver qué personas nacieron allí.",
        font=("Segoe UI", 10),
    )
    self.lbl_info_lugar_rel.pack(anchor="nw", fill="both", expand=True)

    self.actualizar_tabla_lugares()

  def actualizar_tabla_lugares(self):
    if not hasattr(self, "tree_lugares"):
      return
    for item in self.tree_lugares.get_children():
      self.tree_lugares.delete(item)

    lugares_unicos = self.obtener_lugares_unicos()
    for lugar in lugares_unicos:
      cuantos = sum(
          1 for d in self.familia.values() if d.get("lugar", "").strip() == lugar
      )
      self.tree_lugares.insert("", tk.END, iid=lugar, values=(lugar, cuantos))

  def actualizar_relacion_lugar(self):
    seleccion = self.tree_lugares.selection()
    if not seleccion:
      return
    lugar_seleccionado = seleccion[0]

    personas_asociadas = []
    for pid, pdat in self.familia.items():
      if pdat.get("lugar", "").strip() == lugar_seleccionado:
        personas_asociadas.append(
            f"• {self.obtener_nombre_completo(pdat)} (Nacimiento:"
            f" {pdat.get('nacimiento', 'Desconocido')})"
        )

    if personas_asociadas:
      texto = (
          f"📍 Lugar: {lugar_seleccionado}\n\nPersonas vinculadas a este"
          f" lugar:\n" + "\n".join(personas_asociadas)
      )
    else:
      texto = f"📍 Lugar: {lugar_seleccionado}\n\nNo hay personas asociadas actualmente."

    self.lbl_info_lugar_rel.config(text=texto)

  # ==========================================
  # VISTA 5: MEDIOS
  # ==========================================
  def mostrar_vista_medios(self):
    self.limpiar_panel_derecho()

    frame_med = ttk.Frame(self.frame_contenido_principal, padding=15)
    frame_med.pack(fill="both", expand=True)

    ttk.Label(
        frame_med, text="Gestión de Archivos y Medios", style="Heading.TLabel"
    ).pack(anchor="w", pady=(0, 10))

    f_toolbar = ttk.Frame(frame_med)
    f_toolbar.pack(fill="x", pady=8)

    tk.Button(
        f_toolbar,
        text="➕ Adjuntar Archivo",
        bg="#10b981",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=5,
        command=self.abrir_dialogo_medio,
        cursor="hand2",
    ).pack(side="left")

    tk.Button(
        f_toolbar,
        text="🗑️️ Eliminar Registro",
        bg="#ef4444",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=5,
        command=self.eliminar_medio,
        cursor="hand2",
    ).pack(side="left", padx=8)

    columnas_m = ("medio_id", "titulo", "persona_asociada", "ruta", "tipo")
    self.tree_medios = ttk.Treeview(
        frame_med, columns=columnas_m, show="headings", height=14
    )

    self.tree_medios.heading("medio_id", text="ID")
    self.tree_medios.heading("titulo", text="Título / Descripción")
    self.tree_medios.heading("persona_asociada", text="Persona Relacionada")
    self.tree_medios.heading("ruta", text="Ruta del Archivo")
    self.tree_medios.heading("tipo", text="Formato")

    self.tree_medios.column("medio_id", width=60, anchor="center")
    self.tree_medios.column("titulo", width=180, anchor="w")
    self.tree_medios.column("persona_asociada", width=180, anchor="w")
    self.tree_medios.column("ruta", width=260, anchor="w")
    self.tree_medios.column("tipo", width=80, anchor="center")

    self.tree_medios.pack(
        side="left", fill="both", expand=True, padx=2, pady=5
    )

    scroll_m = ttk.Scrollbar(
        frame_med, orient="vertical", command=self.tree_medios.yview
    )
    scroll_m.pack(side="right", fill="y")
    self.tree_medios.config(yscrollcommand=scroll_m.set)

    self.actualizar_tabla_medios()

  def actualizar_tabla_medios(self):
    if not hasattr(self, "tree_medios"):
      return
    for item in self.tree_medios.get_children():
      self.tree_medios.delete(item)

    for mid, mdat in self.medios.items():
      pid_rel = mdat.get("persona_id", "")
      nombre_persona = "Ninguna"
      if pid_rel in self.familia:
        nombre_persona = self.obtener_nombre_completo(self.familia[pid_rel])

      self.tree_medios.insert(
          "",
          tk.END,
          iid=mid,
          values=(
              mid,
              mdat.get("titulo", ""),
              nombre_persona,
              mdat.get("ruta", ""),
              mdat.get("tipo", ""),
          ),
      )

  def abrir_dialogo_medio(self):
    top = tk.Toplevel(self.root)
    top.title("Añadir Archivo Multimedia")
    top.geometry("450x320")
    top.config(bg="#f4f6f9")
    top.grab_set()

    ttk.Label(top, text="Registro de Medio", style="Heading.TLabel").pack(
        pady=(15, 5)
    )

    f_form = ttk.Frame(top, padding=20)
    f_form.pack(fill="both", expand=True)

    ttk.Label(f_form, text="Título o Descripción:").pack(anchor="w")
    txt_t = ttk.Entry(f_form, width=40)
    txt_t.pack(fill="x", pady=(2, 6))

    ttk.Label(f_form, text="Relacionar con Persona (Opcional):").pack(
        anchor="w"
    )
    nombres_pers = ["(Ninguna)"] + [
        (pid, self.obtener_nombre_completo(d)) for pid, d in self.familia.items()
    ]
    combo_pers_medio = ttk.Combobox(
        f_form,
        values=[n[1] if isinstance(n, tuple) else n for n in nombres_pers],
        state="readonly",
        width=38,
    )
    combo_pers_medio.pack(fill="x", pady=(2, 6))
    combo_pers_medio.set("(Ninguna)")

    ttk.Label(f_form, text="Archivo:").pack(anchor="w")
    f_arch = ttk.Frame(f_form)
    f_arch.pack(fill="x", pady=(2, 12))

    ruta_var = tk.StringVar()
    lbl_r = ttk.Label(
        f_arch, text="Ningún archivo seleccionado", foreground="#64748b"
    )
    lbl_r.pack(side="left", fill="x", expand=True)

    def buscar_archivo():
      archivo = filedialog.askopenfilename(
          title="Seleccionar Archivo",
          filetypes=[
              ("Todos los archivos", "*.*"),
              ("Imágenes", "*.png *.jpg *.jpeg"),
              ("Documentos", "*.pdf *.txt"),
          ],
      )
      if archivo:
        ruta_var.set(archivo)
        lbl_r.config(text=os.path.basename(archivo), foreground="#10b981")

    tk.Button(
        f_arch,
        text="📁 Explorar...",
        command=buscar_archivo,
        font=("Segoe UI", 8),
    ).pack(side="right")

    def guardar_medio():
      titulo = txt_t.get().strip()
      ruta = ruta_var.get()
      if not titulo or not ruta:
        messagebox.showwarning(
            "Aviso",
            "Completa el título y selecciona un archivo.",
            parent=top,
        )
        return

      selected_p_nom = combo_pers_medio.get()
      pid_relacionado = ""
      if selected_p_nom != "(Ninguna)":
        for pid, d in self.familia.items():
          if self.obtener_nombre_completo(d) == selected_p_nom:
            pid_relacionado = pid
            break

      mid = f"medio_{self.contador_medio_id}"
      self.contador_medio_id += 1
      ext = os.path.splitext(ruta)[1].upper().replace(".", "")
      self.medios[mid] = {
          "titulo": titulo,
          "ruta": ruta,
          "tipo": ext if ext else "GENERAL",
          "persona_id": pid_relacionado,
      }

      self.actualizar_tabla_medios()
      top.destroy()
      messagebox.showinfo("Éxito", "Medio añadido correctamente.")

    tk.Button(
        f_form,
        text="💾 Guardar Archivo",
        bg="#2563eb",
        fg="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        pady=5,
        command=guardar_medio,
        cursor="hand2",
    ).pack(fill="x")

  def eliminar_medio(self):
    seleccion = self.tree_medios.selection()
    if not seleccion:
      messagebox.showwarning(
          "Selección vacía", "Selecciona un medio de la tabla para eliminar."
      )
      return
    mid = seleccion[0]
    if messagebox.askyesno("Confirmar", "¿Eliminar este registro de medio?"):
      del self.medios[mid]
      self.actualizar_tabla_medios()

  # ==========================================
  # DIÁLOGO DE PERSONA
  # ==========================================
  def abrir_dialogo_persona(self, persona_id=None):
    top = tk.Toplevel(self.root)
    top.title(
        "Editar Persona" if persona_id else "Registrar Nueva Persona en la Base"
    )
    top.geometry("900x700")
    top.config(bg="#f4f6f9")
    top.grab_set()

    datos_actuales = self.familia.get(persona_id, {}) if persona_id else {}

    header_frame = tk.Frame(top, bg="#ffffff", height=50)
    header_frame.pack(side="top", fill="x")
    tk.Label(
        header_frame,
        text=(
            "✏️ Edición de Registro Biográfico"
            if persona_id
            else "➕ Registro de Nueva Persona"
        ),
        bg="#ffffff",
        fg="#1e293b",
        font=("Segoe UI", 12, "bold"),
    ).pack(anchor="w", padx=20, pady=12)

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

      conyuges_ids = []
      estado_civil_val = combo_estado.get()
      if estado_civil_val == "Casado/a":
        for c in combos_conyuges:
          c_nom = c.get()
          if c_nom and c_nom != "(Ninguno)":
            for pid, d in self.familia.items():
              if self.obtener_nombre_completo(d) == c_nom and pid != persona_id:
                conyuges_ids.append(pid)

      info = {
          "nombre": nombre,
          "apellido1": txt_ap1.get().strip(),
          "apellido2": txt_ap2.get().strip(),
          "sexo": combo_sexo.get(),
          "estado_civil": estado_civil_val,
          "conyuges": list(set(conyuges_ids)),
          "nacimiento": txt_nac.get().strip(),
          "fallecimiento": txt_fal.get().strip(),
          "lugar": txt_lugar.get().strip(),
          "foto": ruta_foto_var.get(),
          "padres": list(set(padres_ids)),
      }

      if persona_id:
        pid_final = persona_id
        conyuges_antiguos = self.familia.get(pid_final, {}).get("conyuges", [])
        for ca in conyuges_antiguos:
          if ca in self.familia and pid_final in self.familia[ca].get(
              "conyuges", []
          ):
            self.familia[ca]["conyuges"].remove(pid_final)

        for fdat in self.familias_conyugales.values():
          if pid_final in fdat["hijos"]:
            fdat["hijos"].remove(pid_final)
        self.familia[pid_final] = info
      else:
        pid_final = f"persona_{self.contador_id}"
        self.contador_id += 1
        self.familia[pid_final] = info

      self.sincronizar_todo_automaticamente()
      self.mostrar_vista_personas()
      top.destroy()
      messagebox.showinfo(
          "Éxito",
          "Registro guardado y relaciones sincronizadas automáticamente.",
          parent=self.root,
      )

    bottom_action_frame = tk.Frame(top, bg="#e2e8f0", height=60)
    bottom_action_frame.pack(side="bottom", fill="x")

    tk.Button(
        bottom_action_frame,
        text="💾 Guardar Cambios",
        bg="#2563eb",
        fg="white",
        font=("Segoe UI", 10, "bold"),
        relief="flat",
        padx=20,
        pady=8,
        command=guardar_datos,
        cursor="hand2",
    ).pack(side="right", padx=20, pady=10)

    canvas = tk.Canvas(top, bg="#f4f6f9", highlightthickness=0)
    scrollbar = ttk.Scrollbar(top, orient="vertical", command=canvas.yview)
    scrollable_frame = ttk.Frame(canvas, padding=15)

    scrollable_frame.bind(
        "<Configure>",
        lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
    )
    canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)

    canvas.pack(side="left", fill="both", expand=True, padx=10, pady=10)
    scrollbar.pack(side="right", fill="y", pady=10)

    main_container = ttk.Frame(scrollable_frame)
    main_container.pack(fill="both", expand=True)

    main_container.columnconfigure(0, weight=1, uniform="col")
    main_container.columnconfigure(1, weight=1, uniform="col")

    col_izq = ttk.Frame(main_container)
    col_izq.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

    col_der = ttk.Frame(main_container)
    col_der.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

    card_estilo = {"bg": "#ffffff", "bd": 1, "relief": "solid"}

    # TARJETA 1
    f_card1 = tk.Frame(col_izq, **card_estilo)
    f_card1.pack(fill="x", pady=(0, 12))
    f1_inner = ttk.Frame(f_card1, padding=14)
    f1_inner.pack(fill="both", expand=True)
    f1_inner.columnconfigure(1, weight=1)

    tk.Label(
        f1_inner,
        text="Información Personal",
        font=("Segoe UI", 10, "bold"),
        bg="#ffffff",
        fg="#2563eb",
    ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

    ttk.Label(f1_inner, text="Nombre:").grid(
        row=1, column=0, sticky="w", pady=6
    )
    txt_nombre = ttk.Entry(f1_inner, font=("Segoe UI", 9))
    txt_nombre.grid(row=1, column=1, sticky="ew", pady=6, padx=(10, 0))
    txt_nombre.insert(0, datos_actuales.get("nombre", ""))

    ttk.Label(f1_inner, text="1º Apellido:").grid(
        row=2, column=0, sticky="w", pady=6
    )
    txt_ap1 = ttk.Entry(f1_inner, font=("Segoe UI", 9))
    txt_ap1.grid(row=2, column=1, sticky="ew", pady=6, padx=(10, 0))
    txt_ap1.insert(0, datos_actuales.get("apellido1", ""))

    ttk.Label(f1_inner, text="2º Apellido:").grid(
        row=3, column=0, sticky="w", pady=6
    )
    txt_ap2 = ttk.Entry(f1_inner, font=("Segoe UI", 9))
    txt_ap2.grid(row=3, column=1, sticky="ew", pady=6, padx=(10, 0))
    txt_ap2.insert(0, datos_actuales.get("apellido2", ""))

    ttk.Label(f1_inner, text="Sexo:").grid(row=4, column=0, sticky="w", pady=6)
    combo_sexo = ttk.Combobox(
        f1_inner, values=["Hombre", "Mujer"], state="readonly"
    )
    combo_sexo.grid(row=4, column=1, sticky="ew", pady=6, padx=(10, 0))
    combo_sexo.set(datos_actuales.get("sexo", "Hombre"))

    # TARJETA 2
    f_card2 = tk.Frame(col_izq, **card_estilo)
    f_card2.pack(fill="x", pady=(0, 0))
    f2_inner = ttk.Frame(f_card2, padding=14)
    f2_inner.pack(fill="both", expand=True)

    tk.Label(
        f2_inner,
        text="Estado Civil y Conyugales",
        font=("Segoe UI", 10, "bold"),
        bg="#ffffff",
        fg="#2563eb",
    ).pack(anchor="w", pady=(0, 8))

    ttk.Label(f2_inner, text="Estado Civil:").pack(anchor="w", pady=(0, 2))
    combo_estado = ttk.Combobox(
        f2_inner,
        values=["Soltero/a", "Casado/a", "Otros"],
        state="readonly",
    )
    combo_estado.pack(fill="x", pady=(0, 10))
    combo_estado.set(datos_actuales.get("estado_civil", "Soltero/a"))

    frame_matrimonios_contenedor = ttk.Frame(f2_inner)
    frame_matrimonios_contenedor.pack(fill="x", expand=True)
    combos_conyuges = []

    def actualizar_campos_matrimonio(event=None):
      for w in frame_matrimonios_contenedor.winfo_children():
        w.destroy()
      combos_conyuges.clear()

      if combo_estado.get() == "Casado/a":
        ttk.Label(
            frame_matrimonios_contenedor, text="Número de Matrimonios:"
        ).pack(anchor="w", pady=(0, 2))
        spin_mat = ttk.Spinbox(
            frame_matrimonios_contenedor,
            from_=1,
            to=10,
            width=8,
            state="readonly",
        )
        spin_mat.pack(anchor="w", pady=(0, 8))

        matrimonios_previos = datos_actuales.get("conyuges", [])
        cant_inicial = (
            len(matrimonios_previos) if matrimonios_previos else 1
        )
        spin_mat.set(cant_inicial)

        frame_dinamico = ttk.Frame(frame_matrimonios_contenedor)
        frame_dinamico.pack(fill="x", expand=True)

        nombres_disponibles = ["(Ninguno)"] + [
            self.obtener_nombre_completo(d)
            for pid, d in self.familia.items()
            if pid != persona_id
        ]

        def reconstruir_combos(*args):
          for w in frame_dinamico.winfo_children():
            w.destroy()
          combos_conyuges.clear()

          try:
            num = int(spin_mat.get())
          except ValueError:
            num = 1

          for i in range(num):
            ttk.Label(
                frame_dinamico, text=f"Cónyuge #{i+1}:"
            ).pack(anchor="w", pady=(2, 1))
            c = ttk.Combobox(
                frame_dinamico,
                values=nombres_disponibles,
                state="readonly",
            )
            c.pack(fill="x", pady=(0, 6))
            c.set("(Ninguno)")

            if (
                i < len(matrimonios_previos)
                and matrimonios_previos[i] in self.familia
            ):
              c.set(
                  self.obtener_nombre_completo(
                      self.familia[matrimonios_previos[i]]
                  )
              )
            combos_conyuges.append(c)

        spin_mat.config(command=reconstruir_combos)
        spin_mat.bind(
            "<<Increment>>", lambda e: top.after(10, reconstruir_combos)
        )
        spin_mat.bind(
            "<<Decrement>>", lambda e: top.after(10, reconstruir_combos)
        )
        reconstruir_combos()

    combo_estado.bind("<<ComboboxSelected>>", actualizar_campos_matrimonio)
    actualizar_campos_matrimonio()

    # TARJETA 3
    f_card3 = tk.Frame(col_der, **card_estilo)
    f_card3.pack(fill="x", pady=(0, 12))
    f3_inner = ttk.Frame(f_card3, padding=14)
    f3_inner.pack(fill="both", expand=True)

    tk.Label(
        f3_inner,
        text="Fechas, Lugar y Fotografía",
        font=("Segoe UI", 10, "bold"),
        bg="#ffffff",
        fg="#2563eb",
    ).pack(anchor="w", pady=(0, 8))

    f_anos = ttk.Frame(f3_inner)
    f_anos.pack(fill="x", pady=(0, 8))
    f_anos.columnconfigure(0, weight=1, uniform="ano")
    f_anos.columnconfigure(1, weight=1, uniform="ano")

    f_n = ttk.Frame(f_anos)
    f_n.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
    ttk.Label(f_n, text="Nacimiento (Año):").pack(anchor="w", pady=(0, 2))
    txt_nac = ttk.Entry(f_n)
    txt_nac.pack(fill="x", expand=True)
    txt_nac.insert(0, datos_actuales.get("nacimiento", ""))

    f_f = ttk.Frame(f_anos)
    f_f.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
    ttk.Label(f_f, text="Fallecimiento (Año):").pack(anchor="w", pady=(0, 2))
    txt_fal = ttk.Entry(f_f)
    txt_fal.pack(fill="x", expand=True)
    txt_fal.insert(0, datos_actuales.get("fallecimiento", ""))

    ttk.Label(f3_inner, text="Lugar de Nacimiento:").pack(anchor="w", pady=(0, 2))
    txt_lugar = ttk.Entry(f3_inner, font=("Segoe UI", 9))
    txt_lugar.pack(fill="x", pady=(0, 10))
    txt_lugar.insert(0, datos_actuales.get("lugar", ""))

    ruta_foto_var = tk.StringVar(value=datos_actuales.get("foto", ""))
    ttk.Label(f3_inner, text="Fotografía:").pack(anchor="w", pady=(0, 2))
    f_foto = ttk.Frame(f3_inner)
    f_foto.pack(fill="x", pady=(0, 0))

    lbl_f_path = ttk.Label(
        f_foto,
        text=(
            os.path.basename(ruta_foto_var.get())
            if ruta_foto_var.get()
            else "Ninguna"
        ),
        foreground="#64748b",
    )
    lbl_f_path.pack(side="left", fill="x", expand=True)

    def buscar_foto():
      archivo = filedialog.askopenfilename(
          title="Seleccionar Fotografía",
          filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.gif")],
      )
      if archivo:
        ruta_foto_var.set(archivo)
        lbl_f_path.config(
            text=os.path.basename(archivo), foreground="#10b981"
        )

    tk.Button(
        f_foto,
        text="📁 Explorar...",
        command=buscar_foto,
        font=("Segoe UI", 8),
    ).pack(side="right")

    # TARJETA 4
    f_card4 = tk.Frame(col_der, **card_estilo)
    f_card4.pack(fill="x", pady=(0, 0))
    f4_inner = ttk.Frame(f_card4, padding=14)
    f4_inner.pack(fill="both", expand=True)

    tk.Label(
        f4_inner,
        text="Progenitores / Padres",
        font=("Segoe UI", 10, "bold"),
        bg="#ffffff",
        fg="#2563eb",
    ).pack(anchor="w", pady=(0, 8))

    nombres_disponibles_padres = ["(Ninguno)"] + [
        self.obtener_nombre_completo(d)
        for pid, d in self.familia.items()
        if pid != persona_id
    ]

    ttk.Label(f4_inner, text="Primer Progenitor:").pack(anchor="w", pady=(0, 2))
    combo_p1 = ttk.Combobox(
        f4_inner, values=nombres_disponibles_padres, state="readonly"
    )
    combo_p1.pack(fill="x", pady=(0, 8))
    combo_p1.set("(Ninguno)")

    ttk.Label(f4_inner, text="Segundo Progenitor:").pack(anchor="w", pady=(0, 2))
    combo_p2 = ttk.Combobox(
        f4_inner, values=nombres_disponibles_padres, state="readonly"
    )
    combo_p2.pack(fill="x", pady=(0, 0))
    combo_p2.set("(Ninguno)")

    if persona_id and datos_actuales.get("padres"):
      p_list = datos_actuales["padres"]
      if len(p_list) > 0 and p_list[0] in self.familia:
        combo_p1.set(self.obtener_nombre_completo(self.familia[p_list[0]]))
      if len(p_list) > 1 and p_list[1] in self.familia:
        combo_p2.set(self.obtener_nombre_completo(self.familia[p_list[1]]))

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
        if id_a_borrar in d.get("padres", [])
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
      self.sincronizar_todo_automaticamente()
      self.actualizar_lista_visual_personas()

  def guardar_archivo(self):
    if not self.familia and not self.medios:
      messagebox.showwarning("Vacío", "No hay registros para guardar.")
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
            "contador_medio_id": self.contador_medio_id,
            "familia": self.familia,
            "familias_conyugales": self.familias_conyugales,
            "medios": self.medios,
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
          self.contador_medio_id = contenido.get("contador_medio_id", 1)
          self.familia = contenido.get("familia", {})
          self.familias_conyugales = contenido.get("familias_conyugales", {})
          self.medios = contenido.get("medios", {})
        self.sincronizar_todo_automaticamente()
        self.mostrar_vista_personas()
        messagebox.showinfo("Éxito", "Proyecto cargado con éxito.")
      except Exception as e:
        messagebox.showerror("Error", f"No se pudo cargar: {e}")

  def generar_arbol_graphviz(self):
    if not self.familia:
      messagebox.showwarning(
          "Árbol vacío", "Añade al menos una persona para generar el gráfico."
      )
      return

    try:
      self.sincronizar_todo_automaticamente()

      # Construir código DOT optimizado para árbol genealógico (SIN FLECHAS)
      dot_lines = [
          "digraph ArbolGenealogico {",
          '    fontname="Segoe UI";',
          '    node [fontname="Segoe UI", shape=box, style="filled,rounded", margin=0.2];',
          '    edge [dir=none, color="#64748b", penwidth=1.5];',
          "    rankdir=TB;",
          "    node [fontsize=12];",
      ]

      # 1. Definir nodos con colores según sexo
      for pid, datos in self.familia.items():
        nombre = self.obtener_nombre_completo(datos)
        nac = datos.get("nacimiento", "????")
        fall = datos.get("fallecimiento", "")
        fechas = f"Nac: {nac}" + (f" - Fall: {fall}" if fall else "")
        sexo = datos.get("sexo", "Hombre")

        color_bg = "#e3f2fd" if sexo == "Hombre" else "#fce4ec"
        color_borde = "#90caf9" if sexo == "Hombre" else "#f48fb1"

        label_texto = f"{nombre}\\n{fechas}"
        dot_lines.append(
            f'    {pid} [label="{label_texto}", fillcolor="{color_bg}",'
            f' color="{color_borde}"];'
        )

      # 2. Conectar padres e hijos mediante líneas limpias sin flechas
      for hid, hdat in self.familia.items():
        padres = hdat.get("padres", [])
        for pid in padres:
          if pid in self.familia:
            dot_lines.append(f"    {pid} -> {hid};")

      dot_lines.append("}")
      dot_content = "\n".join(dot_lines)

      # Utilizar archivos temporales seguros del sistema operativo (Evita Permission Denied)
      temp_dir = tempfile.gettempdir()
      dot_path = os.path.join(temp_dir, "arbol_temp.dot")
      output_png = os.path.join(temp_dir, "arbol_temp.png")

      with open(dot_path, "w", encoding="utf-8") as f:
        f.write(dot_content)

      # Intentar compilar con graphviz (dot)
      resultado = subprocess.run(
          ["dot", "-Tpng", dot_path, "-o", output_png],
          stdout=subprocess.PIPE,
          stderr=subprocess.PIPE,
      )

      if resultado.returncode != 0:
        messagebox.showerror(
            "Graphviz no encontrado",
            "No se ha encontrado el ejecutable 'dot' de Graphviz en tu sistema."
            " Asegúrate de tener Graphviz instalado y añadido al PATH de"
            " Windows.",
        )
        return

      if os.path.exists(output_png):
        self.imagen_arbol_temporal = output_png
        self.mostrar_ventana_previsualizacion_graphviz(output_png)
      else:
        messagebox.showerror(
            "Error",
            "Graphviz no generó la imagen correctamente.",
        )

    except Exception as e:
      messagebox.showerror(
          "Error Graphviz",
          f"Ocurrió un error al procesar el árbol:\n{e}",
      )

  def mostrar_ventana_previsualizacion_graphviz(self, ruta_png):
    top = tk.Toplevel(self.root)
    top.title("Previsualización del Árbol Genealógico (Graphviz)")
    top.geometry("850x680")
    top.config(bg="#f4f6f9")
    top.grab_set()

    ttk.Label(
        top,
        text="📊 Árbol Genealógico Generado (Líneas Limpias / Sin Flechas)",
        style="Heading.TLabel",
    ).pack(pady=(15, 5))

    frame_preview = ttk.Frame(top, padding=10)
    frame_preview.pack(fill="both", expand=True, padx=15, pady=5)

    if Image is not None and ImageTk is not None:
      try:
        img_pil = Image.open(ruta_png)
        img_pil.thumbnail((780, 500))
        img_tk = ImageTk.PhotoImage(img_pil)

        lbl_img = tk.Label(
            frame_preview, image=img_tk, bg="#ffffff", bd=1, relief="solid"
        )
        lbl_img.image = img_tk
        lbl_img.pack(fill="both", expand=True)
      except Exception:
        ttk.Label(
            frame_preview, text="No se pudo cargar la vista previa gráfica."
        ).pack()

    f_acciones = ttk.Frame(top, padding=15)
    f_acciones.pack(fill="x", side="bottom")

    def guardar_imagen_disco():
      archivo = filedialog.asksaveasfilename(
          defaultextension=".png",
          filetypes=[("Imagen PNG", "*.png"), ("Imagen JPEG", "*.jpg")],
          title="Guardar Árbol Gráfico",
      )
      if archivo and self.imagen_arbol_temporal:
        try:
          with open(self.imagen_arbol_temporal, "rb") as src, open(
              archivo, "wb"
          ) as dst:
            dst.write(src.read())
          messagebox.showinfo(
              "Éxito",
              f"Árbol guardado correctamente en:\n{archivo}",
              parent=top,
          )
        except Exception as e:
          messagebox.showerror(
              "Error", f"No se pudo guardar la imagen: {e}", parent=top
          )

    tk.Button(
        f_acciones,
        text="💾 Guardar Imagen...",
        bg="#10b981",
        fg="white",
        font=("Segoe UI", 10, "bold"),
        relief="flat",
        padx=20,
        pady=8,
        command=guardar_imagen_disco,
        cursor="hand2",
    ).pack(side="right", padx=5)

    tk.Button(
        f_acciones,
        text="Cerrar",
        bg="#64748b",
        fg="white",
        font=("Segoe UI", 10, "bold"),
        relief="flat",
        padx=20,
        pady=8,
        command=top.destroy,
        cursor="hand2",
    ).pack(side="right", padx=5)


if __name__ == "__main__":
  root = tk.Tk()
  app = GrampsGenealogiaApp(root)
  root.mainloop()