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

# DIY #2: Bluetooth LED Strip Controller

Companion notebook for the video [*Android DIY #2 — Bluetooth LED Strip Controller*](https://youtube.com/shorts/uetSH9awev0)

Many RGB LED strips come with a phone app for picking colors. Let's build our own with PythonHere.

![The LED strip](diy_led_strip.webp)

First we'll turn the strip amber from a Python notebook. Then we'll make it cycle through the rainbow. By the end, you'll be able to mix colors with two fingers on your Android phone.

The controller on our strip shows up as **ELK-BLEDOM** in a Bluetooth scan. It works with the **Lotus Lantern** app and sets one color for the whole strip.

We'll use the [Lotus Lantern protocol](https://github.com/Rxflex/LotusLantern/blob/main/docs/PROTOCOL.md) to send commands directly from Python over Bluetooth Low Energy (BLE). Other BLE controllers may use a different command format.

## Connect to Android

Open PythonHere on your phone and connect this notebook to it.

```{code-cell} ipython3
%load_ext pythonhere
%connect-there
```

## Find the controller

Power on the strip. If Lotus Lantern is connected, disconnect it so the controller shows up in our scan.

```{code-cell} ipython3
%%there
from threading import Event
from able import BluetoothDispatcher, Permission, WriteType
from kivy.clock import Clock

ble = BluetoothDispatcher(runtime_permissions=[
    Permission.BLUETOOTH_SCAN, Permission.BLUETOOTH_CONNECT,
    Permission.ACCESS_FINE_LOCATION,
])
devices = {}
ble_services = None
control = timer = transmit = None
strip_ui = False
link_events = {}
ble_errors = []
scan_done = Event()
discovery_done = Event()
```

[Able](https://herethere.me/able) calls `on_device` each time it spots a device. We may see the same controller several times, so we keep one `BluetoothDevice` per address. Our controller adds spaces to the end of its name, so we call `strip()` before comparing it with `"ELK-BLEDOM"`.

```{code-cell} ipython3
%%there
def found(ble, device, rssi, advertisement):
    if str(device.getName() or "").strip() == "ELK-BLEDOM":
        devices[str(device.getAddress())] = device

def scanning(ble, success):
    if success:
        Clock.schedule_once(stop_scan, 6)
    else:
        error(ble, "Scan failed")

def stop_scan(dt):
    ble.stop_scan()

def scanned(ble):
    scan_done.set()

def error(ble, message):
    ble_errors.append(str(message))
    scan_done.set()
    discovery_done.set()

scan_events = dict(on_device=found, on_scan_started=scanning,
                   on_scan_completed=scanned, on_error=error)
ble.bind(**scan_events)
```

The six-second scan starts after Android grants Bluetooth permissions.

```{code-cell} ipython3
%%there
devices.clear()
ble_errors.clear()
scan_done.clear()
ble.start_scan()
```

When the scan finishes, `scanned()` calls `scan_done.set()`. The next cell waits for that signal. If the scan already finished, it returns immediately. We use `--worker` so the phone's main thread can keep running the timer and Bluetooth callbacks.

```{code-cell} ipython3
%%there --worker
def wait_for_ble(event, step):
    if not event.wait(timeout=15):
        raise TimeoutError(f"{step} timed out")
    if ble_errors:
        raise RuntimeError(ble_errors[-1])

wait_for_ble(scan_done, "Scan")
if len(devices) != 1:
    raise RuntimeError(f"Found {len(devices)} ELK-BLEDOM controllers. Expected one.")
```

## Connect and discover services

Where do we send a color command? BLE devices group related values, called *characteristics*, into GATT services. We're looking for the characteristic that accepts commands.

We'll use `connect_gatt()` to connect to the device we found, then wait one second before asking it for its services.

```{code-cell} ipython3
%%there
from able import STATE_CONNECTED, STATE_DISCONNECTED

def discover(dt):
    ble.discover_services()

def connected(ble, status, state):
    global ble_services, control
    ble_services = control = None
    Clock.unschedule(discover)
    if status:
        error(ble, f"Connection failed ({status})")
    elif state == STATE_CONNECTED:
        Clock.schedule_once(discover, 1)
    elif state == STATE_DISCONNECTED:
        error(ble, "Disconnected")

def discovered(ble, status, services):
    global ble_services
    if status:
        error(ble, f"Discovery failed ({status})")
    else:
        ble_services = services
        discovery_done.set()

if link_events:
    ble.unbind(**link_events)
link_events = dict(on_connection_state_change=connected, on_services=discovered)
ble.bind(**link_events)
```

Connect only if the scan found one ELK-BLEDOM. If several are in range, power off the others and repeat the scan.

```{code-cell} ipython3
%%there
if ble_errors or not scan_done.is_set() or len(devices) != 1:
    print("Repeat the scan and wait for one controller before connecting.")
elif ble.gatt is None:
    ble_services = control = None
    discovery_done.clear()
    device, = devices.values()
    ble.connect_gatt(device, autoconnect=False)
```

The connection starts service discovery. We wait until `discovered()` has stored the services before looking for a writable characteristic. If either wait times out, run the disconnect cells and start again from **Find the controller**.

```{code-cell} ipython3
%%there --worker
wait_for_ble(discovery_done, "Connection and service discovery")
if not ble_services:
    raise RuntimeError("The controller returned no services")

properties = {
    0x02: "Read",
    0x04: "Write Without Response",
    0x08: "Write",
    0x10: "Notify",
    0x20: "Indicate",
}

for service, characteristics in ble_services.items():
    print(f"Service {service}")
    for uuid, char in characteristics.items():
        flags = char.getProperties()
        names = [name for bit, name in properties.items() if flags & bit]
        print(f"  {uuid}  {', '.join(names)}")
```

Only one characteristic supports writing: **FFF3** under service **FFF0**. It supports Write Without Response, so we can send commands without waiting for a GATT response.

Let's store this characteristic in `control` so we can use it to send commands to the strip.

```{code-cell} ipython3
%%there
control = ble_services.search("fff3")
print(control)
```

## Send a power command

The UUID tells Android *where* to write. The Lotus Lantern protocol tells us *what* to write. Let's start by turning the strip on.

The third byte, `04`, selects power. Both `01` bytes mean on. Replacing both with `00` switches the light off. `bytes.fromhex()` converts each pair of hex digits into one byte.

```{code-cell} ipython3
%%there
power_on = bytes.fromhex("7E 04 04 01 00 01 FF 00 EF")
ble.write_characteristic(control, power_on, WriteType.NO_RESPONSE)
```

## Set the color

Each color command is nine bytes long. Compare the commands for black and amber. Can you spot the three bytes that set the red, green and blue levels?

```text
7E 07 05 03 00 00 00 10 EF    black
7E 07 05 03 C3 4C 0C 10 EF    amber
```

| Bytes | Meaning for this controller |
| --- | --- |
| `7E` | Start of command |
| `07` | Length marker for the RGB command. We still send all nine bytes. |
| `05` | Set color |
| `03` | Use three RGB channels |
| `C3 4C 0C` | Red 195, green 76, blue 12 in decimal |
| `10` | Fixed parameter for a steady RGB color |
| `EF` | End of command |

Only bytes at Python indices 4, 5 and 6 change. Setting all three to zero leaves the controller powered, ready for the next color.

```{code-cell} ipython3
%%there
amber = bytes.fromhex("7E 07 05 03 C3 4C 0C 10 EF")
print(list(amber[4:7]))
ble.write_characteristic(control, amber, WriteType.NO_RESPONSE)
```

Check that the strip turns amber. With *write without response*, a successful Android write callback tells us only that Android handled the write. The strip sends no confirmation. If the color stays unchanged, check `%there print(ble_errors)`.

Build the same packet from integers in the range 0 to 255. Keep red and green unchanged and increase blue from 12 (`0C`) to 255 (`FF`). The strip should change from amber to violet.

```{code-cell} ipython3
%%there
def packet(red, green, blue):
    return bytes([0x7E, 0x07, 0x05, 0x03, red, green, blue, 0x10, 0xEF])

print(packet(195, 76, 12) == amber)
violet = packet(195, 76, 255)
print(violet.hex(" "))
ble.write_characteristic(control, violet, WriteType.NO_RESPONSE)
```

## Send colors from Python

So far we've sent one color at a time. A slider can generate colors faster than Android can send them. To keep the strip from lagging behind your finger, we'll save only the latest color while a write is in progress.

`Clock.create_trigger()` schedules a function once, even if we call the trigger several times before it runs. A 50 ms delay gives us about 20 writes per second at most. The write callback clears `pending` when Android finishes.

```{code-cell} ipython3
%%there
from time import monotonic

pending = False
latest = None

def written(ble, characteristic, status):
    global pending
    pending = False
    if status:
        ble_errors.append(f"Write failed ({status})")

def write(dt):
    global pending, deadline
    if control is None or ble_errors:
        return
    if pending:
        if monotonic() < deadline:
            transmit()
        else:
            ble_errors.append("Write timed out")
        return
    pending = True
    deadline = monotonic() + 2
    ble.write_characteristic(control, latest, WriteType.NO_RESPONSE)

ble.bind(on_characteristic_write=written)
transmit = Clock.create_trigger(write, 0.05)
```

Scale all three channels by the same factor to dim the strip. At half intensity, `(0, 140, 255)` becomes `(0, 70, 128)` after rounding. This scales the numbers sent to the LEDs. Perceived brightness can vary.

```{code-cell} ipython3
%%there
def rgb(red, green, blue, level=1):
    global latest
    channels = [round(c * level) for c in (red, green, blue)]
    latest = packet(*channels)
    transmit()

rgb(0, 140, 255)
```

```{code-cell} ipython3
%%there
rgb(0, 140, 255, level=0.5)
print(latest.hex(" "))
```

## Change the color over time

Let's make the strip cycle through the rainbow. In the HSV (hue, saturation, value) color model, hue is a position on a color wheel. We'll move around the wheel once every twelve seconds, keeping saturation at 1 and value at 0.6.

`hsv_to_rgb()` returns red, green and blue levels between 0 and 1. Multiply each by 255 to get the range our strip expects.

Kivy calls `rainbow()` every 0.1 seconds. Elapsed time determines the hue, so a delayed frame won't slow down the cycle. Try `%there period = 4` in a new cell while it runs to shorten a cycle from twelve seconds to four.

```{code-cell} ipython3
%%there
from colorsys import hsv_to_rgb

period = 12
start = monotonic()

def rainbow(dt):
    hue = ((monotonic() - start) / period) % 1
    red, green, blue = hsv_to_rgb(hue, 1, 0.6)
    rgb(255 * red, 255 * green, 255 * blue)

if timer is not None:
    timer.cancel()
timer = Clock.schedule_interval(rainbow, 0.1)
```

Cancel the scheduled callback before changing the color manually. Otherwise the next frame will overwrite your choice.

```{code-cell} ipython3
%%there
timer.cancel()
timer = None
rgb(0, 0, 0)
```

## Adjust hue and brightness on Android

In the rainbow effect, time determined the hue. Now you'll control it with a slider on your phone. The first slider selects a hue from 0 to 360 degrees. The second sets the brightness from 0 to 100%.

Each slider track uses a texture one pixel high. The hue track contains a full color cycle. Tinting a grayscale track with the selected hue gives the brightness scale.

```{code-cell} ipython3
%%there
from kivy.properties import ColorProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.slider import Slider
from kivy.uix.widget import Widget

class PrismPage(BoxLayout):
    status = StringProperty("READY")
    light = ColorProperty("#565974")

class SliderTitle(BoxLayout):
    name = StringProperty()
    value = StringProperty()

class PrismOrb(Widget):
    diameter = NumericProperty()

class ColorTrack(Slider):
    gradient = ObjectProperty(None)
    tint = ColorProperty("#FFFFFF")
    knob = ColorProperty("#FFFFFF")
```

```{code-cell} ipython3
%%there
from kivy.graphics.texture import Texture

def gradient(sample):
    colors = [sample(i / 120) for i in range(121)]
    pixels = bytes(round(c * 255) for shade in colors for c in shade)
    texture = Texture.create(size=(len(colors), 1), colorfmt="rgb")
    texture.blit_buffer(pixels, colorfmt="rgb", bufferfmt="ubyte")
    return texture

spectrum = gradient(lambda t: hsv_to_rgb(t, 1, 1))
grayscale = gradient(lambda t: (t, t, t))
```

The solid center shows the color sent to the strip. Two translucent circles around it use the same RGB values.

```{code-cell} ipython3
%%there kv
#:import dp kivy.metrics.dp
#:import sp kivy.metrics.sp

<-SliderTitle>:
    padding: dp(16), 0
    size_hint_y: 0.55
    Label:
        text: root.name
        bold: True
        font_size: sp(18)
        text_size: self.size
        valign: "bottom"
    Label:
        text: root.value
        color: 0.78, 0.80, 0.92, 1
        font_size: sp(18)
        text_size: self.size
        halign: "right"
        valign: "bottom"

<-PrismPage>:
    orientation: "vertical"
    padding: dp(16), dp(12)
    spacing: dp(8)
    canvas.before:
        Color:
            rgb: 0.04, 0.045, 0.08
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        size_hint_y: None
        height: dp(48)
        Label:
            markup: True
            text: '[i][color=ff5879]/[/color][color=ffd33d]/[/color][color=48dfff]/[/color][/i]  Prism'
            bold: True
            font_size: sp(29)
            text_size: self.size
            valign: 'middle'
        Label:
            text: root.status
            color: 0.83, 0.84, 0.94, 1
            font_size: sp(16)
            bold: True
            halign: 'right'
            valign: 'middle'
            text_size: self.size
        Widget:
            size_hint_x: None
            width: dp(30)
            canvas:
                Color:
                    rgba: root.light
                Ellipse:
                    size: dp(14), dp(14)
                    pos: self.center_x - dp(4), self.center_y - dp(7)

<-ColorTrack>:
    background_width: 0
    cursor_size: 0, 0
    canvas.after:
        Color:
            rgba: self.tint
        RoundedRectangle:
            pos: self.x + self.padding, self.center_y - dp(8)
            size: self.width - 2 * self.padding, dp(16)
            radius: [dp(8)]
            texture: self.gradient
        Color:
            rgb: 1, 1, 1
        Ellipse:
            size: dp(30), dp(30)
            pos: self.value_pos[0] - dp(15), self.center_y - dp(15)
        Color:
            rgba: self.knob
        Ellipse:
            size: dp(20), dp(20)
            pos: self.value_pos[0] - dp(10), self.center_y - dp(10)

BoxLayout:
    PrismPage:
        id: panel
        PrismOrb:
            id: swatch
            diameter: .96 * (self.width if self.width < self.height else self.height)
            canvas:
                Color:
                    rgba: panel.light[:3] + [0.07]
                Ellipse:
                    size: self.diameter, self.diameter
                    pos: self.center_x - self.diameter * .5, self.center_y - self.diameter * .5
                Color:
                    rgba: panel.light[:3] + [0.15]
                Ellipse:
                    size: self.diameter * .88, self.diameter * .88
                    pos: self.center_x - self.diameter * .44, self.center_y - self.diameter * .44
                Color:
                    rgba: panel.light
                Ellipse:
                    size: self.diameter * .76, self.diameter * .76
                    pos: self.center_x - self.diameter * .38, self.center_y - self.diameter * .38
            size_hint_y: 4.1
        SliderTitle:
            id: hue_label
            name: "Hue"
        ColorTrack:
            id: hue
            max: 360
            value: 195
        SliderTitle:
            id: dim_label
            name: "Brightness"
        ColorTrack:
            id: dim
            max: 100
            value: 80
        Widget:
            size_hint_y: 0.3
```

Both sliders update the same three bytes. The preview and hex label use the rounded values sent to the controller.

```{code-cell} ipython3
%%there
strip_ui = True
view = root.ids
view.hue.gradient = spectrum
view.dim.gradient = grayscale
names = "Red Orange Yellow Lime Green Mint Cyan Azure Blue Violet Magenta Rose".split()

def refresh(*args):
    degrees = view.hue.value
    level = view.dim.value / 100
    hue = hsv_to_rgb(degrees / 360, 1, 1)
    channels = tuple(round(c * 255 * level) for c in hue)
    rgb(*channels)

    view.panel.status = "#%02X%02X%02X" % channels
    view.panel.light = [c / 255 for c in channels] + [1]
    view.hue_label.value = names[int((degrees + 15) / 30) % 12]
    view.dim_label.value = f"{level:.0%}"
    view.dim.tint = view.hue.knob = [*hue, 1]
    view.dim.knob = view.panel.light

view.hue.bind(value=refresh)
view.dim.bind(value=refresh)
refresh()
```

```{code-cell} ipython3
%there -d 1 screenshot -w 200
```

At 195 degrees and 80% brightness the preview reads `#0099CC`. Compare it with indices 4 through 6 of the last command. Move the brightness slider to zero and check again.

```{code-cell} ipython3
%%there
print(latest.hex(" "), ble_errors)
```

## Mix colors with two fingers

What happens if you hold down two colors at once? The whole strip shares one color, so if we sent a command for each finger, the last touch would win.

Let's mix the colors in Python first. Each pad has its own color. Slide right to make that color stronger, or left to make it weaker. We'll average the colors of the pads you're holding, channel by channel, and send the result to the strip.

The keys in `held` are pad numbers. For example, `{1: 1, 5: 0.5}` means pad 1 at full intensity and pad 5 at half intensity. The red channel is `(255 + 32 * 0.5) / 2`, which rounds to 136.

```{code-cell} ipython3
%%there
palette = [(255, 62, 84), (255, 133, 34), (255, 209, 42), (22, 222, 130),
           (32, 204, 255), (92, 116, 255), (202, 92, 255)]

def mix(held):
    if not held:
        return (0, 0, 0)
    colors = [[c * power for c in palette[number - 1]]
              for number, power in held.items()]
    return tuple(round(sum(channel) / len(colors)) for channel in zip(*colors))

print(mix({1: 1, 5: 0.5}))
```

Each pad's `power` property sets the position of the white dot and the height of the bars nearby.

```{code-cell} ipython3
%%there
from math import sin, cos, exp, pi
from kivy.metrics import dp
from kivy.graphics import Color, Ellipse, Line, InstructionGroup

class PrismPad(BoxLayout):
    tint = ColorProperty()
    letter = StringProperty()
    power = NumericProperty(0)

    def __init__(self, index):
        super().__init__()
        self.index = index
        self.letter = str(index + 1)
        self.tint = [c / 255 for c in palette[index]]
        self.wave = InstructionGroup()
        self.canvas.after.add(self.wave)
        self.bind(pos=self.draw, size=self.draw, power=self.draw)

    def draw(self, *_):
        self.wave.clear()
        left, right = self.x + dp(66), self.right - dp(22)
        pitch = self.index + 2
        for n in range(49):
            u = n / 48
            x = left + u * (right - left)
            swell = exp(-48 * (u - self.power)**2) if self.power else 0
            shape = abs(sin(pi * u * pitch) * cos(15 * u + pitch))
            h = dp(1) + self.height * (0.21 * shape + 0.16 * swell)
            alpha = 0.35 + 0.65 * (u if not self.power else swell)
            self.wave.add(Color(*self.tint[:3], alpha))
            self.wave.add(Line(points=[x, self.center_y-h, x, self.center_y+h],
                               width=dp(1.25)))
        if self.power:
            x = left + self.power * (right - left)
            for radius, alpha in [(16, 0.14), (10, 0.3), (5, 1)]:
                r = dp(radius)
                self.wave.add(Color(1, 1, 1, alpha))
                self.wave.add(Ellipse(pos=(x-r, self.center_y-r), size=(2*r, 2*r)))
```

```{code-cell} ipython3
%%there kv
#:import dp kivy.metrics.dp
#:import sp kivy.metrics.sp

<-PrismPad>:
    canvas.before:
        Color:
            rgba: self.tint[:3] + [0.12 + 0.25 * self.power]
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18)]
    Label:
        text: root.letter
        bold: True
        color: root.tint
        font_size: sp(26)
        size_hint_x: None
        width: dp(64)

BoxLayout:
    PrismPage:
        id: panel
        BoxLayout:
            id: bank
            orientation: 'vertical'
            spacing: dp(8)
        Label:
            text: 'Slide right to brighten   /   Hold two to mix'
            color: 0.77, 0.79, 0.9, 1
            font_size: sp(15)
            size_hint_y: None
            height: dp(36)
```

Kivy assigns each touch a unique `uid`. Store the pad number and intensity under that ID. Two fingers can land on the same pad, so we take the larger intensity for each pad before mixing. Lifting the last finger leaves an empty dictionary and sends black.

```{code-cell} ipython3
%%there
bank = root.ids.bank
pads = [PrismPad(i) for i in range(len(palette))]
for pad in reversed(pads):
    bank.add_widget(pad)

fingers = {}

def update_mix():
    held = {}
    for number, power in fingers.values():
        held[number] = max(power, held.get(number, 0))
    for number, pad in enumerate(pads, start=1):
        pad.power = held.get(number, 0)

    color = mix(held)
    rgb(*color)
    panel = root.ids.panel
    panel.light = [c / 255 for c in color] + [1]
    separator = " + " if len(held) < 4 else " "
    panel.status = separator.join(map(str, sorted(held))) or "READY"
```

Grab the touch on press so that we still get the release if the finger moves outside the pads. The drawing leaves 66 dp on the left for the number and 22 dp on the right. Scale the remaining width to an intensity between 8% and 100%.

```{code-cell} ipython3
%%there
def slide(bank, touch):
    if touch.grab_current is not bank:
        return
    return locate(touch)

def locate(touch):
    for number, pad in enumerate(pads, start=1):
        if pad.collide_point(*touch.pos):
            x = (touch.x - pad.x - dp(66)) / max(1, pad.width - dp(88))
            fingers[touch.uid] = (number, min(1, max(0.08, x)))
            update_mix()
            break
    return True

def press(bank, touch):
    if bank.collide_point(*touch.pos):
        touch.grab(bank)
        return locate(touch)

def lift(bank, touch):
    if touch.grab_current is bank:
        touch.ungrab(bank)
        fingers.pop(touch.uid, None)
        update_mix()
        return True

bank.bind(on_touch_down=press, on_touch_move=slide, on_touch_up=lift)
update_mix()
```

Hold pad **1** and slide a second finger from **3** to **5**. Move right to increase the contribution of either color. To reproduce the screenshot, hold **1**, **3** and **5** during the one-second delay. Release all three to send black.

```{code-cell} ipython3
%there -d 1 screenshot -w 200
```

## Disconnect

Stop the animation and send black. Leave time for the last write before closing GATT. The controller stays powered.

```{code-cell} ipython3
%%there
if timer is not None:
    timer.cancel()
    timer = None
if strip_ui:
    root.clear_widgets()
    strip_ui = False
if control is not None and not ble_errors:
    latest = bytes.fromhex("7E 07 05 03 00 00 00 10 EF")
    if transmit is None:
        ble.write_characteristic(control, latest, WriteType.NO_RESPONSE)
    else:
        transmit()
```

```{code-cell} ipython3
%%there -d 1
if transmit is not None:
    transmit.cancel()
    ble.unbind(on_characteristic_write=written)
if link_events:
    Clock.unschedule(discover)
    ble.unbind(**link_events)
if not scan_done.is_set():
    ble.stop_scan()
Clock.unschedule(stop_scan)
ble.unbind(**scan_events)
if ble.gatt is not None:
    ble.close_gatt()
control = ble_services = None
print("GATT closed", ble.gatt is None, ble_errors)
```
