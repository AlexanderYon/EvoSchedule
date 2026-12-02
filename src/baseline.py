"""
Módulo de Algoritmo Baseline para EvoSchedule.
Implementa el Algoritmo Voraz (Greedy Baseline) como método de referencia base:
- Algoritmo constructivo secuencial: asigna cada sesión (duración de 2 o 3 bloques)
  en el mejor casillero disponible (día, bloque, sala) minimizando penalizaciones inmediatas.
- Favorece la alternancia de días para sesiones de una misma asignatura (ej. Lunes y Miércoles).
- Criterio de selección local: First-Fit / Best-Fit voraz.
- Evaluación formal con el FitnessEvaluator del problema.
"""

import time
from typing import List, Dict, Any
from src.domain import TOTAL_BLOQUES, Horario, Asignacion, salas_compatibles, bloques_validos, dias_tardios, BLOQUE_TARDIO, MAX_DIAS_TARDIOS, docentes_de
from src.fitness import FitnessEvaluator
from src.prerrequisitos import conflicto_estudiantes
from src.ubicacion import buscar_ubicacion


class GreedyBaseline:
    def __init__(self, asignaturas: List[Dict[str, Any]], salas: List[str], total_bloques: int = TOTAL_BLOQUES, dias: int = 5):
        self.asignaturas = asignaturas
        self.salas = salas
        self.total_bloques = min(total_bloques, TOTAL_BLOQUES)
        self.dias = dias

    def ejecutar(self, evaluador: FitnessEvaluator) -> Dict[str, Any]:
        """
        Ejecuta el Algoritmo Voraz (Greedy Baseline) de forma determinista:
        Para cada sesión, evalúa combinaciones posibles de (día, bloque, sala)
        y selecciona vorazmente la primera que minimice los conflictos inmediatos.
        """
        t_start = time.time()
        flexibles = sorted({a.get("flexible") for a in self.asignaturas if a.get("flexible")})
        mejor = self._construir(evaluador, set())
        # Mantener 3+3 salvo que dividir mejore la factibilidad.
        divididas = set()
        # Probar una división a la vez, únicamente si reduce infracciones duras.
        while mejor["horario"].duros:
            candidato_mejor = mejor
            nueva = None
            for id_asig in flexibles:
                if id_asig in divididas:
                    continue
                candidato = self._construir(evaluador, divididas | {id_asig})
                if candidato["horario"].duros < candidato_mejor["horario"].duros:
                    candidato_mejor, nueva = candidato, id_asig
            if nueva is None:
                break
            divididas.add(nueva)
            mejor = candidato_mejor
        mejor["tiempo_segundos"] = time.time() - t_start
        return mejor

    def _construir(self, evaluador, divididas):
        t_start = time.time()
        genes: List[Asignacion] = []
        tardes = {}
        from collections import defaultdict
        por_prof, por_nivel, por_sala = defaultdict(list), defaultdict(list), defaultdict(list)

        # Dificultad de asignación (no dificultad académica): laboratorios, carga docente y duración.
        from collections import Counter
        carga = Counter(a["profesor"] for a in self.asignaturas)
        orden = sorted(self.asignaturas, key=lambda a: (a.get("requiere_lab", False), carga[a["profesor"]], a.get("duracion", 2)), reverse=True)
        # Las parejas Cálculo/Ecuaciones se colocan juntas, con salas distintas.
        parejas = defaultdict(list)
        for a in orden:
            if a.get("paralelo"):
                parejas[a["paralelo"]].append(a)
        procesadas = set()
        for asig in orden:
            paralelo = asig.get("paralelo", "")
            if paralelo:
                if paralelo in procesadas:
                    continue
                unidad = [Asignacion(a["id"], a["nombre"], a["profesor"], a["nivel"],
                    a["duracion"], 1, 1, self.salas[0], estudiantes=a["estudiantes"],
                    dia_no_disponible=a["dia_no_disponible"], prefiere_manana=a["prefiere_manana"],
                    ramo=a["ramo"], seccion=a["seccion"], paralelo=paralelo)
                    for a in parejas[paralelo]]
                if len(unidad) != 2 or unidad[0].duracion != unidad[1].duracion:
                    raise ValueError("Pareja paralela incompleta o de distinta duración")
                ubicacion = buscar_ubicacion(unidad, [g for g in genes if g.duracion],
                                             self.salas, self.total_bloques, self.dias)
                if ubicacion is None:
                    raise ValueError("No hay ubicación para la pareja " + paralelo)
                dia, bloque, espacios = ubicacion
                for g, sala in zip(unidad, espacios):
                    g.dia, g.bloque, g.sala = dia, bloque, sala
                    genes.append(g)
                    for prof in docentes_de(g.profesor):
                        por_prof[prof, dia].append(g)
                    por_nivel[g.nivel, dia].append(g)
                    por_sala[sala, dia].append(g)
                    if bloque + g.duracion - 1 >= BLOQUE_TARDIO:
                        tardes.setdefault(g.nivel, set()).add(dia)
                procesadas.add(paralelo)
                continue
            duracion = 2 if asig.get("flexible") in divididas else asig.get("duracion", 2)
            bloques_inicio = bloques_validos(self.total_bloques, duracion)
            if duracion == 0:
                # Posición inactiva: se conserva para mantener los mismos IDs del cromosoma.
                genes.append(Asignacion(asig["id"], asig["nombre"], asig["profesor"], asig["nivel"], 0, 1, 1,
                    self.salas[0], estudiantes=asig["estudiantes"], flexible=asig.get("flexible", ""),
                    posicion_flexible=asig.get("posicion_flexible", 0),
                    ramo=asig.get("ramo", ""), seccion=asig.get("seccion")))
                continue
            tardes_nivel = tardes.setdefault(asig["nivel"], set())
            mejor_slot = None
            menor_costo = float("inf")

            # Identificar si ya existe una sesión previa de la misma asignatura
            asig_base_id = asig.get("asig_id", asig["id"].split("_S")[0] if "_S" in asig["id"] else asig["id"])
            dia_sesion_previa = None
            for g in genes:
                if g.duracion and g.id_asig.startswith(asig_base_id + "_"):
                    dia_sesion_previa = g.dia
                    break

            # Orden de días: priorizar días distintos si ya hay una sesión asignada
            if dia_sesion_previa is not None:
                dias_orden = [d for d in range(1, self.dias + 1) if d != dia_sesion_previa] + [dia_sesion_previa]
            else:
                dias_orden = list(range(1, self.dias + 1))

            # Indexar por día y entidad: mismo costo que recorrer todos los genes,
            # pero evita comparar sesiones de otros días o entidades.
            compatibles = salas_compatibles(self.salas, asig.get("estudiantes", 40), asig.get("requiere_lab", False), asig.get("salas_permitidas", ()))
            candidatas = compatibles or self.salas
            from src.domain import CAPACIDADES, LABORATORIOS
            permitidas = asig.get("salas_permitidas", ()) or (LABORATORIOS if asig.get("requiere_lab") else self.salas)
            costo_salas = {s: 100 * (int(asig.get("estudiantes", 40) > CAPACIDADES.get(s, 0)) + int(s not in permitidas)) for s in candidatas}
            def contar_choques(lista, inicio):
                return sum(g.bloque < inicio + duracion and inicio < g.bloque + g.duracion for g in lista)
            # Secciones y prerrequisitos: mismo criterio que el evaluador.
            por_dia_incompatible = {d: [g for g in por_nivel[asig["nivel"], d]
                if conflicto_estudiantes(asig["nivel"], asig.get("ramo", ""), asig.get("seccion"),
                                         g.nivel, g.ramo, g.seccion)] for d in dias_orden}
            por_dia_docente = {d: list({id(g): g for prof in docentes_de(asig["profesor"])
                for g in por_prof[prof, d]}.values()) for d in dias_orden}
            for dia in dias_orden:
                for bloque in bloques_inicio:
                    if bloque + duracion - 1 >= BLOQUE_TARDIO and dia not in tardes_nivel and len(tardes_nivel) >= MAX_DIAS_TARDIOS:
                        continue
                    costo_base = 100 * (int(dia == asig.get("dia_no_disponible", 0))
                        + contar_choques(por_dia_docente[dia], bloque)
                        + contar_choques(por_dia_incompatible[dia], bloque))
                    costo_base += int((bloque <= 8) != asig.get("prefiere_manana", True))
                    if dia_sesion_previa is not None and dia == dia_sesion_previa:
                        costo_base += 5
                    if costo_base >= menor_costo:
                        continue
                    for sala in candidatas:
                        costo = costo_base + costo_salas[sala] + 100 * contar_choques(por_sala[sala, dia], bloque)
                        if costo < menor_costo:
                            menor_costo = costo
                            mejor_slot = (dia, bloque, sala)
                            if costo == 0.0:
                                break
                    if menor_costo == 0.0:
                        break
                if menor_costo == 0.0:
                    break

            dia_asig, bloque_asig, sala_asig = mejor_slot
            if bloque_asig + duracion - 1 >= BLOQUE_TARDIO:
                tardes_nivel.add(dia_asig)
            genes.append(Asignacion(
                id_asig=asig["id"],
                            estudiantes=asig.get("estudiantes", 40), requiere_lab=asig.get("requiere_lab", False), dia_no_disponible=asig.get("dia_no_disponible", 0), prefiere_manana=asig.get("prefiere_manana", True),
                salas_permitidas=asig.get("salas_permitidas", ()), grupo=asig.get("grupo", ""), flexible=asig.get("flexible", ""), posicion_flexible=asig.get("posicion_flexible", 0),
                ramo=asig.get("ramo", ""), seccion=asig.get("seccion"), paralelo=asig.get("paralelo", ""),
                asignatura=asig["nombre"],
                profesor=asig["profesor"],
                nivel=asig["nivel"],
                duracion=duracion,
                dia=dia_asig,
                bloque=bloque_asig,
                sala=sala_asig
            ))

            g = genes[-1]
            for prof in docentes_de(g.profesor):
                por_prof[prof, g.dia].append(g)
            por_nivel[g.nivel, g.dia].append(g)
            por_sala[g.sala, g.dia].append(g)

        # Construir y evaluar el horario resultante
        horario = Horario(genes=genes)
        evaluador.evaluar(horario)
        t_end = time.time()

        p = horario.penalizaciones
        return {
            "metodo": "Algoritmo Voraz (Greedy Baseline)",
            "tiempo_segundos": t_end - t_start,
            "fitness": horario.fitness,
            "distancia": horario.distancia,
            "penalizaciones": {
                "P_prof": p[0],
                "P_asig": p[1],
                "P_vent": p[2],
                "P_sal": p[3],
                "P_disp": p[4], "P_cap": p[5], "P_tipo": p[6], "P_pref": p[7], "P_tarde": p[8], "duros": horario.duros,
            },
            "horario": horario
        }


if __name__ == "__main__":
    from src.data_loader import DataLoader
    loader = DataLoader()
    sesiones, salas = loader.extraer_datos()
    evaluador = FitnessEvaluator()
    greedy = GreedyBaseline(sesiones, salas)
    res = greedy.ejecutar(evaluador)
    print("=== RESULTADO BASELINE VORAZ (GREEDY) ===")
    print(f"Método: {res['metodo']}")
    print(f"Tiempo: {res['tiempo_segundos']:.4f} segundos")
    print(f"Fitness F(H): {res['fitness']:.6f}")
    print(f"Distancia D(H): {res['distancia']:.2f}")
    print(f"Penalizaciones: {res['penalizaciones']}")
