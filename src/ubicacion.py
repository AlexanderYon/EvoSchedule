"""Búsqueda local de una ubicación válida para una sesión o pareja paralela."""
from src.domain import (salas_compatibles, bloques_validos, BLOQUE_TARDIO,
                        MAX_DIAS_TARDIOS)


def buscar_ubicacion(unidad, otros, salas, total_bloques, dias=5):
    """Busca un día y bloque común minimizando choques y luego preferencias.

    Las sesiones de una pareja tienen salas distintas. Los demás genes no
    se modifican. Se respetan duración, disponibilidad, capacidad y tardes.
    """
    otros = [g for g in otros if g.duracion > 0]
    claves = {g.clave_diaria() for g in unidad}
    dias_ocupados = {g.dia for g in otros if g.clave_diaria() in claves}
    duracion = unidad[0].duracion
    nivel = unidad[0].nivel
    tardes = {g.dia for g in otros if g.nivel == nivel and
              g.bloque + g.duracion - 1 >= BLOQUE_TARDIO}
    opciones = [salas_compatibles(salas, g.estudiantes, g.requiere_lab,
                                g.salas_permitidas) for g in unidad]
    por_dia = {d: [g for g in otros if g.dia == d] for d in range(1, dias+1)}
    mejor = None
    mejor_costo = (float('inf'), float('inf'))
    for dia in range(1, dias+1):
        if dia in dias_ocupados or any(dia == g.dia_no_disponible for g in unidad):
            continue
        for bloque in bloques_validos(total_bloques, duracion):
            if (bloque + duracion - 1 >= BLOQUE_TARDIO and dia not in tardes
                    and len(tardes) >= MAX_DIAS_TARDIOS):
                continue
            coinciden = [g for g in por_dia[dia]
                         if g.bloque < bloque+duracion and bloque < g.bloque+g.duracion]
            choques = sum(int(g.comparte_docente(x)) + int(g.comparte_estudiantes(x))
                          for g in unidad for x in coinciden)
            preferencias = sum(int((bloque <= 8) != g.prefiere_manana) for g in unidad)
            if choques > mejor_costo[0]:
                continue
            ocupacion = {}
            for x in coinciden:
                ocupacion[x.sala] = ocupacion.get(x.sala, 0) + 1
            # Basta considerar las dos mejores salas por sesión: si la primera
            # coincide en ambas, una de ellas debe usar su segunda alternativa.
            candidatas = [sorted(ss, key=lambda s: ocupacion.get(s, 0))[:2]
                          for ss in opciones]
            if any(not ss for ss in candidatas):
                continue
            if len(unidad) == 1:
                combinaciones = [(candidatas[0][0],)]
            else:
                combinaciones = [(a,b) for a in candidatas[0] for b in candidatas[1] if a != b]
            for seleccion in combinaciones:
                costo = (choques + sum(ocupacion.get(s, 0) for s in seleccion), preferencias)
                if costo < mejor_costo:
                    mejor_costo = costo
                    mejor = (dia, bloque, seleccion)
            if mejor_costo == (0, 0):
                return mejor
    return mejor
