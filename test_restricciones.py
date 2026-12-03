"""Pruebas pequeñas del modelo: ejecutar python test_restricciones.py."""
from src.domain import Asignacion, Horario, TOTAL_BLOQUES
from src.fitness import FitnessEvaluator
from src.data_loader import DataLoader
from src.baseline import GreedyBaseline
from src.genetic import AlgoritmoGenetico

f = FitnessEvaluator()
# A tiene un choque; B tiene muchas ventanas pero es factible.
a = (1, 0, 0, 0, 0, 0, 0, 0)
b = (0, 0, 200, 0, 0, 0, 0, 200)
assert f.calcular_fitness(f.calcular_distancia(b)) > f.calcular_fitness(f.calcular_distancia(a))
g = Asignacion('A', 'Prueba', 'P', 1, 2, 1, 9, 'A3', 66, True, 1, True)
assert f.restricciones_sesion(g) == (1, 1, 1, 1)
assert f.evaluar_penalizaciones(Horario([g]))[4:] == (1, 1, 1, 1, 0, 0)
assert g.clonar() == g
loader = DataLoader(); sesiones, salas = loader.extraer_datos()
assert loader.capacidades["A3"] == 40 and loader.capacidades["LAB-Q"] == 20
assert loader.capacidades["LAB-E1"] == loader.capacidades["LAB-E2"] == 32
from src.domain import salas_compatibles
assert all(salas_compatibles(salas, s["estudiantes"], s["requiere_lab"], s["salas_permitidas"]) for s in sesiones)
for a in loader.asignaturas:
    ss = [s for s in sesiones if s["asig_id"] == a["id"]]
    grupos = [s for s in ss if s["requiere_lab"]]
    if grupos:
        for sesion in {s["sesion"] for s in grupos}:
            assert sum(s["estudiantes"] for s in grupos if s["sesion"] == sesion) == a["matricula_simulada"]
greedy = GreedyBaseline(sesiones, salas).ejecutar(f)['horario']
assert greedy.num_genes == len(sesiones)
assert greedy.penalizaciones[5:7] == (0, 0)
assert greedy.penalizaciones[8] == 0  # Puede haber choques de nivel por carga semanal
# La capacidad depende de la sala, y un laboratorio de otra familia no es válido.
g2 = Asignacion("B", "Química G1", "P", 1, 2, 1, 1, "LAB-F", 20, True, salas_permitidas=("LAB-Q",), grupo="G1")
assert f.restricciones_sesion(g2)[1:3] == (0, 1)
g2.sala = "LAB-Q"; g2.estudiantes = 21
assert f.restricciones_sesion(g2)[1:3] == (1, 0)
print("Greedy: infracciones duras", greedy.duros)
ag = AlgoritmoGenetico(sesiones, salas, f, tam_poblacion=10, seed=42)
r = ag.evolucionar(3, False)
assert r['mejor_individuo'].num_genes == len(sesiones)
assert r['mejor_individuo'].penalizaciones[5:7] == (0, 0)
assert len({g.id_asig for g in r['mejor_individuo'].genes}) == len(sesiones)
assert all(a['mejor_fitness'] <= b['mejor_fitness'] for a,b in zip(r['historial'],r['historial'][1:]))
print('Pruebas correctas. Motor:', ag.motor)

from src.domain import dias_tardios, BLOQUE_TARDIO
# 18:30 cuenta; 17:50 no. Cuatro días tardíos producen una infracción.
clases = [Asignacion(str(i), "Test", str(i), 1, 2, i, 13, "A6") for i in (1, 2, 3, 4)]
assert f.evaluar_penalizaciones(Horario(clases))[8] == 1
clases[3].bloque = 12
assert f.evaluar_penalizaciones(Horario(clases))[8] == 0
assert f.calcular_distancia((0,0,0,0,0,0,0,0,1)) == 1
for h in [greedy, *ag.poblacion]:
    assert all(len(d) <= 3 for d in dias_tardios(h.genes).values())
    assert all(1 <= g.bloque <= g.bloque+g.duracion-1 <= TOTAL_BLOQUES for g in h.sesiones_activas)
    for a in loader.asignaturas:
        propios = [g for g in h.genes if g.flexible.startswith(a['id'] + "_F")]
        if propios:
            assert sorted(g.duracion for g in propios) in ([0,3,3], [2,2,2])
        if 'Inteligencia Artificial' in a['nombre']:
            assert [g.duracion for g in h.sesiones_activas if g.id_asig.startswith(a['id']+'_')] == [3]
