# EvoSchedule – Diseño de horarios universitarios (Avance 2)

Proyecto Python para Ingeniería Civil en Informática UBB. Compara un algoritmo genético con un baseline voraz sobre el mismo escenario.

## Ejecutar
Desde la carpeta EvoSchedule, con Python 3.9 o superior:

```bash
python -m pip install -r requirements.txt
python gui.py
```

Para reproducir las cinco semillas y las comparaciones de parámetros:

```bash
python run_experiments.py
```

También se conserva `python app.py` (consola). En Linux puede ser necesario instalar `python3-tk`. El AG utiliza DEAP para torneo y cruces cuando está instalado; si no está disponible, conserva los operadores Python originales como respaldo. El motor utilizado se registra en el JSON. Para la entrega con DEAP, instalarlo y volver a ejecutar los experimentos.

## Datos y supuestos
- Fuente: archivo institucional `dataset/HorarioICI_2026-2.xlsx`, planificación ICI UBB. Licencia/autorización no informada; verificar antes de distribuir fuera del curso.
- Se planifican 44 registros de asignaturas/secciones y 18 salas (del catálogo original de 45 registros; SO se reduce a una sección). La cantidad de sesiones activas depende de los grupos y del formato de clases. Las duraciones se extraen de la cuadrícula del Excel; no se distingue automáticamente la asistencia de secciones paralelas.
- Cinco días, 15 bloques de 40 minutos por día según la interfaz original. Las sesiones activas duran dos o tres bloques consecutivos; pueden comenzar en cualquier bloque que permita completar su duración dentro de la jornada.
- Capacidades: A3, B4, C3, F2 y LC1: 40; LAB-C: 48; LAB-E1 y LAB-E2: 32 cada uno; LAB-F y LAB-Q: 20; A6, B7, B8, D1, D4, E1, E2 y E3: 65. Se normaliza LAB-E 1 / LAB-E 2 del Excel como dos salas físicas.
- Matrícula simulada de 30 a 65 estudiantes por registro; disponibilidad simulada de cuatro días por docente y preferencia mañana/tarde, generadas con `random.Random(2026)` en `src/data_loader.py`. Las sesiones teóricas conservan la matrícula completa; los grupos prácticos reparten esa matrícula sin duplicarla y conservan el mismo docente. No son datos reales.
- Química General: un laboratorio semanal por estudiante, exclusivamente LAB-Q. Electromagnetismo: LAB-F. Sistemas Operativos: LAB-E1 o LAB-E2. Se mantienen los grupos semanales y se actualizan las duraciones de los ramos identificados en la planilla. Las prácticas informáticas de los ramos clasificados (incluida Seguridad Informática) utilizan LAB-E1 o LAB-E2.
- Salvo Sistemas Operativos, cada sección se divide automáticamente en ceil(matrícula/capacidad del laboratorio) grupos equilibrados G1, G2, etc. Los nombres de sección se conservan. Los estudiantes pueden mezclar secciones de ramos distintos. Los grupos usan el docente de la sección y no pueden solaparse con otros grupos ni teoría de esa sección. Los grupos se recalculan con la matrícula simulada; no se reproduce el número histórico de grupos.

## Modelo
El cromosoma mantiene una asignación por sesión (día, bloque, sala, docente, nivel y duración), con metadatos de matrícula y perfil. El evaluador devuelve P_prof, P_asig, P_vent, P_sal, P_disp, P_cap, P_tipo, P_pref, P_tarde, en ese orden.

Restricciones duras: choques de profesor, estudiantes potencialmente comunes y sala; indisponibilidad docente; matrícula superior a la capacidad de la sala asignada; sesión práctica fuera de su laboratorio permitido; más de tres días tardíos por nivel. Blandas: ventanas y preferencias mañana/tarde.

