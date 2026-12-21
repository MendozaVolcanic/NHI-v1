# Máscara de nubes por AOI para NHI-Tool — Plan de Implementación

> **Para trabajadores agénticos:** SUB-SKILL REQUERIDA: usar `superpowers:subagent-driven-development` (recomendado) o `superpowers:executing-plans` para implementar tarea por tarea. Los pasos usan checkbox (`- [ ]`) para seguimiento.

**Goal:** Reemplazar el filtro de nubosidad a escala de tile (110×110 km) por una medición de nubosidad sobre el AOI real del cráter, y registrar esa fracción en cada observación para que "no se pudo observar" deje de confundirse con "no hay anomalía".

**Architecture:** El pipeline TOA sigue leyendo Sentinel-2 **L1C** para la radiometría (el algoritmo de Genzano exige radiancia TOA y no se toca). La información de nubes se toma del item **L2A pareado**, cuyo ID es derivable por sustitución de sufijo (`_L1C` → `_L2A`). Se lee la banda `scl` en la misma ventana geográfica que las bandas NHI, se mide la fracción de clases de nube dentro de la máscara circular, y esa fracción decide si se procesa la escena y queda registrada en el resultado.

**Tech Stack:** Python 3.12, rasterio 1.5.0, pystac_client 0.9.0, numpy 2.4.4, STAC Element84 (`earth-search.aws.element84.com/v1`). Sin dependencias nuevas.

---

## Contexto y evidencia

Medición real sobre **Villarrica, 2026-04-01 a 2026-06-05, 64 escenas L1C** (script `probe_scl.py`, ejecutado 2026-08-02):

| Fecha | Nube tile % | Nube AOI % | px calientes | Clase SCL dominante en AOI |
|---|---|---|---|---|
| 2026-04-12 | **87.3** | **0.0** | 0 | snow_ice 85% |
| 2026-05-24 | **70.7** | **0.2** | 0 | snow_ice 88% |
| 2026-05-12 | 57.0 | 0.4 | 0 | snow_ice 99% |
| 2026-05-29 | 54.0 | 0.0 | 0 | snow_ice 68% |
| 2026-06-01 | 72.6 | **82.1** | 0 | cloud_high 58% |
| 2026-05-07 | 65.9 | **73.5** | 0 | cloud_med 70% |
| 2026-05-22 | 12.2 | 0.0 | **7** | snow_ice 69% |
| 2026-05-17 | 1.2 | 0.0 | **6** | snow_ice 78% |

Agregados sobre las 64 escenas:
- Nubosidad media del tile **46.9%** vs del AOI **32.3%** — el tile sobreestima sistemáticamente.
- **20 escenas descartadas hoy** por `tile > 80`; de esas, **2 tenían el cráter despejado** (AOI < 20%) → observaciones perdidas.
- **4 escenas aceptadas hoy** (`tile ≤ 80`) tenían el **cráter tapado** (AOI > 60%) → cómputo desperdiciado y un `0` registrado que parece "volcán tranquilo".

### Los dos hallazgos que condicionan el diseño

**1. Ningún píxel caliente cayó nunca sobre una clase de nube del SCL** (columna `hot_en_nube` = 0 en las 64 escenas, incluyendo las de 2026-05-17 y 2026-05-22 que sí detectaron anomalía). El enmascaramiento por SCL no destruye detecciones en esta muestra.

**2. El SCL clasifica el cráter de Villarrica como `snow_ice` (clase 11) en 68–99% del AOI.** Villarrica tiene glaciar de cumbre y el cráter activo está dentro de esa superficie. **Enmascarar la clase 11 borraría exactamente los píxeles donde vive la anomalía.** Lo mismo con `cast_shadow` (clase 2, 12–26% del AOI): es sombra topográfica del cono, terreno, no nube.

