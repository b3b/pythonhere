---
jupytext:
  text_representation:
    extension: .md
    format_name: myst
    format_version: 0.13
    jupytext_version: 1.19.3
kernelspec:
  display_name: Python 3 (ipykernel)
  language: python
  name: python3
---

# Material Icons

PythonHere includes Google's classic [Material Icons](https://fonts.google.com/icons?icon.set=Material+Icons) for Kivy labels and buttons. The icons work offline.

```{code-cell} ipython3
%load_ext pythonhere
%connect-there
```

## Add icons to labels and buttons

`icon()` returns a string with Kivy font markup. Turn on `markup` so the label uses the icon font. Try changing `font_size` or `color` and run the cell again.

```{code-cell} ipython3
%%there kv
#:import icon icons_here.icon

Label:
    markup: True
    text: icon("material:rocket_launch")
    font_size: "300sp"
    color: .38, .92, .78, 1
```

```{code-cell} ipython3
%there screenshot -w 80
```

Only the rocket uses the icon font. Add a few words and Kivy renders them in the button's usual font.

```{code-cell} ipython3
%%there kv
#:import icon icons_here.icon

Button:
    markup: True
    text: icon("material:rocket_launch") + "  Lift off!"
    font_size: "75sp"
```

```{code-cell} ipython3
%there screenshot -w 80
```

## Find an icon

In `material:rocket_launch`, the part before the colon selects the collection. Search its names on the phone. Try `"music"` or `"cake"` instead of `"rocket"`.

```{code-cell} ipython3
%%there
from icons_here import names

print([name for name in names("material") if "rocket" in name])
```

## Build a gallery

Start with a large preview and its name. The preview reads the name from the label below it. When we change that label, KV updates the picture for us.

```{code-cell} ipython3
%%there kv
#:import icon icons_here.icon

BoxLayout:
    orientation: "vertical"
    padding: "20dp"
    spacing: "10dp"
    canvas.before:
        Color:
            rgba: .065, .08, .14, 1
        Rectangle:
            pos: self.pos
            size: self.size
    Label:
        text: "Material Icons"
        bold: True
        font_size: "24sp"
        size_hint_y: .3
    Label:
        markup: True
        text: icon(selected.text)
        font_size: min(self.width, self.height) * .75
        color: .38, .92, .78, 1
    Label:
        id: selected
        text: "material:rocket_launch"
        font_size: "18sp"
        color: .74, .81, .94, 1
        size_hint_y: .3
    GridLayout:
        id: gallery
        cols: 4
        spacing: "8dp"
```

Try selecting a different icon from Jupyter.

```{code-cell} ipython3
%%there
root.ids.selected.text = "material:icecream"
```

Now fill the grid. Each button shows a single character, so we can set its font directly. `partial` remembers which name to display when you tap that button.

```{code-cell} ipython3
%%there
from functools import partial
from kivy.metrics import sp
from kivy.uix.button import Button
from icons_here import font, glyph

favorites = [
    "rocket_launch", "pets", "icecream", "sports_esports",
    "sailing", "local_pizza", "celebration", "palette",
    "forest", "surfing", "cake", "auto_awesome",
]

def select_icon(key, button):
    root.ids.selected.text = key

gallery = root.ids.gallery
gallery.clear_widgets()
for name in favorites:
    key = "material:" + name
    button = Button(
        font_name=font("material"), text=glyph(key), font_size=sp(32),
        color=(1, .78, .45, 1),
        background_normal="", background_color=(.13, .16, .26, 1),
    )
    button.bind(on_release=partial(select_icon, key))
    gallery.add_widget(button)
```

Tap a tile to see the icon and its full name. Swap a few entries in `favorites` for names you found earlier and rerun just the grid cell. `clear_widgets()` removes the old buttons before adding your new ones.

```{code-cell} ipython3
%there screenshot -w 300
```

## Browse all icons

Run the next two cells, then scroll through the icons or search by name. Tap a tile to see its full identifier.