Sea H el número total de infracciones duras y B = sqrt(0.05 * ventanas² + 0.05 * preferencias²). La distancia modificada es D = H + B/(1+B); el fitness sigue siendo F = 1/(1+D). La parte blanda es inferior a uno, por lo que un horario factible siempre supera a uno no factible. La distancia y fitness no son directamente comparables con los del avance anterior.

Greedy ordena sesiones por necesidad de laboratorio, número de sesiones a cargo del docente y duración, en orden descendente. Esta dificultad es logística, no académica. Prioriza evitar infracciones duras, luego preferencias y días distintos de una misma asignatura. El AG mantiene población aleatoria, torneo, cruce uniforme o de dos puntos, mutación y elitismo; genera y muta días y salas compatibles cuando existen.

## Interfaz y experimentos
La interfaz permite ejecutar ambos métodos, consultar horarios por nivel/docente/sala y seleccionar una celda para ver únicamente las sesiones de ese día y bloque, nombres completos, matrícula y duración. El AG usa parámetros fijos en la interfaz: población 80, 40 generaciones, mutación 0.05, semilla 123 y cruce uniforme. Los gráficos y comparaciones se generan mediante run_experiments.py. Una celda rosada indica un choque en la vista seleccionada; una verde indica clases paralelas compatibles; el resumen contabiliza todas las infracciones del horario.

`run_experiments.py` ejecuta 5 semillas (42, 101, 202, 303, 404), población 80 y 40 generaciones; compara tres parámetros con semilla 123 y 30 generaciones. Guarda resultados y gráficos actualizados en `logs/`. Las comparaciones de parámetros son preliminares (una semilla). No se garantiza que AG supere a Greedy. Los tiempos dependen del equipo.

## Archivos principales
`src/domain.py`, `data_loader.py`, `fitness.py`, `baseline.py`, `genetic.py`, `visualizer.py`, `gui.py`, `app.py`, `run_experiments.py`. El informe y anexo IAG deben documentar los supuestos, cambios y resultados; no se incluyen como entregables terminados en este ZIP.

## Duraciones y salidas tardías
- Salir a las 18:30 o después cuenta como tarde (bloque 14 o posterior). Máximo tres días distintos por nivel. Greedy descarta un cuarto día; el AG normaliza sus individuos. P_tarde es una restricción dura.
- El cargador lee las filas consecutivas de la cuadrícula del Excel y relaciona abreviaturas y secciones con el catálogo. IA tiene una sesión de tres bloques por sección; POO dos de tres y una práctica de dos. Los grupos G de Química, Electromagnetismo, SO y Seguridad se interpretan como una práctica semanal por estudiante y se regeneran según capacidad. Las prácticas informáticas identificadas por L o P en laboratorio usan LAB-E1/E2. Inglés conserva sus bloques sin imponer laboratorio informático. Programa de Tutores no aparece en la cuadrícula: conserva dos sesiones supuestas de dos bloques. Se mantienen matrículas sintéticas, aunque el Excel incluye cupos históricos.
- Solo parejas de sesiones teóricas de tres bloques pueden convertirse de (3,3,0) a (2,2,2). Greedy acepta divisiones solo si reducen infracciones duras. El AG conserva el patrón durante la evolución y prueba una reparación final, primero reubicando las sesiones sin dividir; acepta la división únicamente si reduce más infracciones que las alternativas intactas. No es una prueba exhaustiva. Una clase única de tres bloques no se divide. Las curvas registran la evolución anterior a la reparación final, cuyo resultado se guarda aparte.
## Compatibilidad curricular
- Fuente: malla curricular ICI 2057-1 proporcionada por el equipo. `src/prerrequisitos.py` registra relaciones de prerrequisito identificables en la imagen y calcula su cierre transitivo. La imagen no se distribuye. No se infieren prerrequisitos de electivos ni de flechas ambiguas; no es una transcripción exhaustiva de la malla.
- P_asig ahora cuenta pares de sesiones solapadas con estudiantes potencialmente comunes: se permiten secciones distintas del mismo ramo, y ramos relacionados por prerrequisito directo o transitivo (por ejemplo Introducción a la Programación y POO). Los demás ramos del mismo nivel siguen siendo incompatibles aunque tengan números de sección distintos, salvo las parejas explícitas Cálculo/Ecuaciones que aparecen en el Excel. Una sección única se considera común a su generación, salvo prerrequisito. Los niveles distintos conservan la independencia del modelo anterior; no se modela inscripción irregular entre años.
- Los grupos de una sección no se superponen entre sí ni con su teoría. Los choques de docentes y salas se comprueban independientemente de la compatibilidad académica. Los nombres de docentes separados por / se tratan como recursos compartidos (se cuenta una infracción por par, aunque compartan más de un docente); los perfiles sintéticos siguen asociados al registro original. Variantes ortográficas de nombres no se unifican automáticamente.
- El máximo de tres días tardíos se aplica a la unión de clases de toda la generación, no por sección. Las ventanas siguen calculándose sobre la unión de bloques ocupados por nivel: son una aproximación, no las ventanas individuales de estudiantes. El límite de 71 bloques es de ocupación temporal, no de suma de sesiones ahora que algunas pueden coincidir. No se garantiza la factibilidad ni se eliminan sesiones para conseguirla.

