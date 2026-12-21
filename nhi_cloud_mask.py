# ════════════════════════════════════════════════════════════════════
# FICHA SDA · nhi_cloud_mask.py · SDA: NHI-v1 (NHI-Tool) · ID: NHI-V1-CLOUDMASK
# Objetivo      : Decidir si el crater de un volcan es OBSERVABLE en una escena
#                 Sentinel-2, para no confundir "cielo tapado" con "sin anomalia"
#                 en el apoyo a la alerta volcanica.
# Logica        : Mide que fraccion del area del crater esta cubierta por nubes
#                 segun la clasificacion de escena (SCL) del producto L2A pareado.
# Modelo/metodo : Reglas deterministicas sobre clases discretas del SCL de Sen2Cor.
#                 NO es machine learning: no hay modelo entrenado ni caja negra.
# Datos entrada : Sentinel-2 L2A banda SCL (Copernicus/ESA, via STAC Element84).
#                 SIN datos personales.
# Variables     : SCL_CLOUD_CLASSES (que clases cuentan como nube),
#                 MAX_AOI_CLOUD_COVER (umbral de descarte, en config_nhi.py).
# Limitaciones  : El SCL proviene de Sen2Cor, ~87.1% de exactitud global en S2
#                 (Qiu et al. 2019) — Fmask 4.0 alcanza 94.3%. Sen2Cor sobredetecta
#                 nube sobre superficies brillantes; en volcanes glaciados eso se
#                 mitiga excluyendo snow_ice de la mascara, pero puede quedar
#                 comision residual en cirrus fino.
#                 Cirrus fino NO detectado atenua el SWIR -> subestima la anomalia
#                 (falso negativo silencioso), no genera falso positivo.
# Refs/datos    : Qiu, Zhu & He (2019) RSE 231:111205, doi:10.1016/j.rse.2019.05.024
#                 (ver Documentacion/Qiu2019_Fmask4.0.md).
#                 Validacion: 64 escenas Villarrica 2026-04/06, 0 px calientes
#                 sobre clase de nube (Documentacion/plans/2026-08-02-cloud-mask-aoi.md).
# ════════════════════════════════════════════════════════════════════
"""
Mascara de nubes por AOI para el pipeline NHI TOA.

Modulo PURO: no hace red ni I/O. Recibe arrays ya leidos y devuelve numeros.
Eso permite testear la logica de clasificacion sin tocar AWS.
"""
import numpy as np

# Clases del Scene Classification Layer (SCL) de Sen2Cor, producto S2 L2A.
SCL_NODATA        = 0
SCL_SATURATED     = 1
SCL_CAST_SHADOW   = 2    # sombra topografica (terreno) — NO es nube
SCL_CLOUD_SHADOW  = 3
SCL_VEGETATION    = 4
SCL_NOT_VEGETATED = 5
SCL_WATER         = 6
SCL_UNCLASSIFIED  = 7
SCL_CLOUD_MEDIUM  = 8
SCL_CLOUD_HIGH    = 9
SCL_THIN_CIRRUS   = 10
SCL_SNOW_ICE      = 11   # glaciar de cumbre — NO es nube

# POR QUE estas cuatro y no mas: son las unicas clases que implican que el
# sensor NO vio el suelo. Excluimos deliberadamente:
#   - SCL_SNOW_ICE (11): en volcanes glaciados el crater activo esta DENTRO del
#     glaciar. Medido en Villarrica: el SCL etiqueta snow_ice el 68-99% del AOI,
#     incluyendo las fechas con anomalia confirmada. Enmascararlo borraria la senal.
#   - SCL_CAST_SHADOW (2): sombra proyectada por el propio cono. Es terreno
#     observado, solo que con poca iluminacion; el NHI opera sobre radiancia y
#     lo maneja con sus propios umbrales.
SCL_CLOUD_CLASSES = frozenset({
    SCL_CLOUD_SHADOW,
    SCL_CLOUD_MEDIUM,
    SCL_CLOUD_HIGH,
    SCL_THIN_CIRRUS,
})

_CLOUD_LIST = sorted(SCL_CLOUD_CLASSES)


def l2a_id_from_l1c(l1c_id):
    """
    Deriva el ID del item L2A pareado a partir del ID L1C.

    Element84 usa el mismo identificador de escena para ambos niveles de
    procesamiento, cambiando solo el sufijo:
        S2C_18HYB_20260601_0_L1C  ->  S2C_18HYB_20260601_0_L2A

    Retorna None si el ID no termina en _L1C (no adivinamos).
    """
    if not isinstance(l1c_id, str) or not l1c_id.endswith("_L1C"):
        return None
    return l1c_id[: -len("_L1C")] + "_L2A"


def fraccion_nube_aoi(scl, circular_mask):
    """
    Porcentaje del AOI cubierto por nube segun el SCL.

    scl:            array 2D con los codigos SCL del L2A, misma ventana y
                    resolucion que las bandas NHI (20 m). Puede venir como float
                    (leer_banda_nativa castea a float32) o como entero.
    circular_mask:  array 2D booleano, True dentro del buffer del volcan.

    Retorna float 0-100, o None si no hay pixeles dentro de la mascara
    (sin pixeles no se puede afirmar nada sobre la nubosidad).
    """
    aoi = np.asarray(scl)[np.asarray(circular_mask, dtype=bool)]
    if aoi.size == 0:
        return None
    # POR QUE el cast a int16: rasterio nos entrega el SCL como float32 y comparar
    # floats contra los codigos enteros del SCL por igualdad es fragil. Los codigos
    # van de 0 a 11, asi que el redondeo es exacto.
    es_nube = np.isin(np.rint(aoi).astype(np.int16), _CLOUD_LIST)
    return float(es_nube.mean() * 100.0)
