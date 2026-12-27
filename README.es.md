# Strinova Toon Setup

**Español** · [English](README.md) · **[Video tutorial en YouTube](https://youtu.be/VxEE8AULq78)** (en inglés)

[![Video tutorial](https://img.youtube.com/vi/VxEE8AULq78/maxresdefault.jpg)](https://youtu.be/VxEE8AULq78)

Add-on de Blender que importa personajes de **Strinova** y los deja listos para animar y renderizar con un solo botón.

Funciona con los dos formatos de modelo: **`.uemodel`** y **`.fbx`**, vengan de donde vengan.

## Qué hace

- **Importa** `.uemodel` y `.fbx`, o la carpeta entera de una skin: trae el modelo 3D y, si quieres, su versión de papel. Encuentra solo las texturas que estén cerca del modelo.
- **Toon shading** como en el juego: materiales reconstruidos desde las texturas, rampas de color de sombra por material, sombra de cara suave, brillos, partes luminosas y contorno.
- **Iluminación por personaje**: un sol que se mueve con un control, colores de luz y sombra duras y suaves, luz de borde (rim) y suavidad de la sombra. Los colores se eligen con ruedas en el rig o en el panel lateral, solo para el personaje seleccionado.
- **Rig completo** con [Gacha Setup](https://github.com/PaoloESAN/gacha-setup) con codos y rodillas por rotación o por poles, y física de pelo, ropa y pecho que se activa con una casilla.
- **Colisión de falda**: la tela de la falda se aparta de las piernas en vez de atravesarlas.
- **Cara ordenada**: los controles de expresión agrupados en Ojos, Pupilas, Cejas, Boca, Labios y Cabeza, con colores, control de mirada y parpadeo. Con Gacha Setup 3.9 o superior arma su propio panel con todas las expresiones del personaje: un deslizador con nombre por expresión, ojos, pupilas y cejas a la izquierda de la cara y boca, labios y cabeza a su derecha, cada bloque de su color.
- **Versión de papel**: cambia entre el modelo 3D y el de papel en un fotograma, como en el juego.
- **Accesorios**: máscaras y sombreros con su propio hueso y un interruptor para mostrarlos u ocultarlos.
- **Luces toon**: luces de punto, foco, área y sol que iluminan solo a su personaje, con el corte toon, controladas desde el rig. Cada una puede limitarse al pelo, la cara, la piel o la ropa, u oscurecer en vez de iluminar.
- **Varios personajes** en la misma escena, cada uno con su propia luz.
- **Armas** con su propio botón: cuerpo, mira, colgante y cargador montados, con su shading y su propia luz, y un botón para ponerlas en la mano del personaje, donde toman la luz de este.

## Necesitas

| | |
|---|---|
| **Blender 5.2 o 5.3** | |
| **[Gacha Setup](https://github.com/PaoloESAN/gacha-setup/releases)** | Obligatorio para el rig: este add-on usa su rigger. La 3.9 necesita además **[Expy Kit](https://github.com/pKrime/Expy-Kit)** instalado (puede quedar desactivado); la 4.0 ya no. Su Lights+ se oculta para los personajes de Strinova (NPR reemplaza su sombreado toon). |
| **[UEFormat](https://github.com/h4lfheart/UEFormat)** | Solo para importar `.uemodel` (con `.fbx` no hace falta). Si está instalado pero desactivado, el add-on lo activa solo. Se recomienda el oficial. |

## Descarga e instalación

1. Instala **[Gacha Setup](https://github.com/PaoloESAN/gacha-setup/releases)** y, si vas a usar `.uemodel`, **[UEFormat](https://github.com/h4lfheart/UEFormat)**, siguiendo las instrucciones de cada uno.
2. Descarga `strinova_toon-vX.Y.Z.zip` de la última versión en **[Releases](https://github.com/Juanca-48/Stinova_Importer/releases/latest)**. No lo descomprimas.
3. En Blender: *Edit > Preferences > Add-ons > Install from Disk* y elige ese zip.
4. Activa **Strinova Toon Setup** y comprueba que **Gacha Setup** y **Rigify** (incluido en Blender) también estén activos.

Desde la versión 2.1.0 el add-on se actualiza solo: en sus preferencias, *Buscar actualizaciones* e *Instalar actualización*, y después reinicia Blender. Desde versiones anteriores, instala el zip nuevo de la misma forma.

El panel aparece en el viewport 3D, pestaña **Strinova** (tecla N). Sale en español si Blender tiene la interfaz en español (*Edit > Preferences > Interface > Translation*); si no, en inglés.

La guía de uso completa, con todas las opciones, está en [INSTRUCCIONES.txt](INSTRUCCIONES.txt).

## Licencia

[GPL-3.0-or-later](LICENSE), la misma que Blender y que [Gacha Setup](https://github.com/PaoloESAN/gacha-setup), cuyo rigger usa este add-on para generar el rig.
