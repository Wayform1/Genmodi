"""Genmodi - Gestor genealógico (versión 3.6).

Pensado para funcionar en cualquier PC sin instalar nada a mano:
  * El árbol se calcula y dibuja con código propio (sin Graphviz ni programas externos).
  * Exporta a SVG sin dependencias; a PNG/PDF usa Pillow.
  * Si falta Pillow y se ejecuta como .pyw, lo instala solo (carpeta privada) la primera vez.
  * Se puede empaquetar en un único .exe (ver crear_exe.bat) que ya incluye todo.

Compatible con los proyectos .json creados con versiones anteriores.
"""

import datetime
import importlib
import json
import math
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unicodedata
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont
from xml.sax.saxutils import escape as xml_escape

# Carpeta privada donde se instalan componentes extra (sin permisos de administrador ni
# tocar el Python del sistema). Se añade al path antes de intentar importar Pillow.
LIBS_DIR = os.path.join(os.path.expanduser("~"), ".genmodi", "libs")
if os.path.isdir(LIBS_DIR) and LIBS_DIR not in sys.path:
    sys.path.append(LIBS_DIR)

Image = ImageOps = ImageTk = ImageDraw = ImageFont = None  # Pillow es opcional


def cargar_pillow():
    """Importa Pillow si está disponible. Devuelve True/False."""
    global Image, ImageOps, ImageTk, ImageDraw, ImageFont
    try:
        from PIL import Image as _i, ImageOps as _o, ImageTk as _t
        from PIL import ImageDraw as _d, ImageFont as _f
    except Exception:  # ImportError, o DLL dañada en algunos Windows
        return False
    Image, ImageOps, ImageTk, ImageDraw, ImageFont = _i, _o, _t, _d, _f
    return True


cargar_pillow()

APP_NOMBRE = "Genmodi"
VERSION = "3.6"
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

RUTA_LOG = os.path.join(os.path.expanduser("~"), "genmodi.log")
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


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def parsear_fecha(iso):
    """'AAAA-MM-DD' -> datetime.date, o None si está vacía o no es válida."""
    try:
        return datetime.date.fromisoformat(iso) if iso else None
    except (ValueError, TypeError):
        return None


def texto_fecha(datos, campo):
    """Texto para mostrar: 'dd/mm/aaaa' si hay fecha completa; si no, solo el año."""
    f = parsear_fecha(datos.get("fecha_" + campo, ""))
    if f:
        return f"{f.day:02d}/{f.month:02d}/{f.year}"
    return datos.get(campo, "") or ""


def clave_fecha(datos, campo):
    """Clave de ordenación (las fechas desconocidas van al final)."""
    f = parsear_fecha(datos.get("fecha_" + campo, ""))
    if f:
        return (False, f.year, f.month, f.day)
    y = a_int(datos.get(campo))
    return (y is None, y or 0, 0, 0)


TIPOS_FIN = {"divorcio": "Divorcio", "viudedad": "Viudedad"}


def texto_matrimonio(mat):
    """Resumen legible de los datos de un matrimonio ('' si no hay datos)."""
    if not mat:
        return ""
    partes = [texto_fecha(mat, "inicio"), (mat.get("lugar") or "").strip()]
    tipo = TIPOS_FIN.get(mat.get("fin_tipo", ""))
    if tipo:
        partes.append(f"{tipo} {texto_fecha(mat, 'fin')}".strip())
    return " · ".join(p for p in partes if p)


