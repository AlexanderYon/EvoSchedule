"""
Módulo de carga de datos para EvoSchedule.
Extrae el catálogo oficial de asignaturas, docentes e infraestructura:
- 45 registros originales extraídos del archivo HorarioICI_2026-2.xlsx.
- Las sesiones prácticas se dividen en grupos según capacidad.
- Las sesiones activas duran 2 o 3 bloques pedagógicos de 40 minutos.
- El número de sesiones (genes) depende de la matrícula y grupos.
- 18 salas físicas disponibles en una jornada de 5 días x 15 bloques (75 bloques).
"""

import zipfile
import xml.etree.ElementTree as ET
import re
import random
import math
import unicodedata
from collections import defaultdict
from src.domain import CAPACIDADES, TOTAL_BLOQUES
from typing import List, Dict, Any, Tuple


def clave(nombre):
    n = ''.join(c for c in unicodedata.normalize('NFD', nombre.lower()) if unicodedata.category(c) != 'Mn')
    n = re.sub(r'^\d+\s*-\s*electivo:\s*|^electivo:\s*', '', n.strip())
    seccion = re.search(r'\b(?:s|sec\.?\s*)(\d+)\b', n)
    grupo = re.search(r'\bg(\d+)\b', n)
    aliases = [('int. program','intro'),('introduccion a la program','intro'),('poo','poo'),('programacion orientada','poo'),('cal. difer','caldif'),('calculo diferencial','caldif'),('quimica','quimica'),('estructuras discret','discretas'),('electromagnet','electro'),('calculo varias','calvar'),('calculo en varias','calvar'),('ecuaciones dif','ecdif'),('modelam','modelam'),('estad.','estad'),('estadistica','estad'),('analisis y diseno','ada'),('ing. de software','ingsoft'),('ingenieria de software','ingsoft'),('f. y ev.','proyectos'),('formulacion y evaluacion','proyectos'),('int. artificial','ia'),('inteligencia artificial','ia'),('sist. operativos','so'),('sistemas operativos','so'),('desarrollando web','react'),('desarrollo web','react'),('taller software web','web'),('taller de software web','web'),('arquitectura de sw','arq'),('arquitectura de software','arq'),('taller de computacion grafica','grafica'),('seguridad informatica','seguridad'),('estructura de datos','ed'),('base de datos','bd'),('ingles iv','ingles4'),('ingles ii','ingles2'),('economia','economia'),('legislacion','legislacion'),('anteproyecto','anteproyecto'),('programa de tutores','tutores')]
    tipo = next((v for p,v in aliases if n.startswith(p)),None)
    return tipo, int(seccion.group(1)) if seccion else None, bool(grupo)

def leer_patrones(rows, get_value, ns):
    celdas = {}
    for r in rows:
        for c in r.findall(f'{ns}c'):
            pos = c.attrib['r']; col = ''.join(x for x in pos if x.isalpha()); fila = int(''.join(x for x in pos if x.isdigit()))
            if col != 'A' and fila <= 34:
                celdas[col, fila] = get_value(c)
    patrones = defaultdict(list)
    grupos = defaultdict(list)
    filas = list(range(2,18,2))+list(range(19,35,2))
    for col in sorted({c for c,r in celdas}):
        anterior = None
        def guardar(s):
            if s:
                tipo,sec,es_grupo,nombre,duracion,metas = s
                # L o P en laboratorio denotan práctica; T en laboratorio no implica grupo.
                practica = es_grupo or (tipo not in ("ingles2", "ingles4") and any(re.search(r'\bL\b',m) or (re.search(r'\bP\b',m) and re.search(r'LAB-|\bLC1\b',m)) for m in metas))
                (grupos if es_grupo else patrones)[tipo if es_grupo else (tipo,sec)].append((duracion, practica, nombre))
        for fila in filas:
            nombre=celdas.get((col,fila),''); meta=celdas.get((col,fila+1),'')
            tipo,sec,es_grupo=clave(nombre)
            # Los nombres repetidos en bloques consecutivos corresponden a la misma clase.
            if tipo and anterior and (tipo,sec,es_grupo,nombre)==tuple(anterior[:4]):
                anterior[4]+=1; anterior[5].append(meta)
            else:
                guardar(anterior)
                anterior=[tipo,sec,es_grupo,nombre,1,[meta]] if tipo else None
        guardar(anterior)
    return patrones,grupos


