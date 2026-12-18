import json
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
  import graphviz
  # Forzar la ruta predeterminada de Graphviz en Windows por si el PATH falla
  if os.path.exists(r"C:\Program Files\Graphviz\bin"):
    os.environ["PATH"] += os.pathsep + r"C:\Program Files\Graphviz\bin"
  elif os.path.exists(r"C:\Program Files (x86)\Graphviz\bin"):
    os.environ["PATH"] += os.pathsep + r"C:\Program Files (x86)\Graphviz\bin"
except ImportError:
  graphviz = None


class ArbolGenealogicoApp:

  def __init__(self, root):
    self.root = root
    self.root.title("Generador de Árbol Genealógico Profesional")
    self.root.state("zoomed")
    self.root.config(bg="#f4f6f9")

    self.familia = {}
    self.contador_id = 1
    self.id_en_edicion = None

    # --- ESTILOS GLOBALES ---
    estilo = ttk.Style()
    estilo.theme_use("clam")
    estilo.configure(
        "TButton", font=("Arial", 10), padding=5, background="#e1e4e8"
    )
    estilo.configure("TLabel", background="#f4f6f9", font=("Arial", 10))
    estilo.configure(
        "Labelframe", background="#f4f6f9", font=("Arial", 11, "bold")
    )
    estilo.configure("Labelframe.Label", background="#f4f6f9", foreground="#1a73e8")

    # --- MENÚ SUPERIOR ---
    menu_barra = tk.Menu(root)
    root.config(menu=menu_barra)

    menu_archivo = tk.Menu(menu_barra, tearoff=0)
    menu_barra.add_cascade(label="Archivo", menu=menu_archivo)
    menu_archivo.add_command(
        label="💾 Guardar familia...", command=self.guardar_archivo
    )
    menu_archivo.add_command(
        label="📂 Cargar familia...", command=self.cargar_archivo
    )
    menu_archivo.add_separator()
    menu_archivo.add_command(label="Salir", command=root.quit)

    # --- TÍTULO ---
    titulo = tk.Label(
        root,
        text="Gestor de Árbol Genealógico Familiar",
        font=("Arial", 16, "bold"),
        bg="#f4f6f9",
        fg="#2c3e50",
    )
    titulo.pack(pady=10)

    # --- MARCO PRINCIPAL DE ENTRADA (2 Columnas) ---
    marco_entrada = ttk.LabelFrame(
        root, text=" Datos del Familiar ", padding=15
    )
    marco_entrada.pack(fill="x", padx=20, pady=5)

    # Columna Izquierda (Datos personales)
    frame_izq = ttk.Frame(marco_entrada)
    frame_izq.pack(side="left", fill="both", expand=True, padx=10)

    ttk.Label(frame_izq, text="Nombre:").pack(anchor="w", pady=(0, 2))
    self.txt_nombre = ttk.Entry(frame_izq, font=("Arial", 10))
    self.txt_nombre.pack(fill="x", pady=(0, 8))

    frame_apellidos = ttk.Frame(frame_izq)
    frame_apellidos.pack(fill="x", pady=(0, 8))

    f_ap1 = ttk.Frame(frame_apellidos)
    f_ap1.pack(side="left", fill="x", expand=True, padx=(0, 5))
    ttk.Label(f_ap1, text="Primer Apellido:").pack(anchor="w", pady=(0, 2))
    self.txt_ap1 = ttk.Entry(f_ap1, font=("Arial", 10))
    self.txt_ap1.pack(fill="x")

    f_ap2 = ttk.Frame(frame_apellidos)
    f_ap2.pack(side="right", fill="x", expand=True, padx=(5, 0))
    ttk.Label(f_ap2, text="Segundo Apellido:").pack(anchor="w", pady=(0, 2))
    self.txt_ap2 = ttk.Entry(f_ap2, font=("Arial", 10))
    self.txt_ap2.pack(fill="x")

    ttk.Label(frame_izq, text="Sexo:").pack(anchor="w", pady=(0, 2))
    self.combo_sexo = ttk.Combobox(
        frame_izq,
        values=["Hombre", "Mujer"],
        state="readonly",
        font=("Arial", 10),
    )
    self.combo_sexo.pack(fill="x", pady=(0, 8))
    self.combo_sexo.set("Hombre")

    # Columna Derecha (Fechas, lugar y foto)
    frame_der = ttk.Frame(marco_entrada)
    frame_der.pack(side="right", fill="both", expand=True, padx=10)

    frame_anos = ttk.Frame(frame_der)
    frame_anos.pack(fill="x", pady=(0, 8))

    f_nac = ttk.Frame(frame_anos)
    f_nac.pack(side="left", fill="x", expand=True, padx=(0, 5))
    ttk.Label(f_nac, text="Año Nacimiento:").pack(anchor="w", pady=(0, 2))
    self.txt_nacimiento = ttk.Entry(f_nac, font=("Arial", 10))
    self.txt_nacimiento.pack(fill="x")

    f_fal = ttk.Frame(frame_anos)
    f_fal.pack(side="right", fill="x", expand=True, padx=(5, 0))
    ttk.Label(f_fal, text="Año Fallecimiento:").pack(anchor="w", pady=(0, 2))
    self.txt_fallecimiento = ttk.Entry(f_fal, font=("Arial", 10))
    self.txt_fallecimiento.pack(fill="x")

    ttk.Label(frame_der, text="Lugar de Nacimiento:").pack(
        anchor="w", pady=(0, 2)
    )
    self.txt_lugar = ttk.Entry(frame_der, font=("Arial", 10))
    self.txt_lugar.pack(fill="x", pady=(0, 8))

    ttk.Label(frame_der, text="Fotografía (Opcional):").pack(
        anchor="w", pady=(0, 2)
    )
    frame_foto = ttk.Frame(frame_der)
    frame_foto.pack(fill="x", pady=(0, 8))

    self.lbl_ruta_foto = ttk.Label(
        frame_foto, text="Ninguna foto seleccionada", foreground="#7f8c8d"
    )
    self.lbl_ruta_foto.pack(side="left", fill="x", expand=True)

    btn_foto = tk.Button(
        frame_foto,
        text="📁 Buscar...",
        font=("Arial", 9),
        command=self.seleccionar_foto,
        cursor="hand2",
    )
    btn_foto.pack(side="right", padx=(5, 0))
    self.ruta_foto_actual = ""

    # Progenitores (Ocupan el ancho inferior del marco)
    frame_padres = ttk.Frame(marco_entrada)
    frame_padres.pack(fill="x", padx=10, pady=(5, 0))

    f_p1 = ttk.Frame(frame_padres)
    f_p1.pack(side="left", fill="x", expand=True, padx=(0, 5))
    ttk.Label(f_p1, text="Primer Progenitor:").pack(anchor="w", pady=(0, 2))
    self.combo_padre1 = ttk.Combobox(
        f_p1, state="disabled", font=("Arial", 10)
    )
    self.combo_padre1.pack(fill="x")

    f_p2 = ttk.Frame(frame_padres)
    f_p2.pack(side="right", fill="x", expand=True, padx=(5, 0))
    ttk.Label(f_p2, text="Segundo Progenitor:").pack(anchor="w", pady=(0, 2))
    self.combo_padre2 = ttk.Combobox(
        f_p2, state="disabled", font=("Arial", 10)
    )
    self.combo_padre2.pack(fill="x")

    self.btn_guardar_familiar = tk.Button(
        root,
        text="➕ Añadir Familiar a la Lista",
        bg="#27ae60",
        fg="white",
        font=("Arial", 10, "bold"),
        relief="flat",
        padx=15,
        pady=8,
        cursor="hand2",
        command=self.guardar_o_actualizar_familiar,
    )
    self.btn_guardar_familiar.pack(pady=8)

    # --- MARCO DE TABLA DE FAMILIARES (TREEVIEW) ---
    marco_lista = ttk.LabelFrame(
        root,
        text=(
            " Familiares Registrados (Haz doble clic para editar o seleccionar"
            " abajo) "
        ),
        padding=10,
    )
    marco_lista.pack(fill="both", expand=True, padx=20, pady=5)

    columnas = (
        "nombre",
        "padre",
        "madre",
        "nacimiento",
        "fallecimiento",
        "foto",
    )
    self.tree_familia = ttk.Treeview(
        marco_lista, columns=columnas, show="headings", height=8
    )

    self.tree_familia.heading("nombre", text="Nombre y Apellidos")
    self.tree_familia.heading("padre", text="Padre")
    self.tree_familia.heading("madre", text="Madre")
    self.tree_familia.heading("nacimiento", text="Año Nac.")
    self.tree_familia.heading("fallecimiento", text="Año Fall.")
    self.tree_familia.heading("foto", text="Foto")

    self.tree_familia.column("nombre", width=220, anchor="w")
    self.tree_familia.column("padre", width=180, anchor="w")
    self.tree_familia.column("madre", width=180, anchor="w")
    self.tree_familia.column("nacimiento", width=90, anchor="center")
    self.tree_familia.column("fallecimiento", width=90, anchor="center")
    self.tree_familia.column("foto", width=60, anchor="center")

    self.tree_familia.pack(side="left", fill="both", expand=True)
    self.tree_familia.bind(
        "<Double-1>", lambda event: self.cargar_en_formulario()
    )

    scrollbar = ttk.Scrollbar(
        marco_lista,
        orient="vertical",
        command=self.tree_familia.yview,
    )
    scrollbar.pack(side="right", fill="y")
    self.tree_familia.config(yscrollcommand=scrollbar.set)

    # --- BOTONES INFERIORES DE ACCIÓN ---
    marco_botones = tk.Frame(root, bg="#f4f6f9")
    marco_botones.pack(fill="x", padx=20, pady=12)

    btn_editar = tk.Button(
        marco_botones,
        text="✏️ Cargar para Editar",
        bg="#f39c12",
        fg="white",
        font=("Arial", 9, "bold"),
        relief="flat",
        padx=10,
        pady=6,
        cursor="hand2",
        command=self.cargar_en_formulario,
    )
    btn_editar.pack(side="left")

    btn_eliminar = tk.Button(
        marco_botones,
        text="🗑️ Eliminar",
        bg="#c0392b",
        fg="white",
        font=("Arial", 9, "bold"),
        relief="flat",
        padx=10,
        pady=6,
        cursor="hand2",
        command=self.eliminar_familiar,
    )
    btn_eliminar.pack(side="left", padx=8)

    btn_guardar_archivo = tk.Button(
        marco_botones,
        text="💾 Guardar Proyecto",
        bg="#2980b9",
        fg="white",
        font=("Arial", 9, "bold"),
        relief="flat",
        padx=10,
        pady=6,
        cursor="hand2",
        command=self.guardar_archivo,
    )
    btn_guardar_archivo.pack(side="left")

    btn_cargar_archivo = tk.Button(
        marco_botones,
        text="📂 Cargar Proyecto",
        bg="#8e44ad",
        fg="white",
        font=("Arial", 9, "bold"),
        relief="flat",
        padx=10,
        pady=6,
        cursor="hand2",
        command=self.cargar_archivo,
    )
    btn_cargar_archivo.pack(side="left", padx=8)

    btn_generar = tk.Button(
        marco_botones,
        text="🌳 Generar Árbol Gráfico",
        bg="#27ae60",
        fg="white",
        font=("Arial", 10, "bold"),
        relief="flat",
        padx=15,
        pady=6,
        cursor="hand2",
        command=self.generar_arbol_grafico,
    )
    btn_generar.pack(side="right")

    self.actualizar_comboboxes()

  def obtener_nombre_completo(self, datos):
    partes = [
        datos.get("nombre", ""),
        datos.get("apellido1", ""),
        datos.get("apellido2", ""),
    ]
    return " ".join([p.strip() for p in partes if p and p.strip()])

  def seleccionar_foto(self):
    archivo = filedialog.askopenfilename(
        title="Seleccionar Fotografía",
        filetypes=[
            ("Imágenes", "*.png *.jpg *.jpeg *.gif"),
            ("Todos los archivos", "*.*"),
        ],
    )
    if archivo:
      self.ruta_foto_actual = archivo
      nombre_corto = os.path.basename(archivo)
      self.lbl_ruta_foto.config(text=nombre_corto, foreground="#27ae60")

  def actualizar_comboboxes(self):
    if not self.familia:
      self.combo_padre1["values"] = []
      self.combo_padre2["values"] = []
      self.combo_padre1.set("")
      self.combo_padre2.set("")
      self.combo_padre1.config(state="disabled")
      self.combo_padre2.config(state="disabled")
    else:
      nombres = ["(Ninguno)"] + [
          self.obtener_nombre_completo(datos) for datos in self.familia.values()
      ]
      self.combo_padre1["values"] = nombres
      self.combo_padre2["values"] = nombres
      self.combo_padre1.config(state="readonly")
      self.combo_padre2.config(state="readonly")
      self.combo_padre1.set("(Ninguno)")
      self.combo_padre2.set("(Ninguno)")

  def actualizar_lista_visual(self):
    for item in self.tree_familia.get_children():
      self.tree_familia.delete(item)

    for id_p, datos in self.familia.items():
      padre_nombre = ""
      madre_nombre = ""

      for p_id in datos["padres"]:
        if p_id in self.familia:
          p_datos = self.familia[p_id]
          p_completo = self.obtener_nombre_completo(p_datos)
          if p_datos["sexo"] == "Hombre":
            padre_nombre = p_completo
          elif p_datos["sexo"] == "Mujer":
            madre_nombre = p_completo

      if not padre_nombre and not madre_nombre and datos["padres"]:
        nombres_p = [
            self.obtener_nombre_completo(self.familia[p])
            for p in datos["padres"]
        ]
        padre_nombre = nombres_p[0]
        if len(nombres_p) > 1:
          madre_nombre = nombres_p[1]

      tiene_foto = (
          "Sí" if datos["foto"] and os.path.exists(datos["foto"]) else "No"
      )
      nombre_completo = self.obtener_nombre_completo(datos)

      self.tree_familia.insert(
          "",
          tk.END,
          iid=id_p,
          values=(
              nombre_completo,
              padre_nombre,
              madre_nombre,
              datos["nacimiento"],
              datos["fallecimiento"],
              tiene_foto,
          ),
      )

  def limpiar_formulario(self):
    self.txt_nombre.delete(0, tk.END)
    self.txt_ap1.delete(0, tk.END)
    self.txt_ap2.delete(0, tk.END)
    self.txt_nacimiento.delete(0, tk.END)
    self.txt_fallecimiento.delete(0, tk.END)
    self.txt_lugar.delete(0, tk.END)
    self.lbl_ruta_foto.config(
        text="Ninguna foto seleccionada", foreground="#7f8c8d"
    )
    self.ruta_foto_actual = ""
    self.combo_sexo.set("Hombre")
    if self.familia:
      self.combo_padre1.set("(Ninguno)")
      self.combo_padre2.set("(Ninguno)")
    self.id_en_edicion = None
    self.btn_guardar_familiar.config(
        text="➕ Añadir Familiar a la Lista", bg="#27ae60"
    )

  def guardar_o_actualizar_familiar(self):
    nombre = self.txt_nombre.get().strip()
    if not nombre:
      messagebox.showwarning(
          "Campo vacío", "Por favor, introduce al menos el nombre."
      )
      return

    apellido1 = self.txt_ap1.get().strip()
    apellido2 = self.txt_ap2.get().strip()
    sexo = self.combo_sexo.get()
    nacimiento = self.txt_nacimiento.get().strip()
    fallecimiento = self.txt_fallecimiento.get().strip()
    lugar = self.txt_lugar.get().strip()
    foto = self.ruta_foto_actual

    padres_ids = []
    if self.familia:
      p1_nombre = self.combo_padre1.get()
      p2_nombre = self.combo_padre2.get()
      for pid, datos in self.familia.items():
        p_completo = self.obtener_nombre_completo(datos)
        if p_completo == p1_nombre or p_completo == p2_nombre:
          if self.id_en_edicion is None or pid != self.id_en_edicion:
            padres_ids.append(pid)
      padres_ids = list(set(padres_ids))

    if self.id_en_edicion:
      id_persona = self.id_en_edicion
      if not foto and "foto" in self.familia[id_persona]:
        foto = self.familia[id_persona]["foto"]

      self.familia[id_persona] = {
          "nombre": nombre,
          "apellido1": apellido1,
          "apellido2": apellido2,
          "sexo": sexo,
          "nacimiento": nacimiento,
          "fallecimiento": fallecimiento,
          "lugar": lugar,
          "foto": foto,
          "padres": padres_ids,
      }
      messagebox.showinfo(
          "Actualizado", "Familiar actualizado correctamente."
      )
    else:
      id_persona = f"persona_{self.contador_id}"
      self.contador_id += 1

      self.familia[id_persona] = {
          "nombre": nombre,
          "apellido1": apellido1,
          "apellido2": apellido2,
          "sexo": sexo,
          "nacimiento": nacimiento,
          "fallecimiento": fallecimiento,
          "lugar": lugar,
          "foto": foto,
          "padres": padres_ids,
      }

    self.actualizar_lista_visual()
    self.actualizar_comboboxes()
    self.limpiar_formulario()

  def cargar_en_formulario(self):
    seleccion = self.tree_familia.selection()
    if not seleccion:
      messagebox.showwarning(
          "Selección vacía",
          "Selecciona un familiar de la tabla para cargar sus datos.",
      )
      return

    id_persona = seleccion[0]
    datos = self.familia[id_persona]

    self.id_en_edicion = id_persona
    self.txt_nombre.delete(0, tk.END)
    self.txt_nombre.insert(0, datos.get("nombre", ""))

    self.txt_ap1.delete(0, tk.END)
    self.txt_ap1.insert(0, datos.get("apellido1", ""))

    self.txt_ap2.delete(0, tk.END)
    self.txt_ap2.insert(0, datos.get("apellido2", ""))

    self.combo_sexo.set(datos["sexo"])

    self.txt_nacimiento.delete(0, tk.END)
    self.txt_nacimiento.insert(0, datos["nacimiento"])

    self.txt_fallecimiento.delete(0, tk.END)
    self.txt_fallecimiento.insert(0, datos["fallecimiento"])

    self.txt_lugar.delete(0, tk.END)
    self.txt_lugar.insert(0, datos["lugar"])

    self.ruta_foto_actual = datos["foto"]
    if datos["foto"]:
      self.lbl_ruta_foto.config(
          text=os.path.basename(datos["foto"]), foreground="#27ae60"
      )
    else:
      self.lbl_ruta_foto.config(
          text="Ninguna foto seleccionada", foreground="#7f8c8d"
      )

    if datos["padres"] and self.familia:
      for p_id in datos["padres"]:
        if p_id in self.familia:
          p_completo = self.obtener_nombre_completo(self.familia[p_id])
          p_datos = self.familia[p_id]
          if p_datos["sexo"] == "Hombre":
            self.combo_padre1.set(p_completo)
          elif p_datos["sexo"] == "Mujer":
            self.combo_padre2.set(p_completo)

    self.btn_guardar_familiar.config(
        text="💾 Actualizar Familiar Seleccionado", bg="#d35400"
    )

  def eliminar_familiar(self):
    seleccion = self.tree_familia.selection()
    if not seleccion:
      messagebox.showwarning(
          "Selección vacía", "Selecciona un familiar de la tabla para eliminar."
      )
      return

    id_a_borrar = seleccion[0]

    dependientes = [
        self.obtener_nombre_completo(datos)
        for datos in self.familia.values()
        if id_a_borrar in datos["padres"]
    ]
    if dependientes:
      messagebox.showerror(
          "No se puede eliminar",
          f"No se puede borrar a esta persona porque figura como progenitor"
          f" de: {', '.join(dependientes)}.",
      )
      return

    del self.familia[id_a_borrar]
    self.actualizar_lista_visual()
    self.actualizar_comboboxes()
    self.limpiar_formulario()
    messagebox.showinfo(
        "Eliminado", "El familiar ha sido eliminado correctamente."
    )

  def guardar_archivo(self):
    if not self.familia:
      messagebox.showwarning("Vacío", "No hay datos familiares para guardar.")
      return

    archivo = filedialog.asksaveasfilename(
        defaultextension=".json",
        filetypes=[("Archivo JSON", "*.json"), ("Todos los archivos", "*.*")],
        title="Guardar Árbol Genealógico",
    )
    if archivo:
      try:
        datos_guardar = {
            "contador_id": self.contador_id,
            "familia": self.familia,
        }
        with open(archivo, "w", encoding="utf-8") as f:
          json.dump(datos_guardar, f, ensure_ascii=False, indent=4)
        messagebox.showinfo("Éxito", "¡Datos guardados correctamente!")
      except Exception as e:
        messagebox.showerror("Error", f"No se pudo guardar el archivo: {e}")

  def cargar_archivo(self):
    archivo = filedialog.askopenfilename(
        filetypes=[("Archivo JSON", "*.json"), ("Todos los archivos", "*.*")],
        title="Cargar Árbol Genealógico",
    )
    if archivo:
      try:
        with open(archivo, "r", encoding="utf-8") as f:
          contenido = json.load(f)
          self.contador_id = contenido.get("contador_id", 1)
          self.familia = contenido.get("familia", {})

        self.actualizar_lista_visual()
        self.actualizar_comboboxes()
        self.limpiar_formulario()
        messagebox.showinfo("Éxito", "¡Datos cargados correctamente!")
      except Exception as e:
        messagebox.showerror("Error", f"No se pudo cargar el archivo: {e}")

  def generar_arbol_grafico(self):
    if not self.familia:
      messagebox.showwarning(
          "Árbol vacío", "Añade al menos un familiar antes de generar el árbol."
      )
      return

    if graphviz is None:
      messagebox.showerror(
          "Error de Dependencia",
          "La librería 'graphviz' no está instalada.\nEjecuta en tu terminal:"
          " pip install graphviz",
      )
      return

    try:
      dot = graphviz.Digraph(comment="Árbol Genealógico", format="png")
      dot.attr(rankdir="TB", size="12,12")

      for id_persona, datos in self.familia.items():
        color_fondo = "#e3f2fd" if datos["sexo"] == "Hombre" else "#fce4ec"
        color_borde = "#90caf9" if datos["sexo"] == "Hombre" else "#f48fb1"

        nombre_completo = self.obtener_nombre_completo(datos)
        etiqueta = f"{nombre_completo}\n"

        anos = []
        if datos["nacimiento"]:
          anos.append(f"({datos['nacimiento']}")
        else:
          anos.append("(??")

        if datos["fallecimiento"]:
          anos.append(f" - {datos['fallecimiento']})")
        else:
          anos.append(")")
        etiqueta += "".join(anos)

        if datos["lugar"]:
          etiqueta += f"\n📍 {datos['lugar']}"

        kwargs = {
            "shape": "box",
            "style": "rounded,filled",
            "fillcolor": color_fondo,
            "color": color_borde,
            "fontname": "Arial",
            "fontsize": "11",
        }

        if datos["foto"] and os.path.exists(datos["foto"]):
          kwargs["image"] = datos["foto"]
          kwargs["labelloc"] = "b"

        dot.node(id_persona, etiqueta, **kwargs)

      for id_persona, datos in self.familia.items():
        for padre_id in datos["padres"]:
          dot.edge(padre_id, id_persona, color="#7f8c8d", penwidth="1.5")

      escritorio = os.path.join(os.path.expanduser("~"), "Desktop")
      nombre_archivo = os.path.join(escritorio, "arbol_genealogico")

      dot.render(nombre_archivo, view=True)
      messagebox.showinfo(
          "¡Éxito!",
          "¡Árbol generado con éxito!\nSe ha guardado y abierto desde tu"
          f" Escritorio como 'arbol_genealogico.png'.",
      )
    except Exception as e:
      messagebox.showerror(
          "Error",
          "Ocurrió un error al generar la imagen. Asegúrate de tener Graphviz"
          f" instalado.\nDetalles: {e}",
      )


if __name__ == "__main__":
  root = tk.Tk()
  app = ArbolGenealogicoApp(root)
  root.mainloop()