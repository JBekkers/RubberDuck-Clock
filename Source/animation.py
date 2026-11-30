from Source.Config.style import CENTER_X, CENTER_Y
from Source.UI.window_manager import root, canvas
from Source.Config.paths import SPRITES_DIR, DATA_DIR

from dataclasses import dataclass

import random
import json
import os
import tkinter

from PIL import Image, ImageTk
from Source.sound import play_sound
import time

from Source.Effects.effects import EffectManager
from Source.UI import speech_bubble
from functools import lru_cache


SPRITE_SIZE = (150, 150)
HAT_DEFAULT_OFFSET = (12,10)
##was 13,10

HAT_OFFSETS = {
    "tophat": (0, 7),
    "afro": (-4, 20),
    "rainbow_afro": (-4, 20),
    "diving_goggles": (13, 38),
    "blue_cap_1": (10, 11),
    "blue_cap_2": (-6, 11),
}

hat_manager = None
hat_images = {}
hat_photo = None
hat_photo_size = None


# Create one persistent canvas item for the equipped hat.
hat_canvas_id = canvas.create_image(
    CENTER_X,
    CENTER_Y,
    anchor="s",
    tags=("hat", "draggable"),
    state="hidden"
)

ANIMATION_FILE = os.path.join(DATA_DIR, "animations.json")

## 1 in 6667 chance (about every 11h)
RAREANIM_CHANCE = 0.00015

@dataclass
class Animation:
    frames: list[Image.Image]
    speed: int
    looping: bool
    loop_time: float | int | list[float]
    next_animation: str
    weight: float
    isRare: bool = False
    sound: str | None = None
    effect: str | None = None
    bubble: str | None = None
    current_loop_time: float = 0

animations: dict[str, Animation] = {}
current_animation = "Idle"
current_frame = 0
loop_start_time = None

app_config = None
app_stats = None

rare_animation_callback = None

effect_manager = None

def get_current_animation():
    return current_animation

@lru_cache(maxsize=32)
def get_sprite_photo(animation_name, frame_index, width, height):

    frame = animations[animation_name].frames[frame_index]

    if frame.size == (width, height):
        resized_frame = frame
    else:
        resized_frame = frame.resize(
            (width, height),
            Image.Resampling.NEAREST
        )

    return ImageTk.PhotoImage(
        resized_frame,
        master=root
    )

def start_effect(effect_name):

    if effect_manager is None:
        return False

    return effect_manager.start(effect_name)

def set_config(config, stats):
    global app_config, app_stats

    app_config = config
    app_stats = stats

def set_rare_animation_callback(callback):
    global rare_animation_callback
    rare_animation_callback = callback

def record_rare_animation(name):
    if app_stats is None:
        return

    animation = animations.get(name)

    if animation is None or not animation.isRare:
        return

    from Source.Config.stats import record_rare_animation

    record_rare_animation(
        app_stats,
        name
    )

    if rare_animation_callback is not None:
        rare_animation_callback()

