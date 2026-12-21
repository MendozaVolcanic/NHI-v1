"""
Tests de la mascara de nubes por AOI (nhi_cloud_mask.py).

Casos construidos a mano, sin red: la logica de clasificacion es pura.

Correr: python test_nhi_cloud_mask.py
"""
import numpy as np
from nhi_cloud_mask import (
    SCL_CLOUD_CLASSES, SCL_SNOW_ICE, SCL_CAST_SHADOW, SCL_THIN_CIRRUS,
    l2a_id_from_l1c, fraccion_nube_aoi,
)


def test_id_l2a_derivado():
    assert l2a_id_from_l1c("S2C_18HYB_20260601_0_L1C") == "S2C_18HYB_20260601_0_L2A"
    assert l2a_id_from_l1c("S2A_19HCC_20260412_1_L1C") == "S2A_19HCC_20260412_1_L2A"
    print("OK test_id_l2a_derivado")


def test_id_no_l1c_devuelve_none():
    # Si el ID no termina en _L1C no podemos derivar la pareja: fallar explicito,
    # no adivinar.
    assert l2a_id_from_l1c("S2C_18HYB_20260601_0_L2A") is None
    assert l2a_id_from_l1c("cualquier_cosa") is None
    assert l2a_id_from_l1c(None) is None
    print("OK test_id_no_l1c_devuelve_none")


def test_nieve_y_sombra_topografica_no_son_nube():
    # BLINDAJE CRITICO: el crater de Villarrica esta dentro del glaciar de cumbre
    # y el SCL lo etiqueta snow_ice en 68-99% del AOI. Si la clase 11 entrara a
    # la mascara, borrariamos justo los pixeles donde vive la anomalia.
    # Idem clase 2 (cast_shadow): es sombra del cono, terreno, no nube.
    assert SCL_SNOW_ICE not in SCL_CLOUD_CLASSES
    assert SCL_CAST_SHADOW not in SCL_CLOUD_CLASSES
    assert SCL_CLOUD_CLASSES == frozenset({3, 8, 9, 10})
    print("OK test_nieve_y_sombra_topografica_no_son_nube")


def test_fraccion_nube_aoi_basica():
    # Grilla 10x10, mascara circular = todo. 25 px cloud_high -> 25%.
    scl = np.full((10, 10), 5, dtype=np.uint8)       # not_vegetated
    scl[:5, :5] = 9                                   # cloud_high
    mask = np.ones((10, 10), dtype=bool)
    assert abs(fraccion_nube_aoi(scl, mask) - 25.0) < 1e-6
    print("OK test_fraccion_nube_aoi_basica")


def test_fraccion_ignora_pixeles_fuera_de_mascara():
    # La nube esta TODA fuera del circulo -> la fraccion dentro del AOI es 0.
    scl = np.full((10, 10), 5, dtype=np.uint8)
    scl[:5, :] = 9                                    # mitad superior nublada
    mask = np.zeros((10, 10), dtype=bool)
    mask[5:, :] = True                                # AOI = mitad inferior
    assert fraccion_nube_aoi(scl, mask) == 0.0
    print("OK test_fraccion_ignora_pixeles_fuera_de_mascara")


def test_glaciar_completo_da_cero_nube():
    # Caso Villarrica: AOI 100% snow_ice. Debe dar 0% de nube, NO 100%.
    scl = np.full((10, 10), SCL_SNOW_ICE, dtype=np.uint8)
    mask = np.ones((10, 10), dtype=bool)
    assert fraccion_nube_aoi(scl, mask) == 0.0
    print("OK test_glaciar_completo_da_cero_nube")


def test_cast_shadow_no_cuenta_como_nube():
    scl = np.full((10, 10), SCL_CAST_SHADOW, dtype=np.uint8)
    mask = np.ones((10, 10), dtype=bool)
    assert fraccion_nube_aoi(scl, mask) == 0.0
    print("OK test_cast_shadow_no_cuenta_como_nube")


def test_mascara_vacia_devuelve_none():
    # Sin pixeles validos no se puede afirmar nada sobre nubosidad.
    scl = np.full((10, 10), 9, dtype=np.uint8)
    mask = np.zeros((10, 10), dtype=bool)
    assert fraccion_nube_aoi(scl, mask) is None
    print("OK test_mascara_vacia_devuelve_none")


def test_cirrus_fino_cuenta_como_nube():
    scl = np.full((10, 10), 5, dtype=np.uint8)
    scl[:, :2] = SCL_THIN_CIRRUS                      # 20%
    mask = np.ones((10, 10), dtype=bool)
    assert abs(fraccion_nube_aoi(scl, mask) - 20.0) < 1e-6
    print("OK test_cirrus_fino_cuenta_como_nube")


def test_scl_float_desde_rasterio():
    # leer_banda_nativa devuelve float32 (castea todo). La funcion debe manejarlo
    # sin que el isin falle por comparar floats contra enteros.
    scl = np.full((10, 10), 9.0, dtype=np.float32)
    mask = np.ones((10, 10), dtype=bool)
    assert fraccion_nube_aoi(scl, mask) == 100.0
    print("OK test_scl_float_desde_rasterio")


if __name__ == "__main__":
    test_id_l2a_derivado()
    test_id_no_l1c_devuelve_none()
    test_nieve_y_sombra_topografica_no_son_nube()
    test_fraccion_nube_aoi_basica()
    test_fraccion_ignora_pixeles_fuera_de_mascara()
    test_glaciar_completo_da_cero_nube()
    test_cast_shadow_no_cuenta_como_nube()
    test_mascara_vacia_devuelve_none()
    test_cirrus_fino_cuenta_como_nube()
    test_scl_float_desde_rasterio()
    print("\n=== TODOS LOS TESTS PASARON ===")
