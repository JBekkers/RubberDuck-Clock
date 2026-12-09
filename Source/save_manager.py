
import json
import math
import os
import time
from datetime import datetime
from tkinter import filedialog, messagebox

from Source.Config.paths import CONFIG_DIR
from Source.Config.stats import DEFAULT_STATS, STATS_FILE


SAVE_VERSION = 2
MAX_SAVE_SIZE = 2 * 1024 * 1024


def validate_stats(stats):
    if not isinstance(stats, dict):
        raise ValueError("Statistics data is invalid.")

    if set(stats) != set(DEFAULT_STATS):
        raise ValueError("Statistics data is incomplete.")

    integer_fields = (
        "session_count",
        "rare_animations_seen",
        "total_hats_collected",
        "hats_exchanged",
    )

    for key in integer_fields:
        value = stats[key]

        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"Invalid statistics value: {key}")

    uptime = stats["total_uptime"]

    if (
        not isinstance(uptime, (int, float))
        or isinstance(uptime, bool)
        or not math.isfinite(uptime)
        or uptime < 0
    ):
        raise ValueError("Invalid total uptime.")

    discovered = stats["rare_animations_discovered"]

    if (
        not isinstance(discovered, list)
        or any(not isinstance(name, str) or not name.strip() for name in discovered)
    ):
        raise ValueError("Invalid discovered animations.")

    counts = stats["rare_animation_counts"]

    if not isinstance(counts, dict):
        raise ValueError("Invalid animation counts.")

    for name, count in counts.items():
        if (
            not isinstance(name, str)
            or not name.strip()
            or not isinstance(count, int)
            or isinstance(count, bool)
            or count < 0
        ):
            raise ValueError("Invalid animation count.")


def validate_save(data, hat_manager):
    if not isinstance(data, dict):
        raise ValueError("This is not a valid Duck Clock save file.")

    required_fields = {
        "format_version",
        "exported_at",
        "stats",
        "owned",
        "equipped",
        "drop_cooldown",
    }

    if set(data) != required_fields:
        raise ValueError("The save file is incomplete or unsupported.")

    if (
        not isinstance(data["format_version"], int)
        or isinstance(data["format_version"], bool)
        or data["format_version"] != SAVE_VERSION
    ):
        raise ValueError("This save file uses an unsupported format.")

    if not isinstance(data["exported_at"], str) or not data["exported_at"].strip():
        raise ValueError("The save file is missing its export date.")

    drop_cooldown = data["drop_cooldown"]

    if (
        not isinstance(drop_cooldown, int)
        or isinstance(drop_cooldown, bool)
        or not 0 <= drop_cooldown <= 20 * 60
    ):
        raise ValueError("The hat drop cooldown is invalid.")

    validate_stats(data["stats"])

    owned = data["owned"]

    if not isinstance(owned, list):
        raise ValueError("The hat collection is invalid.")

    instance_ids = set()

    for item in owned:
        if not isinstance(item, dict) or set(item) != {"instance_id", "hat_id"}:
            raise ValueError("A hat entry is invalid.")

        instance_id = item["instance_id"]
        hat_id = item["hat_id"]

        if (
            not isinstance(instance_id, str)
            or not instance_id.strip()
            or instance_id in instance_ids
        ):
            raise ValueError("The save contains an invalid or repeated hat.")

        if not isinstance(hat_id, str) or hat_id not in hat_manager.catalog:
            raise ValueError(f"The save contains an unknown hat: {hat_id}")

        instance_ids.add(instance_id)

    equipped = data["equipped"]

    if equipped is not None and (
        not isinstance(equipped, str) or equipped not in instance_ids
    ):
        raise ValueError("The equipped hat is not in the collection.")

    if not owned and not any(data["stats"].values()):
        raise ValueError("This save file contains no progress.")

    return data


def make_save_data(stats, hat_manager):
    save_stats = {
        key: stats.get(key)
        for key in DEFAULT_STATS
    }

    cooldown = max(
        0,
        int(hat_manager.next_drop_at - time.time())
    )

    data = {
        "format_version": SAVE_VERSION,
        "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "stats": save_stats,
        "owned": [
            {
                "instance_id": item["instance_id"],
                "hat_id": item["hat_id"],
            }
            for item in hat_manager.owned
        ],
        "equipped": hat_manager.equipped,
        "drop_cooldown": cooldown,
    }

    return validate_save(data, hat_manager)


def save_json(path, data):
    temp_path = path + ".tmp"

    try:
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_path, path)

    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)

        raise


def export_save(stats, hat_manager, parent):
    try:
        data = make_save_data(stats, hat_manager)

    except (ValueError, KeyError, TypeError, OverflowError) as error:
        messagebox.showerror(
            "Export Failed",
            f"Unable to prepare your save file.\n\n{error}",
            parent=parent,
        )
        return

    path = filedialog.asksaveasfilename(
        parent=parent,
        title="Export Duck Clock Save",
        defaultextension=".ducksave",
        filetypes=[("Duck Clock Save", "*.ducksave")],
        initialfile="DuckClock_Save.ducksave",
    )

    if not path:
        return

    protected_paths = {
        os.path.normcase(os.path.abspath(STATS_FILE)),
        os.path.normcase(os.path.abspath(hat_manager.inventory_file)),
    }

    if os.path.normcase(os.path.abspath(path)) in protected_paths:
        messagebox.showerror(
            "Export Failed",
            "You cannot overwrite Duck Clock's local data files.",
            parent=parent,
        )
        return

    try:
        save_json(path, data)

        messagebox.showinfo(
            "Export Complete",
            "Your progress has been exported successfully.",
            parent=parent,
        )

    except (OSError, TypeError, ValueError) as error:
        messagebox.showerror(
            "Export Failed",
            f"Your save could not be exported.\n\n{error}",
            parent=parent,
        )


