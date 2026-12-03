"""
Módulo de dominio para EvoSchedule.
Define las entidades fundamentales del problema de asignación de horarios
siguiendo estrictamente las especificaciones de DESC_PROBLEMA.md:

- Asignacion (Gen): Tupla t = (dia, bloque, duracion, profesor, asignatura, sala)
- Horario (Individuo / Cromosoma): H = { t_1, t_2, ..., t_m }
"""

from dataclasses import dataclass, field
from typing import List, Tuple, Optional
from src.prerrequisitos import conflicto_estudiantes
from functools import lru_cache
import re

@lru_cache(maxsize=None)
def clave_repeticion(id_asig, ramo, seccion, nivel, requiere_lab=False, grupo=""):
    """Identidad de sección y actividad, sin número de sesión semanal."""
    base = re.sub(r"_(?:S\d+|L\d+_G\d+)$", "", id_asig)
    return (nivel, base if base != id_asig else (ramo or base), seccion,
            requiere_lab, grupo if requiere_lab else "")



# Capacidades por espacio físico. LAB-E1 y LAB-E2 son salas distintas.
CAPACIDADES = {
    **dict.fromkeys(('A3', 'B4', 'C3', 'F2', 'LC1'), 40),
    'LAB-C': 48, 'LAB-E1': 32, 'LAB-E2': 32,
    'LAB-F': 20, 'LAB-Q': 20,
    **dict.fromkeys(('A6', 'B7', 'B8', 'D1', 'D4', 'E1', 'E2', 'E3'), 65),
}
TOTAL_BLOQUES = 15  # Último bloque: 18:40–19:20.
BLOQUE_TARDIO = 14  # 17:50–18:30; salir a las 18:30 cuenta.
MAX_DIAS_TARDIOS = 3

def bloques_validos(total, duracion):
    return list(range(1, total - max(1, duracion) + 2))

def dias_tardios(genes):
    resultado = {}
    for g in genes:
        if g.duracion > 0 and g.bloque + g.duracion - 1 >= BLOQUE_TARDIO:
            resultado.setdefault(g.nivel, set()).add(g.dia)
    return resultado

LABORATORIOS = ('LAB-C', 'LAB-E1', 'LAB-E2', 'LAB-F', 'LAB-Q', 'LC1')

def salas_compatibles(salas, estudiantes, requiere_lab=False, salas_permitidas=()):
    """Espacios que cumplen simultáneamente capacidad y tipo de sesión."""
    permitidas = salas_permitidas or (LABORATORIOS if requiere_lab else salas)
    return [s for s in salas if s in permitidas and CAPACIDADES.get(s, 0) >= estudiantes]


@lru_cache(maxsize=None)
def docentes_de(nombre):
    """El Excel puede registrar varios docentes separados por / en una sesión."""
    return frozenset(p.strip().casefold() for p in nombre.split('/') if p.strip())


@dataclass
class Asignacion:
    """
    Tupla de asignación atómica de una asignatura (un gen en el cromosoma):
    t = (dia, bloque, duracion, profesor, asignatura, sala)
    """
    id_asig: str
    asignatura: str
    profesor: str
    nivel: int
    duracion: int
    dia: int        # 1 a 5 (Lunes a Viernes)
    bloque: int     # 1 a n (Bloque de la jornada académica)
    sala: str       # Identificador del espacio físico asignado
    estudiantes: int = 40
    requiere_lab: bool = False
    dia_no_disponible: int = 0
    prefiere_manana: bool = True
    salas_permitidas: Tuple[str, ...] = ()
    grupo: str = ""
    flexible: str = ""  # ID de sección con teoría de 3+3 o 2+2+2
    posicion_flexible: int = 0
    ramo: str = ""
    seccion: Optional[int] = None
    paralelo: str = ""  # Sesiones de Cálculo y Ecuaciones que deben coincidir.

    def clave_diaria(self):
        return clave_repeticion(self.id_asig, self.ramo, self.seccion, self.nivel,
                                self.requiere_lab, self.grupo)

    def comparte_docente(self, otra):
        return bool(docentes_de(self.profesor) & docentes_de(otra.profesor))

    def comparte_estudiantes(self, otra):
        return conflicto_estudiantes(self.nivel, self.ramo, self.seccion,
                                     otra.nivel, otra.ramo, otra.seccion)

    def solapa_con(self, otra: 'Asignacion') -> bool:
        """Determina si dos asignaciones coinciden en día y se solapan en tiempo."""
        if not self.duracion or not otra.duracion or self.dia != otra.dia:
            return False
        # Rango de bloques continuos: [inicio, inicio + duracion)
        inicio_a, fin_a = self.bloque, self.bloque + self.duracion
        inicio_b, fin_b = otra.bloque, otra.bloque + otra.duracion
        return max(inicio_a, inicio_b) < min(fin_a, fin_b)

    def clonar(self) -> 'Asignacion':
        return Asignacion(
            id_asig=self.id_asig,
            asignatura=self.asignatura,
            profesor=self.profesor,
            nivel=self.nivel,
            duracion=self.duracion,
            dia=self.dia,
            bloque=self.bloque,
            sala=self.sala, estudiantes=self.estudiantes, requiere_lab=self.requiere_lab,
            dia_no_disponible=self.dia_no_disponible, prefiere_manana=self.prefiere_manana,
            salas_permitidas=self.salas_permitidas, grupo=self.grupo,
            flexible=self.flexible, posicion_flexible=self.posicion_flexible,
            ramo=self.ramo, seccion=self.seccion, paralelo=self.paralelo
        )


@dataclass
class Horario:
    """
    Horario completo universitario (un individuo en el Algoritmo Genético):
    H = { t_1, t_2, ..., t_m }
    """
    genes: List[Asignacion] = field(default_factory=list)
    penalizaciones: Optional[Tuple[int, ...]] = None  # (prof, nivel, ventanas, sala, disponibilidad, capacidad, tipo, preferencias, días tardíos, repetición diaria)
    distancia: float = float('inf')  # D(H)
    fitness: float = 0.0             # F(H)

    @property
    def duros(self) -> int:
        p = self.penalizaciones
        return sum(p[i] for i in (0, 1, 3, 4, 5, 6, 8, 9) if i < len(p)) if p else 0

    @property
    def sesiones_activas(self):
        return [g for g in self.genes if g.duracion > 0]

    @property
    def num_genes(self) -> int:
        return len(self.genes)

    def clonar(self) -> 'Horario':
        nuevo = Horario(
            genes=[g.clonar() for g in self.genes],
            penalizaciones=self.penalizaciones,
            distancia=self.distancia,
            fitness=self.fitness
        )
        return nuevo

    def obtener_por_nivel(self, nivel: int) -> List[Asignacion]:
        return [g for g in self.sesiones_activas if g.nivel == nivel]

    def obtener_por_profesor(self, profesor: str) -> List[Asignacion]:
        return [g for g in self.sesiones_activas if g.profesor == profesor]

    def obtener_por_sala(self, sala: str) -> List[Asignacion]:
        return [g for g in self.sesiones_activas if g.sala == sala]

    def obtener_por_dia(self, dia: int) -> List[Asignacion]:
        return [g for g in self.sesiones_activas if g.dia == dia]