> **Regla vinculante para la implementación:** la máscara usa **solo** las clases {3, 8, 9, 10} (cloud_shadow, cloud_medium, cloud_high, thin_cirrus). **Nunca** 11 (snow_ice) ni 2 (cast_shadow). Un test debe blindar esto.

### Por qué importa más allá del cómputo

Hoy una escena con el cráter tapado y un volcán en calma producen **el mismo output**: `pixeles_calientes = 0`. Para la alerta volcánica de SERNAGEOMIN eso es una confusión entre *ausencia de observación* y *ausencia de fenómeno*. Registrar `aoi_cloud_pct` en cada fecha separa ambos casos y es el aporte científico central de este cambio.

---

## Estructura de archivos

| Archivo | Responsabilidad |
|---|---|
| `nhi_cloud_mask.py` *(nuevo)* | Constantes SCL, derivación de ID L2A, cálculo de fracción de nube sobre AOI. **Puro: sin red, sin I/O** → testeable offline. |
| `test_nhi_cloud_mask.py` *(nuevo)* | Tests del módulo anterior con arrays construidos a mano, sin red. |
| `config_nhi.py` *(modificar)* | Nuevos umbrales `MAX_AOI_CLOUD_COVER`, prefiltro de tile relajado. |
| `nhi_analyzer_toa.py` *(modificar)* | Índice de items L2A, lectura de `scl`, gate por AOI, registro de `aoi_cloud_pct`. |
| `.gitignore` *(nuevo)* | El repo no tiene ninguno. |

La separación puro/impuro es deliberada: toda la lógica que decide qué es nube vive en un módulo sin red, así los tests corren en CI sin tocar AWS.

---

### Task 1: `.gitignore`

El repo no tiene `.gitignore`, por eso `__pycache__/`, `.claude/` y `Documentacion/` (con un PDF de 29 MB) aparecen como ruido en `git status`.

**Files:**
- Create: `.gitignore`

- [ ] **Step 1: Crear el archivo**

```gitignore
# Python
__pycache__/
*.py[cod]
*.egg-info/
.venv/
venv/

# Claude Code (config local, no versionar)
.claude/

# Documentacion: PDFs de papers (pesados, no redistribuibles).
# El texto extraido a .md SI se versiona: es liviano y sirve para consulta.
Documentacion/*.pdf

# Credenciales
.env
*.key

# SO
Thumbs.db
desktop.ini
.DS_Store
```

- [ ] **Step 2: Verificar que limpia el ruido**

Run: `git status --short`
Expected: desaparecen `__pycache__/`, `.claude/`; `Documentacion/` aparece pero solo con los `.md`, no con el PDF.

- [ ] **Step 3: Commit**

```bash
git add .gitignore
git commit -m "chore: agregar .gitignore (el repo no tenia)"
```

---

### Task 2: Constantes SCL y derivación del ID L2A

**Files:**
- Create: `nhi_cloud_mask.py`
- Test: `test_nhi_cloud_mask.py`

- [ ] **Step 1: Escribir el test que falla**

```python
"""
Tests de la mascara de nubes por AOI (nhi_cloud_mask.py).

Casos construidos a mano, sin red: la logica de clasificacion es pura.

Correr: python test_nhi_cloud_mask.py
"""
import numpy as np
from nhi_cloud_mask import (
    SCL_CLOUD_CLASSES, SCL_SNOW_ICE, SCL_CAST_SHADOW,
    l2a_id_from_l1c,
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


if __name__ == "__main__":
    test_id_l2a_derivado()
    test_id_no_l1c_devuelve_none()
    test_nieve_y_sombra_topografica_no_son_nube()
    print("\n=== TODOS LOS TESTS PASARON ===")
```

- [ ] **Step 2: Correr el test para verificar que falla**

Run: `python test_nhi_cloud_mask.py`
Expected: FAIL con `ModuleNotFoundError: No module named 'nhi_cloud_mask'`

- [ ] **Step 3: Implementación mínima**