# Forzar una variante y comprobar que no se pierden bloques.
h = ag.generar_individuo_aleatorio()
poo = next(a['id'] for a in loader.asignaturas if 'Programación Orientada' in a['nombre'])
flex = [g for g in h.genes if g.flexible.startswith(poo + "_F")]
flex[0].duracion = 2
ag.normalizar(h)
assert [g.duracion for g in flex] == [2,2,2]
flex[0].duracion = 3
ag.normalizar(h)
assert [g.duracion for g in flex] == [3,3,0]
print('Pruebas de duración variable y salidas tardías correctas.')

for a in loader.asignaturas:
    if "Programación Orientada" in a["nombre"]:
        assert a["duraciones_teoria"] == [3,3] and a["duraciones_practica"] == [2]
    if "Inteligencia Artificial" in a["nombre"]:
        assert a["duraciones_teoria"] == [3] and not a["duraciones_practica"]

for h in [greedy, r['mejor_individuo']]:
    for a in loader.asignaturas:
        propios = [g for g in h.sesiones_activas if g.id_asig.startswith(a['id']+'_')]
        assert sum(g.duracion for g in propios if not g.requiere_lab) == sum(a['duraciones_teoria'])
        for j,d in enumerate(a['duraciones_practica'],1):
            practicas = [g for g in propios if g.id_asig.startswith(f"{a['id']}_L{j}_")]
            assert all(g.duracion == d for g in practicas)
            assert sum(g.estudiantes for g in practicas) == a['matricula_simulada']
    assert all(len(d) <= 3 for d in dias_tardios(h.genes).values())

# Compatibilidad curricular: casos de la malla y reglas del equipo.
from src.prerrequisitos import son_prerrequisitos
assert son_prerrequisitos('intro', 'poo')
assert son_prerrequisitos('intro', 'ed')  # cierre transitivo
assert son_prerrequisitos('caldif', 'calvar')
assert not son_prerrequisitos('poo', 'quimica')
def sesion(ramo, seccion, profesor, sala, grupo=''):
    return Asignacion(ramo+str(seccion)+grupo, ramo, profesor, 1, 2, 1, 1, sala,
                      ramo=ramo, seccion=seccion, grupo=grupo)
intro = sesion('intro',1,'P1','A6')
poo = sesion('poo',1,'P2','B7')
poo2 = sesion('poo',2,'P3','B8')
quimica = sesion('quimica',2,'P4','D1')
assert f.evaluar_penalizaciones(Horario([intro,poo]))[1] == 0
assert f.evaluar_penalizaciones(Horario([poo,poo2]))[1] == 0
assert f.evaluar_penalizaciones(Horario([poo,quimica]))[1] == 1
assert f.evaluar_penalizaciones(Horario([poo, sesion('poo',1,'P2','LAB-E1','G1')]))[:2] == (1,1)
g1 = sesion('poo',1,'P2','LAB-E1','G1')
g2 = sesion('poo',1,'P2','LAB-E2','G2')
assert f.evaluar_penalizaciones(Horario([g1,g2]))[:2] == (1,1)
poo2.profesor = 'P2/P3'
assert f.evaluar_penalizaciones(Horario([poo,poo2]))[:2] == (1,0)
poo2.sala = poo.sala
assert f.evaluar_penalizaciones(Horario([poo,poo2]))[3] == 1
assert f.evaluar_penalizaciones(Horario([poo,sesion('quimica',None,'P4','D1')]))[1] == 1
for h in (greedy, r['mejor_individuo']):
    por_id = {s['id']: s for s in sesiones}
    assert all(g.ramo == por_id[g.id_asig]['ramo'] and g.seccion == por_id[g.id_asig]['seccion'] for g in h.genes)
print('Pruebas de prerrequisitos, secciones, grupos y docentes compartidos correctas.')

# Una única sección de SO, una teoría de 3 bloques y dos grupos de 2 bloques.
so = [s for s in sesiones if s['ramo'] == 'so']
assert len([a for a in loader.asignaturas if 'Sistemas Operativos' in a['nombre']]) == 1
assert len(so) == 3
assert [s['duracion'] for s in so if not s['requiere_lab']] == [3]
assert sorted((s['grupo'], s['duracion']) for s in so if s['requiere_lab']) == [('G1', 2), ('G2', 2)]
assert len({s['profesor'] for s in so}) == 1
assert all(1 <= g.bloque <= g.bloque + g.duracion - 1 <= TOTAL_BLOQUES for h in (greedy,r['mejor_individuo']) for g in h.sesiones_activas)
assert TOTAL_BLOQUES == loader.total_bloques == 15
print('Pruebas de horario máximo 19:20 y Sistemas Operativos correctas.')