def load_animation(
    name,
    frame_width,
    frame_height,
    speed,
    looping=False,
    loop_time=0,
    next_animation="Idle",
    weight=0,
    sound=None,
    isRare=False,
    effect=None,
    bubble=None,
):

    with Image.open(
        os.path.join(SPRITES_DIR, f"{name}.png")
    ) as source:
        sheet = source.convert("RGBA")

    frames = []

    for i in range(sheet.height // frame_height):

        frame = sheet.crop((
            0,
            i * frame_height,
            frame_width,
            (i + 1) * frame_height
        ))

        frame = frame.resize(
            SPRITE_SIZE,
            Image.Resampling.NEAREST
        )

        frames.append(frame)


    animations[name] = Animation(
        frames=frames,
        speed=speed,
        looping=looping,
        loop_time=loop_time,
        next_animation=next_animation,
        weight=weight,
        sound=sound,
        isRare=isRare,
        effect=effect,
        bubble=bubble,
    )

with open(ANIMATION_FILE, "r") as f:
    animation_data = json.load(f)

default = animation_data["default"]


for name, data in animation_data["animations"].items():

    load_animation(
        name=name,
        frame_width=default["frame_width"],
        frame_height=default["frame_height"],
        speed=data["speed"],
        looping=data.get("looping", False),
        loop_time=data.get("loop_time", 0),
        next_animation=data.get("next", "Idle"),
        weight=data.get("weight", 0),
        sound=data.get("sound"),
        isRare=data.get("isRare", False),
        effect=data.get("effect"),
        bubble=data.get("bubble"),
    )

initial_photo = get_sprite_photo(
    current_animation,
    0,
    SPRITE_SIZE[0],
    SPRITE_SIZE[1]
)

sprite_id = canvas.create_image(
    CENTER_X,
    CENTER_Y,
    image=initial_photo,
    anchor="center",
    tags=("draggable",)
)

canvas.tag_raise(hat_canvas_id, sprite_id)
canvas.image = initial_photo

def set_hat_manager(manager):
    global hat_manager

    hat_manager = manager


def get_hat_image(hat_id):
    if hat_id not in hat_images:
        hat = hat_manager.catalog[hat_id]

        with Image.open(hat["path"]) as source:
            image = source.convert("RGBA")

        hat_images[hat_id] = image

    return hat_images[hat_id]



def update_hat(x, y, scale):
    global hat_photo
    global hat_photo_size

    if hat_manager is None or hat_manager.equipped is None:
        canvas.itemconfig(hat_canvas_id, state="hidden")
        return

    # Find the equipped inventory item.
    equipped_item = next(
        (
            item for item in hat_manager.owned
            if item["instance_id"] == hat_manager.equipped
        ),
        None
    )

    if equipped_item is None:
        canvas.itemconfig(hat_canvas_id, state="hidden")
        return

    hat_id = equipped_item["hat_id"]

    if hat_id not in hat_manager.catalog:
        canvas.itemconfig(hat_canvas_id, state="hidden")
        return

    image = get_hat_image(hat_id)

    # Calculate exactly the same display dimensions as the duck.
    width = max(
        1,
        round(SPRITE_SIZE[0] * scale / 4) * 4
    )

    height = max(
        1,
        round(SPRITE_SIZE[1] * scale / 4) * 4
    )

    # Cache the resized image.
    cache_key = (hat_id, width, height)

    if hat_photo_size != cache_key:

        resized_image = image.resize(
            (width, height),
            Image.Resampling.NEAREST
        )

        hat_photo = ImageTk.PhotoImage(
            resized_image,
            master=root
        )

        hat_photo_size = cache_key

        canvas.itemconfig(
            hat_canvas_id,
            image=hat_photo
        )

    default_x, default_y = HAT_DEFAULT_OFFSET

    extra_x, extra_y = HAT_OFFSETS.get(
        hat_id,
        (0, 0)
    )

    offset_x = default_x + extra_x
    offset_y = default_y + extra_y

    scale_x = width / 128
    scale_y = height / 120

    hat_x = x + offset_x * scale_x
    hat_y = y - (height / 2) + offset_y * scale_y

    canvas.coords(
        hat_canvas_id,
        hat_x,
        hat_y
    )

    canvas.itemconfig(
        hat_canvas_id,
        state="normal"
    )

def animate_sprite():

    global current_animation
    global current_frame

    if effect_manager is not None:
        effect_manager.update()

    scale = (
        effect_manager.scale
        if effect_manager is not None
        else 1.0
    )

    try:
        if not canvas.winfo_exists():
            return
        x = canvas.winfo_width() // 2
    except tkinter.TclError:
        return

    x = canvas.winfo_width() // 2

    y = (
        canvas.winfo_height()
        - (SPRITE_SIZE[1] * scale) / 2
    )

    update_hat(x, y, scale)

    canvas.coords(
        sprite_id,
        x,
        y
    )

    animation = animations[current_animation]

    frames = animation.frames

    if not frames:

        root.after(
            animation.speed,
            animate_sprite
        )

        return

    if current_frame >= len(frames):
        current_frame = 0

    frame = frames[current_frame]

    width = max(
        1,
        round(frame.width * scale / 4) * 4
    )

    height = max(
        1,
        round(frame.height * scale / 4) * 4
    )

    photo = get_sprite_photo(
        current_animation,
        current_frame,
        width,
        height
    )

    canvas.itemconfig(
        sprite_id,
        image=photo
    )

    current_frame += 1

    if current_frame >= len(frames):

        if animation.looping:

            elapsed = (
                time.monotonic() - loop_start_time
                if loop_start_time is not None
                else 0
            )

            if elapsed >= animation.current_loop_time:

                finish_current_animation(
                    animation
                )

            else:

                current_frame = 0

        else:

            finish_current_animation(
                animation
            )

    root.after(
        animation.speed,
        animate_sprite
    )

def choose_random_animation():

    if current_animation != "Idle":

        root.after(
            2000,
            choose_random_animation
        )

        return

    dialogue_enabled = (
        app_config is None
        or app_config.get("settings", {}).get(
            "show_dialogue",
            True
        )
    )
    # --------------------------------------------------
    # RARE POOL
    # --------------------------------------------------

    rare_choices = [

        name
        for name, anim in animations.items()
        if anim.isRare

    ]

    if rare_choices and random.random() < RAREANIM_CHANCE:

        animation_name = random.choice(
            rare_choices
        )

    # --------------------------------------------------
    # NORMAL POOL
    # --------------------------------------------------

    else:

        normal_choices = []
        normal_weights = []

        for name, anim in animations.items():

            if not anim.isRare and anim.weight > 0 and (name != "random_dialogue" or dialogue_enabled):

                normal_choices.append(name)
                normal_weights.append(anim.weight)

        if not normal_choices:

            root.after(
                6000,
                choose_random_animation
            )

            return

        animation_name = random.choices(
            normal_choices,
            weights=normal_weights,
            k=1
        )[0]

    play_animation(
        animation_name
    )

    root.after(
        6000,
        choose_random_animation
    )

def play_animation(name):

    global current_animation
    global current_frame
    global loop_start_time

    if name not in animations:

        print(
            f"Warning: animation '{name}' does not exist."
        )

        return

    current_animation = name
    current_frame = 0

    animation = animations[name]

    dialogue_enabled = (
        app_config is None
        or app_config.get("settings", {}).get(
            "show_dialogue",
            True
        )
    )

    if dialogue_enabled and animation.bubble:
        speech_bubble.show_animation_bubble(
            animation.bubble
        )
    else:
        speech_bubble.clear_animation_bubble()

    record_rare_animation(name)

    loop_start_time = time.monotonic()

    if animation.looping:

        loop_time = animation.loop_time

        if isinstance(loop_time, list):

            animation.current_loop_time = random.uniform(
                loop_time[0],
                loop_time[1]
            )

        else:

            animation.current_loop_time = loop_time

    if animation.sound:

        play_sound(
            animation.sound
        )

effect_manager = EffectManager(
    root=root,
    get_current_animation=get_current_animation,
    play_animation=play_animation,
)

def finish_current_animation(animation):

    if animation.effect:

        handled = start_effect(
            animation.effect
        )

        if handled:

            play_animation("Idle")

            return

    play_animation(
        animation.next_animation
    )

def duck_clicked(event):

    if current_animation.startswith("Sleeping"):
        play_animation("Mad_Start")
        return

def is_idle():
    return current_animation == "Idle"