```python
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
# Limitaciones  : El SCL proviene de Sen2Cor 2.5.5, ~87.1% de exactitud global en
#                 S2 (Qiu et al. 2019, Tabla 8) — Fmask 4.0 alcanza 94.3%.
#                 Sen2Cor sobredetecta nube sobre superficies brillantes; en
#                 volcanes glaciados eso se mitiga excluyendo snow_ice de la
#                 mascara, pero puede quedar comision residual en cirrus fino.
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
```

- [ ] **Step 4: Correr el test para verificar que pasa**

Run: `python test_nhi_cloud_mask.py`
Expected: PASS — imprime las 3 líneas `OK` y `=== TODOS LOS TESTS PASARON ===`

- [ ] **Step 5: Commit**

```bash
git add nhi_cloud_mask.py test_nhi_cloud_mask.py
git commit -m "feat: constantes SCL y derivacion de ID L2A para mascara de nubes"
```

---

### Task 3: Cálculo de la fracción de nube sobre el AOI

**Files:**
- Modify: `nhi_cloud_mask.py`
- Test: `test_nhi_cloud_mask.py`

- [ ] **Step 1: Agregar los tests que fallan**

Agregar a `test_nhi_cloud_mask.py`, antes del bloque `if __name__`:

```python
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
```

Actualizar el import al tope del archivo:

```python
from nhi_cloud_mask import (
    SCL_CLOUD_CLASSES, SCL_SNOW_ICE, SCL_CAST_SHADOW, SCL_THIN_CIRRUS,
    l2a_id_from_l1c, fraccion_nube_aoi,
)
```

Y agregar las llamadas al runner:

```python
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
    print("\n=== TODOS LOS TESTS PASARON ===")
```

- [ ] **Step 2: Correr para verificar que falla**

Run: `python test_nhi_cloud_mask.py`
Expected: FAIL con `ImportError: cannot import name 'fraccion_nube_aoi'`

- [ ] **Step 3: Implementar**

Agregar a `nhi_cloud_mask.py`, y al tope del archivo `import numpy as np`:

```python
def fraccion_nube_aoi(scl, circular_mask):
    """
    Porcentaje del AOI cubierto por nube segun el SCL.

    scl:            array 2D con los codigos SCL del L2A, misma ventana y
                    resolucion que las bandas NHI (20 m).
    circular_mask:  array 2D booleano, True dentro del buffer del volcan.

    Retorna float 0-100, o None si no hay pixeles dentro de la mascara
    (sin pixeles no se puede afirmar nada sobre la nubosidad).
    """
    aoi = np.asarray(scl)[np.asarray(circular_mask, dtype=bool)]
    if aoi.size == 0:
        return None
    es_nube = np.isin(aoi.astype(np.int16), list(SCL_CLOUD_CLASSES))
    return float(es_nube.mean() * 100.0)
```

- [ ] **Step 4: Correr para verificar que pasa**

Run: `python test_nhi_cloud_mask.py`
Expected: PASS — 9 líneas `OK` y `=== TODOS LOS TESTS PASARON ===`

- [ ] **Step 5: Commit**

```bash
git add nhi_cloud_mask.py test_nhi_cloud_mask.py
git commit -m "feat: calcular fraccion de nube sobre el AOI del crater"
```

---

### Task 4: Umbrales en configuración

**Files:**
- Modify: `config_nhi.py:19-26`

- [ ] **Step 1: Reemplazar el bloque de umbral de nube**

Reemplazar las líneas 19–26 actuales (el comentario `MEJORA FUTURA` y `MAX_CLOUD_COVER = 80`) por:

