"""Árbol Genealógico - Gestor Profesional (versión 3.0).

Cambios principales respecto a la versión anterior:
  * Los desplegables trabajan con IDs, no con nombres (ya no se confunden homónimos).
  * Eliminar personas/familias deja los datos coherentes.
  * Validaciones (años, ciclos familiares, edades de progenitores).
  * Guardado atómico con copia .bak, aviso de cambios sin guardar, Ctrl+S / Ctrl+O.
  * Sin autoinstalación con pip: Graphviz se usa directamente (ejecutable "dot")
    y Pillow es opcional (solo para previsualizar fotos).
  * Modelo de datos separado de la interfaz.

Compatible con los proyectos .json creados con la versión anterior.
"""

import datetime
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

try:
    from PIL import Image, ImageOps, ImageTk
except ImportError:  # La previsualización de fotos es opcional
    Image = ImageOps = ImageTk = None

APP_NOMBRE = "Árbol Genealógico - Gestor Profesional"
VERSION = "3.0"
AUTOR = "Enrique Bao"

# --- Paleta de colores ---
C_FONDO = "#f4f6f9"
C_OSCURO = "#1e293b"
C_OSCURO_HOVER = "#334155"
C_GRIS = "#64748b"
C_GRIS_CLARO = "#94a3b8"
C_BORDE = "#e2e8f0"
C_BLANCO = "#ffffff"
C_PRIMARIO = "#2563eb"
C_OK = "#10b981"
C_AVISO = "#f59e0b"
C_PELIGRO = "#ef4444"
C_TURQUESA = "#0d9488"

FUENTE = "Segoe UI"  # Se ajusta en el arranque si no existe en el sistema

SEXOS = ["Hombre", "Mujer", "Desconocido"]
ESTADOS_CIVILES = ["Soltero/a", "Casado/a", "Viudo/a", "Divorciado/a", "Otros"]
NINGUNO = "(Ninguno)"

RUTA_LOG = os.path.join(os.path.expanduser("~"), "arbol_genealogico.log")
try:
    logging.basicConfig(
        filename=RUTA_LOG,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8",
    )
except Exception:  # Si no se puede escribir el log, el programa sigue igual
    logging.disable(logging.CRITICAL)
log = logging.getLogger("arbol")


def fuente(tam=10, negrita=False):
    return (FUENTE, tam, "bold") if negrita else (FUENTE, tam)


