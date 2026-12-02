"""
Módulo del Algoritmo Genético (AG) para EvoSchedule.
Implementa el motor evolutivo para optimizar la asignación de horarios universitarios:
- Cromosoma de m genes (sesiones teóricas y grupos prácticos, duración de 2 o 3 bloques)
- Inicialización estocástica con inicios válidos según duración
- Selección por torneo (k=3)
- Cruzamiento uniforme
- Mutación estocástica (día, bloque o sala)
- Elitismo (preservación de los mejores individuos)
- Monitoreo de convergencia generacional.
"""

import random
try:
    from deap import base, tools
except ImportError:
    base = tools = None  # Respaldo original si DEAP no está instalado.
from typing import List, Dict, Any, Tuple
from src.domain import TOTAL_BLOQUES, Horario, Asignacion, salas_compatibles, bloques_validos, BLOQUE_TARDIO, MAX_DIAS_TARDIOS
from src.fitness import FitnessEvaluator
from src.ubicacion import buscar_ubicacion


class AlgoritmoGenetico:
    def __init__(
        self,
        asignaturas: List[Dict[str, Any]], # lista oficial de asignaturas
        salas: List[str], # lista oficial de salas
        evaluador: FitnessEvaluator,         
        tam_poblacion: int = 100, # tamaño máximo de cada generación: Fio en 100 por defecto
        tasa_cruce: float = 0.85, 
        tasa_mutacion: float = 0.05, # probabilidad de que cada gen individual mute
        elitismo: int = 2, # se seleccionan los 2 mejores individuos de cada generación para pasar a la siguiente
        k_torneo: int = 3, # cantidad de individuos que serán seleccionados en el torneo para evaluar su aptitud
        total_bloques: int = TOTAL_BLOQUES, # 15 bloques; fin máximo 19:20
        dias: int = 5, # asumimos que son clases solo de lunes a viernes
        seed: int = None,
        tipo_cruce: str = "uniforme" # "uniforme" o "dos_puntos"
    ):
        self.asignaturas = asignaturas
        self.salas = salas
        self.evaluador = evaluador
        self.tam_poblacion = tam_poblacion
        self.tasa_cruce = tasa_cruce
        self.tasa_mutacion = tasa_mutacion
        self.elitismo = elitismo
        self.k_torneo = k_torneo
        self.total_bloques = min(total_bloques, TOTAL_BLOQUES)
        self.dias = dias
        self.seed = seed
        self.tipo_cruce = tipo_cruce

        self.poblacion: List[Horario] = []
        self.historial: List[Dict[str, Any]] = []
        self.mejor_historico: Horario = None

        self.motor = "DEAP" if tools else "Python (respaldo)"
        if tools:
            self.toolbox = base.Toolbox()
            self.toolbox.register("mate_uniforme", tools.cxUniform, indpb=0.5)
            self.toolbox.register("mate_dos_puntos", tools.cxTwoPoint)
        if seed is not None:
            random.seed(seed)

    # ===========================================================
    #       Generar un individuo aleatorio
    # ===========================================================
    def generar_individuo_aleatorio(self) -> Horario:
        """Genera un individuo con asignación estocástica de día, bloque y sala."""
        genes = []

        # por cada asignatura
        for asig in self.asignaturas:
            duracion = asig.get("duracion", 2)
            
            # asignarle un día, bloque y sala aleatorios
            dia = random.choice([d for d in range(1, self.dias+1) if d != asig.get("dia_no_disponible", 0)])
            bloque = random.choice(bloques_validos(self.total_bloques, duracion))
            sala = random.choice(salas_compatibles(self.salas, asig.get("estudiantes", 40), asig.get("requiere_lab", False), asig.get("salas_permitidas", ())) or self.salas)

            # agregar esa nueva asignación a la lista de genes (una asignación es un gen)
            genes.append(Asignacion(
                id_asig=asig["id"],
                estudiantes=asig.get("estudiantes", 40), requiere_lab=asig.get("requiere_lab", False), dia_no_disponible=asig.get("dia_no_disponible", 0), prefiere_manana=asig.get("prefiere_manana", True),
                salas_permitidas=asig.get("salas_permitidas", ()), grupo=asig.get("grupo", ""), flexible=asig.get("flexible", ""), posicion_flexible=asig.get("posicion_flexible", 0),
                ramo=asig.get("ramo", ""), seccion=asig.get("seccion"), paralelo=asig.get("paralelo", ""),
                asignatura=asig["nombre"],
                profesor=asig["profesor"],
                nivel=asig["nivel"],
                duracion=duracion,
                dia=dia,
                bloque=bloque,
                sala=sala
            ))
        horario = Horario(genes=genes)
        self.normalizar(horario)
        return horario

    # ===========================================================
    #       Crear población inicial
    # ===========================================================
    def inicializar_poblacion(self):
        """Crea la población inicial con individuos aleatorios."""
        self.poblacion = []
        for _ in range(self.tam_poblacion):
            h = self.generar_individuo_aleatorio()
            self.evaluador.evaluar(h)
            self.poblacion.append(h)

        self.poblacion.sort(key=lambda x: x.fitness, reverse=True)
        self.mejor_historico = self.poblacion[0].clonar()


    # ===========================================================
    #       Selección para reproducción por torneo
    # ===========================================================
    def seleccion_torneo(self) -> Horario:
        """Selecciona un individuo mediante torneo de tamaño k."""
        if tools:
            # DEAP selecciona por un objeto fitness comparable; aquí usamos el valor escalar.
            return tools.selTournament(self.poblacion, 1, tournsize=self.k_torneo)[0]
        candidatos = random.sample(self.poblacion, self.k_torneo)
        candidatos.sort(key=lambda x: x.fitness, reverse=True)
        return candidatos[0]


    # ===========================================================
    #       Cruce Uniforme 
    # ===========================================================
    def cruce_uniforme(self, p1: Horario, p2: Horario) -> Horario:
        """
        Aplica cruzamiento uniforme entre dos progenitores para generar un único hijo:
        Recorre los m genes en paralelo y, para cada gen, escoge aleatoriamente (50/50)
        si hereda la asignación horaria del Padre 1 o del Padre 2.
        """
        if random.random() > self.tasa_cruce:
            return p1.clonar()

        if tools:
            a, b = p1.clonar(), p2.clonar()
            self.toolbox.mate_uniforme(a.genes, b.genes)
            return a
        hijo_genes = []
        for g1, g2 in zip(p1.genes, p2.genes):
            if random.random() < 0.5:
                hijo_genes.append(g1.clonar())
            else:
                hijo_genes.append(g2.clonar())

        return Horario(genes=hijo_genes)

    def cruce_dos_puntos(self, p1: Horario, p2: Horario) -> Horario:
        """Aplica cruce en dos puntos aleatorios."""
        if random.random() > self.tasa_cruce:
            return p1.clonar()
        if tools and len(p1.genes) >= 2:
            a, b = p1.clonar(), p2.clonar()
            self.toolbox.mate_dos_puntos(a.genes, b.genes)
            return a
        n = len(p1.genes)
        pt1 = random.randint(0, n - 2)
        pt2 = random.randint(pt1 + 1, n - 1)
        hijo_genes = [
            p2.genes[i].clonar() if pt1 <= i <= pt2 else p1.genes[i].clonar()
            for i in range(n)
        ]
        return Horario(genes=hijo_genes)

    def cruzar(self, p1: Horario, p2: Horario) -> Horario:
        """Aplica el cruce configurado (uniforme o dos puntos)."""
        if self.tipo_cruce == "dos_puntos":
            return self.cruce_dos_puntos(p1, p2)
        return self.cruce_uniforme(p1, p2)

    
    # ===========================================================
    #       Introducir mutaciones
    # ===========================================================
    def mutar(self, individuo: Horario):
        """Muta aleatoriamente día, bloque o sala con probabilidad tasa_mutacion."""

        # por cada gen del individuo
        for gen in individuo.genes:
            if random.random() < self.tasa_mutacion:
                opcion = random.choice(["bloque", "dia", "sala", "todo"]) # se elige al azar si se muta el bloque, el día, la sala o las tres al mismo tiempo
                
                # hacer las mutaciones según el resultado anterior
                if opcion in ["bloque", "todo"]:
                    gen.bloque = random.choice(bloques_validos(self.total_bloques, gen.duracion))
                if opcion in ["dia", "todo"]:
                    gen.dia = random.choice([d for d in range(1, self.dias+1) if d != gen.dia_no_disponible])
                if opcion in ["sala", "todo"]:
                    gen.sala = random.choice(salas_compatibles(self.salas, gen.estudiantes, gen.requiere_lab, gen.salas_permitidas) or self.salas)


        self.normalizar(individuo)

    def normalizar(self, horario):
        """Mantiene la carga de las secciones flexibles y un máximo de tres días tardíos por nivel."""
        from collections import Counter, defaultdict
        formatos = {g.flexible: g.duracion == 2 for g in horario.genes
                    if g.flexible and g.posicion_flexible == 1}
        for g in horario.genes:
            if g.flexible:
                g.duracion = 2 if formatos[g.flexible] else (3 if g.posicion_flexible < 3 else 0)
            if g.duracion and g.bloque + g.duracion - 1 > self.total_bloques:
                g.bloque = self.total_bloques - g.duracion + 1
        # Los seis pares del Excel se comportan como unidades de horario:
        # conservan sus salas y docentes, pero comparten día y bloque.
        pares = defaultdict(list)
        for g in horario.sesiones_activas:
            if g.paralelo:
                pares[g.paralelo].append(g)
        for par in pares.values():
            if len(par) != 2:
                raise ValueError("Pareja paralela incompleta")
            a, b = sorted(par, key=lambda x: x.ramo)
            dias = [d for d in range(1, self.dias+1)
                    if d not in (a.dia_no_disponible, b.dia_no_disponible)]
            a.dia = a.dia if a.dia in dias else random.choice(dias)
            b.dia, b.bloque = a.dia, a.bloque
            if a.sala == b.sala:
                b.sala = random.choice([s for s in salas_compatibles(self.salas, b.estudiantes, b.requiere_lab, b.salas_permitidas) if s != a.sala])
        tardias = defaultdict(Counter)
        for g in horario.sesiones_activas:
            if g.bloque + g.duracion - 1 >= BLOQUE_TARDIO:
                tardias[g.nivel][g.dia] += 1
        permitidos = {nivel: {d for d, _ in cuenta.most_common(MAX_DIAS_TARDIOS)}
                      for nivel, cuenta in tardias.items()}
        movidos = set()
        for g in horario.sesiones_activas:
            if g.bloque + g.duracion - 1 >= BLOQUE_TARDIO and g.dia not in permitidos[g.nivel]:
                if g.paralelo and g.paralelo not in movidos:
                    bloque = random.choice(bloques_validos(min(self.total_bloques, BLOQUE_TARDIO-1), g.duracion))
                    for miembro in pares[g.paralelo]:
                        miembro.bloque = bloque
                    movidos.add(g.paralelo)
                elif not g.paralelo:
                    g.bloque = random.choice(bloques_validos(min(self.total_bloques, BLOQUE_TARDIO-1), g.duracion))

    def intentar_division(self, horario):
        """Solo divide una pareja de tres bloques si reduce las infracciones duras.

        La población evoluciona con el formato del Excel; se prueba esta alternativa
        sobre el mejor horario encontrado, sin alterar las horas de ninguna sección.
        """
        from collections import defaultdict
        grupos = defaultdict(list)
        for g in horario.genes:
            if g.flexible:
                grupos[g.flexible].append(g)
        mejor = horario
        for clave in grupos:
            if not mejor.duros:
                break
            originales = [g for g in mejor.genes if g.flexible == clave]
            if sorted(g.duracion for g in originales) != [0, 3, 3]:
                continue
            def reubicar(dividir):
                candidato = mejor.clonar()
                parte = [g for g in candidato.genes if g.flexible == clave]
                for g in parte:
                    g.duracion = 2 if dividir else (3 if g.posicion_flexible < 3 else 0)
                for g in parte:
                    if not g.duracion:
                        continue
                    otros = [x for x in candidato.sesiones_activas if x is not g]
                    tardes = {x.dia for x in otros if x.nivel == g.nivel and x.bloque+x.duracion-1 >= BLOQUE_TARDIO}
                    opciones = salas_compatibles(self.salas, g.estudiantes, g.requiere_lab, g.salas_permitidas) or self.salas
                    mejor_slot, mejor_costo = None, float('inf')
                    for dia in range(1, self.dias+1):
                        if dia == g.dia_no_disponible:
                            continue
                        for bloque in bloques_validos(self.total_bloques, g.duracion):
                            if bloque+g.duracion-1 >= BLOQUE_TARDIO and dia not in tardes and len(tardes) >= MAX_DIAS_TARDIOS:
                                continue
                            coinciden = [x for x in otros if x.dia == dia and x.bloque < bloque+g.duracion and bloque < x.bloque+x.duracion]
                            base = sum(int(x.comparte_estudiantes(g))+int(x.comparte_docente(g)) for x in coinciden)*100 + int((bloque<=8) != g.prefiere_manana)
                            for sala in opciones:
                                costo = base + 100*sum(x.sala == sala for x in coinciden)
                                if costo < mejor_costo:
                                    mejor_slot, mejor_costo = (dia,bloque,sala), costo
                    if mejor_slot:
                        g.dia,g.bloque,g.sala = mejor_slot
                self.normalizar(candidato)
                self.evaluador.evaluar(candidato)
                return candidato
            intacto = reubicar(False)
            dividido = reubicar(True)
            if dividido.duros < min(mejor.duros, intacto.duros):
                mejor = dividido
            elif intacto.fitness > mejor.fitness:
                mejor = intacto
        return mejor

    def reparar_choques(self, horario, max_pasadas=4):
        """Reubica sesiones conflictivas al final de la evolución.

        Solo conserva cambios que disminuyen el número de infracciones duras.
        Las parejas paralelas se trasladan juntas; no elimina clases ni horas.
        """
        from collections import defaultdict
        grupos = defaultdict(list)
        for g in horario.sesiones_activas:
            grupos[g.paralelo or g.id_asig].append(g)
        for _ in range(max_pasadas):
            if not horario.duros:
                break
            mejoro = False
            activas = horario.sesiones_activas
            conflictos = defaultdict(int)
            for i, a in enumerate(activas):
                for b in activas[i+1:]:
                    if a.solapa_con(b):
                        n = int(a.comparte_docente(b)) + int(a.comparte_estudiantes(b)) + int(a.sala == b.sala)
                        if n:
                            conflictos[a.paralelo or a.id_asig] += n
                            conflictos[b.paralelo or b.id_asig] += n
            for clave in sorted(conflictos, key=conflictos.get, reverse=True):
                unidad = grupos[clave]
                ids = {g.id_asig for g in unidad}
                otros = [g for g in activas if g.id_asig not in ids]
                ubicacion = buscar_ubicacion(unidad, otros, self.salas, self.total_bloques, self.dias)
                if ubicacion is None:
                    continue
                anteriores = [(g.dia, g.bloque, g.sala) for g in unidad]
                duros = horario.duros
                dia, bloque, salas = ubicacion
                for g, sala in zip(unidad, salas):
                    g.dia, g.bloque, g.sala = dia, bloque, sala
                self.evaluador.evaluar(horario)
                if horario.duros < duros:
                    mejoro = True
                else:
                    for g, anterior in zip(unidad, anteriores):
                        g.dia, g.bloque, g.sala = anterior
                    self.evaluador.evaluar(horario)
                if not horario.duros:
                    break
            if not mejoro:
                break
        return horario

    # ===========================================================
    #       Evolucionar: ciclo generacional con cantidad fija
    #       de generaciones y supervivencia por elitismo
    # ===========================================================
    def evolucionar(self, num_generaciones: int = 60, verbose: bool = True) -> Dict[str, Any]:
        """Ejecuta el ciclo generacional completo del Algoritmo Genético con cantidad fija de generaciones."""
        if not self.poblacion:
            self.inicializar_poblacion()

        self.historial = []
        self._registrar_generacion(0, verbose)

        for gen_idx in range(1, num_generaciones + 1):
            nueva_poblacion: List[Horario] = []

            # 1. Elitismo: transferir directamente los E mejores individuos intactos
            for i in range(min(self.elitismo, len(self.poblacion))):
                nueva_poblacion.append(self.poblacion[i].clonar())

            # 2. Reproducción: Torneo + Cruce + Mutación
            while len(nueva_poblacion) < self.tam_poblacion:
                p1 = self.seleccion_torneo()
                p2 = self.seleccion_torneo()

                hijo = self.cruzar(p1, p2)
                self.mutar(hijo)
                self.evaluador.evaluar(hijo)
                nueva_poblacion.append(hijo)

            self.poblacion = nueva_poblacion
            self.poblacion.sort(key=lambda x: x.fitness, reverse=True)

            if self.poblacion[0].fitness > self.mejor_historico.fitness:
                self.mejor_historico = self.poblacion[0].clonar()

            self._registrar_generacion(gen_idx, verbose)

        # La división no es un operador aleatorio: solo se acepta como reparación.
        fitness_evolutivo = self.mejor_historico.fitness
        self.mejor_historico = self.reparar_choques(self.mejor_historico)
        self.mejor_historico = self.intentar_division(self.mejor_historico)
        self.mejor_historico = self.reparar_choques(self.mejor_historico)
        return {
            "fitness_antes_reparacion": fitness_evolutivo,
            "mejor_individuo": self.mejor_historico,
            "motor": self.motor,
            "historial": self.historial,
            "generaciones": num_generaciones,
            "tam_poblacion": self.tam_poblacion,
            "tasa_cruce": self.tasa_cruce,
            "tasa_mutacion": self.tasa_mutacion,
            "elitismo": self.elitismo,
            "k_torneo": self.k_torneo
        }

    # APOYO DE LA IA GENERATIVA: se solicitó ayuda para crear registros y recopilar resultados de los experimentos
    def _registrar_generacion(self, gen_idx: int, verbose: bool) -> Dict[str, Any]:
        p0 = self.poblacion[0]
        fitness_vals = [ind.fitness for ind in self.poblacion]
        avg_fit = sum(fitness_vals) / len(fitness_vals)
        var_fit = sum((f - avg_fit) ** 2 for f in fitness_vals) / len(fitness_vals)
        p = p0.penalizaciones

        entry = {
            "generacion": gen_idx,
            "mejor_fitness": p0.fitness,
            "promedio_fitness": avg_fit,
            "varianza_fitness": var_fit,
            "distancia": p0.distancia,
            "P_prof": p[0],
            "P_asig": p[1],
            "P_vent": p[2],
            "P_sal": p[3], "P_disp": p[4], "P_cap": p[5], "P_tipo": p[6], "P_pref": p[7], "P_tarde": p[8], "duros": p0.duros
        }
        self.historial.append(entry)

        if verbose and (gen_idx % 10 == 0 or gen_idx == 1):
            print(f"Gen {gen_idx:3d} | Mejor F(H): {p0.fitness:.6f} | D(H): {p0.distancia:6.2f} | "
                  f"P=[{p[0]}, {p[1]}, {p[2]}, {p[3]}] | Prom F: {avg_fit:.6f} | Var: {var_fit:.2e}")

        return entry


if __name__ == "__main__":
    from src.data_loader import DataLoader
    loader = DataLoader()
    sesiones, salas = loader.extraer_datos()
    evaluador = FitnessEvaluator()
    ga = AlgoritmoGenetico(sesiones, salas, evaluador, tam_poblacion=80)
    print("Iniciando evolución del Algoritmo Genético (sesiones y grupos, duración variable)...")
    res = ga.evolucionar(num_generaciones=40, verbose=True)
    m = res["mejor_individuo"]
    print("=== RESULTADO AG ===")
    print(f"Mejor Fitness: {m.fitness:.6f}")
    print(f"Distancia: {m.distancia:.2f}")
    print(f"Penalizaciones: {m.penalizaciones}")
