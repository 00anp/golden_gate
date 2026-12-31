# Macro de Excel

Un solo archivo, `Razo_LLC_TLC.xlsm`, con el mismo flujo de la app web: elegir archivo y carpeta, revisar filas,
revisar prefijos y crear un archivo por compañía. Funciona en Excel de escritorio para Windows, sin servidor ni internet.

## Generar el archivo

```
uv pip install -r requirements-dev.txt
python -m excel.build                       # crea excel/dist/Razo_LLC_TLC.xlsm
python -m excel.build --sftp ACME,OTRA      # con las compañías SFTP ya cargadas
```

Las reglas, los tiers, el corte de SIF y el umbral iniciales salen de `data/*.json`. No se incluyen los cambios hechos
en la base de datos de la app web. Después, cada copia del archivo guarda sus propias reglas.

## Estructura

| Archivo | Contenido |
|---|---|
| `src/modRules.bas` | Reglas de negocio. Funciones puras, equivalentes a `core/settlement.py` y `core/rules_engine.py` |
| `src/modPipeline.bas` | Lee el Excel, aplica las reglas y escribe los archivos |
| `src/modSheets.bas` | Lee y escribe las hojas de la macro |
| `src/modActions.bas` | Lo que hace cada botón, y los mensajes |
| `src/*.cls` | Eventos de las hojas y del libro |
| `build.py` | Crea las hojas, los botones y el `.xlsm` |
| `tools/vba_project.py` | Empaqueta el código VBA sin necesitar Excel |

Si cambias una regla en `core/`, cámbiala también en `modRules.bas`. Las pruebas comparan las dos versiones.

## Pruebas

`python -m pytest tests/excel` ejecuta la macro en LibreOffice con datos inventados y compara cada celda con el
resultado de Python. Se omiten si LibreOffice no está instalado. Los botones, las ventanas y el guardado con
contraseña de Excel solo se pueden probar en Excel.

## Seguridad

- La contraseña se pide en cada proceso y no se guarda.
- Los datos de las cuentas se borran de la macro al terminar y al cerrarla. El historial conserva los nombres de las
  compañías y del archivo.