## Ajustes de horario y Sistemas Operativos
- Fin máximo 19:20 (bloque 15); se excluye el bloque 16 de la planificación y las vistas, pero se conserva intacta la planilla de origen y se leen todas sus filas para no perder duraciones. Máximo tres días tardíos por nivel.
- Sistemas Operativos: se conserva la sección S1, su matrícula sintética de 61 alumnos y sus docentes originales. Se omite S2 del escenario, sin sumar sus 57 alumnos simulados (dos grupos de LAB-E admiten como máximo 64). Una teoría semanal de 3 bloques y dos grupos de laboratorio de 2 bloques, de 31 y 30 alumnos. Se mantienen los demás datos sintéticos mediante la misma secuencia aleatoria.
- La estimación anterior de 80 bloques mínimos deja de aplicar al introducir el paralelismo y separar docentes.

## Paralelismo del nivel 2 y reparación del AG
- El Excel original ya contiene Cálculo en Varias Variables S1 y S2, y Ecuaciones Diferenciales S1 y S2, cada una con tres sesiones de dos bloques. En la hoja Nivel III y IV, Cálculo S1 coincide con Ecuaciones S2, y Cálculo S2 con Ecuaciones S1. Se replica ese patrón, no las horas exactas. El estudiante que tome ambos ramos puede elegir S1 de ambos o S2 de ambos; mezclar estas secciones cruzadas podría causar un conflicto. No se alteran el Excel, las matrículas ni los profesores de estos dos ramos.
- Se crean seis parejas identificadas por `paralelo`. Greedy busca sus ubicaciones conjuntamente; el AG sincroniza día y bloque tras inicialización, cruce y mutación, y conserva las parejas durante la reparación. Cada miembro conserva su profesor y una sala compatible distinta. P_asig permite solo estas coincidencias cruzadas adicionales; los choques de profesores y salas siguen siendo infracciones.
- Estructura de Datos conserva dos secciones y dos prácticas semanales por estudiante. Gilberto Gutiérrez dicta las teorías; Martita Muñoz los laboratorios. Ambos conservan el perfil sintético del registro original; no se presupone disponibilidad real.
- `src/ubicacion.py` busca una posición de menor costo para una sesión o pareja. El AG mantiene la población aleatoria y, tras evolucionar, intenta reparar los choques reubicando sesiones conflictivas (hasta cuatro pasadas por llamada, solo acepta reducciones de infracciones duras), antes y después de probar la división de sesiones flexibles. La comparación con Greedy incluye esta reparación; no se usa Greedy para inicializar el AG. La curva de convergencia registra la fase evolutiva, y el resultado final incluye la reparación. No se garantiza obtener cero choques en todas las semillas.
