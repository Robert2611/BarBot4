import matplotlib.pyplot as plt
import numpy as np

from matplotlib.widgets import Button, Slider
from enum import Enum, auto
import colorsys
import math

class LED_Type(Enum):
    Waterfall = auto(),
    Rainbow = auto(),
    Draft = auto(),
    Breathing = auto(),
    RainbowSlow = auto(),
    DrinkReady = auto(),
    ColorDraft = auto(),
    Progress = auto(),
    ColorPulse = auto(),
    ErrorPulse = auto()
    # TWINKLE is random, it isn't simulated


# the time-based modes take one frame as this many ms
MS_PER_FRAME = 100
# SetLEDColor and SetLEDProgress of the colour modes (B-056)
COLOR = (1.0, 0.55, 0.0)
PROGRESS = 60


def dimmed(brightness, color=COLOR):
    return tuple(part * brightness for part in color)


def pulse(millis, period_ms):
    return 0.5 - 0.5 * math.cos(2 * math.pi * (millis % period_ms) / period_ms)


def pulse_at(position, millis, period_ms, color, background):
    wave = 0.15 + 0.85 * pulse(millis, period_ms)
    colors = []
    for i in X:
        closeness = max(1 - abs(i - position) / 4.0, 0.0)
        brightness = wave * closeness * closeness
        colors.append(tuple(max(b, c * brightness) for c, b in zip(color, background)))
    return colors
    
    
selected_LED_Type = LED_Type.Draft

PIXEL_COUNT = 60
X = range(PIXEL_COUNT)

# The parametrized function to be plotted
def get_colors(frame, position):
    colors = []
    if selected_LED_Type == LED_Type.Waterfall:
        platform_position = position
        period = 10
        frame %= period
        for i in X:
            dist = (abs(i - platform_position) + frame) % period
            if (dist > (period - 1) / 2):
                dist = period - dist
            brightness = max(1 - dist / 3.0, 0.0)
            colors.append((0, 0, brightness * brightness))
            
    elif selected_LED_Type == LED_Type.Rainbow:
        frame %= PIXEL_COUNT
        for i in X:
            pos = (i + frame) % PIXEL_COUNT
            colors.append(colorsys.hsv_to_rgb(float(pos) / PIXEL_COUNT, 1.0, 0.8))
            
    elif selected_LED_Type == LED_Type.Draft:
        period = 20
        draft_position = position
        frame %= period
        for i in X:
            dist = (abs(i - draft_position) + frame) % period
            if dist > (period - 1) / 2:
                dist = period - dist
            brightness = max(1 - dist / 3.0, 0.0)
            if abs(i - draft_position) < 2:
                brightness = 0.999
            colors.append((0, brightness * brightness, 0))
            
    elif selected_LED_Type == LED_Type.Breathing:
        millis = frame * MS_PER_FRAME
        phase = (millis % 4000) / 4000
        wave = 0.5 - 0.5 * math.cos(2 * math.pi * phase)
        brightness = 0.05 + 0.6 * wave * wave
        hue = (millis % 60000) / 60000
        colors = [colorsys.hsv_to_rgb(hue, 0.8, brightness) for _ in X]

    elif selected_LED_Type == LED_Type.RainbowSlow:
        offset = (frame * MS_PER_FRAME % 15000) / 15000
        for i in X:
            colors.append(colorsys.hsv_to_rgb((i / PIXEL_COUNT + offset) % 1, 1.0, 0.4))

    elif selected_LED_Type == LED_Type.DrinkReady:
        period = 12
        frame %= period
        for i in X:
            distance = abs(i - position)
            dist = (distance - frame + period) % period
            if dist > period // 2:
                dist = period - dist
            brightness = max(1 - dist / 2.5, 0.0)
            if distance < 2:
                brightness = 0.999
            colors.append((0, brightness * brightness, 60 / 255 * brightness * brightness))

    elif selected_LED_Type == LED_Type.ColorDraft:
        # Draft in COLOR
        period = 20
        frame %= period
        for i in X:
            dist = (abs(i - position) + frame) % period
            if dist > (period - 1) / 2:
                dist = period - dist
            brightness = max(1 - dist / 3.0, 0.0)
            if abs(i - position) < 2:
                brightness = 0.999
            colors.append(dimmed(brightness * brightness))

    elif selected_LED_Type == LED_Type.Progress:
        filled = PROGRESS * PIXEL_COUNT // 100
        tip = 0.1 + 0.9 * pulse(frame * MS_PER_FRAME, 1000)
        for i in X:
            colors.append(dimmed(0.6 if i < filled else tip if i == filled else 0.03))

    elif selected_LED_Type == LED_Type.ColorPulse:
        colors = pulse_at(position, frame * MS_PER_FRAME, 1500, COLOR, (0, 0, 0))

    elif selected_LED_Type == LED_Type.ErrorPulse:
        colors = pulse_at(position, frame * MS_PER_FRAME, 800, (1.0, 0, 0), (8 / 255, 0, 0))

    #print([g for r,g,b in colors])
    return colors

# Define initial parameters
init_pos = 0
init_time = 0

# Create the figure and the line that we will manipulate
fig, ax = plt.subplots()
ax.set_facecolor("black")
figure = ax.scatter(X, [0 for _ in X], lw=2)
ax.set_xlabel('Pixels')

# adjust the main plot to make room for the sliders
fig.subplots_adjust(left=0.25, bottom=0.25)

# Make a horizontal slider to control the time.
axfreq = fig.add_axes([0.25, 0.1, 0.65, 0.03])
frame_slider = Slider(
    ax=axfreq,
    label='frame',
    valmin=0,
    valmax=100,
    valstep=1,
    valinit=init_time,
)

# Make a vertically oriented slider to control the position
axamp = fig.add_axes([0.1, 0.25, 0.0225, 0.63])
pos_slider = Slider(
    ax=axamp,
    label="position",
    valmin=0,
    valmax=PIXEL_COUNT-1,
    valstep=1,
    valinit=init_pos,
    orientation="vertical"
)

# The function to be called anytime a slider's value changes
def update(val):
    figure.set_facecolors( get_colors(frame_slider.val, pos_slider.val))
    fig.canvas.draw_idle()


# register the update function with the slider
frame_slider.on_changed(update)
pos_slider.on_changed(update)

# Create a `matplotlib.widgets.Button` to reset the sliders to initial values.
resetax = fig.add_axes([0.8, 0.025, 0.1, 0.04])
button = Button(resetax, 'Reset', hovercolor='0.975')
def reset(event):
    frame_slider.reset()
    pos_slider.reset()
button.on_clicked(reset)

plt.show()