```python
# ---- Nubosidad: prefiltro barato de tile + decision real sobre el AOI ----
#
# MAX_CLOUD_COVER es solo un PRE-FILTRO sobre el metadato del tile completo
# (~110x110 km) en la busqueda STAC. Es una escala equivocada por dos ordenes de
# magnitud respecto del AOI real (Villarrica: circulo de 1.5 km de radio).
# Medido sobre 64 escenas de Villarrica (2026-04/06): nubosidad media del tile
# 46.9% vs 32.3% del AOI; hubo escenas con tile 87% y crater 0% despejado.
# Por eso se relaja a 98: solo descarta el tile integramente tapado, donde ni
# vale la pena leer el SCL.
MAX_CLOUD_COVER = 98

# MAX_AOI_CLOUD_COVER es la decision REAL: fraccion de nube medida con el SCL
# del L2A pareado, dentro del buffer circular del volcan. Por encima de esto el
# crater se considera no observable y la escena se salta.
# 85 deja pasar escenas parcialmente nubladas (el algoritmo NHI ya rechaza nube
# con sus tests de b703) y solo corta las que estan practicamente tapadas.
MAX_AOI_CLOUD_COVER = 85
```

- [ ] **Step 2: Verificar que el módulo importa**

Run: `python -c "from config_nhi import MAX_CLOUD_COVER, MAX_AOI_CLOUD_COVER; print(MAX_CLOUD_COVER, MAX_AOI_CLOUD_COVER)"`
Expected: `98 85`

- [ ] **Step 3: Commit**

```bash
git add config_nhi.py
git commit -m "feat: umbral de nube por AOI; tile pasa a ser solo prefiltro"
```

---

### Task 5: Integrar la máscara en el pipeline TOA

**Files:**
- Modify: `nhi_analyzer_toa.py` (imports, `procesar_volcan_toa`)

- [ ] **Step 1: Agregar imports y el asset SCL**

En `nhi_analyzer_toa.py`, después de la línea 57 (`S2_L1C_COLLECTION = "sentinel-2-l1c"`):

```python
S2_L2A_COLLECTION = "sentinel-2-l2a"   # solo para la banda SCL (mascara de nubes)
```

En el bloque de imports desde `config_nhi` (línea 44-47), agregar `MAX_AOI_CLOUD_COVER`:

```python
from config_nhi import (
    VOLCANES, MAX_CLOUD_COVER, MAX_AOI_CLOUD_COVER, IMAGE_SIZE, HOTSPOT_IMAGE_SIZE,
    get_bbox, get_active_volcanoes,
)
```

Y después de esa importación:

```python
from nhi_cloud_mask import l2a_id_from_l1c, fraccion_nube_aoi
```

- [ ] **Step 2: Agregar la función que indexa los L2A**

Insertar antes de `def procesar_volcan_toa` (línea 297):

```python
def indexar_l2a(catalog, bbox, fi, ff):
    """
    Trae los items L2A de la ventana y los indexa por su ID.

    POR QUE una sola busqueda y no una por escena: hacer un search STAC por cada
    item L1C multiplicaria las llamadas de red por el numero de escenas. Una
    busqueda por volcan cuesta lo mismo que la de L1C y se resuelve en memoria.

    Retorna dict {id_l2a: item}. Si la busqueda falla devuelve {} y el pipeline
    sigue sin mascara (degradacion suave: mejor medir de menos que caerse).
    """
    try:
        search = catalog.search(
            collections=[S2_L2A_COLLECTION], bbox=bbox,
            datetime=f"{fi.strftime('%Y-%m-%d')}/{ff.strftime('%Y-%m-%d')}",
            sortby="-properties.datetime",
        )
        return {it.id: it for it in search.items()}
    except Exception as e:
        log.warning(f"  no se pudo indexar L2A para mascara de nubes: {e}")
        return {}


def medir_nube_aoi(l2a_index, item_l1c, lat, lon, buffer_km, shape_esperado):
    """
    Fraccion de nube (0-100) dentro del buffer del volcan, o None si no se pudo medir.

    Lee la banda SCL del L2A pareado en la MISMA ventana geografica que las
    bandas NHI. El SCL es nativo a 20 m, igual que B5/B8A/B11/B12, asi que la
    grilla coincide sin resamplear.
    """
    l2a_id = l2a_id_from_l1c(item_l1c.id)
    if l2a_id is None:
        return None
    item_l2a = l2a_index.get(l2a_id)
    if item_l2a is None or "scl" not in item_l2a.assets:
        return None
    try:
        scl, tr, crs = leer_banda_nativa(item_l2a.assets["scl"].href, lat, lon, buffer_km)
    except Exception as e:
        log.warning(f"  no se pudo leer SCL de {l2a_id}: {e}")
        return None
    if scl.shape != shape_esperado:
        log.warning(f"  SCL shape {scl.shape} != bandas {shape_esperado}; se omite mascara")
        return None
    cm = _circular_mask_geo(scl.shape, tr, crs, lat, lon, buffer_km)
    return fraccion_nube_aoi(scl, cm)
```

