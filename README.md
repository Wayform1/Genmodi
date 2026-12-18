# Genmodi - Gestor Genealógico

**Genmodi** es una aplicación de escritorio para crear y gestionar árboles genealógicos, escrita en Python con Tkinter. Funciona en Windows y Linux sin necesidad de instalar dependencias externas (salvo Python estándar).

## Características principales

- **Interfaz gráfica nativa** con Tkinter (sin dependencias de frameworks pesados)
- **Árbol genealógico vectorial** dibujado con código propio (sin Graphviz ni programas externos)
- **Exportación** a SVG (solo Python), PNG y PDF (requiere Pillow)
- **Instalación automática de Pillow** la primera vez que se ejecuta como `.pyw` (carpeta privada, sin permisos de administrador)
- **Empaquetado en un solo `.exe`** autocontenido para Windows (ver `crear_exe.bat`)
- **Compatibilidad** con proyectos `.json` de versiones anteriores
- **Gestión completa**: personas, familias, matrimonios (incl. divorcios/viudedad), lugares, fotos
- **Filtros de árbol**: antepasados, descendientes, generaciones, hermanos/tíos
- **Búsqueda y ordenación** en la lista de personas

## Requisitos

- **Python 3.8+** (incluye `tkinter` en la instalación estándar de Windows y macOS; en Linux: `python3-tk`)
- Conexión a internet **solo la primera vez** (para descargar Pillow automáticamente si se quiere exportar a PNG/PDF)

## Ejecución rápida

### Windows
```cmd
python genmodi_3_6.pyw
```
O doble clic en `genmodi_3_6.pyw` (si Python está asociado a `.pyw`).

### Linux / macOS
```bash
python3 genmodi_3_6.pyw
```
> En Linux, asegúrate de tener `tkinter`: `sudo apt install python3-tk` (Debian/Ubuntu) o `sudo dnf install python3-tkinter` (Fedora).

## Crear ejecutable standalone (solo Windows)

```cmd
crear_exe.bat
```
Genera `dist/ArbolGenealogico.exe` — un único archivo que funciona en cualquier Windows 10/11 sin Python instalado.

Para Linux, puedes usar PyInstaller directamente:
```bash
pip install pyinstaller pillow
pyinstaller --onefile --windowed --name genmodi genmodi_3_6.pyw
```
El ejecutable estará en `dist/genmodi`.

## Estructura del proyecto

```
.
├── genmodi_3_6.pyw          # Aplicación principal
├── crear_exe.bat            # Script para crear .exe en Windows
├── build.sh                 # Script para crear ejecutable en Linux
├── requirements.txt         # Dependencias opcionales (Pillow)
├── LICENSE                  # Licencia MIT
├── .gitignore
├── datos/                   # Carpeta opcional para proyectos de ejemplo
│   └── ejemplo.json
└── versiones_antiguas/      # Historial (no necesario para ejecutar)
```

## Uso básico

1. **Archivo → Nuevo proyecto** o **Abrir…** (`.json`)
2. **Personas → ➕ Añadir** para crear la primera persona
3. Rellena nombre, apellidos, sexo, fechas, lugares, foto
4. En **Progenitores** elige padre/madre de la lista (se crean vínculos automáticos)
5. En **Estado civil y cónyuges** añade cónyuges; botón «Datos del matrimonio…» para fecha, lugar, divorcio/viudedad
6. **Familias → ➕ Nueva familia** para crear unidades familiares explícitas
7. **Árbol gráfico** → elige una persona en «Mostrar» para ver sus antepasados/descendientes
8. **Exportar…** → SVG (siempre), PNG/PDF (si hay Pillow)

## Atajos de teclado

| Tecla | Acción |
|-------|--------|
| `Ctrl+N` | Nuevo proyecto |
| `Ctrl+O` | Abrir proyecto |
| `Ctrl+S` | Guardar |
| `Ctrl+Shift+S` | Guardar como… |
| `Supr` | Eliminar persona/familia seleccionada |
| `Doble clic` | Editar persona (en lista o árbol) |
| `Arrastre` | Mover el árbol gráfico |
| `Ctrl + Rueda` | Zoom en el árbol |

## Formato de datos (`.json`)

El proyecto se guarda en un único archivo JSON con esta estructura:

```json
{
  "version": "3.6",
  "contador_id": 42,
  "contador_fam_id": 10,
  "familia": {
    "persona_1": {
      "nombre": "Juan",
      "apellido1": "García",
      "apellido2": "López",
      "sexo": "Hombre",
      "estado_civil": "Casado/a",
      "nacimiento": "1950",
      "fecha_nacimiento": "1950-03-15",
      "fallecimiento": "",
      "fecha_fallecimiento": "",
      "lugar": "Madrid",
      "lugar_fallecimiento": "",
      "foto": "fotos/juan.jpg",
      "padres": ["persona_5", "persona_6"],
      "conyuges": ["persona_2"]
    }
  },
  "familias_conyugales": {
    "fam_1": { "padres": ["persona_1", "persona_2"], "hijos": ["persona_3", "persona_4"] }
  },
  "matrimonios": {
    "persona_1|persona_2": {
      "inicio": "1975",
      "fecha_inicio": "1975-06-20",
      "lugar": "Iglesia de San Pedro, Madrid",
      "fin_tipo": "divorcio",
      "fin": "1990",
      "fecha_fin": "1990-01-15"
    }
  }
}
```

- Las rutas de fotos se guardan **relativas** al archivo del proyecto (portabilidad).
- Se crea una copia `.bak` automática al guardar.

## Licencia

MIT License — ver [LICENSE](LICENSE).

## Autor

Enrique Bao