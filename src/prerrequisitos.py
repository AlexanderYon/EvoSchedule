"""Compatibilidad académica basada en la malla 2057-1 (sin copiar la imagen).
Las claves coinciden con las de data_loader.clave. Solo se registran relaciones
identificables; no se inventan requisitos para electivos o ramos sin flechas.
"""

# Predecesor -> sucesor. Se incluyen intermediarios aunque no estén en el Excel.
PRERREQUISITOS = (
    ('intro', 'poo'), ('poo', 'ed'), ('discretas', 'ed'),
    ('caldif', 'calint'), ('calint', 'calvar'), ('calint', 'estad'),
    ('algebra_lineal', 'ecdif'), ('fisica_newtoniana', 'electro'),
    ('electro', 'ondas'), ('ecdif', 'ondas'),
    ('fundamentos', 'ada'), ('ada', 'ia'),
    ('sistemas_digitales', 'arq_computadores'), ('arq_computadores', 'so'),
    ('ingles1', 'ingles2'), ('ingles2', 'ingles3'), ('ingles3', 'ingles4'),
    ('bd', 'admin_bd'),
    ('gestion_presupuestaria', 'proyectos'),
)


def _alcance():
    relaciones = set(PRERREQUISITOS)
    while True:
        nuevas = {(a, d) for a, b in relaciones for c, d in relaciones if b == c}
        if nuevas <= relaciones:
            return frozenset(relaciones)
        relaciones.update(nuevas)


CONTINUIDAD = _alcance()


def son_prerrequisitos(a, b):
    return (a, b) in CONTINUIDAD or (b, a) in CONTINUIDAD


def conflicto_estudiantes(nivel_a, ramo_a, seccion_a, nivel_b, ramo_b, seccion_b):
    """Modelo conservador: no conocemos la inscripción individual.
    Secciones distintas del mismo ramo son alternativas. Entre ramos distintos,
    S1/S2 no implica separación de estudiantes. Los niveles distintos mantienen
    la independencia del modelo original.
    """
    if nivel_a != nivel_b:
        return False
    if ramo_a and ramo_b:
        if ramo_a == ramo_b:
            return not (seccion_a is not None and seccion_b is not None and seccion_a != seccion_b)
        # Parejas cruzadas observadas en el horario institucional del nivel 2.
        # El alumno puede elegir una pareja complementaria de secciones.
        if nivel_a == 2 and {ramo_a, ramo_b} == {"calvar", "ecdif"} and {seccion_a, seccion_b} == {1, 2}:
            return False
        if son_prerrequisitos(ramo_a, ramo_b):
            return False
    return True