- [ ] **Step 3: Aplicar el gate dentro del loop**

En `procesar_volcan_toa`, después de obtener `items` (línea 308-309), agregar el índice L2A:

```python
    items = list(search.items())
    log.info(f"  {len(items)} escenas S2 L1C")
    l2a_index = indexar_l2a(catalog, bbox, fi, ff)
```

Luego, en el loop, **después** del chequeo de shapes (línea 334-336) y **antes** de `circular_mask = ...` (línea 338), insertar:

```python
        # POR QUE aca y no antes de leer las bandas: necesitamos el shape de las
        # bandas NHI para validar que la grilla del SCL coincide. El costo es una
        # lectura extra de ventana pequena por escena.
        aoi_cloud = medir_nube_aoi(l2a_index, item, lat, lon, buffer_km, b703.shape)
        if aoi_cloud is not None and aoi_cloud > MAX_AOI_CLOUD_COVER:
            log.info(f"    {fecha}: crater tapado ({aoi_cloud:.0f}% nube en AOI) -> saltada")
            fechas_procesadas.add(fecha)
            continue
```

- [ ] **Step 4: Registrar la fracción en el resultado**

Después de `stats["cloud_cover"] = item.properties.get("eo:cloud_cover")` (línea 359), agregar:

```python
        # POR QUE se registra siempre, incluso cuando no hay anomalia: sin este
        # dato, una escena con el crater tapado y un volcan en calma producen el
        # mismo 0 y se confunde "no se pudo observar" con "no hay anomalia".
        stats["aoi_cloud_pct"] = round(aoi_cloud, 1) if aoi_cloud is not None else None
```

- [ ] **Step 5: Correr el pipeline sobre Villarrica y verificar**

Run: `python nhi_analyzer_toa.py --volcan Villarrica --dias 60`
Expected: en el log aparecen líneas `crater tapado (NN% nube en AOI) -> saltada` para las fechas nubladas, y las detecciones conocidas de 2026-05-17 y 2026-05-22 **siguen apareciendo** con sus píxeles calientes.

- [ ] **Step 6: Verificar que no se perdieron detecciones**

Run: `git diff --stat docs/nhi_data_toa/Villarrica/`
Expected: no desaparece ningún `*_s2_hotspot.png` previamente existente. Si alguno desaparece, **parar**: significa que la máscara está borrando señal y hay que revisar qué clase SCL la disparó antes de continuar.

- [ ] **Step 7: Commit**

```bash
git add nhi_analyzer_toa.py
git commit -m "feat: gate de escenas y registro de nubosidad por AOI en pipeline TOA"
```

---

### Task 6: Ficha SDA en los archivos tocados

El proyecto está **en scope** de la Resolución CPLT N°372 (transparencia algorítmica) según `Automatizacion web/CLAUDE.md`. Ningún `.py` de NHI-Tool tiene ficha todavía.

**Files:**
- Modify: `nhi_analyzer_toa.py` (encabezado)

- [ ] **Step 1: Agregar la ficha al tope de `nhi_analyzer_toa.py`**