def etiqueta_matrimonio(mat):
    """Líneas cortas para el gráfico, p. ej. ['m. 1965', 'div. 1980'] (vacío si no hay datos)."""
    if not mat:
        return []
    lineas = []
    if mat.get("inicio"):
        lineas.append(f"m. {mat['inicio']}")
    tipo = mat.get("fin_tipo")
    if tipo in TIPOS_FIN:
        fin = mat.get("fin") or ""
        abreviatura = {"divorcio": "div.", "viudedad": "viud."}[tipo]
        lineas.append(f"{abreviatura} {fin}" if fin else TIPOS_FIN[tipo].lower())
    return lineas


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
        "fecha_nacimiento": "",    # 'AAAA-MM-DD' solo si se conoce la fecha exacta
        "fecha_fallecimiento": "",
        "lugar": "",               # Lugar de NACIMIENTO (nombre antiguo, se conserva por compatibilidad)
        "lugar_fallecimiento": "",
        "foto": "",
        "padres": None,
    }

    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.personas = {}
        self.familias = {}
        self.matrimonios = {}  # {"idA|idB": datos}: independientes del vínculo conyugal actual
        self.medios_conservados = {}  # Dato de versiones antiguas: no se muestra, pero no se pierde
        self.contador_id = 1
        self.contador_fam_id = 1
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

    def edad_texto(self, d):
        """Texto de edad ('vivió 83 años', '86 años aprox.'...) o '' si no se puede calcular."""
        hoy = datetime.date.today()
        fn = parsear_fecha(d.get("fecha_nacimiento", ""))
        ff = parsear_fecha(d.get("fecha_fallecimiento", ""))
        n, f = a_int(d.get("nacimiento")), a_int(d.get("fallecimiento"))

        def anios(a, b):
            return b.year - a.year - ((b.month, b.day) < (a.month, a.day))

        if fn and ff:
            return f"vivió {anios(fn, ff)} años"
        if n is not None and f is not None:
            return f"vivió {f - n} años aprox."
        if n is not None and f is None and not d.get("fallecimiento"):
            edad = anios(fn, hoy) if fn else hoy.year - n
            if 0 <= edad <= 110:
                return f"{edad} años" if fn else f"{edad} años aprox."
        return ""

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
        """{lugar: {"nacimiento": [ids], "fallecimiento": [ids], "matrimonio": [claves "idA|idB"]}}.

        'Segovia', 'segovia' y ' Segovia ' cuentan como el mismo lugar.
        """
        res, nombre_de = {}, {}
        for pid, d in self.personas.items():
            for campo, clave in (("lugar", "nacimiento"), ("lugar_fallecimiento", "fallecimiento")):
                lugar = (d.get(campo) or "").strip()
                if not lugar or lugar.lower() in ("(ninguno)", "ninguno"):
                    continue
                k = normalizar(lugar)
                nombre_de.setdefault(k, lugar)
                res.setdefault(k, {"nacimiento": [], "fallecimiento": [], "matrimonio": []})[clave].append(pid)
        for clave_par, mat in self.matrimonios.items():
            lugar = (mat.get("lugar") or "").strip()
            if lugar and lugar.lower() not in ("(ninguno)", "ninguno"):
                k = normalizar(lugar)
                nombre_de.setdefault(k, lugar)
                res.setdefault(k, {"nacimiento": [], "fallecimiento": [], "matrimonio": []})["matrimonio"].append(clave_par)
        return {nombre_de[k]: res[k] for k in sorted(res)}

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
        fn = parsear_fecha(info.get("fecha_nacimiento", ""))
        ff = parsear_fecha(info.get("fecha_fallecimiento", ""))
        hoy = datetime.date.today()
        if fn and fn > hoy:
            errores.append("Nacimiento: la fecha está en el futuro.")
        if ff and ff > hoy:
            errores.append("Fallecimiento: la fecha está en el futuro.")
        if fn and ff and ff < fn and not (n is not None and f is not None and f < n):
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
        for campo in ("nacimiento", "fallecimiento"):
            fecha = parsear_fecha(datos.get("fecha_" + campo, ""))
            datos["fecha_" + campo] = fecha.isoformat() if fecha else ""
            if fecha:
                datos[campo] = str(fecha.year)  # El año es el dato "principal" del resto del programa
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
        for clave in [k for k in self.matrimonios if pid in k.split("|")]:
            del self.matrimonios[clave]  # Un matrimonio no puede existir sin sus dos personas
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

        # 5. Matrimonios: se conservan aunque ya no haya vínculo, pero no con personas inexistentes
        for k in list(self.matrimonios):
            a, _, b = k.partition("|")
            if a == b or a not in self.personas or b not in self.personas:
                del self.matrimonios[k]

    # ---------------- Matrimonios ----------------
    @staticmethod
    def _normalizar_matrimonio(d):
        """Deja los datos del matrimonio limpios y coherentes ({} si no hay nada)."""
        res = {}
        for campo in ("inicio", "fin"):
            f = parsear_fecha(d.get("fecha_" + campo, ""))
            res["fecha_" + campo] = f.isoformat() if f else ""
            res[campo] = str(f.year) if f else str(d.get(campo, "") or "").strip()
        res["lugar"] = str(d.get("lugar", "") or "").strip()
        res["fin_tipo"] = d.get("fin_tipo") if d.get("fin_tipo") in TIPOS_FIN else ""
        if not res["fin_tipo"]:
            res["fin"] = res["fecha_fin"] = ""
        return res if any(res.values()) else {}

    @staticmethod
    def _clave_pareja(a, b):
        return "|".join(sorted((a, b)))

    def matrimonio(self, a, b):
        """Datos del matrimonio entre a y b ({} si no hay), aunque ya no sean cónyuges."""
        return dict(self.matrimonios.get(self._clave_pareja(a, b), {}))

    def matrimonios_anteriores(self, pid):
        """[(otra_persona, datos)] de matrimonios registrados sin vínculo conyugal vigente."""
        res = []
        for clave, mat in self.matrimonios.items():
            a, _, b = clave.partition("|")
            if pid not in (a, b):
                continue
            otro = b if a == pid else a
            if otro in self.personas and otro not in self.personas.get(pid, {}).get("conyuges", []):
                res.append((otro, dict(mat)))
        res.sort(key=lambda t: (a_int(t[1].get("inicio")) or 9999, normalizar(self.nombre(t[0]))))
        return res

    def anios_persona(self, pid):
        d = self.personas.get(pid, {})
        return a_int(d.get("nacimiento")), a_int(d.get("fallecimiento"))

    def validar_matrimonio(self, datos, anios_a, anios_b):
        """(errores, avisos). anios_x = (año_nacimiento, año_fallecimiento) de cada cónyuge."""
        errores, avisos = [], []
        hoy = datetime.date.today()
        ini_f = parsear_fecha(datos.get("fecha_inicio", ""))
        ini = ini_f.year if ini_f else a_int(datos.get("inicio"))
        con_fin = datos.get("fin_tipo") in TIPOS_FIN
        fin_f = parsear_fecha(datos.get("fecha_fin", "")) if con_fin else None
        fin = (fin_f.year if fin_f else a_int(datos.get("fin"))) if con_fin else None
        if datos.get("inicio") and ini is None:
            errores.append("El año del matrimonio no es válido.")
        if con_fin and datos.get("fin") and fin is None:
            errores.append("El año de fin del matrimonio no es válido.")
        if (ini_f and ini_f > hoy) or (ini is not None and ini > hoy.year):
            errores.append("La fecha del matrimonio está en el futuro.")
        if (fin_f and fin_f > hoy) or (fin is not None and fin > hoy.year):
            errores.append("La fecha de fin del matrimonio está en el futuro.")
        if ini is not None and fin is not None and (
                fin < ini or (ini_f and fin_f and fin_f < ini_f)):
            errores.append("El fin del matrimonio no puede ser anterior a su inicio.")
        if ini is not None:
            for nac, fal in (anios_a, anios_b):
                if nac is not None and ini < nac:
                    errores.append("El matrimonio es anterior al nacimiento de uno de los cónyuges.")
                elif nac is not None and ini - nac < 14:
                    avisos.append(f"Uno de los cónyuges tendría solo {ini - nac} años al casarse.")
                if fal is not None and ini > fal:
                    errores.append("El matrimonio es posterior al fallecimiento de uno de los cónyuges.")
        return list(dict.fromkeys(errores)), list(dict.fromkeys(avisos))

    def guardar_matrimonio(self, a, b, datos):
        """Devuelve None si se guardó, o un texto con el motivo del rechazo.

        Los datos se guardan para la pareja, no para el vínculo: siguen ahí aunque
        dejen de figurar como cónyuges.
        """
        if a == b or a not in self.personas or b not in self.personas:
            return "Hacen falta dos personas distintas que existan en el proyecto."
        mat = self._normalizar_matrimonio(datos)
        clave = self._clave_pareja(a, b)
        if mat:
            self.matrimonios[clave] = mat
        else:
            self.matrimonios.pop(clave, None)
        self.modificado = True
        return None

    def eliminar_matrimonio(self, a, b):
        if self.matrimonios.pop(self._clave_pareja(a, b), None) is not None:
            self.modificado = True

    # ---------------- Árbol de una persona ----------------
    def subarbol(self, foco, modo="ambos", generaciones=None, hermanos="no"):
        """IDs a mostrar para una persona ('antepasados', 'descendientes' o 'ambos').

        Devuelve None si hay que mostrar todo el árbol. 'generaciones' limita cuántas
        generaciones se recorren hacia arriba y hacia abajo (None = todas).
        hermanos: 'no'; 'persona' (hermanos y medio hermanos de la persona central);
        'rama' (los de la persona central y los de cada antepasado mostrado: tíos, etc.).
        Para dibujar a los hermanos se añaden también sus progenitores.
        """
        pers = self.personas
        if modo == "todos" or foco not in pers:
            return None
        limite = generaciones if generaciones and generaciones > 0 else None
        hijos = {}
        for h, d in pers.items():
            for x in d["padres"]:
                hijos.setdefault(x, []).append(h)
        incl, ancestros = {foco}, set()
        if modo in ("antepasados", "ambos"):
            nivel, g = [foco], 0
            while nivel and (limite is None or g < limite):
                sig = []
                for p in nivel:
                    for x in pers[p]["padres"]:
                        if x in pers and x not in incl:
                            incl.add(x)
                            ancestros.add(x)
                            sig.append(x)
                nivel, g = sig, g + 1
        if modo in ("descendientes", "ambos"):
            desc, nivel, g = set(), [foco], 0
            while nivel and (limite is None or g < limite):
                sig = []
                for p in nivel:
                    for h in hijos.get(p, []):
                        if h != foco and h not in desc:
                            desc.add(h)
                            sig.append(h)
                nivel, g = sig, g + 1
            incl |= desc
            for h in desc:  # El otro progenitor de cada descendiente, para dibujar bien su familia
                incl.update(x for x in pers[h]["padres"] if x in pers)
            for p in desc | {foco}:  # y los cónyuges
                incl.update(c for c in pers[p]["conyuges"] if c in pers)
        if hermanos in ("persona", "rama"):
            base = [foco] + (sorted(ancestros) if hermanos == "rama" else [])
            for p in base:
                progenitores = [x for x in pers[p]["padres"] if x in pers]
                hermanos_p = {h for x in progenitores for h in hijos.get(x, [])} - {p}
                if not hermanos_p:
                    continue  # Sin hermanos no hay nada que añadir (ni siquiera los padres)
                incl.update(progenitores)
                for h in hermanos_p:
                    incl.add(h)
                    incl.update(x for x in pers[h]["padres"] if x in pers)
        return incl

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
        data = {
            "version": VERSION,
            "contador_id": self.contador_id,
            "contador_fam_id": self.contador_fam_id,
            "familia": personas,
            "familias_conyugales": self.familias,
        }
        if self.matrimonios:
            data["matrimonios"] = self.matrimonios
        if self.medios_conservados:
            data["medios"] = self.medios_conservados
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
            for campo in ("nacimiento", "fallecimiento"):
                fecha = parsear_fecha(ficha.get("fecha_" + campo, ""))
                ficha["fecha_" + campo] = fecha.isoformat() if fecha else ""
                if fecha:
                    ficha[campo] = str(fecha.year)
            nuevo.personas[pid] = ficha
        for fid, fd in data.get("familias_conyugales", {}).items():
            if isinstance(fd, dict):
                nuevo.familias[fid] = {"padres": list(fd.get("padres", [])),
                                       "hijos": list(fd.get("hijos", []))}
                # Archivos de la 3.5: el matrimonio colgaba de la familia; ahora es de la pareja
                if isinstance(fd.get("matrimonio"), dict) and len(fd.get("padres", [])) == 2:
                    mat = self._normalizar_matrimonio(fd["matrimonio"])
                    if mat:
                        nuevo.matrimonios.setdefault(self._clave_pareja(*fd["padres"]), mat)
        if isinstance(data.get("matrimonios"), dict):
            for clave, mat in data["matrimonios"].items():
                a, _, b = str(clave).partition("|")
                if a and b and isinstance(mat, dict):
                    mat = self._normalizar_matrimonio(mat)
                    if mat:
                        nuevo.matrimonios[self._clave_pareja(a, b)] = mat
        if isinstance(data.get("medios"), dict):
            nuevo.medios_conservados = data["medios"]  # Se conserva tal cual, sin mostrarse

        def maximo(claves, prefijo):
            nums = [int(k[len(prefijo):]) for k in claves
                    if k.startswith(prefijo) and k[len(prefijo):].isdigit()]
            return max(nums, default=0) + 1

        nuevo.contador_id = max(a_int(data.get("contador_id")) or 1,
                                maximo(nuevo.personas, "persona_"))
        nuevo.contador_fam_id = max(a_int(data.get("contador_fam_id")) or 1,
                                    maximo(nuevo.familias, "fam_"))
        nuevo.sincronizar()
        nuevo.ruta = archivo
        nuevo.modificado = False
        self.__dict__.update(nuevo.__dict__)

    # ---------------- Diseño del árbol (código propio, sin programas externos) ----------------
    MARGEN = 30
    SEP_PAREJA = 24   # hueco entre los miembros de una pareja
    SEP_GRUPO = 40    # hueco entre parejas / personas distintas
    SEP_Y = 90        # hueco vertical entre generaciones
    COLOR_LINEA = "#6c757d"
    COLORES_SEXO = {"Hombre": ("#e3f2fd", "#90caf9"), "Mujer": ("#fce4ec", "#f48fb1")}
    COLOR_NEUTRO = ("#f1f5f9", "#cbd5e1")

    def _lineas_nodo(self, pid):
        """Líneas de texto del recuadro: nombre (máx. 2 líneas) y fechas."""
        d = self.personas[pid]
        nombre = textwrap.wrap(self.nombre(pid) or "(sin nombre)", 20) or ["(sin nombre)"]
        if len(nombre) > 2:
            nombre = [nombre[0], nombre[1][:17] + "…"]
        nac, fal = d.get("nacimiento", ""), d.get("fallecimiento", "")
        fechas = f"{nac} – {fal}" if nac and fal else (
            f"n. {nac}" if nac else (f"† {fal}" if fal else ""))
        return nombre, fechas

    def diseno_arbol(self, incluir=None, foco=None):
        """Calcula posiciones de los recuadros y líneas. Devuelve None si no hay personas.

        incluir: conjunto de IDs a dibujar (None = todos). foco: persona a resaltar.

        Resultado: {"ancho", "alto", "nodos": [...], "segmentos": [((x1,y1),(x2,y2))...],
                    "puntos": [(x, y)...]}   (coordenadas en píxeles lógicos)
        """
        pers = self.personas
        ids = [p for p in pers if incluir is None or p in incluir]
        if not ids:
            return None
        conjunto = set(ids)
        padres_ = {p: [x for x in pers[p]["padres"] if x in conjunto] for p in ids}
        conyuges_ = {p: [x for x in pers[p]["conyuges"] if x in conjunto] for p in ids}

        textos = {p: self._lineas_nodo(p) for p in ids}
        n_lin = max(len(t[0]) + (1 if t[1] else 0) for t in textos.values())
        alto = 17 * n_lin + 20
        ancho = {}
        for p, (nom, fechas) in textos.items():
            mayor = max([len(x) for x in nom] + [len(fechas)])
            ancho[p] = max(104, int(mayor * 7.8) + 28)

        def clave_nac(p):
            return (a_int(pers[p].get("nacimiento")) or 9999, normalizar(self.nombre(p)))

        hijos = {p: [] for p in ids}
        for h in ids:
            for pd in padres_[h]:
                if pd in hijos:
                    hijos[pd].append(h)

        # 1) Generaciones: los hijos siempre debajo de sus padres, las parejas en la misma fila
        nivel = {p: 0 for p in ids}
        for _ in range(len(ids) + 2):
            cambio = False
            for p in ids:
                if padres_[p]:
                    n = max(nivel[x] for x in padres_[p]) + 1
                    if n > nivel[p]:
                        nivel[p], cambio = n, True
                for c in conyuges_[p]:
                    if nivel[c] < nivel[p]:
                        nivel[c], cambio = nivel[p], True
                if len(padres_[p]) > 1:  # Los dos progenitores de un hijo van en la misma generación
                    mas_bajo = max(nivel[x] for x in padres_[p])
                    for x in padres_[p]:
                        if nivel[x] < mas_bajo:
                            nivel[x], cambio = mas_bajo, True
            if not cambio:
                break

        # 2) Grupos: cada pareja (o cadena de matrimonios) forma un bloque que no se separa
        def ordenar_cadena(comp):
            vecinos = {x: [c for c in conyuges_[x] if c in comp] for x in comp}
            extremos = [x for x in comp if len(vecinos[x]) == 1]
            es_camino = (extremos and all(len(v) <= 2 for v in vecinos.values())
                         and sum(len(v) for v in vecinos.values()) == 2 * (len(comp) - 1))
            if not es_camino:
                return comp
            actual, previo, res = min(extremos, key=clave_nac), None, []
            while actual is not None:
                res.append(actual)
                siguiente = [v for v in vecinos[actual] if v != previo and v not in res]
                previo, actual = actual, (siguiente[0] if siguiente else None)
            return res

        visto, grupos = set(), []
        for p in sorted(ids, key=clave_nac):
            if p in visto:
                continue
            comp, pila = [], [p]
            visto.add(p)
            while pila:
                x = pila.pop()
                comp.append(x)
                for c in conyuges_[x]:
                    if c not in visto:
                        visto.add(c)
                        pila.append(c)
            grupos.append(ordenar_cadena(comp) if len(comp) > 1 else comp)
        grupo_de = {x: gi for gi, g in enumerate(grupos) for x in g}
        niv_g = [max(nivel[x] for x in g) for g in grupos]
        for gi, g in enumerate(grupos):
            for x in g:
                nivel[x] = niv_g[gi]
        niveles = sorted(set(niv_g))
        fila = {lv: i for i, lv in enumerate(niveles)}
        orden = {lv: sorted([gi for gi in range(len(grupos)) if niv_g[gi] == lv],
                            key=lambda gi: clave_nac(grupos[gi][0])) for lv in niveles}

        # 3) Orden dentro de cada fila (baricentros) para reducir cruces de líneas
        def posiciones():
            pos = {}
            for lv in niveles:
                total = sum(len(grupos[gi]) for gi in orden[lv]) or 1
                i = 0
                for gi in orden[lv]:
                    for x in grupos[gi]:
                        pos[x] = (i + 0.5) / total
                        i += 1
            return pos

        def reordenar(lv, referencias):
            pos = posiciones()

            def clave(gi):
                refs = [pos[r] for x in grupos[gi] for r in referencias(x) if r in pos]
                if refs:
                    return sum(refs) / len(refs)
                return sum(pos[x] for x in grupos[gi]) / len(grupos[gi])
            orden[lv] = sorted(orden[lv], key=clave)

        for _ in range(4):
            for lv in niveles[1:]:
                reordenar(lv, lambda x: padres_[x])
            for lv in reversed(niveles[:-1]):
                reordenar(lv, lambda x: hijos[x])

        # 4) Coordenadas horizontales: cada hijo bajo sus padres y cada pareja sobre sus hijos
        etiq_par, div_par = {}, set()
        for clave_par, mat in self.matrimonios.items():
            a_, _, b_ = clave_par.partition("|")
            if a_ in conjunto and b_ in conjunto:
                par = frozenset((a_, b_))
                if etiqueta_matrimonio(mat):
                    etiq_par[par] = etiqueta_matrimonio(mat)
                if mat.get("fin_tipo") == "divorcio":
                    div_par.add(par)

        def sep(a, b):
            """Hueco entre dos cónyuges contiguos: más ancho si hay que escribir datos del matrimonio."""
            lineas = etiq_par.get(frozenset((a, b)))
            if not lineas:
                return self.SEP_PAREJA
            return max(self.SEP_PAREJA, int(max(len(x) for x in lineas) * 6.4) + 18)

        ancho_g = {gi: sum(ancho[x] for x in g) + sum(sep(g[i], g[i + 1]) for i in range(len(g) - 1))
                   for gi, g in enumerate(grupos)}
        cx = {}
        for lv in niveles:
            cursor = 0.0
            for gi in orden[lv]:
                cx[gi] = cursor + ancho_g[gi] / 2
                cursor += ancho_g[gi] + self.SEP_GRUPO

        def desfase(x):
            """Centro del recuadro x respecto al centro de su grupo."""
            g = grupos[grupo_de[x]]
            izq = -ancho_g[grupo_de[x]] / 2
            for i, y in enumerate(g):
                if y == x:
                    return izq + ancho[y] / 2
                izq += ancho[y] + (sep(y, g[i + 1]) if i + 1 < len(g) else 0)
            return 0.0

        def centro(x):
            return cx[grupo_de[x]] + desfase(x)

        def resolver(lv):
            borde = None
            for gi in orden[lv]:
                if borde is not None:
                    cx[gi] = max(cx[gi], borde + self.SEP_GRUPO + ancho_g[gi] / 2)
                borde = cx[gi] + ancho_g[gi] / 2

        def atraer(lv, referencias):
            for gi in orden[lv]:
                deseos = []
                for x in grupos[gi]:
                    refs = [centro(r) for r in referencias(x) if r in grupo_de]
                    if refs:
                        deseos.append(sum(refs) / len(refs) - desfase(x))
                if deseos:
                    cx[gi] = sum(deseos) / len(deseos)
            resolver(lv)

        for _ in range(12):
            for lv in niveles[1:]:
                atraer(lv, lambda x: padres_[x])
            for lv in reversed(niveles[:-1]):
                atraer(lv, lambda x: hijos[x])
        for lv in niveles:
            resolver(lv)

        izq_min = min(centro(x) - ancho[x] / 2 for x in ids)
        desplaza = self.MARGEN - izq_min
        pos_x = {x: centro(x) - ancho[x] / 2 + desplaza for x in ids}
        pos_y = {x: self.MARGEN + fila[nivel[x]] * (alto + self.SEP_Y) for x in ids}

        # 5) Líneas: pareja, punto de unión y conexión con los hijos
        segmentos, puntos = [], []
        discontinuos, etiquetas = [], []  # Parejas divorciadas (línea a trazos) y textos del matrimonio
        usadas = {}
        for fid, fd in self.familias.items():
            padres = [p for p in fd["padres"] if p in conjunto]
            kids = [h for h in fd["hijos"] if h in conjunto]
            if not padres or (len(padres) < 2 and not kids):
                continue
            if len(padres) == 2:
                a, b = sorted(padres, key=lambda p: pos_x[p])
                ga, gb = grupos[grupo_de[a]], grupos[grupo_de[b]]
                adyacentes = (ga is gb and abs(ga.index(a) - ga.index(b)) == 1
                              and pos_y[a] == pos_y[b])
                par = frozenset((a, b))
                lineas_m = etiq_par.get(par, [])
                linea_pareja = discontinuos if par in div_par else segmentos
                if adyacentes:
                    ym = pos_y[a] + alto / 2
                    xa, xb = pos_x[a] + ancho[a], pos_x[b]
                    linea_pareja.append(((xa, ym), (xb, ym)))
                    junta = ((xa + xb) / 2, ym)
                    y_texto = ym - 8
                else:
                    ca, cb = pos_x[a] + ancho[a] / 2, pos_x[b] + ancho[b] / 2
                    ya, yb = pos_y[a] + alto, pos_y[b] + alto
                    yj = max(ya, yb) + 14 + 12 * len(lineas_m)  # Más bajo si hay que dejar sitio al texto
                    segmentos += [((ca, ya), (ca, yj)), ((cb, yb), (cb, yj))]
                    linea_pareja.append(((ca, yj), (cb, yj)))
                    junta = ((ca + cb) / 2, yj)
                    y_texto = yj - 8
                puntos.append(junta)
                for i, linea in enumerate(lineas_m):
                    etiquetas.append((junta[0], y_texto - (len(lineas_m) - 1 - i) * 12, linea))
            else:
                p = padres[0]
                junta = (pos_x[p] + ancho[p] / 2, pos_y[p] + alto)
            if not kids:
                continue
            base = max(pos_y[p] for p in padres) + alto
            k = usadas.get(base, 0)
            usadas[base] = k + 1
            bus = max(base + 30, junta[1] + 14) + (k % 3) * 10
            xs = [junta[0]] + [pos_x[h] + ancho[h] / 2 for h in kids]
            segmentos.append((junta, (junta[0], bus)))
            segmentos.append(((min(xs), bus), (max(xs), bus)))
            for h in kids:
                xh = pos_x[h] + ancho[h] / 2
                segmentos.append(((xh, bus), (xh, pos_y[h])))

        nodos = []
        for x in ids:
            fondo, borde = self.COLORES_SEXO.get(pers[x].get("sexo"), self.COLOR_NEUTRO)
            destacado = x == foco
            nodos.append({"id": x, "x": pos_x[x], "y": pos_y[x], "w": ancho[x], "h": alto,
                          "nombre": textos[x][0], "fechas": textos[x][1],
                          "fondo": fondo, "borde": "#2563eb" if destacado else borde,
                          "grueso": destacado})
        return {
            "ancho": max(n["x"] + n["w"] for n in nodos) + self.MARGEN,
            "alto": max(n["y"] + n["h"] for n in nodos) + self.MARGEN + 40,
            "nodos": nodos, "segmentos": segmentos, "puntos": puntos,
            "discontinuos": discontinuos, "etiquetas": etiquetas,
        }

    @staticmethod
    def _lineas_texto(nodo):
        """[(texto, en_negrita)] centradas verticalmente en el recuadro."""
        return [(t, True) for t in nodo["nombre"]] + ([(nodo["fechas"], False)] if nodo["fechas"] else [])

    def exportar_svg(self, destino, dis=None):
        dis = dis or self.diseno_arbol()
        if dis is None:
            raise RuntimeError("No hay personas que dibujar.")
        c = self.COLOR_LINEA
        p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{dis["ancho"]:.0f}" '
             f'height="{dis["alto"]:.0f}" viewBox="0 0 {dis["ancho"]:.0f} {dis["alto"]:.0f}">',
             '<rect width="100%" height="100%" fill="#ffffff"/>']
        for (x1, y1), (x2, y2) in dis["segmentos"]:
            p.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                     f'stroke="{c}" stroke-width="1.6" stroke-linecap="round"/>')
        for x, y in dis["puntos"]:
            p.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{c}"/>')
        for (x1, y1), (x2, y2) in dis.get("discontinuos", []):
            p.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{c}" '
                     f'stroke-width="1.6" stroke-dasharray="6 5"/>')
        for x, y, texto in dis.get("etiquetas", []):
            p.append(f'<text x="{x:.1f}" y="{y + 3.5:.1f}" text-anchor="middle" '
                     f'font-family="Segoe UI, Arial, Helvetica, sans-serif" font-size="10" '
                     f'fill="#64748b">{xml_escape(texto)}</text>')
        for n in dis["nodos"]:
            p.append(f'<rect x="{n["x"]:.1f}" y="{n["y"]:.1f}" width="{n["w"]}" height="{n["h"]}" '
                     f'rx="9" fill="{n["fondo"]}" stroke="{n["borde"]}" '
                     f'stroke-width="{3 if n.get("grueso") else 1.5}"/>')
            lineas = self._lineas_texto(n)
            cy = n["y"] + n["h"] / 2
            for i, (texto, negrita) in enumerate(lineas):
                y = cy + (i - (len(lineas) - 1) / 2) * 17 + 4.5
                p.append(f'<text x="{n["x"] + n["w"] / 2:.1f}" y="{y:.1f}" text-anchor="middle" '
                         f'font-family="Segoe UI, Arial, Helvetica, sans-serif" font-size="12" '
                         f'font-weight="{"bold" if negrita else "normal"}" '
                         f'fill="{"#1e293b" if negrita else "#64748b"}">{xml_escape(texto)}</text>')
        p.append("</svg>")
        with open(destino, "w", encoding="utf-8") as f:
            f.write("\n".join(p))

    @staticmethod
    def _trazos(p1, p2, trazo, hueco):
        """Divide un segmento en trazos para dibujar una línea discontinua."""
        (x1, y1), (x2, y2) = p1, p2
        largo = math.hypot(x2 - x1, y2 - y1)
        if largo == 0:
            return []
        ux, uy = (x2 - x1) / largo, (y2 - y1) / largo
        res, pos = [], 0.0
        while pos < largo:
            fin = min(pos + trazo, largo)
            res.append(((x1 + ux * pos, y1 + uy * pos), (x1 + ux * fin, y1 + uy * fin)))
            pos += trazo + hueco
        return res

    @staticmethod
    def _fuente_pillow(tam, negrita):
        nombres = (["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]
                   if negrita else
                   ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"])
        for nombre in nombres:
            try:
                return ImageFont.truetype(nombre, tam)
            except OSError:
                continue
        try:
            return ImageFont.load_default(size=tam)
        except TypeError:  # Pillow antiguo
            return ImageFont.load_default()

    def exportar_imagen(self, destino, escala=2.0, dis=None):
        """PNG o PDF (según la extensión). Requiere Pillow."""
        if Image is None:
            raise RuntimeError(
                "Para exportar a PNG o PDF hace falta el componente Pillow, que no está disponible.\n"
                "Exporta en formato SVG (se abre en cualquier navegador) o instala Pillow.")
        dis = dis or self.diseno_arbol()
        if dis is None:
            raise RuntimeError("No hay personas que dibujar.")
        while dis["ancho"] * dis["alto"] * escala * escala > 60_000_000 and escala > 0.3:
            escala *= 0.8  # Árboles enormes: limitar el tamaño de la imagen
        e = escala
        img = Image.new("RGB", (int(dis["ancho"] * e), int(dis["alto"] * e)), "white")
        d = ImageDraw.Draw(img)
        grosor = max(1, round(1.6 * e))
        for (x1, y1), (x2, y2) in dis["segmentos"]:
            d.line([(x1 * e, y1 * e), (x2 * e, y2 * e)], fill=self.COLOR_LINEA, width=grosor)
        for x, y in dis["puntos"]:
            r = 3.5 * e
            d.ellipse([x * e - r, y * e - r, x * e + r, y * e + r], fill=self.COLOR_LINEA)
        for p1, p2 in dis.get("discontinuos", []):
            for (x1, y1), (x2, y2) in self._trazos(p1, p2, 6 * e, 5 * e):
                d.line([(x1 * e, y1 * e), (x2 * e, y2 * e)], fill=self.COLOR_LINEA, width=grosor)
        f_peq = self._fuente_pillow(round(10 * e), False)
        for x, y, texto in dis.get("etiquetas", []):
            try:
                d.text((x * e, y * e), texto, font=f_peq, fill="#64748b", anchor="mm")
            except (ValueError, TypeError):
                d.text((x * e - d.textlength(texto, font=f_peq) / 2, (y - 5) * e), texto,
                       font=f_peq, fill="#64748b")
        f_neg, f_nor = self._fuente_pillow(round(12 * e), True), self._fuente_pillow(round(12 * e), False)
        for n in dis["nodos"]:
            d.rounded_rectangle([n["x"] * e, n["y"] * e, (n["x"] + n["w"]) * e, (n["y"] + n["h"]) * e],
                                radius=9 * e, fill=n["fondo"], outline=n["borde"],
                                width=max(1, round((3 if n.get("grueso") else 1.5) * e)))
            lineas = self._lineas_texto(n)
            cy = n["y"] + n["h"] / 2
            for i, (texto, negrita) in enumerate(lineas):
                y = (cy + (i - (len(lineas) - 1) / 2) * 17) * e
                x = (n["x"] + n["w"] / 2) * e
                fuente_ = f_neg if negrita else f_nor
                color = "#1e293b" if negrita else "#64748b"
                try:
                    d.text((x, y), texto, font=fuente_, fill=color, anchor="mm")
                except (ValueError, TypeError):  # Fuente sin soporte de anclaje
                    ancho_t = d.textlength(texto, font=fuente_)
                    d.text((x - ancho_t / 2, y - 6 * e), texto, font=fuente_, fill=color)
        if os.path.splitext(destino)[1].lower() == ".pdf":
            img.save(destino, "PDF", resolution=72 * e)
        else:
            img.save(destino, "PNG")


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
    def __init__(self, app, titulo, ancho, alto, padre=None):
        super().__init__(padre or app.root)
        self.app = app
        self._padre = padre
        self.title(titulo)
        self.configure(bg=C_FONDO)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        ancho, alto = min(ancho, sw - 60), min(alto, sh - 120)
        self.geometry(f"{ancho}x{alto}+{(sw - ancho) // 2}+{max(10, (sh - alto) // 3)}")
        self.transient(padre or app.root)
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass  # En algunos sistemas la ventana aún no es visible
        self.bind("<Escape>", lambda e: self.destroy())

    def destroy(self):
        padre = self._padre
        super().destroy()
        if padre is not None:  # Al cerrar una ventana anidada, la madre vuelve a ser modal
            try:
                padre.grab_set()
            except tk.TclError:
                pass

    def seccion(self, parent, texto, fila):
        tk.Label(parent, text=texto, font=fuente(11, True), bg=C_BLANCO, fg=C_PRIMARIO,
                 anchor="w").grid(row=fila, column=0, columnspan=2, sticky="ew",
                                  padx=20, pady=(16, 4))

    def campo(self, parent, texto, fila, sticky="w", pady=4):
        tk.Label(parent, text=texto, font=fuente(10), bg=C_BLANCO, fg=C_OSCURO,
                 anchor="w").grid(row=fila, column=0, sticky=sticky, padx=(20, 10), pady=pady)


# ======================================================================
# SELECTOR DE FECHA: completa (día/mes/año) o solo año
# ======================================================================
class SelectorFecha(tk.Frame):
    MESES_TXT = [m.capitalize() for m in MESES]

    def __init__(self, parent, anio="", iso=""):
        super().__init__(parent, bg=C_BLANCO)
        f = parsear_fecha(iso)
        self.modo = tk.StringVar(value="completa" if f else "anio")
        self.v_dia = tk.StringVar(value=str(f.day) if f else "")
        self.v_mes = tk.StringVar(value=self.MESES_TXT[f.month - 1] if f else "")
        self.v_anio = tk.StringVar(value=str(f.year) if f else (anio or ""))

        opciones = tk.Frame(self, bg=C_BLANCO)
        opciones.pack(anchor="w")
        ttk.Radiobutton(opciones, text="Fecha completa", variable=self.modo, value="completa",
                        command=self.actualizar).pack(side="left")
        ttk.Radiobutton(opciones, text="Solo el año", variable=self.modo, value="anio",
                        command=self.actualizar).pack(side="left", padx=(14, 0))

        self.fila = tk.Frame(self, bg=C_BLANCO)
        self.fila.pack(anchor="w", pady=(4, 0))
        self.lbl_dia = tk.Label(self.fila, text="Día", bg=C_BLANCO, fg=C_GRIS, font=fuente(9))
        self.e_dia = ttk.Spinbox(self.fila, from_=1, to=31, width=4, textvariable=self.v_dia)
        self.lbl_mes = tk.Label(self.fila, text="Mes", bg=C_BLANCO, fg=C_GRIS, font=fuente(9))
        self.c_mes = ttk.Combobox(self.fila, values=self.MESES_TXT, width=12, state="readonly",
                                  textvariable=self.v_mes)
        self.lbl_anio = tk.Label(self.fila, text="Año", bg=C_BLANCO, fg=C_GRIS, font=fuente(9))
        self.e_anio = ttk.Entry(self.fila, width=7, textvariable=self.v_anio)
        self.actualizar()

    def actualizar(self):
        """Muestra día y mes solo en modo 'Fecha completa'."""
        for w in self.fila.winfo_children():
            w.pack_forget()
        if self.modo.get() == "completa":
            self.lbl_dia.pack(side="left")
            self.e_dia.pack(side="left", padx=(4, 12))
            self.lbl_mes.pack(side="left")
            self.c_mes.pack(side="left", padx=(4, 12))
        self.lbl_anio.pack(side="left")
        self.e_anio.pack(side="left", padx=(4, 0))

    def valor(self, etiqueta):
        """Devuelve (año, fecha_iso, error). La fecha ISO queda vacía en modo 'Solo el año'."""
        anio = self.v_anio.get().strip()
        if self.modo.get() == "anio":
            return anio, "", None
        dia, mes = self.v_dia.get().strip(), self.v_mes.get().strip()
        if not (anio or dia or mes):
            return "", "", None
        if not (anio and dia and mes):
            return anio, "", (f"{etiqueta}: indica día, mes y año, o elige «Solo el año» "
                              "si no conoces la fecha exacta.")
        if not (dia.isdigit() and es_anio_valido(anio) and mes in self.MESES_TXT):
            return anio, "", f"{etiqueta}: la fecha no es válida (usa solo cifras en día y año)."
        try:
            fecha = datetime.date(int(anio), self.MESES_TXT.index(mes) + 1, int(dia))
        except ValueError:
            return anio, "", f"{etiqueta}: la fecha {dia} de {mes.lower()} de {anio} no existe."
        return str(fecha.year), fecha.isoformat(), None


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
        self.v_lugar = tk.StringVar(value=d.get("lugar", ""))
        self.v_lugar_fal = tk.StringVar(value=d.get("lugar_fallecimiento", ""))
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
        lugares = list(m.lugares())
        self.campo(c, "Nacimiento", f, sticky="nw", pady=(8, 4))
        self.sel_nac = SelectorFecha(c, d.get("nacimiento", ""), d.get("fecha_nacimiento", ""))
        self.sel_nac.grid(row=f, column=1, sticky="w", pady=4); f += 1
        self.campo(c, "Lugar de nacimiento", f)
        ttk.Combobox(c, textvariable=self.v_lugar, values=lugares).grid(
            row=f, column=1, sticky="ew", padx=(0, 20), pady=4); f += 1
        self.campo(c, "Fallecimiento", f, sticky="nw", pady=(8, 4))
        self.sel_fal = SelectorFecha(c, d.get("fallecimiento", ""), d.get("fecha_fallecimiento", ""))
        self.sel_fal.grid(row=f, column=1, sticky="w", pady=4); f += 1
        self.campo(c, "Lugar de fallecimiento", f)
        ttk.Combobox(c, textvariable=self.v_lugar_fal, values=lugares).grid(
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
        self.matrimonios_pendientes = {}  # {id_conyuge: datos}; se guardan al pulsar «Guardar»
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
            ttk.Button(self.lista_conyuges, text="Datos del matrimonio…",
                       command=lambda i=i: self.editar_matrimonio(i)).grid(
                row=i, column=2, padx=(8, 0), pady=3)
            self.combos_conyuges.append(cb)

    def editar_matrimonio(self, i):
        m = self.app.m
        sid = self.l2i.get(self.combos_conyuges[i].get())
        if not sid:
            messagebox.showinfo("Cónyuge", "Elige primero al cónyuge en la lista.", parent=self)
            return
        datos = self.matrimonios_pendientes.get(sid)
        if datos is None:
            datos = m.matrimonio(self.pid, sid) if self.pid else {}

        def anios_yo():  # Años según lo que hay ahora mismo en el formulario
            return a_int(self.sel_nac.valor("")[0]), a_int(self.sel_fal.valor("")[0])

        DialogoMatrimonio(
            self.app, self.v_nombre.get().strip() or "Esta persona", m.nombre(sid), datos,
            lambda nuevos: self.matrimonios_pendientes.__setitem__(sid, nuevos),
            lambda d: m.validar_matrimonio(d, anios_yo(), m.anios_persona(sid)), padre=self)

    def guardar(self):
        m = self.app.m
        anio_n, iso_n, err_n = self.sel_nac.valor("Nacimiento")
        anio_f, iso_f, err_f = self.sel_fal.valor("Fallecimiento")
        if err_n or err_f:
            messagebox.showerror("Revisa las fechas", "\n\n".join(e for e in (err_n, err_f) if e),
                                 parent=self)
            return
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
            "nacimiento": anio_n,
            "fallecimiento": anio_f,
            "fecha_nacimiento": iso_n,
            "fecha_fallecimiento": iso_f,
            "lugar": self.v_lugar.get().strip(),
            "lugar_fallecimiento": self.v_lugar_fal.get().strip(),
            "foto": self.v_foto.get().strip(),
            "padres": padres,
            "conyuges": conyuges,
        }
        errores, avisos = m.validar_persona(self.pid, info)
        for sid, datos in self.matrimonios_pendientes.items():  # Revalidar con los años finales
            if sid in conyuges:
                e2, a2 = m.validar_matrimonio(datos, (a_int(anio_n), a_int(anio_f)), m.anios_persona(sid))
                errores += [f"Matrimonio con {m.nombre(sid)}: {x}" for x in e2]
                avisos += [f"Matrimonio con {m.nombre(sid)}: {x}" for x in a2]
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
        for sid, datos in self.matrimonios_pendientes.items():
            if sid in conyuges:
                m.guardar_matrimonio(pid, sid, datos)
        self.destroy()
        self.app.refrescar(seleccionar=pid)


# ======================================================================
# DIÁLOGO: FAMILIA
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


# ======================================================================
# DIÁLOGO: DATOS DEL MATRIMONIO
# ======================================================================
class DialogoMatrimonio(DialogoBase):
    """Fecha, lugar y situación (vigente / divorcio / viudedad) del matrimonio de una pareja.

    al_aceptar(datos) recibe el resultado ({} si se quitan todos los datos);
    validador(datos) -> (errores, avisos) comprueba coherencia con las fechas de las personas.
    """
    ESTADOS = [("Vigente / no se indica", ""), ("Divorcio", "divorcio"), ("Viudedad", "viudedad")]

    def __init__(self, app, nombre_a, nombre_b, datos, al_aceptar, validador, padre=None):
        super().__init__(app, "Datos del matrimonio", 620, 540, padre=padre)
        self.al_aceptar, self.validador = al_aceptar, validador
        datos = datos or {}
        cuerpo = tk.Frame(self, bg=C_BLANCO)
        cuerpo.pack(fill="both", expand=True, padx=20, pady=(16, 0))
        cuerpo.columnconfigure(1, weight=1)
        tk.Label(cuerpo, text=f"{nombre_a}  y  {nombre_b}", font=fuente(12, True), bg=C_BLANCO,
                 fg=C_OSCURO, wraplength=540, justify="left", anchor="w").grid(
            row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(10, 8))
        self.campo(cuerpo, "Fecha del matrimonio", 1, sticky="nw", pady=(8, 4))
        self.sel_ini = SelectorFecha(cuerpo, datos.get("inicio", ""), datos.get("fecha_inicio", ""))
        self.sel_ini.grid(row=1, column=1, sticky="w", pady=4)
        self.campo(cuerpo, "Lugar del matrimonio", 2)
        self.v_lugar = tk.StringVar(value=datos.get("lugar", ""))
        ttk.Combobox(cuerpo, textvariable=self.v_lugar, values=list(app.m.lugares())).grid(
            row=2, column=1, sticky="ew", padx=(0, 20), pady=4)
        self.campo(cuerpo, "Situación actual", 3)
        self.tipo_de = dict(self.ESTADOS)
        actual = next((t for t, k in self.ESTADOS if k == datos.get("fin_tipo", "")), self.ESTADOS[0][0])
        self.v_estado = tk.StringVar(value=actual)
        cb = ttk.Combobox(cuerpo, textvariable=self.v_estado, state="readonly",
                          values=[t for t, _ in self.ESTADOS])
        cb.grid(row=3, column=1, sticky="ew", padx=(0, 20), pady=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.actualizar())
        self.lbl_fin = tk.Label(cuerpo, text="Fecha de fin", font=fuente(10), bg=C_BLANCO,
                                fg=C_OSCURO, anchor="w")
        self.lbl_fin.grid(row=4, column=0, sticky="nw", padx=(20, 10), pady=(8, 4))
        self.sel_fin = SelectorFecha(cuerpo, datos.get("fin", ""), datos.get("fecha_fin", ""))
        self.sel_fin.grid(row=4, column=1, sticky="w", pady=4)
        self.actualizar()

        barra = tk.Frame(self, bg=C_FONDO)
        barra.pack(fill="x", padx=20, pady=12)
        boton(barra, "Guardar", C_OK, self.guardar).pack(side="right")
        boton(barra, "Cancelar", C_GRIS, self.destroy).pack(side="right", padx=8)
        boton(barra, "Quitar datos", C_PELIGRO, self.quitar).pack(side="left")

    def tipo(self):
        return self.tipo_de.get(self.v_estado.get(), "")

    def actualizar(self):
        """La fecha de fin solo tiene sentido si el matrimonio terminó."""
        if self.tipo():
            self.lbl_fin.grid()
            self.sel_fin.grid()
        else:
            self.lbl_fin.grid_remove()
            self.sel_fin.grid_remove()

    def quitar(self):
        if messagebox.askyesno("Quitar datos", "¿Borrar todos los datos de este matrimonio?", parent=self):
            self.al_aceptar({})
            self.destroy()

    def guardar(self):
        anio_i, iso_i, err_i = self.sel_ini.valor("Fecha del matrimonio")
        tipo = self.tipo()
        anio_f, iso_f, err_f = self.sel_fin.valor("Fecha de fin") if tipo else ("", "", None)
        if err_i or err_f:
            messagebox.showerror("Revisa las fechas", "\n\n".join(e for e in (err_i, err_f) if e),
                                 parent=self)
            return
        datos = {"inicio": anio_i, "fecha_inicio": iso_i, "lugar": self.v_lugar.get().strip(),
                 "fin_tipo": tipo, "fin": anio_f, "fecha_fin": iso_f}
        errores, avisos = self.validador(datos)
        if errores:
            messagebox.showerror("Revisa los datos", "\n\n".join(errores), parent=self)
            return
        if avisos and not messagebox.askyesno(
                "Comprobación", "\n\n".join(avisos) + "\n\n¿Guardar de todos modos?", parent=self):
            return
        self.al_aceptar(datos)
        self.destroy()


# ======================================================================
# COMPONENTES OPCIONALES: instalación automática de Pillow
# ======================================================================
def _python_para_pip():
    exe = sys.executable
    if sys.platform == "win32" and exe.lower().endswith("pythonw.exe"):
        candidato = exe[: -len("pythonw.exe")] + "python.exe"
        if os.path.exists(candidato):
            return candidato  # pythonw no tiene consola y pip puede fallar al escribir
    return exe


def _ejecutar_pip(args, root, limite=240):
    """Ejecuta 'python -m <args>' sin bloquear la ventana. Devuelve (código, salida)."""
    extra = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    with tempfile.TemporaryFile() as salida:
        try:
            proc = subprocess.Popen([_python_para_pip(), "-m", *args], stdin=subprocess.DEVNULL,
                                    stdout=salida, stderr=subprocess.STDOUT, **extra)
        except OSError as e:
            return -1, str(e)
        inicio = time.time()
        while proc.poll() is None:
            try:
                root.update()  # La ventana sigue respondiendo mientras se instala
            except tk.TclError:
                proc.kill()
                return -1, "ventana cerrada"
            time.sleep(0.05)
            if time.time() - inicio > limite:
                proc.kill()
                return -1, "tiempo agotado"
        salida.seek(0)
        return proc.returncode, salida.read().decode("utf-8", "replace")


def instalar_paquete(nombre, root):
    """Instala un paquete con pip en la carpeta privada de la aplicación. True si lo logra."""
    try:
        os.makedirs(LIBS_DIR, exist_ok=True)
    except OSError:
        log.exception("No se pudo crear %s", LIBS_DIR)
        return False
    ensurepip_probado, texto = False, ""
    for _ in range(2):
        codigo, texto = _ejecutar_pip(
            ["pip", "install", "--target", LIBS_DIR, "--upgrade", "--disable-pip-version-check",
             "--no-input", "--quiet", "--retries", "1", "--timeout", "15", nombre], root)
        if codigo == 0:
            if LIBS_DIR not in sys.path:
                sys.path.append(LIBS_DIR)
            importlib.invalidate_caches()
            return True
        if "No module named pip" in texto and not ensurepip_probado:
            ensurepip_probado = True
            _ejecutar_pip(["ensurepip", "--user", "--default-pip"], root)
            continue
        break
    log.warning("pip install %s falló: %s", nombre, texto[-300:])
    return False


def asegurar_pillow(root):
    """Si falta Pillow, intenta instalarlo solo (una vez al día como máximo). Devuelve si está disponible."""
    if Image is not None or getattr(sys, "frozen", False):
        return Image is not None
    marca = os.path.join(os.path.expanduser("~"), ".genmodi_pillow")
    try:
        if os.path.exists(marca) and time.time() - os.path.getmtime(marca) < 86400:
            return False  # Ya se intentó hoy sin éxito (p. ej. sin internet)
    except OSError:
        pass
    aviso = tk.Label(root, font=fuente(12), padx=30, pady=30, bg=C_FONDO, fg=C_OSCURO,
                     text="Preparando componentes de imagen…\n\n"
                          "Solo ocurre la primera vez y necesita conexión a internet.")
    aviso.pack(expand=True)
    try:
        root.update()
        ok = instalar_paquete("pillow", root)
    finally:
        try:
            aviso.destroy()
        except tk.TclError:
            pass
    if ok:
        ok = cargar_pillow()
    try:
        if ok:
            if os.path.exists(marca):
                os.remove(marca)
        else:
            open(marca, "w").close()
    except OSError:
        pass
    log.info("Instalación automática de Pillow: %s", "correcta" if ok else "no disponible")
    return ok


# ======================================================================
# DIBUJO DEL ÁRBOL EN PANTALLA (vectorial, no necesita Pillow)
# ======================================================================
def _rect_redondeado(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


def nodo_en_punto(dis, zoom, x, y):
    """ID de la persona cuyo recuadro contiene el punto (x, y) del canvas, o None."""
    for n in reversed(dis["nodos"]):
        if (n["x"] * zoom <= x <= (n["x"] + n["w"]) * zoom
                and n["y"] * zoom <= y <= (n["y"] + n["h"]) * zoom):
            return n["id"]
    return None


def dibujar_arbol_canvas(canvas, dis, zoom, seleccion=None):
    z = zoom
    canvas.delete("all")
    for (x1, y1), (x2, y2) in dis["segmentos"]:
        canvas.create_line(x1 * z, y1 * z, x2 * z, y2 * z, fill=ModeloGenealogico.COLOR_LINEA,
                           width=max(1, round(1.6 * z)), capstyle="round")
    for (x1, y1), (x2, y2) in dis.get("discontinuos", []):  # Parejas divorciadas
        canvas.create_line(x1 * z, y1 * z, x2 * z, y2 * z, fill=ModeloGenealogico.COLOR_LINEA,
                           width=max(1, round(1.6 * z)), dash=(max(2, round(6 * z)), max(2, round(5 * z))))
    for x, y in dis["puntos"]:
        r = 3.5 * z
        canvas.create_oval(x * z - r, y * z - r, x * z + r, y * z + r,
                           fill=ModeloGenealogico.COLOR_LINEA, outline="")
    if z >= 0.45:  # Datos del matrimonio (con menos zoom no se leerían)
        for x, y, texto in dis.get("etiquetas", []):
            canvas.create_text(x * z, y * z, text=texto, fill=C_GRIS,
                               font=(FUENTE, -max(7, round(10 * z))))
    tam = -max(6, round(12 * z))  # Tamaño negativo = píxeles (coincide con SVG y PNG)
    for n in dis["nodos"]:
        x0, y0 = n["x"] * z, n["y"] * z
        elegido = n["id"] == seleccion
        grosor = 3 if (elegido or n.get("grueso")) else 1.5
        _rect_redondeado(canvas, x0, y0, x0 + n["w"] * z, y0 + n["h"] * z, 9 * z,
                         fill=n["fondo"], outline=C_AVISO if elegido else n["borde"],
                         width=max(1, round(grosor * z)))
        if z < 0.3:
            continue  # A tan poco zoom el texto no se lee
        lineas = ModeloGenealogico._lineas_texto(n)
        cy = (n["y"] + n["h"] / 2) * z
        for i, (texto, negrita) in enumerate(lineas):
            canvas.create_text(x0 + n["w"] * z / 2, cy + (i - (len(lineas) - 1) / 2) * 17 * z,
                               text=texto, font=(FUENTE, tam, "bold") if negrita else (FUENTE, tam),
                               fill=C_OSCURO if negrita else C_GRIS)
    canvas.configure(scrollregion=(0, 0, dis["ancho"] * z, dis["alto"] * z))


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
        self.arbol_foco = None        # Persona central del árbol (None = todo el árbol)
        self.arbol_modo = "ambos"     # 'antepasados', 'descendientes' o 'ambos'
        self.arbol_gens = None        # Límite de generaciones (None = todas)
        self.arbol_hermanos = "persona"  # 'no', 'persona' o 'rama' (incluir hermanos / tíos)
        self.arbol_sel = None         # Persona seleccionada con un clic en el árbol
        self.diseno = None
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
        tk.Label(lateral, text="🌳 Genmodi", font=fuente(15, True), bg=C_OSCURO,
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
        self.root.title(f"{'● ' if self.m.modificado else ''}{nombre} — {APP_NOMBRE} {VERSION}")

    def actualizar_estado(self):
        m = self.m
        ruta = m.ruta or "proyecto sin guardar"
        guardado = "cambios sin guardar" if m.modificado else "guardado"
        aviso = "" if Image is not None else "  ·  sin Pillow: no hay fotos ni exportación PNG/PDF"
        self.var_estado.set(f"  {len(m.personas)} personas  ·  {len(m.familias)} familias  ·  "
                            f"{ruta}  ·  {guardado}{aviso}")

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
        self.sel_persona = self.arbol_foco = self.arbol_sel = None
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
        self.sel_persona = self.arbol_foco = self.arbol_sel = None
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
        messagebox.showinfo("Acerca de", f"{APP_NOMBRE} {VERSION}\nGestor genealógico\n\nAutor: {AUTOR}")

    def mostrar_ayuda(self):
        messagebox.showinfo(
            "Guía rápida",
            "• Personas: añade, edita (doble clic) o elimina (tecla Supr).\n"
            "• Los cónyuges y las familias se crean y se mantienen solos a partir de las fichas.\n"
            "• Árbol gráfico: elige una persona para ver solo sus antepasados y/o descendientes (con límite de\n"
            "  generaciones). Clic = seleccionar, doble clic = editar, arrastra para moverte, Ctrl+rueda = zoom.\n"
            "• Hermanos: en el árbol de una persona puedes incluir a sus hermanos, o también a los de\n"
            "  sus antepasados (tíos...), con el selector «Hermanos».\n"
            "• Matrimonios: en la ficha, botón «Datos del matrimonio…» junto a cada cónyuge, o desde Familias.\n"
            "  Los datos se conservan aunque dejen de ser cónyuges, y se dibujan en el árbol\n"
            "  (con línea a trazos si hubo divorcio).\n"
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
                            ("🗑 Eliminar", C_PELIGRO, self.eliminar_persona),
                            ("🌳 Ver su árbol", C_TURQUESA, self.ver_arbol_de_persona)])

        detalle = tk.Frame(self.contenido, bg=C_BLANCO, height=215, highlightthickness=1,
                           highlightbackground=C_BORDE)
        detalle.pack(side="bottom", fill="x", padx=24, pady=(8, 16))
        detalle.pack_propagate(False)
        marco_foto = tk.Frame(detalle, bg=C_BLANCO, width=150, height=150)
        marco_foto.pack(side="left", padx=12, pady=8)
        marco_foto.pack_propagate(False)  # Tamaño fijo: la etiqueta no lo reduce ni lo agranda
        self.lbl_foto = tk.Label(marco_foto, bg=C_BLANCO)  # Sin 'width': con imagen se mide en píxeles
        self.lbl_foto.pack(fill="both", expand=True)
        self.lbl_detalle = tk.Label(detalle, bg=C_BLANCO, fg=C_OSCURO, font=fuente(10),
                                    justify="left", anchor="nw", wraplength=800)
        self.lbl_detalle.pack(side="left", fill="both", expand=True, padx=8, pady=10)

        cols = [("nombre", "Nombre", 260, "w"), ("sexo", "Sexo", 90, "center"),
                ("estado", "Estado civil", 110, "center"), ("padre", "Padre", 190, "w"),
                ("madre", "Madre", 190, "w"), ("nac", "Nacimiento", 110, "center"),
                ("fal", "Fallecimiento", 115, "center")]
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
            return clave_fecha(d, "nacimiento" if col == "nac" else "fallecimiento")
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
                padre, madre, texto_fecha(d, "nacimiento"), texto_fecha(d, "fallecimiento")))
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
        self._img_foto = cargar_miniatura(d.get("foto", ""), 146)
        if self._img_foto:
            self.lbl_foto.config(image=self._img_foto, text="")
        else:
            self.lbl_foto.config(image="", text="Sin foto" if not d.get("foto") else "Foto no\ndisponible",
                                 fg=C_GRIS_CLARO)
        edad_txt = self.m.edad_texto(d)
        edad = f"  ·  {edad_txt}" if edad_txt else ""
        cony = []
        for c in d.get("conyuges", []):
            txt = texto_matrimonio(self.m.matrimonio(pid, c))
            cony.append(self.m.nombre(c) + (f"  ({txt})" if txt else ""))
        if not cony:
            bloque_cony = ["Cónyuges: —"]
        elif len(cony) == 1:
            bloque_cony = ["Cónyuges: " + cony[0]]
        else:
            bloque_cony = ["Cónyuges:"] + ["      • " + x for x in cony]
        bloque_ant = []
        for otro, mat in self.m.matrimonios_anteriores(pid):
            txt = texto_matrimonio(mat)
            bloque_ant.append("      • " + self.m.nombre(otro) + (f"  ({txt})" if txt else ""))
        if bloque_ant:
            bloque_ant.insert(0, "Antiguos cónyuges:")
        hijos = ", ".join(self.m.nombre(h) for h in self.m.hijos_de(pid)) or "—"
        lineas = [
            self.m.nombre(pid),
            f"{d.get('sexo', '')}  ·  {d.get('estado_civil', '')}{edad}",
            "Nacimiento: " + self._fecha_y_lugar(d, "nacimiento", "lugar"),
            "Fallecimiento: " + self._fecha_y_lugar(d, "fallecimiento", "lugar_fallecimiento"),
            *bloque_cony,
            *bloque_ant,
            f"Hijos: {hijos}",
        ]
        self.lbl_detalle.config(text="\n".join(lineas), fg=C_OSCURO)

    @staticmethod
    def _fecha_y_lugar(d, campo_fecha, campo_lugar):
        fecha, lugar = texto_fecha(d, campo_fecha), (d.get(campo_lugar) or "").strip()
        if fecha and lugar:
            return f"{fecha}  ·  {lugar}"
        return fecha or lugar or "—"

    def ver_arbol_de_persona(self, pid=None):
        pid = pid or self.sel_persona
        if not pid:
            messagebox.showinfo("Árbol", "Selecciona primero una persona de la lista.")
            return
        self.arbol_foco = self.arbol_sel = pid
        self.mostrar_vista("grafico")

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
        self.txt_rel.tag_configure("sub", foreground=C_GRIS, font=fuente(10))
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
        t.insert("end", "Cónyuges\n", "titulo")
        if d.get("conyuges"):
            for c in d["conyuges"]:
                t.insert("end", f"   • {self.etiqueta_persona(c)}\n")
                txt = texto_matrimonio(m.matrimonio(pid, c))
                if txt:
                    t.insert("end", f"        {txt}\n", "sub")
        else:
            t.insert("end", "   —\n")
        antiguos = m.matrimonios_anteriores(pid)
        if antiguos:
            t.insert("end", "Antiguos cónyuges\n", "titulo")
            for otro, mat in antiguos:
                t.insert("end", f"   • {self.etiqueta_persona(otro)}\n")
                txt = texto_matrimonio(mat)
                if txt:
                    t.insert("end", f"        {txt}\n", "sub")
        bloque("Hijos", hijos)
        bloque("Nietos", nietos)
        t.config(state="disabled")

    # ================== VISTA: FAMILIAS ==================
    def vista_familias(self):
        self.cabecera("Familias")
        self.barra_botones([("➕ Nueva familia", C_PRIMARIO, lambda: DialogoFamilia(self)),
                            ("💍 Datos del matrimonio", C_TURQUESA, self.editar_matrimonio_familia),
                            ("🗑 Eliminar", C_PELIGRO, self.eliminar_familia)])
        cols = [("padres", "Progenitores / pareja", 290, "w"), ("mat", "Matrimonio", 300, "w"),
                ("n", "Hijos", 60, "center"), ("hijos", "Nombres de los hijos", 380, "w")]
        marco, self.tree_f = crear_tree(self.contenido, cols)
        marco.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        self.tree_f.bind("<Delete>", lambda e: self.eliminar_familia())
        self.tree_f.bind("<Double-1>", lambda e: self.editar_matrimonio_familia())
        filas = []
        for fid, fd in self.m.familias.items():
            padres = " y ".join(self.m.nombre(p) for p in fd["padres"]) or "Desconocidos"
            hijos = ", ".join(self.m.nombre(h) for h in fd["hijos"])
            mat = texto_matrimonio(self.m.matrimonio(*fd["padres"])) if len(fd["padres"]) == 2 else ""
            filas.append((normalizar(padres), fid, (padres, mat, len(fd["hijos"]), hijos)))
        for clave, mat in self.m.matrimonios.items():  # Matrimonios que ya no tienen familia ni vínculo
            a, b = clave.split("|")
            if self.m.familia_de([a, b]):
                continue  # Ya aparece en su familia
            nombres = f"{self.m.nombre(a)} y {self.m.nombre(b)}"
            filas.append((normalizar(nombres), "mat:" + clave,
                          (nombres, texto_matrimonio(mat), 0, "(matrimonio anterior, sin vínculo conyugal)")))
        for _k, iid, valores in sorted(filas):
            self.tree_f.insert("", "end", iid=iid, values=valores)

    def _pareja_seleccionada(self):
        """(a, b) de la fila seleccionada en Familias, o None (avisando al usuario)."""
        sel = self.tree_f.selection()
        if not sel:
            messagebox.showinfo("Matrimonio", "Selecciona primero una fila de la lista.")
            return None
        if sel[0].startswith("mat:"):
            return tuple(sel[0][4:].split("|"))
        padres = self.m.familias[sel[0]]["padres"]
        if len(padres) != 2:
            messagebox.showinfo("Matrimonio", "Esta familia tiene un solo progenitor: no hay matrimonio.")
            return None
        return tuple(padres)

    def editar_matrimonio_familia(self):
        pareja = self._pareja_seleccionada()
        if not pareja:
            return
        a, b = pareja

        def al_aceptar(datos):
            motivo = self.m.guardar_matrimonio(a, b, datos)
            if motivo:
                messagebox.showwarning("Matrimonio", motivo)
            self.refrescar()

        DialogoMatrimonio(self, self.m.nombre(a), self.m.nombre(b), self.m.matrimonio(a, b),
                          al_aceptar, lambda d: self.m.validar_matrimonio(
                              d, self.m.anios_persona(a), self.m.anios_persona(b)))

    def eliminar_familia(self):
        sel = self.tree_f.selection()
        if not sel:
            messagebox.showinfo("Eliminar", "Selecciona primero una fila de la lista.")
            return
        if sel[0].startswith("mat:"):  # Matrimonio sin familia: se borran sus datos
            a, b = sel[0][4:].split("|")
            if messagebox.askyesno("Eliminar matrimonio",
                                   f"¿Borrar los datos del matrimonio de {self.m.nombre(a)} y {self.m.nombre(b)}?"):
                self.m.eliminar_matrimonio(a, b)
                self.refrescar()
            return
        if not messagebox.askyesno(
                "Eliminar familia",
                "¿Eliminar esta familia?\nSi son cónyuges, se quitará también el vínculo conyugal.\n"
                "Los datos de su matrimonio se conservan (seguirán en esta lista)."):
            return
        motivo = self.m.eliminar_familia(sel[0])
        if motivo:
            messagebox.showwarning("No se puede eliminar", motivo)
            return
        self.refrescar()

    # ================== VISTA: ÁRBOL GRÁFICO ==================
    MODOS_ARBOL = {"Antepasados": "antepasados", "Descendientes": "descendientes",
                   "Antepasados y descendientes": "ambos"}
    HERMANOS_ARBOL = {"No incluir": "no", "De la persona": "persona",
                      "De la persona y sus antepasados": "rama"}
    TODO_EL_ARBOL = "(Todo el árbol)"

    def vista_grafico(self):
        self.cabecera("Árbol gráfico")
        fila = self.barra_botones([
            ("➖", C_GRIS, lambda: self.cambiar_zoom(1 / 1.25)),
            ("➕", C_GRIS, lambda: self.cambiar_zoom(1.25)),
            ("⤢ Ajustar", C_PRIMARIO, self.ajustar_zoom),
            ("💾 Exportar…", C_OK, self.exportar_grafico)])
        tk.Label(fila, text="Arrastra para moverte  ·  Ctrl + rueda para el zoom", bg=C_FONDO,
                 fg=C_GRIS, font=fuente(9)).pack(side="left", padx=12)

        # --- Qué parte del árbol mostrar ---
        filtro = tk.Frame(self.contenido, bg=C_FONDO)
        filtro.pack(fill="x", padx=24, pady=(0, 6))
        opciones = self.m.opciones_personas()
        self._arbol_l2i = dict(opciones)
        i2l = {i: l for l, i in opciones}
        if self.arbol_foco not in self.m.personas:
            self.arbol_foco = None
        tk.Label(filtro, text="Mostrar:", bg=C_FONDO, fg=C_OSCURO, font=fuente(10, True)).pack(side="left")
        self.cb_foco = ttk.Combobox(filtro, state="readonly", width=34,
                                    values=[self.TODO_EL_ARBOL] + [l for l, _ in opciones])
        self.cb_foco.set(i2l.get(self.arbol_foco, self.TODO_EL_ARBOL))
        self.cb_foco.pack(side="left", padx=(6, 14))
        self.cb_modo = ttk.Combobox(filtro, state="readonly", width=26, values=list(self.MODOS_ARBOL))
        self.cb_modo.set(next(k for k, v in self.MODOS_ARBOL.items() if v == self.arbol_modo))
        self.cb_modo.pack(side="left", padx=(0, 14))
        filtro2 = tk.Frame(self.contenido, bg=C_FONDO)
        filtro2.pack(fill="x", padx=24, pady=(0, 6))
        tk.Label(filtro2, text="Generaciones:", bg=C_FONDO, fg=C_OSCURO, font=fuente(10)).pack(side="left")
        self.cb_gens = ttk.Combobox(filtro2, state="readonly", width=7,
                                    values=["Todas"] + [str(n) for n in range(1, 9)])
        self.cb_gens.set(str(self.arbol_gens) if self.arbol_gens else "Todas")
        self.cb_gens.pack(side="left", padx=(6, 18))
        tk.Label(filtro2, text="Hermanos:", bg=C_FONDO, fg=C_OSCURO, font=fuente(10)).pack(side="left")
        self.cb_herm = ttk.Combobox(filtro2, state="readonly", width=30, values=list(self.HERMANOS_ARBOL))
        self.cb_herm.set(next(k for k, v in self.HERMANOS_ARBOL.items() if v == self.arbol_hermanos))
        self.cb_herm.pack(side="left", padx=(6, 0))
        for cb in (self.cb_foco, self.cb_modo, self.cb_gens, self.cb_herm):
            cb.bind("<<ComboboxSelected>>", lambda e: self._cambio_filtro_arbol())

        # --- Persona seleccionada con un clic ---
        info = tk.Frame(self.contenido, bg=C_FONDO)
        info.pack(fill="x", padx=24, pady=(0, 8))
        boton(info, "🎯 Ver su árbol", C_TURQUESA, self._ver_arbol_seleccion).pack(side="right")
        boton(info, "✏️ Editar", C_AVISO, self._editar_seleccion_arbol).pack(side="right", padx=8)
        self.lbl_sel_arbol = tk.Label(info, bg=C_FONDO, fg=C_GRIS, font=fuente(10), anchor="w",
                                      justify="left")
        self.lbl_sel_arbol.pack(side="left", fill="x", expand=True)

        marco = tk.Frame(self.contenido, bg=C_BLANCO, highlightthickness=1, highlightbackground=C_BORDE)
        marco.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        c = self.canvas_arbol = tk.Canvas(marco, bg=C_BLANCO, highlightthickness=0, cursor="fleur")
        sby = ttk.Scrollbar(marco, orient="vertical", command=c.yview)
        sbx = ttk.Scrollbar(marco, orient="horizontal", command=c.xview)
        c.configure(yscrollcommand=sby.set, xscrollcommand=sbx.set)
        sby.pack(side="right", fill="y")
        sbx.pack(side="bottom", fill="x")
        c.pack(fill="both", expand=True)
        c.bind("<ButtonPress-1>", self._press_arbol)
        c.bind("<B1-Motion>", lambda e: c.scan_dragto(e.x, e.y, gain=1))
        c.bind("<ButtonRelease-1>", self._release_arbol)
        c.bind("<Double-Button-1>", self._doble_clic_arbol)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            c.bind(ev, self._rueda_arbol)
        self.zoom_arbol = 1.0
        self._recalcular_arbol(ajustar=True)

    def _cambio_filtro_arbol(self):
        self.arbol_foco = self._arbol_l2i.get(self.cb_foco.get())
        self.arbol_modo = self.MODOS_ARBOL.get(self.cb_modo.get(), "ambos")
        gens = self.cb_gens.get()
        self.arbol_gens = int(gens) if gens.isdigit() else None
        self.arbol_hermanos = self.HERMANOS_ARBOL.get(self.cb_herm.get(), "persona")
        self._recalcular_arbol(ajustar=True)

    def _recalcular_arbol(self, ajustar=False):
        """Calcula qué personas se muestran y vuelve a dibujar."""
        foco = self.arbol_foco if self.arbol_foco in self.m.personas else None
        incluir = self.m.subarbol(foco, self.arbol_modo, self.arbol_gens, self.arbol_hermanos) if foco else None
        self.diseno = self.m.diseno_arbol(incluir, foco)
        estado = "readonly" if foco else "disabled"  # Modo y generaciones solo aplican a una persona
        self.cb_modo.config(state=estado)
        self.cb_gens.config(state=estado)
        self.cb_herm.config(state=estado)
        c = self.canvas_arbol
        if self.diseno and self.arbol_sel not in {n["id"] for n in self.diseno["nodos"]}:
            self.arbol_sel = None
        if not self.diseno:
            c.delete("all")
            c.create_text(30, 30, anchor="nw", fill=C_GRIS, font=fuente(12),
                          text="Añade personas para poder ver el árbol.")
        else:
            dibujar_arbol_canvas(c, self.diseno, self.zoom_arbol, self.arbol_sel)
            if ajustar:
                c.after(80, lambda: self.ajustar_zoom(solo_ancho=True))
        self._actualizar_info_arbol()

    def _actualizar_info_arbol(self):
        if self.arbol_sel and self.arbol_sel in self.m.personas:
            texto = f"{self.etiqueta_persona(self.arbol_sel)}   ·   doble clic para editar"
        else:
            texto = "Haz clic en una persona para seleccionarla; doble clic para editarla."
        self.lbl_sel_arbol.config(text=texto)

    def _press_arbol(self, e):
        self._press_xy = (e.x, e.y)
        self.canvas_arbol.scan_mark(e.x, e.y)

    def _release_arbol(self, e):
        px, py = getattr(self, "_press_xy", (None, None))
        if px is not None and abs(e.x - px) <= 4 and abs(e.y - py) <= 4:  # Clic, no arrastre
            self.arbol_sel = self._persona_bajo(e)
            self._redibujar_arbol()
            self._actualizar_info_arbol()

    def _persona_bajo(self, e):
        if not self.diseno:
            return None
        c = self.canvas_arbol
        return nodo_en_punto(self.diseno, self.zoom_arbol, c.canvasx(e.x), c.canvasy(e.y))

    def _doble_clic_arbol(self, e):
        pid = self._persona_bajo(e)
        if pid:
            self.arbol_sel = pid
            DialogoPersona(self, pid)

    def _editar_seleccion_arbol(self):
        if not self.arbol_sel:
            messagebox.showinfo("Editar", "Haz clic primero en una persona del árbol.")
            return
        DialogoPersona(self, self.arbol_sel)

    def _ver_arbol_seleccion(self):
        if not self.arbol_sel:
            messagebox.showinfo("Árbol", "Haz clic primero en una persona del árbol.")
            return
        self.arbol_foco = self.arbol_sel
        self.mostrar_vista("grafico")

    def _rueda_arbol(self, e):
        subir = e.num == 4 or (e.num != 5 and e.delta > 0)
        if e.state & 0x4:  # Ctrl pulsado
            self.cambiar_zoom(1.15 if subir else 1 / 1.15)
        else:
            self.canvas_arbol.yview_scroll(-3 if subir else 3, "units")

    def _redibujar_arbol(self):
        try:
            dibujar_arbol_canvas(self.canvas_arbol, self.diseno, self.zoom_arbol, self.arbol_sel)
        except tk.TclError:
            pass  # La vista ya se cerró

    def cambiar_zoom(self, factor):
        if self.diseno and self.vista_actual == "grafico":
            self.zoom_arbol = min(3.0, max(0.15, self.zoom_arbol * factor))
            self._redibujar_arbol()

    def ajustar_zoom(self, solo_ancho=False):
        if not self.diseno or self.vista_actual != "grafico":
            return
        try:
            w, h = self.canvas_arbol.winfo_width() - 24, self.canvas_arbol.winfo_height() - 24
        except tk.TclError:
            return
        if w < 50 or h < 50:
            return
        z = w / self.diseno["ancho"]
        if solo_ancho:
            z = min(1.0, max(0.3, z))
        else:
            z = min(1.0, max(0.15, min(z, h / self.diseno["alto"])))
        self.zoom_arbol = z
        self._redibujar_arbol()

    def exportar_grafico(self):
        if not self.m.personas or not self.diseno:
            messagebox.showinfo("Árbol gráfico", "Aún no hay personas en el proyecto.")
            return
        base = "arbol_genealogico"
        if self.arbol_foco in self.m.personas:
            nombre = re.sub(r"\W+", "_", normalizar(self.m.nombre(self.arbol_foco))).strip("_")
            base = f"arbol_de_{nombre}" if nombre else base
        tipos = [("Imagen PNG", "*.png"), ("Vectorial SVG", "*.svg"), ("Documento PDF", "*.pdf")]
        ext_defecto = ".png"
        if Image is None:  # Sin Pillow solo SVG es seguro: se ofrece primero
            tipos = [tipos[1], tipos[0], tipos[2]]
            ext_defecto = ".svg"
        inicial = os.path.dirname(self.m.ruta) if self.m.ruta else os.path.expanduser("~")
        ruta = filedialog.asksaveasfilename(
            title="Exportar árbol", defaultextension=ext_defecto, initialdir=inicial,
            initialfile=base + ext_defecto, filetypes=tipos)
        if not ruta:
            return
        ext = os.path.splitext(ruta)[1].lower()
        if ext not in (".png", ".svg", ".pdf"):
            ruta, ext = ruta + ext_defecto, ext_defecto
        try:
            self.root.config(cursor="watch")
            self.root.update_idletasks()
            if ext == ".svg":
                self.m.exportar_svg(ruta, self.diseno)
            else:
                self.m.exportar_imagen(ruta, dis=self.diseno)
        except (RuntimeError, OSError) as e:
            log.exception("Error al exportar %s", ruta)
            messagebox.showerror("No se pudo exportar", str(e))
            return
        finally:
            self.root.config(cursor="")
        if messagebox.askyesno("Exportado", f"Gráfico guardado en:\n{ruta}\n\n¿Abrirlo ahora?"):
            if not abrir_archivo(ruta):
                messagebox.showinfo("Abrir", "No se pudo abrir automáticamente. Búscalo en esa carpeta.")

    # ================== VISTA: LUGARES ==================
    def vista_lugares(self):
        self.cabecera("Lugares")
        cols = [("lugar", "Lugar", 210, "w"), ("nac", "Nacimientos", 100, "center"),
                ("fal", "Fallecimientos", 115, "center"), ("mat", "Matrimonios", 100, "center"),
                ("nombres", "Personas", 400, "w")]
        marco, tree = crear_tree(self.contenido, cols)
        marco.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        lugares = self.m.lugares()
        for lugar, datos in lugares.items():
            nombres = [f"{self.m.nombre(p)} (n.)" for p in datos["nacimiento"]]
            nombres += [f"{self.m.nombre(p)} (†)" for p in datos["fallecimiento"]]
            for clave in datos["matrimonio"]:
                nombres.append(" y ".join(self.m.nombre(p) for p in clave.split("|")) + " (m.)")
            tree.insert("", "end", values=(lugar, len(datos["nacimiento"]), len(datos["fallecimiento"]),
                                           len(datos["matrimonio"]), ", ".join(sorted(nombres, key=normalizar))))
        if not lugares:
            tk.Label(self.contenido, text="Aún no hay lugares registrados.", bg=C_FONDO,
                     fg=C_GRIS, font=fuente(11)).pack(pady=6)


def main():
    try:
        root = tk.Tk()
        asegurar_pillow(root)  # Si falta, intenta instalarlo solo (solo con conexión)
        App(root)
        root.mainloop()
    except Exception:
        log.exception("Error fatal al iniciar")
        raise


if __name__ == "__main__":
    main()