def normalizar(texto):
    """Minúsculas y sin acentos, para buscar y ordenar."""
    t = unicodedata.normalize("NFKD", str(texto or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def es_anio_valido(txt):
    return bool(re.fullmatch(r"\d{1,4}", txt or ""))


def a_int(txt):
    try:
        return int(txt)
    except (TypeError, ValueError):
        return None


class ErrorProyecto(Exception):
    """Error de lectura de un proyecto."""


# ======================================================================
# MODELO DE DATOS (sin nada de interfaz)
# ======================================================================
class ModeloGenealogico:
    CAMPOS_PERSONA = {
        "nombre": "",
        "apellido1": "",
        "apellido2": "",
        "sexo": "Desconocido",
        "estado_civil": "Soltero/a",
        "conyuges": None,
        "nacimiento": "",
        "fallecimiento": "",
        "lugar": "",
        "foto": "",
        "padres": None,
    }

    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.personas = {}
        self.familias = {}
        self.medios = {}
        self.contador_id = 1
        self.contador_fam_id = 1
        self.contador_medio_id = 1
        self.ruta = None
        self.modificado = False

    # ---------------- Consultas básicas ----------------
    def nombre(self, pid):
        d = self.personas.get(pid)
        if not d:
            return ""
        partes = [d.get("nombre", ""), d.get("apellido1", ""), d.get("apellido2", "")]
        return " ".join(p.strip() for p in partes if p and p.strip())

    def opciones_personas(self, excluir=()):
        """Lista [(etiqueta_única, id)] ordenada alfabéticamente.

        Si dos personas tienen el mismo nombre y año, se añade su ID a la
        etiqueta para poder distinguirlas.
        """
        items = []
        for pid, d in self.personas.items():
            if pid in excluir:
                continue
            etiqueta = self.nombre(pid) or "(sin nombre)"
            if d.get("nacimiento"):
                etiqueta += f" ({d['nacimiento']})"
            items.append([etiqueta, pid])
        cuenta = {}
        for et, _ in items:
            cuenta[et] = cuenta.get(et, 0) + 1
        for it in items:
            if cuenta[it[0]] > 1:
                it[0] += f" [{it[1]}]"
        items.sort(key=lambda x: normalizar(x[0]))
        return [(a, b) for a, b in items]

    def padre_madre(self, pid):
        """Devuelve (padre, madre) como nombres; rellena huecos si el sexo no encaja."""
        padre = madre = ""
        sin_asignar = []
        for p in self.personas.get(pid, {}).get("padres", []):
            if p not in self.personas:
                continue
            sexo = self.personas[p].get("sexo")
            if sexo == "Hombre" and not padre:
                padre = self.nombre(p)
            elif sexo == "Mujer" and not madre:
                madre = self.nombre(p)
            else:
                sin_asignar.append(p)
        for p in sin_asignar:
            if not padre:
                padre = self.nombre(p)
            elif not madre:
                madre = self.nombre(p)
        return padre, madre

    def hijos_de(self, pid):
        hijos = [h for h, d in self.personas.items() if pid in d.get("padres", [])]
        hijos.sort(key=lambda h: (a_int(self.personas[h].get("nacimiento")) or 9999))
        return hijos

    def ancestros(self, pid):
        visto, pila = set(), list(self.personas.get(pid, {}).get("padres", []))
        while pila:
            p = pila.pop()
            if p in visto or p not in self.personas:
                continue
            visto.add(p)
            pila.extend(self.personas[p].get("padres", []))
        return visto

    def hermanos_de(self, pid):
        """Devuelve (hermanos_completos, medio_hermanos) como listas de IDs."""
        mis = set(self.personas.get(pid, {}).get("padres", []))
        completos, medios = [], []
        if not mis:
            return completos, medios
        for otro, d in self.personas.items():
            if otro == pid:
                continue
            otros = set(d.get("padres", []))
            if not (mis & otros):
                continue
            (completos if mis == otros else medios).append(otro)
        return completos, medios

    def lugares(self):
        cuenta = {}
        for d in self.personas.values():
            lugar = (d.get("lugar") or "").strip()
            if lugar and lugar.lower() not in ("(ninguno)", "ninguno"):
                cuenta[lugar] = cuenta.get(lugar, 0) + 1
        return dict(sorted(cuenta.items(), key=lambda kv: normalizar(kv[0])))

    # ---------------- Validación ----------------
    def validar_persona(self, pid, info):
        """Devuelve (errores, avisos) para los datos que se van a guardar."""
        errores, avisos = [], []
        if not info["nombre"]:
            errores.append("El campo Nombre es obligatorio.")

        nac, fal = info["nacimiento"], info["fallecimiento"]
        anio_actual = datetime.date.today().year
        for etiqueta, valor in (("Nacimiento", nac), ("Fallecimiento", fal)):
            if valor and not es_anio_valido(valor):
                errores.append(f"{etiqueta}: introduce solo el año con cifras (p. ej. 1920).")
            elif valor and int(valor) > anio_actual:
                errores.append(f"{etiqueta}: el año {valor} está en el futuro.")
        n, f = a_int(nac), a_int(fal)
        if n is not None and f is not None and f < n:
            errores.append("El fallecimiento no puede ser anterior al nacimiento.")
        if n is not None and f is not None and f - n > 120:
            avisos.append(f"La persona habría vivido {f - n} años. ¿Es correcto?")

        padres = info["padres"]
        if len(padres) == 2 and padres[0] == padres[1]:
            errores.append("Los dos progenitores no pueden ser la misma persona.")
        for p in padres:
            if pid and (p == pid or pid in self.ancestros(p)):
                errores.append(
                    f"{self.nombre(p)} no puede ser progenitor: sería descendiente "
                    "de esta persona (relación circular)."
                )
                continue
            pn = a_int(self.personas[p].get("nacimiento"))
            pf = a_int(self.personas[p].get("fallecimiento"))
            if n is not None and pn is not None:
                if pn >= n:
                    errores.append(
                        f"{self.nombre(p)} (nac. {pn}) no puede ser progenitor de "
                        f"alguien nacido en {n}."
                    )
                elif n - pn < 12:
                    avisos.append(f"{self.nombre(p)} tendría solo {n - pn} años al nacer esta persona.")
                elif n - pn > 70:
                    avisos.append(f"{self.nombre(p)} tendría {n - pn} años al nacer esta persona.")
            if n is not None and pf is not None and pf < n - 1:
                avisos.append(f"{self.nombre(p)} habría fallecido ({pf}) antes del nacimiento ({n}).")

        for c in info["conyuges"]:
            if c == pid:
                errores.append("Una persona no puede ser su propio cónyuge.")
            elif c in padres or (pid and pid in self.personas.get(c, {}).get("padres", [])):
                errores.append(
                    f"{self.nombre(c)} no puede ser a la vez cónyuge y progenitor/hijo de esta persona."
                )

        if pid and n is not None:  # Coherencia con sus hijos ya registrados
            for h in self.hijos_de(pid):
                hn = a_int(self.personas[h].get("nacimiento"))
                if hn is not None and n >= hn:
                    errores.append(
                        f"Su hijo/a {self.nombre(h)} nació en {hn}, no puede ser anterior "
                        f"o igual al nacimiento de su progenitor ({n})."
                    )
        return errores, avisos

    # ---------------- Escritura de personas ----------------
    def guardar_persona(self, pid, info):
        """Crea o actualiza una persona y mantiene coherentes cónyuges y familias."""
        if pid is None:
            pid = f"persona_{self.contador_id}"
            self.contador_id += 1
        previo = self.personas.get(pid, {})
        antiguos = set(previo.get("conyuges", []))

        datos = dict(previo)  # conserva campos desconocidos
        datos.update(info)
        datos["conyuges"] = list(dict.fromkeys(info["conyuges"]))
        datos["padres"] = list(dict.fromkeys(info["padres"]))
        self.personas[pid] = datos

        for c in antiguos - set(datos["conyuges"]):
            if c in self.personas and pid in self.personas[c].get("conyuges", []):
                self.personas[c]["conyuges"].remove(pid)
        for c in datos["conyuges"]:
            lista = self.personas[c].setdefault("conyuges", [])
            if pid not in lista:
                lista.append(pid)

        self.sincronizar()
        self.modificado = True
        return pid

    def eliminar_persona(self, pid):
        """Devuelve None si se eliminó, o un texto con el motivo de rechazo."""
        hijos = self.hijos_de(pid)
        if hijos:
            return (
                "No se puede eliminar porque figura como progenitor de: "
                + ", ".join(self.nombre(h) for h in hijos)
                + ".\nEdita antes a esos hijos para quitar este progenitor."
            )
        for d in self.personas.values():
            if pid in d.get("conyuges", []):
                d["conyuges"].remove(pid)
        for fid in [f for f, fd in self.familias.items() if pid in fd["padres"]]:
            del self.familias[fid]  # Sin hijos (comprobado arriba)
        for fd in self.familias.values():
            if pid in fd["hijos"]:
                fd["hijos"].remove(pid)
        for m in self.medios.values():
            if m.get("persona_id") == pid:
                m["persona_id"] = ""
        del self.personas[pid]
        self.sincronizar()
        self.modificado = True
        return None

    # ---------------- Familias ----------------
    def familia_de(self, padres):
        conjunto = set(padres)
        for fid, fd in self.familias.items():
            if set(fd["padres"]) == conjunto:
                return fid
        return None

    def crear_familia(self, p1, p2=None):
        """Devuelve (fid, error). Si p2 existe, los vincula como cónyuges."""
        padres = [p1] + ([p2] if p2 else [])
        if p2 and p1 == p2:
            return None, "Los dos progenitores no pueden ser la misma persona."
        if self.familia_de(padres):
            return None, "Ya existe una familia con esos progenitores."
        if p2:
            for a, b in ((p1, p2), (p2, p1)):
                lista = self.personas[a].setdefault("conyuges", [])
                if b not in lista:
                    lista.append(b)
                if self.personas[a].get("estado_civil", "Soltero/a") == "Soltero/a":
                    self.personas[a]["estado_civil"] = "Casado/a"
        fid = f"fam_{self.contador_fam_id}"
        self.contador_fam_id += 1
        self.familias[fid] = {"padres": padres, "hijos": []}
        self.sincronizar()
        self.modificado = True
        return fid, None

    def eliminar_familia(self, fid):
        """Devuelve None si se eliminó, o un texto con el motivo de rechazo."""
        fd = self.familias.get(fid)
        if not fd:
            return "La familia no existe."
        if fd["hijos"]:
            return (
                "Esta familia tiene hijos registrados. Para eliminarla, edita antes a "
                "los hijos y quítales estos progenitores."
            )
        if len(fd["padres"]) == 2:
            a, b = fd["padres"]
            for x, y in ((a, b), (b, a)):
                if x in self.personas and y in self.personas[x].get("conyuges", []):
                    self.personas[x]["conyuges"].remove(y)
        del self.familias[fid]
        self.sincronizar()
        self.modificado = True
        return None

    def sincronizar(self):
        """Deja familias y vínculos coherentes con las fichas de las personas."""
        # 1. Vínculo conyugal siempre bidireccional y sin referencias rotas
        for pid, d in self.personas.items():
            d["conyuges"] = [c for c in dict.fromkeys(d.get("conyuges", []))
                             if c in self.personas and c != pid]
            d["padres"] = [p for p in dict.fromkeys(d.get("padres", []))
                           if p in self.personas and p != pid]
        for pid, d in self.personas.items():
            for c in d["conyuges"]:
                if pid not in self.personas[c]["conyuges"]:
                    self.personas[c]["conyuges"].append(pid)

        # 2. Limpiar familias: IDs inexistentes y duplicados
        vistos = {}
        for fid in list(self.familias):
            fd = self.familias[fid]
            fd["padres"] = [p for p in dict.fromkeys(fd.get("padres", [])) if p in self.personas]
            fd["hijos"] = []
            clave = frozenset(fd["padres"])
            if not clave or clave in vistos:
                del self.familias[fid]
            else:
                vistos[clave] = fid

        # 3. Crear las familias que falten (parejas e hijos)
        def asegurar(padres):
            clave = frozenset(padres)
            if clave in vistos:
                return vistos[clave]
            fid = f"fam_{self.contador_fam_id}"
            self.contador_fam_id += 1
            self.familias[fid] = {"padres": list(padres), "hijos": []}
            vistos[clave] = fid
            return fid

        for pid, d in self.personas.items():
            for c in d["conyuges"]:
                asegurar(sorted([pid, c]))
        for pid, d in self.personas.items():
            if d["padres"]:
                self.familias[asegurar(d["padres"])]["hijos"].append(pid)

        # 4. Parejas de dos que ya no son cónyuges y sin hijos: ya no tienen sentido
        for fid in list(self.familias):
            fd = self.familias[fid]
            if len(fd["padres"]) == 2 and not fd["hijos"]:
                a, b = fd["padres"]
                if b not in self.personas[a]["conyuges"]:
                    del self.familias[fid]

    # ---------------- Medios ----------------
    def anadir_medio(self, titulo, ruta, pid=""):
        mid = f"medio_{self.contador_medio_id}"
        self.contador_medio_id += 1
        ext = os.path.splitext(ruta)[1].upper().replace(".", "")
        self.medios[mid] = {
            "titulo": titulo,
            "ruta": ruta,
            "tipo": ext or "GENERAL",
            "persona_id": pid,
        }
        self.modificado = True
        return mid

    def eliminar_medio(self, mid):
        if mid in self.medios:
            del self.medios[mid]
            self.modificado = True

    # ---------------- Guardar / cargar ----------------
    @staticmethod
    def _relativa(ruta, base):
        if not ruta:
            return ruta
        try:
            if os.path.isabs(ruta):
                rel = os.path.relpath(ruta, base)
                if not rel.startswith(".."):
                    return rel.replace("\\", "/")
        except ValueError:  # Otra unidad de disco en Windows
            pass
        return ruta

    @staticmethod
    def _absoluta(ruta, base):
        if not ruta or os.path.isabs(ruta):
            return ruta
        return os.path.normpath(os.path.join(base, ruta))

    def guardar(self, archivo):
        base = os.path.dirname(os.path.abspath(archivo))
        personas = json.loads(json.dumps(self.personas))
        for d in personas.values():
            d["foto"] = self._relativa(d.get("foto", ""), base)
        medios = json.loads(json.dumps(self.medios))
        for m in medios.values():
            m["ruta"] = self._relativa(m.get("ruta", ""), base)
        data = {
            "version": VERSION,
            "contador_id": self.contador_id,
            "contador_fam_id": self.contador_fam_id,
            "contador_medio_id": self.contador_medio_id,
            "familia": personas,
            "familias_conyugales": self.familias,
            "medios": medios,
        }
        tmp = archivo + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(archivo):
            shutil.copy2(archivo, archivo + ".bak")  # Copia de seguridad previa
        os.replace(tmp, archivo)  # Sustitución atómica
        self.ruta = archivo
        self.modificado = False

    def cargar(self, archivo):
        try:
            with open(archivo, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise ErrorProyecto(f"El archivo no es un JSON válido ({e}).") from e
        if not isinstance(data, dict) or not isinstance(data.get("familia", {}), dict):
            raise ErrorProyecto("El archivo no tiene el formato de un proyecto genealógico.")

        base = os.path.dirname(os.path.abspath(archivo))
        nuevo = ModeloGenealogico()
        for pid, d in data.get("familia", {}).items():
            if not isinstance(d, dict):
                raise ErrorProyecto(f"La ficha '{pid}' está dañada.")
            ficha = dict(d)
            for campo, defecto in self.CAMPOS_PERSONA.items():
                if ficha.get(campo) is None:
                    ficha[campo] = [] if defecto is None else defecto
            ficha["foto"] = self._absoluta(ficha["foto"], base)
            nuevo.personas[pid] = ficha
        for fid, fd in data.get("familias_conyugales", {}).items():
            if isinstance(fd, dict):
                nuevo.familias[fid] = {
                    "padres": list(fd.get("padres", [])),
                    "hijos": list(fd.get("hijos", [])),
                }
        for mid, m in data.get("medios", {}).items():
            if isinstance(m, dict):
                m = dict(m)
                m["ruta"] = self._absoluta(m.get("ruta", ""), base)
                nuevo.medios[mid] = m

        def maximo(claves, prefijo):
            nums = [int(k[len(prefijo):]) for k in claves
                    if k.startswith(prefijo) and k[len(prefijo):].isdigit()]
            return max(nums, default=0) + 1

        nuevo.contador_id = max(a_int(data.get("contador_id")) or 1,
                                maximo(nuevo.personas, "persona_"))
        nuevo.contador_fam_id = max(a_int(data.get("contador_fam_id")) or 1,
                                    maximo(nuevo.familias, "fam_"))
        nuevo.contador_medio_id = max(a_int(data.get("contador_medio_id")) or 1,
                                      maximo(nuevo.medios, "medio_"))
        nuevo.sincronizar()
        nuevo.ruta = archivo
        nuevo.modificado = False
        self.__dict__.update(nuevo.__dict__)

    # ---------------- Gráfico (Graphviz) ----------------
    @staticmethod
    def buscar_dot():
        exe = shutil.which("dot")
        if exe:
            return exe
        candidatos = [
            r"C:\Program Files\Graphviz\bin\dot.exe",
            r"C:\Program Files (x86)\Graphviz\bin\dot.exe",
            os.path.expanduser(r"~\AppData\Local\Programs\Graphviz\bin\dot.exe"),
            "/usr/local/bin/dot",
            "/opt/homebrew/bin/dot",
        ]
        return next((c for c in candidatos if os.path.exists(c)), None)

    @staticmethod
    def _dot_txt(texto):
        return str(texto).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")

    def generar_dot(self):
        q = self._dot_txt
        lineas = [
            "digraph arbol {",
            '  rankdir=TB; nodesep=0.4; ranksep=0.7; splines=polyline;',
            '  node [shape=box, style="rounded,filled", fontname="Arial", fontsize=10];',
            '  edge [color="#6c757d", penwidth=1.4, arrowhead=none];',
        ]
        for pid, d in self.personas.items():
            fondo, borde = {
                "Hombre": ("#e3f2fd", "#90caf9"),
                "Mujer": ("#fce4ec", "#f48fb1"),
            }.get(d.get("sexo"), ("#f1f5f9", "#cbd5e1"))
            nac, fal = d.get("nacimiento", ""), d.get("fallecimiento", "")
            fechas = f"{nac} – {fal}" if nac and fal else (
                f"n. {nac}" if nac else (f"† {fal}" if fal else ""))
            etiqueta = self.nombre(pid) + (f"\n{fechas}" if fechas else "")
            lineas.append(
                f'  "{q(pid)}" [label="{q(etiqueta)}", fillcolor="{fondo}", color="{borde}"];'
            )
        for fid, fd in self.familias.items():
            padres = [p for p in fd["padres"] if p in self.personas]
            hijos = [h for h in fd["hijos"] if h in self.personas]
            if not hijos and len(padres) < 2:
                continue
            lineas.append(f'  "{q(fid)}" [shape=point, width=0.08, label="", color="#6c757d"];')
            if len(padres) == 2:  # Pareja: uno a cada lado del punto de unión
                lineas.append(f'  "{q(padres[0])}" -> "{q(fid)}";')
                lineas.append(f'  "{q(fid)}" -> "{q(padres[1])}";')
            else:
                for p in padres:
                    lineas.append(f'  "{q(p)}" -> "{q(fid)}";')
            if len(padres) == 2:
                lineas.append("  {rank=same; " + f'"{q(padres[0])}"; "{q(fid)}"; "{q(padres[1])}"' + "}")
            for h in hijos:
                lineas.append(f'  "{q(fid)}" -> "{q(h)}" [arrowhead=normal];')
        lineas.append("}")
        return "\n".join(lineas)

    def renderizar(self, destino):
        """Genera el gráfico en 'destino' (.png, .svg o .pdf). Lanza RuntimeError si falla."""
        dot = self.buscar_dot()
        if not dot:
            raise RuntimeError(
                "No se encontró Graphviz en el sistema.\n\n"
                "Instálalo desde https://graphviz.org/download/ (marca la opción "
                "'Add Graphviz to the system PATH') y reinicia el programa."
            )
        formato = os.path.splitext(destino)[1].lstrip(".").lower() or "png"
        if formato not in ("png", "svg", "pdf"):
            raise RuntimeError("Formato no admitido. Usa PNG, SVG o PDF.")
        extra = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        args = [dot, f"-T{formato}", "-o", destino]
        if formato == "png":
            args.insert(1, "-Gdpi=150")
        try:
            res = subprocess.run(args, input=self.generar_dot().encode("utf-8"),
                                 capture_output=True, timeout=120, **extra)
        except subprocess.TimeoutExpired as e:
            raise RuntimeError("Graphviz tardó demasiado en generar el gráfico.") from e
        if res.returncode != 0:
            raise RuntimeError("Graphviz devolvió un error:\n" + res.stderr.decode("utf-8", "replace"))


# ======================================================================
# COMPONENTES DE INTERFAZ
# ======================================================================
def boton(parent, texto, color, comando, **kw):
    return tk.Button(parent, text=texto, command=comando, bg=color, fg=C_BLANCO,
                     font=fuente(10, True), relief="flat", bd=0, cursor="hand2",
                     padx=14, pady=6, activebackground=color, activeforeground=C_BLANCO, **kw)


def crear_tree(parent, columnas, **kw):
    """columnas: [(id, titulo, ancho, anclaje)]. Devuelve (marco, tree)."""
    marco = tk.Frame(parent, bg=C_BORDE, bd=1)
    tree = ttk.Treeview(marco, columns=[c[0] for c in columnas], show="headings",
                        selectmode="browse", **kw)
    for cid, titulo, ancho, anclaje in columnas:
        tree.heading(cid, text=titulo)
        tree.column(cid, width=ancho, anchor=anclaje, minwidth=40)
    sb = ttk.Scrollbar(marco, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    return marco, tree


def abrir_archivo(ruta):
    try:
        if sys.platform == "win32":
            os.startfile(ruta)  # noqa
        elif sys.platform == "darwin":
            subprocess.Popen(["open", ruta])
        else:
            subprocess.Popen(["xdg-open", ruta])
        return True
    except Exception:
        log.exception("No se pudo abrir %s", ruta)
        return False


def cargar_miniatura(ruta, tam):
    """Devuelve un PhotoImage o None (sin Pillow, sin archivo o archivo dañado)."""
    if Image is None or not ruta or not os.path.isfile(ruta):
        return None
    try:
        with Image.open(ruta) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((tam, tam))
            return ImageTk.PhotoImage(img.copy())
    except Exception:
        log.exception("No se pudo cargar la imagen %s", ruta)
        return None


class MarcoDesplazable(tk.Frame):
    """Frame con scroll vertical, ajuste de ancho y rueda del ratón."""

    def __init__(self, parent, bg=C_BLANCO):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.interior = tk.Frame(self.canvas, bg=bg)
        self._ventana = self.canvas.create_window((0, 0), window=self.interior, anchor="nw")
        self.interior.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            self._ventana, width=e.width))
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bind("<Enter>", self._entrar)
        self.bind("<Leave>", self._salir)
        self.bind("<Destroy>", lambda e: self._soltar() if e.widget is self else None)

    def _entrar(self, _e):
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(ev, self._rueda)

    def _salir(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            w = None
        while w is not None:
            if w is self:
                return
            w = getattr(w, "master", None)
        self._soltar()

    def _soltar(self):
        try:
            for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.unbind_all(ev)
        except tk.TclError:
            pass

    def _rueda(self, e):
        try:
            if e.num == 4:
                paso = -1
            elif e.num == 5:
                paso = 1
            else:
                paso = -1 if e.delta > 0 else 1
            self.canvas.yview_scroll(paso, "units")
        except tk.TclError:
            pass


class DialogoBase(tk.Toplevel):
    def __init__(self, app, titulo, ancho, alto):
        super().__init__(app.root)
        self.app = app
        self.title(titulo)
        self.configure(bg=C_FONDO)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        ancho, alto = min(ancho, sw - 60), min(alto, sh - 120)
        self.geometry(f"{ancho}x{alto}+{(sw - ancho) // 2}+{max(10, (sh - alto) // 3)}")
        self.transient(app.root)
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass  # En algunos sistemas la ventana aún no es visible
        self.bind("<Escape>", lambda e: self.destroy())

    def seccion(self, parent, texto, fila):
        tk.Label(parent, text=texto, font=fuente(11, True), bg=C_BLANCO, fg=C_PRIMARIO,
                 anchor="w").grid(row=fila, column=0, columnspan=2, sticky="ew",
                                  padx=20, pady=(16, 4))

    def campo(self, parent, texto, fila):
        tk.Label(parent, text=texto, font=fuente(10), bg=C_BLANCO, fg=C_OSCURO,
                 anchor="w").grid(row=fila, column=0, sticky="w", padx=(20, 10), pady=4)


# ======================================================================
# DIÁLOGO: PERSONA
# ======================================================================
class DialogoPersona(DialogoBase):
    def __init__(self, app, pid=None):
        super().__init__(app, "Editar persona" if pid else "Nueva persona", 640, 780)
        m = app.m
        self.pid = pid
        d = m.personas.get(pid, {}) if pid else {}
        opciones = m.opciones_personas(excluir={pid} if pid else ())
        self.l2i = dict(opciones)
        self.i2l = {i: l for l, i in opciones}
        self.etiquetas = [NINGUNO] + [l for l, _ in opciones]

        barra = tk.Frame(self, bg=C_FONDO)
        barra.pack(side="bottom", fill="x", padx=20, pady=12)
        boton(barra, "Guardar", C_OK, self.guardar).pack(side="right")
        boton(barra, "Cancelar", C_GRIS, self.destroy).pack(side="right", padx=8)

        marco = MarcoDesplazable(self)
        marco.pack(fill="both", expand=True, padx=20, pady=(16, 0))
        c = marco.interior
        c.columnconfigure(1, weight=1)

        self.v_nombre = tk.StringVar(value=d.get("nombre", ""))
        self.v_ap1 = tk.StringVar(value=d.get("apellido1", ""))
        self.v_ap2 = tk.StringVar(value=d.get("apellido2", ""))
        self.v_sexo = tk.StringVar(value=d.get("sexo", "Desconocido"))
        conyuges_ini = [self.i2l[x] for x in d.get("conyuges", []) if x in self.i2l]
        estado = d.get("estado_civil", "Soltero/a")
        if conyuges_ini and estado == "Soltero/a":
            estado = "Casado/a"  # Evita perder vínculos existentes al guardar
        self.v_estado = tk.StringVar(value=estado)
        self.v_nac = tk.StringVar(value=d.get("nacimiento", ""))
        self.v_fal = tk.StringVar(value=d.get("fallecimiento", ""))
        self.v_lugar = tk.StringVar(value=d.get("lugar", ""))
        self.v_foto = tk.StringVar(value=d.get("foto", ""))

        f = 0
        self.seccion(c, "Datos personales", f); f += 1
        for texto, var in (("Nombre *", self.v_nombre), ("Primer apellido", self.v_ap1),
                           ("Segundo apellido", self.v_ap2)):
            self.campo(c, texto, f)
            ttk.Entry(c, textvariable=var).grid(row=f, column=1, sticky="ew", padx=(0, 20), pady=4)
            f += 1
        self.campo(c, "Sexo", f)
        ttk.Combobox(c, textvariable=self.v_sexo, values=SEXOS, state="readonly").grid(
            row=f, column=1, sticky="ew", padx=(0, 20), pady=4); f += 1
        self.campo(c, "Nacimiento (año)", f)
        ttk.Entry(c, textvariable=self.v_nac, width=10).grid(
            row=f, column=1, sticky="w", pady=4); f += 1
        self.campo(c, "Fallecimiento (año)", f)
        ttk.Entry(c, textvariable=self.v_fal, width=10).grid(
            row=f, column=1, sticky="w", pady=4); f += 1
        self.campo(c, "Lugar", f)
        ttk.Combobox(c, textvariable=self.v_lugar, values=list(m.lugares())).grid(
            row=f, column=1, sticky="ew", padx=(0, 20), pady=4); f += 1
        self.campo(c, "Foto", f)
        fr = tk.Frame(c, bg=C_BLANCO)
        fr.grid(row=f, column=1, sticky="ew", padx=(0, 20), pady=4)
        ttk.Entry(fr, textvariable=self.v_foto).pack(side="left", fill="x", expand=True)
        ttk.Button(fr, text="Examinar…", command=self.elegir_foto).pack(side="left", padx=(6, 0))
        ttk.Button(fr, text="Quitar", command=lambda: self.v_foto.set("")).pack(side="left", padx=(6, 0))
        f += 1

        self.seccion(c, "Progenitores", f); f += 1
        self.combos_padres = []
        padres_ini = [self.i2l.get(x, NINGUNO) for x in d.get("padres", [])][:2]
        padres_ini += [NINGUNO] * (2 - len(padres_ini))
        for i in range(2):
            self.campo(c, f"Progenitor {i + 1}", f)
            cb = ttk.Combobox(c, values=self.etiquetas, state="readonly")
            cb.set(padres_ini[i])
            cb.grid(row=f, column=1, sticky="ew", padx=(0, 20), pady=4)
            self.combos_padres.append(cb)
            f += 1

        self.seccion(c, "Estado civil y cónyuges", f); f += 1
        self.campo(c, "Estado civil", f)
        cb = ttk.Combobox(c, textvariable=self.v_estado, values=ESTADOS_CIVILES, state="readonly")
        cb.grid(row=f, column=1, sticky="ew", padx=(0, 20), pady=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.actualizar_conyuges())
        f += 1
        self.sec_conyuges = tk.Frame(c, bg=C_BLANCO)
        self.sec_conyuges.grid(row=f, column=0, columnspan=2, sticky="ew", padx=20, pady=4)
        self.sec_conyuges.columnconfigure(1, weight=1)
        tk.Label(self.sec_conyuges, text="Número de cónyuges", font=fuente(10), bg=C_BLANCO,
                 fg=C_OSCURO).grid(row=0, column=0, sticky="w", pady=4)
        self.v_num = tk.IntVar(value=max(1, len(conyuges_ini)))
        ttk.Spinbox(self.sec_conyuges, from_=1, to=10, width=5, textvariable=self.v_num,
                    state="readonly", command=self.reconstruir_conyuges).grid(
            row=0, column=1, sticky="w", padx=10)
        self.lista_conyuges = tk.Frame(self.sec_conyuges, bg=C_BLANCO)
        self.lista_conyuges.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.lista_conyuges.columnconfigure(1, weight=1)
        self.combos_conyuges = []
        self._conyuges_ini = conyuges_ini
        self.reconstruir_conyuges()
        self.actualizar_conyuges()

    def elegir_foto(self):
        ruta = filedialog.askopenfilename(
            parent=self, title="Seleccionar foto",
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"), ("Todos", "*.*")])
        if ruta:
            self.v_foto.set(os.path.normpath(ruta))

    def actualizar_conyuges(self):
        if self.v_estado.get() == "Soltero/a":
            self.sec_conyuges.grid_remove()
        else:
            self.sec_conyuges.grid()

    def reconstruir_conyuges(self):
        actuales = [cb.get() for cb in self.combos_conyuges] or list(self._conyuges_ini)
        for w in self.lista_conyuges.winfo_children():
            w.destroy()
        self.combos_conyuges = []
        try:
            n = max(1, min(10, int(self.v_num.get())))
        except (tk.TclError, ValueError):
            n = 1
        for i in range(n):
            tk.Label(self.lista_conyuges, text=f"Cónyuge {i + 1}", font=fuente(10),
                     bg=C_BLANCO, fg=C_OSCURO).grid(row=i, column=0, sticky="w", pady=3)
            cb = ttk.Combobox(self.lista_conyuges, values=self.etiquetas, state="readonly")
            cb.set(actuales[i] if i < len(actuales) and actuales[i] in self.etiquetas else NINGUNO)
            cb.grid(row=i, column=1, sticky="ew", padx=(10, 0), pady=3)
            self.combos_conyuges.append(cb)

    def guardar(self):
        m = self.app.m
        padres = [self.l2i[cb.get()] for cb in self.combos_padres if cb.get() in self.l2i]
        estado = self.v_estado.get()
        conyuges = []
        if estado != "Soltero/a":
            conyuges = [self.l2i[cb.get()] for cb in self.combos_conyuges if cb.get() in self.l2i]
        elif self.pid and m.personas[self.pid].get("conyuges"):
            if not messagebox.askyesno(
                    "Quitar vínculos conyugales",
                    "Al marcar 'Soltero/a' se eliminarán los vínculos conyugales actuales "
                    "de esta persona. ¿Continuar?", parent=self):
                return
        info = {
            "nombre": self.v_nombre.get().strip(),
            "apellido1": self.v_ap1.get().strip(),
            "apellido2": self.v_ap2.get().strip(),
            "sexo": self.v_sexo.get(),
            "estado_civil": estado,
            "nacimiento": self.v_nac.get().strip(),
            "fallecimiento": self.v_fal.get().strip(),
            "lugar": self.v_lugar.get().strip(),
            "foto": self.v_foto.get().strip(),
            "padres": padres,
            "conyuges": conyuges,
        }
        errores, avisos = m.validar_persona(self.pid, info)
        if errores:
            messagebox.showerror("Revisa los datos", "\n\n".join(errores), parent=self)
            return
        if not self.pid:
            nombre_nuevo = " ".join(x for x in (info["nombre"], info["apellido1"], info["apellido2"]) if x)
            if any(m.nombre(p) == nombre_nuevo and d.get("nacimiento") == info["nacimiento"]
                   for p, d in m.personas.items()):
                avisos.append("Ya existe una persona con el mismo nombre y año de nacimiento.")
        if avisos and not messagebox.askyesno(
                "Comprobación", "\n\n".join(avisos) + "\n\n¿Guardar de todos modos?", parent=self):
            return
        pid = m.guardar_persona(self.pid, info)
        self.destroy()
        self.app.refrescar(seleccionar=pid)


# ======================================================================
# DIÁLOGOS: FAMILIA Y MEDIO
# ======================================================================
class DialogoFamilia(DialogoBase):
    def __init__(self, app):
        super().__init__(app, "Nueva familia", 520, 300)
        opciones = app.m.opciones_personas()
        self.l2i = dict(opciones)
        etiquetas = [NINGUNO] + [l for l, _ in opciones]
        cuerpo = tk.Frame(self, bg=C_BLANCO)
        cuerpo.pack(fill="both", expand=True, padx=20, pady=20)
        cuerpo.columnconfigure(1, weight=1)
        self.combos = []
        for i, texto in enumerate(("Progenitor 1 *", "Progenitor 2 (opcional)")):
            self.campo(cuerpo, texto, i)
            cb = ttk.Combobox(cuerpo, values=etiquetas, state="readonly")
            cb.set(NINGUNO)
            cb.grid(row=i, column=1, sticky="ew", padx=(0, 20), pady=8)
            self.combos.append(cb)
        tk.Label(cuerpo, text="Si indicas dos progenitores, quedarán vinculados como cónyuges.",
                 font=fuente(9), bg=C_BLANCO, fg=C_GRIS, wraplength=440, justify="left").grid(
            row=2, column=0, columnspan=2, sticky="w", padx=20, pady=8)
        barra = tk.Frame(self, bg=C_FONDO)
        barra.pack(fill="x", padx=20, pady=(0, 14))
        boton(barra, "Crear familia", C_OK, self.guardar).pack(side="right")
        boton(barra, "Cancelar", C_GRIS, self.destroy).pack(side="right", padx=8)

    def guardar(self):
        p1 = self.l2i.get(self.combos[0].get())
        p2 = self.l2i.get(self.combos[1].get())
        if not p1:
            if p2:
                p1, p2 = p2, None
            else:
                messagebox.showwarning("Falta dato", "Selecciona al menos un progenitor.", parent=self)
                return
        _fid, error = self.app.m.crear_familia(p1, p2)
        if error:
            messagebox.showwarning("No se puede crear", error, parent=self)
            return
        self.destroy()
        self.app.refrescar()


class DialogoMedio(DialogoBase):
    def __init__(self, app):
        super().__init__(app, "Añadir medio", 580, 320)
        opciones = app.m.opciones_personas()
        self.l2i = dict(opciones)
        cuerpo = tk.Frame(self, bg=C_BLANCO)
        cuerpo.pack(fill="both", expand=True, padx=20, pady=20)
        cuerpo.columnconfigure(1, weight=1)
        self.v_titulo = tk.StringVar()
        self.v_ruta = tk.StringVar()
        self.campo(cuerpo, "Título *", 0)
        ttk.Entry(cuerpo, textvariable=self.v_titulo).grid(row=0, column=1, sticky="ew", padx=(0, 20), pady=8)
        self.campo(cuerpo, "Archivo *", 1)
        fr = tk.Frame(cuerpo, bg=C_BLANCO)
        fr.grid(row=1, column=1, sticky="ew", padx=(0, 20), pady=8)
        ttk.Entry(fr, textvariable=self.v_ruta).pack(side="left", fill="x", expand=True)
        ttk.Button(fr, text="Examinar…", command=self.elegir).pack(side="left", padx=(6, 0))
        self.campo(cuerpo, "Persona asociada", 2)
        self.cb = ttk.Combobox(cuerpo, values=[NINGUNO] + [l for l, _ in opciones], state="readonly")
        self.cb.set(NINGUNO)
        self.cb.grid(row=2, column=1, sticky="ew", padx=(0, 20), pady=8)
        barra = tk.Frame(self, bg=C_FONDO)
        barra.pack(fill="x", padx=20, pady=(0, 14))
        boton(barra, "Añadir", C_OK, self.guardar).pack(side="right")
        boton(barra, "Cancelar", C_GRIS, self.destroy).pack(side="right", padx=8)

    def elegir(self):
        ruta = filedialog.askopenfilename(parent=self, title="Seleccionar archivo")
        if ruta:
            self.v_ruta.set(os.path.normpath(ruta))
            if not self.v_titulo.get().strip():
                self.v_titulo.set(os.path.splitext(os.path.basename(ruta))[0])

    def guardar(self):
        titulo, ruta = self.v_titulo.get().strip(), self.v_ruta.get().strip()
        if not titulo or not ruta:
            messagebox.showwarning("Faltan datos", "Indica un título y un archivo.", parent=self)
            return
        if not os.path.isfile(ruta):
            messagebox.showwarning("Archivo no encontrado", "El archivo indicado no existe.", parent=self)
            return
        self.app.m.anadir_medio(titulo, ruta, self.l2i.get(self.cb.get(), ""))
        self.destroy()
        self.app.refrescar()


# ======================================================================
# APLICACIÓN PRINCIPAL
# ======================================================================
class App:
    VISTAS = [
        ("personas", "👤  Personas"),
        ("relaciones", "🔗  Relaciones"),
        ("familias", "👪  Familias"),
        ("grafico", "🌳  Árbol gráfico"),
        ("lugares", "📍  Lugares"),
        ("medios", "🖼  Medios"),
    ]

    def __init__(self, root):
        global FUENTE
        self.root = root
        self.m = ModeloGenealogico()
        disponibles = set(tkfont.families(root))
        FUENTE = next((f for f in ("Segoe UI", "Helvetica Neue", "Helvetica", "DejaVu Sans")
                       if f in disponibles), FUENTE)

        self.vista_actual = None
        self.sel_persona = None
        self.texto_busqueda = ""
        self.orden_personas = ("nombre", False)
        self._img_foto = None
        self._img_arbol = None
        self.botones_vista = {}

        root.geometry("1280x800")
        root.minsize(1000, 650)
        try:
            root.state("zoomed")
        except tk.TclError:
            try:
                root.attributes("-zoomed", True)
            except tk.TclError:
                pass
        root.configure(bg=C_FONDO)
        root.report_callback_exception = self.excepcion
        root.protocol("WM_DELETE_WINDOW", self.salir)

        self.configurar_estilos()
        self.construir_menu()
        self.construir_layout()
        for combo, fn in (("<Control-n>", self.nuevo), ("<Control-o>", self.abrir),
                          ("<Control-s>", self.guardar), ("<Control-S>", self.guardar_como)):
            root.bind(combo, lambda e, f=fn: f())
        self.actualizar_titulo()
        self.mostrar_vista("personas")

    # ---------------- Configuración general ----------------
    def configurar_estilos(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("Treeview", rowheight=28, font=fuente(10), background=C_BLANCO,
                     fieldbackground=C_BLANCO, bordercolor=C_BORDE, borderwidth=0)
        st.configure("Treeview.Heading", font=fuente(10, True), background=C_BORDE,
                     foreground=C_OSCURO, relief="flat", padding=6)
        st.map("Treeview", background=[("selected", C_PRIMARIO)],
               foreground=[("selected", C_BLANCO)])
        st.configure("TCombobox", padding=4)
        st.configure("TEntry", padding=4)

    def excepcion(self, exc, val, tb):
        log.error("Excepción no controlada", exc_info=(exc, val, tb))
        messagebox.showerror(
            "Error inesperado",
            f"Ha ocurrido un error:\n{val}\n\nTus datos no se han modificado en disco. "
            f"Detalles técnicos en:\n{RUTA_LOG}")

    def construir_menu(self):
        barra = tk.Menu(self.root)
        archivo = tk.Menu(barra, tearoff=0)
        archivo.add_command(label="Nuevo proyecto", accelerator="Ctrl+N", command=self.nuevo)
        archivo.add_command(label="Abrir…", accelerator="Ctrl+O", command=self.abrir)
        archivo.add_separator()
        archivo.add_command(label="Guardar", accelerator="Ctrl+S", command=self.guardar)
        archivo.add_command(label="Guardar como…", accelerator="Ctrl+Mayús+S", command=self.guardar_como)
        archivo.add_separator()
        archivo.add_command(label="Salir", command=self.salir)
        barra.add_cascade(label="Archivo", menu=archivo)
        ayuda = tk.Menu(barra, tearoff=0)
        ayuda.add_command(label="Guía rápida", command=self.mostrar_ayuda)
        ayuda.add_command(label="Acerca de", command=self.acerca_de)
        barra.add_cascade(label="Ayuda", menu=ayuda)
        self.root.config(menu=barra)

    def construir_layout(self):
        lateral = tk.Frame(self.root, bg=C_OSCURO, width=210)
        lateral.pack(side="left", fill="y")
        lateral.pack_propagate(False)
        tk.Label(lateral, text="🌳 Mi Árbol", font=fuente(15, True), bg=C_OSCURO,
                 fg=C_BLANCO).pack(pady=(24, 24))
        for clave, texto in self.VISTAS:
            b = tk.Button(lateral, text=texto, anchor="w", font=fuente(11), bg=C_OSCURO,
                          fg=C_BLANCO, relief="flat", bd=0, padx=22, pady=11, cursor="hand2",
                          activebackground=C_OSCURO_HOVER, activeforeground=C_BLANCO,
                          command=lambda c=clave: self.mostrar_vista(c))
            b.pack(fill="x")
            self.botones_vista[clave] = b

        self.var_estado = tk.StringVar()
        tk.Label(self.root, textvariable=self.var_estado, anchor="w", font=fuente(9),
                 bg=C_BORDE, fg=C_GRIS, padx=12, pady=4).pack(side="bottom", fill="x")
        self.contenido = tk.Frame(self.root, bg=C_FONDO)
        self.contenido.pack(side="left", fill="both", expand=True)

    def mostrar_vista(self, clave):
        for w in self.contenido.winfo_children():
            w.destroy()
        self._img_foto = self._img_arbol = None
        self.vista_actual = clave
        for k, b in self.botones_vista.items():
            b.config(bg=C_PRIMARIO if k == clave else C_OSCURO,
                     activebackground=C_PRIMARIO if k == clave else C_OSCURO_HOVER)
        getattr(self, f"vista_{clave}")()
        self.actualizar_estado()

    def refrescar(self, seleccionar=None):
        if seleccionar:
            self.sel_persona = seleccionar
        self.actualizar_titulo()
        if self.vista_actual:
            self.mostrar_vista(self.vista_actual)

    def actualizar_titulo(self):
        nombre = os.path.basename(self.m.ruta) if self.m.ruta else "Sin título"
        self.root.title(f"{'● ' if self.m.modificado else ''}{nombre} — {APP_NOMBRE}")

    def actualizar_estado(self):
        m = self.m
        ruta = m.ruta or "proyecto sin guardar"
        guardado = "cambios sin guardar" if m.modificado else "guardado"
        self.var_estado.set(f"  {len(m.personas)} personas  ·  {len(m.familias)} familias  ·  "
                            f"{ruta}  ·  {guardado}")

    def cabecera(self, titulo, derecha=None):
        cab = tk.Frame(self.contenido, bg=C_FONDO)
        cab.pack(fill="x", padx=24, pady=(18, 8))
        tk.Label(cab, text=titulo, font=fuente(20, True), bg=C_FONDO, fg=C_OSCURO).pack(side="left")
        return cab

    def barra_botones(self, botones):
        fila = tk.Frame(self.contenido, bg=C_FONDO)
        fila.pack(fill="x", padx=24, pady=(0, 10))
        for texto, color, cmd in botones:
            boton(fila, texto, color, cmd).pack(side="left", padx=(0, 8))
        return fila

    def etiqueta_persona(self, pid):
        d = self.m.personas.get(pid, {})
        nac, fal = d.get("nacimiento", ""), d.get("fallecimiento", "")
        fechas = f" ({nac or '?'}–{fal})" if (nac or fal) else ""
        return f"{self.m.nombre(pid)}{fechas}"

    # ---------------- Archivo ----------------
    def confirmar_descartar(self):
        if not self.m.modificado:
            return True
        r = messagebox.askyesnocancel(
            "Cambios sin guardar", "Hay cambios sin guardar. ¿Quieres guardarlos antes de continuar?")
        if r is None:
            return False
        return self.guardar() if r else True

    def nuevo(self):
        if not self.confirmar_descartar():
            return
        self.m.reiniciar()
        self.sel_persona = None
        self.refrescar()

    def abrir(self):
        if not self.confirmar_descartar():
            return
        ruta = filedialog.askopenfilename(title="Abrir proyecto",
                                          filetypes=[("Proyecto genealógico", "*.json"), ("Todos", "*.*")])
        if not ruta:
            return
        try:
            self.m.cargar(ruta)
        except (ErrorProyecto, OSError) as e:
            log.exception("Error al abrir %s", ruta)
            messagebox.showerror("No se pudo abrir", str(e))
            return
        self.sel_persona = None
        self.refrescar()

    def guardar(self):
        if not self.m.ruta:
            return self.guardar_como()
        return self._guardar_en(self.m.ruta)

    def guardar_como(self):
        ruta = filedialog.asksaveasfilename(
            title="Guardar proyecto", defaultextension=".json",
            initialfile=os.path.basename(self.m.ruta) if self.m.ruta else "mi_arbol.json",
            filetypes=[("Proyecto genealógico", "*.json")])
        return self._guardar_en(ruta) if ruta else False

    def _guardar_en(self, ruta):
        try:
            self.m.guardar(ruta)
        except OSError as e:
            log.exception("Error al guardar %s", ruta)
            messagebox.showerror("No se pudo guardar", f"{e}\n\nTus datos siguen abiertos en el programa.")
            return False
        self.actualizar_titulo()
        self.actualizar_estado()
        return True

    def salir(self):
        if self.confirmar_descartar():
            self.root.destroy()

    def acerca_de(self):
        messagebox.showinfo("Acerca de", f"{APP_NOMBRE}\nVersión {VERSION}\n\nAutor: {AUTOR}")

    def mostrar_ayuda(self):
        messagebox.showinfo(
            "Guía rápida",
            "• Personas: añade, edita (doble clic) o elimina (tecla Supr).\n"
            "• Los cónyuges y las familias se crean y se mantienen solos a partir de las fichas.\n"
            "• Árbol gráfico: necesita Graphviz instalado (graphviz.org).\n"
            "• Atajos: Ctrl+N nuevo, Ctrl+O abrir, Ctrl+S guardar.\n"
            "• Se crea una copia .bak del archivo anterior cada vez que guardas.")

    # ================== VISTA: PERSONAS ==================
    def vista_personas(self):
        cab = self.cabecera("Personas")
        self.var_buscar = tk.StringVar(value=self.texto_busqueda)
        ttk.Entry(cab, textvariable=self.var_buscar, width=28).pack(side="right")
        tk.Label(cab, text="🔍 Buscar:", bg=C_FONDO, fg=C_GRIS, font=fuente(10)).pack(side="right", padx=6)
        self.var_buscar.trace_add("write", self._buscar_cambiado)

        self.barra_botones([("➕ Añadir", C_PRIMARIO, lambda: DialogoPersona(self)),
                            ("✏️ Editar", C_AVISO, self.editar_persona),
                            ("🗑 Eliminar", C_PELIGRO, self.eliminar_persona)])

        detalle = tk.Frame(self.contenido, bg=C_BLANCO, height=170, highlightthickness=1,
                           highlightbackground=C_BORDE)
        detalle.pack(side="bottom", fill="x", padx=24, pady=(8, 16))
        detalle.pack_propagate(False)
        self.lbl_foto = tk.Label(detalle, bg=C_BLANCO, width=18)
        self.lbl_foto.pack(side="left", padx=12, pady=8)
        self.lbl_detalle = tk.Label(detalle, bg=C_BLANCO, fg=C_OSCURO, font=fuente(10),
                                    justify="left", anchor="nw", wraplength=800)
        self.lbl_detalle.pack(side="left", fill="both", expand=True, padx=8, pady=10)

        cols = [("nombre", "Nombre", 260, "w"), ("sexo", "Sexo", 90, "center"),
                ("estado", "Estado civil", 110, "center"), ("padre", "Padre", 190, "w"),
                ("madre", "Madre", 190, "w"), ("nac", "Nacimiento", 90, "center"),
                ("fal", "Fallecimiento", 100, "center")]
        marco, self.tree_p = crear_tree(self.contenido, cols)
        marco.pack(fill="both", expand=True, padx=24)
        for cid, titulo, _a, _b in cols:
            self.tree_p.heading(cid, text=titulo, command=lambda c=cid: self.ordenar_personas(c))
        self.tree_p.bind("<<TreeviewSelect>>", self._persona_seleccionada)
        self.tree_p.bind("<Double-1>", lambda e: self.editar_persona())
        self.tree_p.bind("<Delete>", lambda e: self.eliminar_persona())
        self.llenar_personas()

    def _buscar_cambiado(self, *_):
        self.texto_busqueda = self.var_buscar.get()
        self.llenar_personas()

    def ordenar_personas(self, col):
        actual, desc = self.orden_personas
        self.orden_personas = (col, (not desc) if col == actual else False)
        self.llenar_personas()

    def _clave_orden(self, pid, col):
        d = self.m.personas[pid]
        if col in ("nac", "fal"):
            v = a_int(d.get("nacimiento" if col == "nac" else "fallecimiento"))
            return (v is None, v or 0)
        if col == "sexo":
            return d.get("sexo", "")
        if col == "estado":
            return d.get("estado_civil", "")
        if col in ("padre", "madre"):
            return normalizar(self.m.padre_madre(pid)[0 if col == "padre" else 1])
        return normalizar(self.m.nombre(pid))

    def llenar_personas(self):
        tree = self.tree_p
        tree.delete(*tree.get_children())
        filtro = normalizar(self.texto_busqueda.strip())
        col, desc = self.orden_personas
        ids = [p for p in self.m.personas if not filtro or filtro in normalizar(self.m.nombre(p))]
        ids.sort(key=lambda p: self._clave_orden(p, col), reverse=desc)
        for pid in ids:
            d = self.m.personas[pid]
            padre, madre = self.m.padre_madre(pid)
            tree.insert("", "end", iid=pid, values=(
                self.m.nombre(pid), d.get("sexo", ""), d.get("estado_civil", ""),
                padre, madre, d.get("nacimiento", ""), d.get("fallecimiento", "")))
        if self.sel_persona in self.m.personas and tree.exists(self.sel_persona):
            tree.selection_set(self.sel_persona)
            tree.see(self.sel_persona)
        else:
            self.sel_persona = None
        self.mostrar_detalle()

    def _persona_seleccionada(self, _e=None):
        sel = self.tree_p.selection()
        self.sel_persona = sel[0] if sel else None
        self.mostrar_detalle()

    def mostrar_detalle(self):
        pid = self.sel_persona
        if not pid or pid not in self.m.personas:
            self.lbl_foto.config(image="", text="")
            self._img_foto = None
            self.lbl_detalle.config(text="Selecciona una persona para ver su ficha.", fg=C_GRIS)
            return
        d = self.m.personas[pid]
        self._img_foto = cargar_miniatura(d.get("foto", ""), 130)
        if self._img_foto:
            self.lbl_foto.config(image=self._img_foto, text="")
        else:
            self.lbl_foto.config(image="", text="Sin foto" if not d.get("foto") else "Foto no\ndisponible",
                                 fg=C_GRIS_CLARO)
        n, f = a_int(d.get("nacimiento")), a_int(d.get("fallecimiento"))
        edad = ""
        if n and f:
            edad = f"  ·  vivió {f - n} años"
        elif n and 0 <= datetime.date.today().year - n <= 110:
            edad = f"  ·  {datetime.date.today().year - n} años aprox."
        conyuges = ", ".join(self.m.nombre(c) for c in d.get("conyuges", [])) or "—"
        hijos = ", ".join(self.m.nombre(h) for h in self.m.hijos_de(pid)) or "—"
        lineas = [
            self.m.nombre(pid),
            f"{d.get('sexo', '')}  ·  {d.get('estado_civil', '')}{edad}",
            f"Nacimiento: {d.get('nacimiento') or '—'}    Fallecimiento: {d.get('fallecimiento') or '—'}"
            f"    Lugar: {d.get('lugar') or '—'}",
            f"Cónyuges: {conyuges}",
            f"Hijos: {hijos}",
        ]
        self.lbl_detalle.config(text="\n".join(lineas), fg=C_OSCURO)

    def editar_persona(self):
        if not self.sel_persona:
            messagebox.showinfo("Editar", "Selecciona primero una persona de la lista.")
            return
        DialogoPersona(self, self.sel_persona)

    def eliminar_persona(self):
        pid = self.sel_persona
        if not pid:
            messagebox.showinfo("Eliminar", "Selecciona primero una persona de la lista.")
            return
        if not messagebox.askyesno("Eliminar persona",
                                   f"¿Eliminar a {self.m.nombre(pid)}?\nEsta acción no se puede deshacer."):
            return
        motivo = self.m.eliminar_persona(pid)
        if motivo:
            messagebox.showwarning("No se puede eliminar", motivo)
            return
        self.sel_persona = None
        self.refrescar()

    # ================== VISTA: RELACIONES ==================
    def vista_relaciones(self):
        self.cabecera("Relaciones familiares")
        opciones = self.m.opciones_personas()
        self._rel_l2i = dict(opciones)
        i2l = {i: l for l, i in opciones}
        fila = tk.Frame(self.contenido, bg=C_FONDO)
        fila.pack(fill="x", padx=24, pady=(0, 10))
        tk.Label(fila, text="Persona:", bg=C_FONDO, font=fuente(10, True), fg=C_OSCURO).pack(side="left")
        self.cb_rel = ttk.Combobox(fila, values=[l for l, _ in opciones], state="readonly", width=50)
        self.cb_rel.pack(side="left", padx=10)
        self.cb_rel.bind("<<ComboboxSelected>>", lambda e: self.mostrar_relaciones())
        if self.sel_persona in i2l:
            self.cb_rel.set(i2l[self.sel_persona])

        marco = tk.Frame(self.contenido, bg=C_BLANCO, highlightthickness=1, highlightbackground=C_BORDE)
        marco.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        self.txt_rel = tk.Text(marco, wrap="word", bg=C_BLANCO, fg=C_OSCURO, font=fuente(11),
                               relief="flat", padx=20, pady=16, state="disabled", cursor="arrow")
        self.txt_rel.pack(fill="both", expand=True)
        self.txt_rel.tag_configure("titulo", font=fuente(11, True), foreground=C_PRIMARIO, spacing1=10)
        self.mostrar_relaciones()

    def mostrar_relaciones(self):
        pid = self._rel_l2i.get(self.cb_rel.get())
        t = self.txt_rel
        t.config(state="normal")
        t.delete("1.0", "end")
        if not pid:
            t.insert("end", "Selecciona una persona para ver sus relaciones.")
            t.config(state="disabled")
            return
        m, d = self.m, self.m.personas[pid]
        self.sel_persona = pid

        def bloque(titulo, ids):
            t.insert("end", f"{titulo}\n", "titulo")
            if ids:
                for i in ids:
                    t.insert("end", f"   • {self.etiqueta_persona(i)}\n")
            else:
                t.insert("end", "   —\n")

        padres = [p for p in d.get("padres", []) if p in m.personas]
        abuelos = list(dict.fromkeys(a for p in padres for a in m.personas[p].get("padres", [])))
        completos, medios = m.hermanos_de(pid)
        hijos = m.hijos_de(pid)
        nietos = list(dict.fromkeys(n for h in hijos for n in m.hijos_de(h)))
        t.insert("end", f"{self.etiqueta_persona(pid)}\n", "titulo")
        bloque("Progenitores", padres)
        bloque("Abuelos", abuelos)
        bloque("Hermanos", completos)
        bloque("Medio hermanos", medios)
        bloque("Cónyuges", d.get("conyuges", []))
        bloque("Hijos", hijos)
        bloque("Nietos", nietos)
        t.config(state="disabled")

    # ================== VISTA: FAMILIAS ==================
    def vista_familias(self):
        self.cabecera("Familias")
        self.barra_botones([("➕ Nueva familia", C_PRIMARIO, lambda: DialogoFamilia(self)),
                            ("🗑 Eliminar familia", C_PELIGRO, self.eliminar_familia)])
        cols = [("padres", "Progenitores", 380, "w"), ("n", "Hijos", 70, "center"),
                ("hijos", "Nombres de los hijos", 520, "w")]
        marco, self.tree_f = crear_tree(self.contenido, cols)
        marco.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        self.tree_f.bind("<Delete>", lambda e: self.eliminar_familia())
        filas = []
        for fid, fd in self.m.familias.items():
            padres = " y ".join(self.m.nombre(p) for p in fd["padres"]) or "Desconocidos"
            hijos = ", ".join(self.m.nombre(h) for h in fd["hijos"])
            filas.append((normalizar(padres), fid, (padres, len(fd["hijos"]), hijos)))
        for _k, fid, valores in sorted(filas):
            self.tree_f.insert("", "end", iid=fid, values=valores)

    def eliminar_familia(self):
        sel = self.tree_f.selection()
        if not sel:
            messagebox.showinfo("Eliminar", "Selecciona primero una familia.")
            return
        if not messagebox.askyesno("Eliminar familia",
                                   "¿Eliminar esta familia?\nSi son cónyuges, se quitará también el vínculo conyugal."):
            return
        motivo = self.m.eliminar_familia(sel[0])
        if motivo:
            messagebox.showwarning("No se puede eliminar", motivo)
            return
        self.refrescar()

    # ================== VISTA: ÁRBOL GRÁFICO ==================
    def vista_grafico(self):
        self.cabecera("Árbol gráfico")
        dot_ok = bool(self.m.buscar_dot())
        fila = self.barra_botones([("🔄 Actualizar vista previa", C_PRIMARIO, self.actualizar_vista_previa),
                                   ("💾 Exportar (PNG / SVG / PDF)…", C_OK, self.exportar_grafico)])
        tk.Label(fila, text="Graphviz detectado ✔" if dot_ok else "Graphviz NO encontrado ✖ (graphviz.org)",
                 bg=C_FONDO, fg=C_OK if dot_ok else C_PELIGRO, font=fuente(10, True)).pack(side="left", padx=12)
        marco = tk.Frame(self.contenido, bg=C_BLANCO, highlightthickness=1, highlightbackground=C_BORDE)
        marco.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        self.canvas_arbol = tk.Canvas(marco, bg=C_BLANCO, highlightthickness=0)
        sby = ttk.Scrollbar(marco, orient="vertical", command=self.canvas_arbol.yview)
        sbx = ttk.Scrollbar(marco, orient="horizontal", command=self.canvas_arbol.xview)
        self.canvas_arbol.configure(yscrollcommand=sby.set, xscrollcommand=sbx.set)
        sby.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        self.canvas_arbol.pack(fill="both", expand=True)
        if not self.m.personas:
            self.canvas_arbol.create_text(30, 30, anchor="nw", fill=C_GRIS, font=fuente(12),
                                          text="Añade personas para poder generar el árbol.")
        elif Image is None:
            self.canvas_arbol.create_text(30, 30, anchor="nw", fill=C_GRIS, font=fuente(12),
                                          text="La vista previa necesita Pillow (pip install pillow).\n"
                                               "Puedes exportar el gráfico igualmente.")
        else:
            self.canvas_arbol.create_text(30, 30, anchor="nw", fill=C_GRIS, font=fuente(12),
                                          text="Pulsa «Actualizar vista previa» para dibujar el árbol.")

    def actualizar_vista_previa(self):
        if not self.m.personas:
            messagebox.showinfo("Árbol gráfico", "Aún no hay personas en el proyecto.")
            return
        if Image is None:
            messagebox.showinfo("Vista previa", "Instala Pillow para ver la vista previa, o usa Exportar.")
            return
        tmp = os.path.join(tempfile.gettempdir(), "arbol_vista_previa.png")
        try:
            self.root.config(cursor="watch")
            self.root.update_idletasks()
            self.m.renderizar(tmp)
            with Image.open(tmp) as img:
                img.load()
                ancho_max = max(600, self.canvas_arbol.winfo_width() - 20)
                if img.width > ancho_max:
                    img = img.resize((ancho_max, int(img.height * ancho_max / img.width)),
                                     Image.LANCZOS)
                self._img_arbol = ImageTk.PhotoImage(img.copy())
        except RuntimeError as e:
            messagebox.showerror("No se pudo generar el gráfico", str(e))
            return
        finally:
            self.root.config(cursor="")
        c = self.canvas_arbol
        c.delete("all")
        c.create_image(10, 10, anchor="nw", image=self._img_arbol)
        c.configure(scrollregion=(0, 0, self._img_arbol.width() + 20, self._img_arbol.height() + 20))

    def exportar_grafico(self):
        if not self.m.personas:
            messagebox.showinfo("Árbol gráfico", "Aún no hay personas en el proyecto.")
            return
        inicial = os.path.dirname(self.m.ruta) if self.m.ruta else os.path.expanduser("~")
        ruta = filedialog.asksaveasfilename(
            title="Exportar árbol", defaultextension=".png", initialdir=inicial,
            initialfile="arbol_genealogico.png",
            filetypes=[("Imagen PNG", "*.png"), ("Vectorial SVG", "*.svg"), ("Documento PDF", "*.pdf")])
        if not ruta:
            return
        try:
            self.m.renderizar(ruta)
        except (RuntimeError, OSError) as e:
            messagebox.showerror("No se pudo exportar", str(e))
            return
        if messagebox.askyesno("Exportado", f"Gráfico guardado en:\n{ruta}\n\n¿Abrirlo ahora?"):
            if not abrir_archivo(ruta):
                messagebox.showinfo("Abrir", "No se pudo abrir automáticamente. Búscalo en esa carpeta.")

    # ================== VISTA: LUGARES ==================
    def vista_lugares(self):
        self.cabecera("Lugares")
        cols = [("lugar", "Lugar", 320, "w"), ("n", "Personas", 80, "center"),
                ("nombres", "Nombres", 560, "w")]
        marco, tree = crear_tree(self.contenido, cols)
        marco.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        por_lugar = {}
        for pid, d in self.m.personas.items():
            lugar = (d.get("lugar") or "").strip()
            if lugar and lugar.lower() not in ("(ninguno)", "ninguno"):
                por_lugar.setdefault(lugar, []).append(self.m.nombre(pid))
        for lugar in sorted(por_lugar, key=normalizar):
            nombres = sorted(por_lugar[lugar], key=normalizar)
            tree.insert("", "end", values=(lugar, len(nombres), ", ".join(nombres)))
        if not por_lugar:
            tk.Label(self.contenido, text="Aún no hay lugares registrados.", bg=C_FONDO,
                     fg=C_GRIS, font=fuente(11)).pack(pady=6)

    # ================== VISTA: MEDIOS ==================
    def vista_medios(self):
        self.cabecera("Medios")
        self.barra_botones([("➕ Añadir", C_PRIMARIO, lambda: DialogoMedio(self)),
                            ("📂 Abrir", C_TURQUESA, self.abrir_medio),
                            ("🗑 Eliminar", C_PELIGRO, self.eliminar_medio)])
        cols = [("titulo", "Título", 260, "w"), ("tipo", "Tipo", 80, "center"),
                ("persona", "Persona", 220, "w"), ("ruta", "Archivo", 460, "w")]
        marco, self.tree_m = crear_tree(self.contenido, cols)
        marco.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        self.tree_m.tag_configure("falta", foreground=C_PELIGRO)
        self.tree_m.bind("<Double-1>", lambda e: self.abrir_medio())
        self.tree_m.bind("<Delete>", lambda e: self.eliminar_medio())
        for mid, md in self.m.medios.items():
            ruta = md.get("ruta", "")
            existe = os.path.isfile(ruta)
            self.tree_m.insert("", "end", iid=mid, tags=() if existe else ("falta",), values=(
                md.get("titulo", ""), md.get("tipo", ""), self.m.nombre(md.get("persona_id", "")) or "—",
                ruta if existe else f"{ruta}  (no encontrado)"))

    def _medio_seleccionado(self):
        sel = self.tree_m.selection()
        if not sel:
            messagebox.showinfo("Medios", "Selecciona primero un medio de la lista.")
            return None
        return sel[0]

    def abrir_medio(self):
        mid = self._medio_seleccionado()
        if not mid:
            return
        ruta = self.m.medios[mid].get("ruta", "")
        if not os.path.isfile(ruta):
            messagebox.showwarning("Archivo no encontrado", f"No existe el archivo:\n{ruta}")
        elif not abrir_archivo(ruta):
            messagebox.showwarning("Medios", "No se pudo abrir el archivo.")

    def eliminar_medio(self):
        mid = self._medio_seleccionado()
        if mid and messagebox.askyesno("Eliminar medio",
                                       "¿Quitar este medio del proyecto?\n(El archivo original no se borra.)"):
            self.m.eliminar_medio(mid)
            self.refrescar()


def main():
    try:
        root = tk.Tk()
        App(root)
        root.mainloop()
    except Exception:
        log.exception("Error fatal al iniciar")
        raise


if __name__ == "__main__":
    main()