Insertar **antes** del docstring actual (línea 1):

```python
# ════════════════════════════════════════════════════════════════════
# FICHA SDA · nhi_analyzer_toa.py · SDA: NHI-v1 (NHI-Tool) · ID: NHI-V1-TOA
# Objetivo      : Detectar anomalias termicas en crateres volcanicos chilenos con
#                 Sentinel-2, como insumo de apoyo a la alerta volcanica.
# Logica        : Un pixel con lava o gas caliente emite mas en SWIR (2.2 um) que
#                 en SWIR corto (1.6 um) y que en NIR. Se calculan razones
#                 normalizadas entre esas bandas y se marca caliente el pixel que
#                 cruza umbrales fijos, dentro de un circulo centrado en el crater.
# Modelo/metodo : Reglas deterministicas con umbrales fijos (replica exacta del
#                 NHI Tool de Genzano en GEE). NO es machine learning.
# Datos entrada : Sentinel-2 L1C radiancia TOA (Copernicus/ESA via STAC Element84)
#                 y banda SCL del L2A pareado para nubosidad.
#                 SIN datos personales.
# Variables     : umbrales NHI_SWIR>0, NHI_SWNIR>0, b2200>2, b800>10, b703<90/<70,
#                 TEST_missreg>-0.6/-0.3, b1600>=70 (extreme); buffer_km por volcan;
#                 MAX_AOI_CLOUD_COVER (observabilidad del crater).
# Limitaciones  : Solo detecta de dia y con crater despejado. Nubes y cirrus fino
#                 atenuan el SWIR y pueden ocultar una anomalia real (falso
#                 negativo); se mitiga registrando aoi_cloud_pct por fecha para
#                 distinguir "no observado" de "sin anomalia". Nieve y suelo
#                 iluminado pueden generar comision, acotada por el test b703.
#                 Saturacion del sensor limita el techo de la medicion (cond.
#                 EXTREME). Resolucion 20 m: anomalias sub-pixel se subestiman.
# Refs/datos    : Marchese et al. 2019, doi:10.3390/rs11232876 (algoritmo NHI).
#                 Genzano et al., NHI Tool GEE (users/nicogenzano/...nhi-v1.5).
#                 Qiu, Zhu & He 2019, doi:10.1016/j.rse.2019.05.024 (nubes).
# ════════════════════════════════════════════════════════════════════
```

- [ ] **Step 2: Verificar que el módulo sigue importando**

Run: `python -c "import nhi_analyzer_toa; print('import OK')"`
Expected: `import OK`

- [ ] **Step 3: Commit**

```bash
git add nhi_analyzer_toa.py
git commit -m "docs: ficha SDA en nhi_analyzer_toa (Res. CPLT N372)"
```

---

### Task 7: Validación empírica del cambio completo

**Files:**
- Create: `Documentacion/validacion_cloud_mask_2026-08-02.md`

- [ ] **Step 1: Correr el pipeline sobre tres volcanes de régimen distinto**

```bash
python nhi_analyzer_toa.py --volcan Villarrica --dias 90
```

```bash
python nhi_analyzer_toa.py --volcan Lascar --dias 90
```

```bash
python nhi_analyzer_toa.py --volcan Nevados de Chillan --dias 90
```

Villarrica (glaciar de cumbre, lago de lava intermitente), Láscar (árido, sin nieve, anomalía persistente) y Nevados de Chillán (nieve estacional) cubren los tres casos donde la máscara se puede comportar distinto.

- [ ] **Step 2: Registrar los resultados**

Crear `Documentacion/validacion_cloud_mask_2026-08-02.md` con, por volcán: número de escenas encontradas, cuántas se saltaron por AOI tapado, cuántas detectaron anomalía, y comparación contra el JSON previo al cambio (`git show HEAD~7:docs/nhi_data_toa/<volcan>/...`).