# Verificación de parejas cruzadas y docentes de Estructura de Datos.
from collections import defaultdict
from src.prerrequisitos import conflicto_estudiantes
assert not conflicto_estudiantes(2, 'calvar', 1, 2, 'ecdif', 2)
assert not conflicto_estudiantes(2, 'calvar', 2, 2, 'ecdif', 1)
assert conflicto_estudiantes(2, 'calvar', 1, 2, 'ecdif', 1)
assert conflicto_estudiantes(2, 'calvar', 2, 2, 'ecdif', 2)
assert len([s for s in sesiones if s.get('paralelo')]) == 12
for h in [greedy, r['mejor_individuo'], *ag.poblacion]:
    pares = defaultdict(list)
    for g in h.sesiones_activas:
        if g.paralelo:
            pares[g.paralelo].append(g)
    assert len(pares) == 6
    for par in pares.values():
        assert len(par) == 2
        a, b = par
        assert {a.ramo, b.ramo} == {'calvar', 'ecdif'}
        assert {a.seccion, b.seccion} == {1, 2}
        assert (a.dia, a.bloque, a.duracion) == (b.dia, b.bloque, b.duracion)
        assert a.duracion == 2 and a.sala != b.sala
        assert not a.comparte_docente(b) and not a.comparte_estudiantes(b)
        assert all(g.dia != g.dia_no_disponible for g in par)
    assert all(len(d) <= 3 for d in dias_tardios(h.genes).values())
    ed = [g for g in h.sesiones_activas if g.ramo == 'ed']
    assert len(ed) == 10
    assert {g.profesor for g in ed if g.requiere_lab} == {'Martita Muñoz'}
    assert {g.profesor for g in ed if not g.requiere_lab} == {'Gilberto Gutiérrez'}
    for sec in (1, 2):
        for grupo in ('G1', 'G2'):
            assert [g.duracion for g in ed if g.seccion == sec and g.grupo == grupo] == [2, 2]
print('Pruebas de paralelismo y docentes de Estructura de Datos correctas.')
assert r['mejor_individuo'].duros <= r['historial'][-1]['duros']

# Repetición diaria: no confundir sesiones independientes con bloques de una clase.
a = Asignacion('ASIG_01_S1', 'Teoría S1', 'P', 1, 3, 1, 1, 'A6', ramo='ejemplo', seccion=1)
b = a.clonar(); b.id_asig = 'ASIG_01_S2'; b.bloque = 4
assert f.evaluar_penalizaciones(Horario([a]))[9] == 0
assert f.evaluar_penalizaciones(Horario([a,b]))[9] == 1
b.dia = 2
assert f.evaluar_penalizaciones(Horario([a,b]))[9] == 0
b.dia = 1; b.seccion = 2; b.id_asig = 'ASIG_02_S1'
assert f.evaluar_penalizaciones(Horario([a,b]))[9] == 0
lab = a.clonar(); lab.id_asig = 'ASIG_01_L1_G1'; lab.requiere_lab = True; lab.grupo = 'G1'; lab.bloque = 4; lab.duracion = 2
assert f.evaluar_penalizaciones(Horario([a,lab]))[9] == 0
lab2 = lab.clonar(); lab2.id_asig = 'ASIG_01_L2_G1'; lab2.bloque = 6
assert f.evaluar_penalizaciones(Horario([lab,lab2]))[9] == 1
lab2.id_asig = 'ASIG_01_L1_G2'; lab2.grupo = 'G2'
assert f.evaluar_penalizaciones(Horario([lab,lab2]))[9] == 0
b = a.clonar(); b.id_asig = 'ASIG_01_S3'; b.duracion = 0
assert f.evaluar_penalizaciones(Horario([a,b]))[9] == 0
assert f.calcular_distancia((0,0,0,0,0,0,0,0,0,1)) == 1
for h in [greedy, r['mejor_individuo'], *ag.poblacion]:
    claves = [(g.clave_diaria(), g.dia) for g in h.sesiones_activas]
    assert len(claves) == len(set(claves))
    assert h.penalizaciones[9] == 0
print('Pruebas de repetición diaria correctas para todas las asignaturas.')
