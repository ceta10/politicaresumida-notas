# Notas de Política Resumida

Acá viven las notas propias que se publican en [politicaresumida.com](https://politicaresumida.com).

## Cómo publicar una nota

1. Abrí la carpeta **`entrada`**.
2. Tocá **Add file → Upload files** y arrastrá el Word (`.docx`) o el texto (`.md`) de la nota.
3. Tocá **Commit changes**.

El workflow convierte el archivo, actualiza `propias.json`, pasa el original a `procesadas/` y la nota aparece en el sitio en unos minutos.

- **Corregir una nota:** subí el archivo corregido **con el mismo nombre de archivo**. Reemplaza la anterior.
- **Si algo falla:** el archivo pasa a `errores/` junto con un `.txt` que explica qué corregir.

## Cómo tiene que ser el Word

1. **Volanta** (primer renglón, en negrita): `PAÍS · SECCIÓN`, por ejemplo `REINO UNIDO · RELACIÓN CON EUROPA`. El país define en qué sección del sitio aparece.
2. **Título** (segundo renglón, en negrita).
3. **Bajada**: un párrafo que resume la nota.
   Opcional, justo debajo: un renglón `Por Nombre Apellido` con la firma del autor.
4. **Foto principal**, seguida de su **epígrafe** y, en el renglón siguiente, el **crédito** empezando con `Foto:`.
5. **Apartado `EN 30 SEGUNDOS`** (obligatorio, inmediatamente después de la foto principal y su crédito): encabezado `EN 30 SEGUNDOS` seguido de 3 viñetas breves (o un párrafo conciso) con lo más importante de la noticia. En el sitio se muestra en un recuadro con fondo gris claro antes del primer párrafo.
6. **Texto**, con subtítulos en negrita o con estilo de título, y una segunda foto en el medio del cuerpo con su epígrafe y crédito `Foto:`.
7. Al final, opcional: un renglón **Fuentes consultadas** y debajo la lista.

## Notas en texto (`.md`, para la redacción y asistentes)

También se puede subir la nota como archivo de texto `.md` en `entrada/`, con la misma estructura:

```markdown
**PAÍS · SECCIÓN**

**Título**

Bajada.

![](ENLACE_DIRECTO_A_LA_FOTO_1.jpg)

Epígrafe de la foto principal.

Foto: crédito de la foto principal.

## EN 30 SEGUNDOS

- Punto clave 1 con lo más importante de la noticia.
- Punto clave 2 con el dato o decisión central.
- Punto clave 3 con el impacto o lo que sigue.

Primer párrafo del cuerpo...

**Subtítulo**

Párrafo...

![](ENLACE_DIRECTO_A_LA_FOTO_2.jpg)

Epígrafe de la segunda foto.

Foto: crédito de la segunda foto.

**Fuentes consultadas**

- Fuente 1
- Fuente 2
```

Notas sobre `## EN 30 SEGUNDOS`:
- Debe ir **justo después de la foto principal** (y su epígrafe + línea `Foto:`) y antes del primer párrafo.
- Se acepta encabezado `## EN 30 SEGUNDOS` o `**EN 30 SEGUNDOS**` (sin distinción de mayúsculas/minúsculas).
- Preferir **3 viñetas con `- `** (también se admite `* ` o un párrafo breve si no hay viñetas).
- `procesar.py` extrae el bloque al campo `en_30_segundos` de `propias.json` y no lo duplica dentro del cuerpo. Las notas anteriores sin ese bloque siguen funcionando igual.

Las fotos se descargan solas desde el enlace.

## Archivos

- `propias.json`: las notas publicadas (lo lee el sitio). No hace falta tocarlo.
- `img/`: las fotos de las notas.
- `procesar.py`: el programa que convierte los `.docx` y `.md`.