Criterio de aceptación: **ninguna fecha que antes tenía `pixeles_calientes > 0` puede quedar sin detección después del cambio.** Si alguna se pierde, es un falso positivo de la máscara y hay que investigarlo antes de dar por buena la tarea.

- [ ] **Step 3: Commit**

```bash
git add Documentacion/validacion_cloud_mask_2026-08-02.md
git commit -m "docs: validacion empirica de la mascara de nubes por AOI"
```

---

## Fase 2 — Evaluación de Fmask 4.0 (con compuerta de decisión)

**No implementar sin pasar antes por la compuerta.** La evidencia disponible sugiere que el retorno es bajo, y conviene medirlo antes de gastar el esfuerzo.

**Lo que Fmask 4.0 aportaría:** exactitud global en Sentinel-2 de **94.3% vs 87.1%** de Sen2Cor (Qiu et al. 2019, comparación contra 90 imágenes de referencia). El SCL que usa la Fase 1 *es* la salida de Sen2Cor, o sea el algoritmo de 87.1%.

**Lo que costaría:**
- Dependencia nueva `python-fmask` (no instalada; verificado 2026-08-02).
- Descargar las **13 bandas** de cada escena en vez de 4 → ~3× volumen de datos y de tiempo.
- Datos auxiliares: un DEM global y la capa GSWO (Global Surface Water Occurrence), que Fmask 4.0 usa para normalizar bandas y separar tierra/agua.

**Por qué probablemente no valga la pena:** el problema medido no era la *exactitud* de la detección de nubes — era la *escala* a la que se aplicaba el filtro. La Fase 1 corrige la escala y ya recupera las observaciones perdidas. Además, en las 64 escenas medidas el SCL no marcó nube sobre ningún píxel caliente, así que el margen de mejora sobre este uso concreto es estrecho.

- [ ] **Compuerta: correr primero la Fase 1 completa y responder con datos**

1. ¿Cuántas escenas quedaron con `aoi_cloud_pct` entre 40 y 85 (zona ambigua, donde un clasificador mejor cambiaría la decisión)?
2. ¿Hubo alguna fecha con anomalía conocida por otra vía (MIROVA, reporte SERNAGEOMIN, cámara) que la máscara SCL haya saltado?

**Si (1) es una fracción despreciable y (2) es cero → no implementar Fmask.** Documentar la decisión y cerrar. Si (2) da distinto de cero, ahí sí hay evidencia concreta de que Sen2Cor está fallando y corresponde evaluar Fmask sobre esas fechas específicas antes de cualquier integración.

- [ ] **Si la compuerta habilita: benchmark acotado, no integración**

Correr `python-fmask` sobre las escenas identificadas en (2) únicamente, comparar su máscara contra el SCL sobre el AOI, y recién con ese número decidir la integración en un plan aparte.

---

## Auto-revisión

**Cobertura del spec:** (1) máscara por AOI → Tasks 2, 3, 4, 5, 7. (2) evaluación Fmask → Fase 2 con compuerta. (3) `.gitignore` → Task 1. Cubierto.

**Placeholders:** ninguno. Todo paso que toca código muestra el código; todo comando trae output esperado.

**Consistencia de tipos:** `fraccion_nube_aoi(scl, circular_mask) -> float|None` se usa igual en Task 3 (tests), Task 5 (`medir_nube_aoi`) y Task 5 Step 4 (`stats["aoi_cloud_pct"]`, que contempla el `None`). `l2a_id_from_l1c(str) -> str|None` idem, y el `None` se maneja en `medir_nube_aoi`. `SCL_CLOUD_CLASSES` es `frozenset` en definición y en el test de blindaje.

**Riesgo principal:** que el SCL etiquete como nube un penacho de gas volcánico caliente. No se observó en las 64 escenas medidas, pero Villarrica en 2026-04/06 no tuvo actividad fuerte. El Step 6 de la Task 5 y el criterio de aceptación de la Task 7 existen para atrapar ese caso si aparece.
