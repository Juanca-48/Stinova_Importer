# Strinova Toon Setup

**English** · [Español](README.es.md) · **[Video tutorial on YouTube](https://youtu.be/VxEE8AULq78)**

[![Video tutorial](https://img.youtube.com/vi/VxEE8AULq78/maxresdefault.jpg)](https://youtu.be/VxEE8AULq78)

Blender add-on that imports **Strinova** characters and gets them ready to animate and render with a single button.

It works with both model formats, **`.uemodel`** and **`.fbx`**, wherever they come from.

## What it does

- **Imports** `.uemodel` and `.fbx`, or a skin's whole folder: brings in the 3D model and, if you want, its paper version. Textures near the model are found by themselves.
- **Toon shading** like in the game: materials rebuilt from the textures, shadow color ramps per material, smooth face shadows, highlights, glowing parts and outlines.
- **Per-character lighting**: a sun moved with a control, hard and soft light and shadow colors, rim light and shadow softness. The colors are set with wheels in the rig or in the side panel, for the selected character only.
- **Full rig** with [Gacha Setup](https://github.com/PaoloESAN/gacha-setup), with elbows and knees by rotation or by poles, plus hair, clothes and chest physics you turn on with a checkbox.
- **Skirt collision**: the skirt's cloth moves out of the way of the legs instead of being crossed by them.
- **Tidy face**: expression controls grouped into Eyes, Pupils, Brows, Mouth, Lips and Head, with colors, a look-at control and blinking. With Gacha Setup 3.9 or later it builds its own panel with every expression the character has: a named slider per expression, eyes, pupils and brows on the left of the face and mouth, lips and head on its right, each block in its own color.
- **Paper version**: switch between the 3D model and the paper one in a single frame, like in the game.
- **Accessories**: masks and hats with their own bone and a switch to show or hide them.
- **Toon lights**: point, spot, area and sun lights that light only their character, with the toon cut, controlled from the rig. Each one can be limited to the hair, face, skin or clothes, or darken instead of lighting.
- **Several characters** in the same scene, each with its own light.
- **Weapons** with their own button: body, sight, pendant and magazine assembled, with their shading and their own light, and a button to put them in the character's hand, where they take the character's light.

## Requirements

| | |
|---|---|
| **Blender 5.2 or 5.3** | |
| **[Gacha Setup](https://github.com/PaoloESAN/gacha-setup/releases)** | Required for the rig: this add-on uses its rigger. Version 3.9 also needs **[Expy Kit](https://github.com/pKrime/Expy-Kit)** installed (it can stay disabled); 4.0 no longer does. Its Lights+ is hidden for Strinova characters (NPR replaces their toon shading). |
| **[UEFormat](https://github.com/h4lfheart/UEFormat)** | Only for importing `.uemodel` (not needed for `.fbx`). If it's installed but disabled, the add-on enables it by itself. The official one is recommended. |

## Download and installation

1. Install **[Gacha Setup](https://github.com/PaoloESAN/gacha-setup/releases)** and, if you'll use `.uemodel`, **[UEFormat](https://github.com/h4lfheart/UEFormat)**, following each one's instructions.
2. Download `strinova_toon-vX.Y.Z.zip` from the latest version in **[Releases](https://github.com/Juanca-48/Stinova_Importer/releases/latest)**. Don't unzip it.
3. In Blender: *Edit > Preferences > Add-ons > Install from Disk* and pick that zip.
4. Enable **Strinova Toon Setup** and check that **Gacha Setup** and **Rigify** (bundled with Blender) are enabled too.

From version 2.1.0 on, the add-on updates itself: in its preferences, *Check for updates* and *Install update*, then restart Blender. From older versions, install the new zip the same way.

The panel is in the 3D viewport, **Strinova** tab (N key). It's in English, or in Spanish when Blender's interface is.

The full user guide, with every option, is in [INSTRUCTIONS.txt](INSTRUCTIONS.txt).

## License

[GPL-3.0-or-later](LICENSE), the same as Blender and [Gacha Setup](https://github.com/PaoloESAN/gacha-setup), whose rigger this add-on uses to build the rig.