def read_save(path, hat_manager):
    with open(path, "rb") as file:
        raw_data = file.read(MAX_SAVE_SIZE + 1)

    if not raw_data or len(raw_data) > MAX_SAVE_SIZE:
        raise ValueError("The selected save file is empty or too large.")

    data = json.loads(raw_data.decode("utf-8"))

    return validate_save(data, hat_manager)


def create_backup(stats, hat_manager):
    data = make_save_data(stats, hat_manager)

    backup_folder = os.path.join(CONFIG_DIR, "Backups")
    os.makedirs(backup_folder, exist_ok=True)

    backup_name = datetime.now().strftime(
        "Before Import - %Y-%m-%d %H-%M-%S-%f.ducksave"
    )

    backup_path = os.path.join(backup_folder, backup_name)

    save_json(backup_path, data)

    read_save(backup_path, hat_manager)

    return backup_path


def restore_file(path, old_data):
    if old_data is None:
        if os.path.exists(path):
            os.remove(path)
        return

    restore_path = path + ".restore"

    try:
        with open(restore_path, "wb") as file:
            file.write(old_data)
            file.flush()
            os.fsync(file.fileno())

        os.replace(restore_path, path)

    except Exception:
        if os.path.exists(restore_path):
            os.remove(restore_path)

        raise


def import_save(stats, hat_manager, parent):
    path = filedialog.askopenfilename(
        parent=parent,
        title="Import Duck Clock Save",
        filetypes=[("Duck Clock Save", "*.ducksave")],
    )

    if not path:
        return

    try:
        data = read_save(path, hat_manager)

    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        ValueError,
        TypeError,
        RecursionError,
    ) as error:
        messagebox.showerror(
            "Import Failed",
            f"The selected save file could not be imported.\n\n{error}",
            parent=parent,
        )
        return

    confirmed = messagebox.askyesno(
        "Confirm Import",
        "This will replace your current statistics and hat collection.\n\n"
        "A backup of your current progress will be created first.\n"
        "Your settings will not be changed.\n\n"
        "Do you want to continue?",
        parent=parent,
    )

    if not confirmed:
        return

    stats_path = STATS_FILE
    inventory_path = hat_manager.inventory_file
    backup_path = None

    old_stats = None
    old_inventory = None
    stats_replaced = False
    inventory_replaced = False

    stats_temp = stats_path + ".tmp"
    inventory_temp = inventory_path + ".tmp"

    try:
        if hat_manager.owned or any(stats.get(key, 0) for key in DEFAULT_STATS):
            backup_path = create_backup(stats, hat_manager)

        if os.path.exists(stats_path):
            with open(stats_path, "rb") as file:
                old_stats = file.read()

        if os.path.exists(inventory_path):
            with open(inventory_path, "rb") as file:
                old_inventory = file.read()

        new_stats = dict(data["stats"])

        new_inventory = {
            "version": 2,
            "owned": data["owned"],
            "equipped": data["equipped"],
            "next_drop_at": time.time() + data["drop_cooldown"],
        }

        os.makedirs(os.path.dirname(stats_path), exist_ok=True)
        os.makedirs(os.path.dirname(inventory_path), exist_ok=True)

        with open(stats_temp, "w", encoding="utf-8") as file:
            json.dump(new_stats, file, indent=4, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())

        with open(inventory_temp, "w", encoding="utf-8") as file:
            json.dump(new_inventory, file, indent=2, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())

        os.replace(stats_temp, stats_path)
        stats_replaced = True

        os.replace(inventory_temp, inventory_path)
        inventory_replaced = True

        stats.clear()
        stats.update(new_stats)

        hat_manager.owned = [
            dict(item)
            for item in data["owned"]
        ]

        hat_manager.equipped = data["equipped"]
        hat_manager.next_drop_at = new_inventory["next_drop_at"]

        used_numbers = []

        for item in hat_manager.owned:
            instance_id = item["instance_id"]

            if instance_id.startswith("hat_"):
                suffix = instance_id[4:]

                if suffix.isdigit():
                    used_numbers.append(int(suffix))

        hat_manager._next_instance_id = max(used_numbers, default=0) + 1

        hat_manager.notify_inventory_changed()

    except Exception as error:
        rollback_errors = []

        for temp_path in (stats_temp, inventory_temp):
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError as cleanup_error:
                    rollback_errors.append(str(cleanup_error))

        if stats_replaced:
            try:
                restore_file(stats_path, old_stats)
            except OSError as restore_error:
                rollback_errors.append(
                    f"Could not restore statistics: {restore_error}"
                )

        if inventory_replaced:
            try:
                restore_file(inventory_path, old_inventory)
            except OSError as restore_error:
                rollback_errors.append(
                    f"Could not restore inventory: {restore_error}"
                )

        message = (
            "Your progress could not be imported.\n\n"
            "Your previous progress backup has been kept."
            if backup_path else
            "Your progress could not be imported."
        )

        if backup_path:
            message += f"\n\nBackup location:\n{backup_path}"

        message += f"\n\nDetails: {error}"

        if rollback_errors:
            message += (
                "\n\nSome files could not be restored. "
                "Do not close or restart the application until you have "
                "checked your backup."
                "\n\n"
                + "\n".join(rollback_errors)
            )

        messagebox.showerror(
            "Import Failed",
            message,
            parent=parent,
        )
        return

    backup_message = (
        f"\n\nA backup is saved in:\n{backup_path}"
        if backup_path else ""
    )

    messagebox.showinfo(
        "Import Complete",
        "Your progress has been imported successfully."
        f"{backup_message}",
        parent=parent,
    )