Define the tile once in KV with `<MaterialIconTile@Button>`. The `RecycleView` creates buttons for the visible icons and reuses them as you scroll. Its `RecycleGridLayout` arranges them in five columns.

The `-c` option clears previous notebook KV rules so you can edit the tile and rerun the cell.

```{code-cell} ipython3
%%there kv -c
#:import icon icons_here.icon
#:import font icons_here.font

<MaterialIconTile@Button>:
    key: ""
    font_name: font("material")
    font_size: "28sp"
    color: 1, .78, .45, 1
    background_normal: ""
    background_color: .13, .16, .26, 1
    on_release: app.root.ids.selected.text = self.key

BoxLayout:
    orientation: "vertical"
    padding: "16dp"
    spacing: "8dp"
    canvas.before:
        Color:
            rgba: .065, .08, .14, 1
        Rectangle:
            pos: self.pos
            size: self.size
    TextInput:
        id: search
        multiline: False
        hint_text: "Search Material Icons"
        font_size: "18sp"
        padding: "12dp", "10dp"
        size_hint_y: None
        height: "48dp"
        background_normal: ""
        background_active: ""
        background_color: .13, .16, .26, 1
        foreground_color: 1, 1, 1, 1
        hint_text_color: .74, .81, .94, 1
    Label:
        markup: True
        text: icon(selected.text) if selected.text else ""
        font_size: min(self.width, self.height) * .85
        color: .38, .92, .78, 1
        size_hint_y: .38
    Label:
        id: selected
        font_size: "16sp"
        text_size: self.width, None
        halign: "center"
        size_hint_y: None
        height: "44dp"
    RecycleView:
        id: tiles
        viewclass: "MaterialIconTile"
        RecycleGridLayout:
            cols: 5
            default_size: None, "68dp"
            default_size_hint: 1, None
            size_hint_y: None
            height: self.minimum_height
            spacing: "5dp"
            padding: 0, 0, "7dp", 0
    Label:
        id: count
        size_hint_y: None
        height: "28dp"
        color: .74, .81, .94, 1
```

Python supplies the data. Each entry in `tiles.data` sets the button's `text` to a character and its `key` to the full icon name. When you tap a recycled button, `on_release` reads its current `key` to update the preview.

```{code-cell} ipython3
%%there
from icons_here import glyph, names

ui = root.ids
catalog = names("material")

def filter_icons(field, text):
    query = text.strip().lower().replace(" ", "_")
    keys = ["material:" + name for name in catalog if query in name]
    ui.tiles.data = [{"text": glyph(key), "key": key} for key in keys]
    ui.tiles.scroll_y = 1
    ui.count.text = f"Matches: {len(keys)}" if keys else "No matches"
    if query:
        ui.selected.text = keys[0] if keys else ""
    else:
        ui.selected.text = "material:rocket_launch"

# Replace the previous search callback when rerunning this cell.
if hasattr(ui.search, "filter_icons"):
    ui.search.unbind(text=ui.search.filter_icons)
ui.search.filter_icons = filter_icons
ui.search.bind(text=filter_icons)
filter_icons(ui.search, ui.search.text)
```

Try `bike`, `music` or `rocket launch`. Spaces match underscores in icon names. Clear the search to return to the full collection.

```{code-cell} ipython3
%there screenshot -w 300
```

Found one you like? Bring its name back to Jupyter. Run this cell again after picking another tile.

```{code-cell} ipython3
chosen = %there get root.ids.selected.text
print(f'icon("{chosen}")' if chosen else "No icon selected")
```

## API reference

Import these functions from `icons_here` on the phone.

| Call | Result |
| --- | --- |
| `icon("material:rocket_launch")` | A string for a Kivy label or button with `markup: True`. |
| `names("material")` | A sorted list of names without the collection prefix. |
| `glyph("material:rocket_launch")` | One Unicode character to display with the icon font. |
| `font("material")` | The registered Kivy font name to use for `font_name`. |

A missing prefix raises `ValueError`. An unknown collection or icon name raises `KeyError`.