class DataLoader:
    def __init__(self, excel_path: str = "dataset/HorarioICI_2026-2.xlsx"):
        self.excel_path = excel_path
        self.ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        self.shared_strings: List[str] = []
        self.sheets: List[Tuple[str, str]] = []
        self.asignaturas: List[Dict[str, Any]] = []
        self.sesiones: List[Dict[str, Any]] = []
        self.salas: List[str] = []
        self.total_bloques: int = TOTAL_BLOQUES
        self.dias_semana: int = 5

    def _load_shared_strings(self, z: zipfile.ZipFile):
        """Carga las cadenas de texto del archivo OpenXML."""
        sst_xml = ET.fromstring(z.read("xl/sharedStrings.xml"))
        self.shared_strings = []
        for si in sst_xml.findall(f"{self.ns}si"):
            text = "".join(t.text for t in si.iter(f"{self.ns}t") if t.text is not None)
            self.shared_strings.append(text)

    def _get_cell_value(self, c_elem) -> str:
        t = c_elem.attrib.get("t")
        v = c_elem.find(f"{self.ns}v")
        val = v.text if v is not None else ""
        if t == "s" and val.isdigit():
            idx = int(val)
            if 0 <= idx < len(self.shared_strings):
                return self.shared_strings[idx].strip()
        return val.strip()

    def extraer_datos(self) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        Extrae las asignaturas y genera las sesiones atómicas para la planificación:
        - 44 registros de asignaturas/secciones planificados (SO tiene una sola sección).
        - Sesiones teóricas de 2 o 3 bloques y grupos prácticos de 2 bloques.
        - Total variable de sesiones a planificar en el cromosoma.
        """
        with zipfile.ZipFile(self.excel_path) as z:
            self._load_shared_strings(z)
            wb_xml = ET.fromstring(z.read("xl/workbook.xml"))
            self.sheets = [
                (s.attrib["name"], f"sheet{idx}.xml")
                for idx, s in enumerate(wb_xml.iter(f"{self.ns}sheet"), 1)
            ]

            self.asignaturas = []
            for sheet_idx, (sheet_name, sheet_filename) in enumerate(self.sheets, 1):
                sheet_xml = ET.fromstring(z.read(f"xl/worksheets/{sheet_filename}"))
                rows = sheet_xml.findall(f"{self.ns}sheetData/{self.ns}row")
                patrones, grupos_excel = leer_patrones(rows, self._get_cell_value, self.ns)

                header_row = -1
                asig_col, doc_col = None, None
                for r in rows:
                    r_idx = int(r.attrib["r"])
                    if r_idx < 30:
                        continue
                    for c in r.findall(f"{self.ns}c"):
                        col = "".join([ch for ch in c.attrib.get("r", "") if ch.isalpha()])
                        val = self._get_cell_value(c).lower()
                        if "asignatura" in val:
                            asig_col = col
                            header_row = r_idx
                        elif "docente" in val:
                            doc_col = col
                    if header_row != -1:
                        break

                if header_row == -1:
                    continue

                for r in rows:
                    r_idx = int(r.attrib["r"])
                    if r_idx <= header_row:
                        continue

                    asig_val, doc_val = "", ""
                    for c in r.findall(f"{self.ns}c"):
                        col = "".join([ch for ch in c.attrib.get("r", "") if ch.isalpha()])
                        val = self._get_cell_value(c)
                        if col == asig_col:
                            asig_val = val
                        elif col == doc_col:
                            doc_val = val

                    if asig_val:
                        docente_clean = doc_val if doc_val else "Docente Por Asignar"
                        self.asignaturas.append({
                            "id": f"ASIG_{len(self.asignaturas) + 1:02d}",
                            "nombre": asig_val,
                            "profesor": docente_clean,
                            "nivel": sheet_idx,
                            "nivel_nombre": sheet_name,
                            "duracion": 2,
                            "patrones": patrones, "grupos_excel": grupos_excel
                        })

            # Catálogo de salas actualizado; el Excel distingue LAB-E 1 y LAB-E 2.
            self.capacidades = CAPACIDADES.copy()
            self.salas = sorted(self.capacidades)

        self.sesiones = []
        rng = random.Random(2026)
        docentes = sorted({a["profesor"] for a in self.asignaturas})
        perfil = {p: (rng.randint(1, 5), rng.choice([True, False])) for p in docentes}
        asignaturas_modeladas = []
        for asig in self.asignaturas:
            estudiantes = rng.randint(30, 65)
            nombre = asig["nombre"].lower()
            tipo, sec, _ = clave(asig["nombre"])
            # SO: conservar la sección 1 como única sección teórica. No sumar
            # matrículas sintéticas de ambas secciones: dos grupos admiten 64 alumnos.
            # Se consume el mismo número aleatorio para no cambiar los demás ramos.
            if tipo == "so" and sec == 2:
                continue
            asignaturas_modeladas.append(asig)
            patrones = asig["patrones"]
            clases = list(patrones.get((tipo, sec), []))
            # Si el horario omite S1 y el catálogo tiene una sola sección, usar esa entrada.
            if sec is not None and len([a for a in self.asignaturas if a["nivel"] == asig["nivel"] and clave(a["nombre"])[0] == tipo]) == 1:
                clases += patrones.get((tipo, None), [])
            if not clases and tipo == "tutores":
                # Registro sin bloques en el horario: conservar supuesto previo, documentado.
                clases = [(2, False, asig["nombre"]), (2, False, asig["nombre"])]
            if not clases:
                raise ValueError(f"No se encontraron bloques para {asig['nombre']}")
            if tipo == "quimica":
                labs = ("LAB-Q",)
            elif tipo == "electro":
                labs = ("LAB-F",)
            else:
                labs = ("LAB-E1", "LAB-E2")
            teoricas = [d for d, practica, _ in clases if not practica]
            practicas = [d for d, practica, _ in clases if practica]
            # Las filas G del Excel representan grupos de una misma práctica semanal.
            grupos_excel = asig["grupos_excel"].get(tipo, [])
            if grupos_excel:
                duraciones_grupo = {d for d, _, _ in grupos_excel}
                if len(duraciones_grupo) != 1:
                    raise ValueError(f"Duraciones de grupo ambiguas: {asig['nombre']}")
                practicas.append(duraciones_grupo.pop())
            asig["matricula_simulada"] = estudiantes
            asig["duraciones_excel"] = [d for d, _, _ in clases]
            asig["duraciones_teoria"] = teoricas[:]
            asig["duraciones_practica"] = practicas[:]
            base = {
                "asig_id": asig["id"], "profesor": asig["profesor"],
                "nivel": asig["nivel"], "nivel_nombre": asig["nivel_nombre"],
                "ramo": tipo, "seccion": sec,
                "dia_no_disponible": perfil[asig["profesor"]][0],
                "prefiere_manana": perfil[asig["profesor"]][1],
            }
            # En Estructura de Datos los docentes tienen funciones distintas.
            # Mantener el perfil sintético original de la sección para no alterar
            # las demás matrículas ni inventar disponibilidades reales.
            base_teoria = dict(base, profesor="Gilberto Gutiérrez") if tipo == "ed" else base
            base_lab = dict(base, profesor="Martita Muñoz") if tipo == "ed" else base
            # Solo parejas completas de tres bloques pueden transformarse en 2+2+2.
            duraciones = []
            pendientes = teoricas.count(3)
            pares = pendientes // 2
            for par in range(pares):
                duraciones.extend((d, f"{asig['id']}_F{par+1}", i) for i,d in enumerate((3,3,0),1))
            duraciones.extend((d,"",0) for d in teoricas if d != 3)
            if pendientes % 2:
                duraciones.append((3,"",0))
            for i, (duracion, flexible, posicion) in enumerate(duraciones, 1):
                self.sesiones.append(dict(base_teoria, id=f"{asig['id']}_S{i}", nombre=asig["nombre"],
                    sesion=i, duracion=duracion, estudiantes=estudiantes, requiere_lab=False,
                    salas_permitidas=(), grupo="", flexible=flexible, posicion_flexible=posicion,
                    paralelo=f"MAT_{sec if tipo == 'calvar' else 3-sec}_{i}"
                    if tipo in ("calvar", "ecdif") and sec in (1, 2) else ""))
            if practicas:
                capacidad = max(self.capacidades[s] for s in labs)
                cantidad = 2 if tipo == "so" else math.ceil(estudiantes / capacidad)
                cuota, resto = divmod(estudiantes, cantidad)
                for j, duracion_lab in enumerate(practicas, 1):
                    for i in range(1, cantidad + 1):
                        grupo = f"G{i}"
                        self.sesiones.append(dict(base_lab, id=f"{asig['id']}_L{j}_G{i}",
                            nombre=f"{asig['nombre']} {grupo}", sesion=len(duraciones)+j, duracion=duracion_lab,
                            estudiantes=cuota+int(i <= resto), requiere_lab=True,
                            salas_permitidas=labs, grupo=grupo))

        self.asignaturas = asignaturas_modeladas
        return self.sesiones, self.salas

    def resumen_eda(self) -> Dict[str, Any]:
        """Resumen estadístico de las dimensiones del problema."""
        if not self.asignaturas or not self.salas:
            self.extraer_datos()

        profesores = set(a["profesor"] for a in self.sesiones)
        por_nivel = {}
        for a in self.asignaturas:
            por_nivel[a["nivel_nombre"]] = por_nivel.get(a["nivel_nombre"], 0) + 1

        prof_carga = {}
        for a in self.sesiones:
            prof_carga[a["profesor"]] = prof_carga.get(a["profesor"], 0) + 1

        return {
            "total_asignaturas": len(self.asignaturas),
            "total_sesiones": len(self.sesiones),
            "total_profesores": len(profesores),
            "total_salas": len(self.salas),
            "salas": self.salas,
            "distribucion_por_nivel": por_nivel,
            "top_profesores_carga": sorted(prof_carga.items(), key=lambda x: x[1], reverse=True)[:5],
            "dias_semana": self.dias_semana,
            "bloques_jornada": self.total_bloques
        }


if __name__ == "__main__":
    loader = DataLoader()
    sesiones, salas = loader.extraer_datos()
    eda = loader.resumen_eda()
    print("=== EXTRACCIÓN DE DATOS ===")
    print(f"Total Asignaturas del Catálogo: {eda['total_asignaturas']}")
    print(f"Total Posiciones de Sesión (incluye grupos y reservas flexibles): {eda['total_sesiones']}")
    print(f"Total Profesores: {eda['total_profesores']}")
    print(f"Total Salas Disponibles: {eda['total_salas']}")
    print("Salas:", eda["salas"])
    print("Distribución de Asignaturas por Nivel:")
    for niv, cant in eda["distribucion_por_nivel"].items():
        print(f"  • {niv}: {cant} asignaturas")
