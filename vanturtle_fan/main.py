"""
VanTurtle Fan Controller - Home Assistant Add-on

Each fan port on the controller board can be independently wired to either
an RJ45 or RJ11 fan. Fan type is configured per-fan.

One VanTurtle_RJ45 controller instance handles the I2C chip (it inherits
all base press() functionality). RJ11 fans use pin numbers directly via
press() since the chip is identical — only the remote-end wiring differs.
"""

import json
import logging
import signal
import sys
import time
import threading
import types

import paho.mqtt.client as mqtt

# ---------------------------------------------------------------------------
# smbus2 -> smbus alias so vanturtle.py works unmodified
# ---------------------------------------------------------------------------
try:
    import smbus2
    fake_smbus = types.ModuleType("smbus")
    fake_smbus.SMBus = smbus2.SMBus
    sys.modules["smbus"] = fake_smbus
except ImportError:
    pass

from vanturtle import VanTurtle_RJ45

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("vanturtle")

# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------
OPTIONS_PATH = "/data/options.json"

def load_options() -> dict:
    try:
        with open(OPTIONS_PATH) as f:
            opts = json.load(f)
        log.info("Loaded options: %s", json.dumps(opts, indent=2))
        return opts
    except Exception as e:
        log.error("Failed to load options: %s", e)
        sys.exit(1)

# ---------------------------------------------------------------------------
# Button definitions per fan type
# Each entry: (key, label, icon, action_fn(controller, fan_number))
# ---------------------------------------------------------------------------

RJ45_BUTTONS = [
    ("faster",  "Faster",            "fan-plus",        lambda c, f: c.faster(f)),
    ("slower",  "Slower",            "fan-minus",       lambda c, f: c.slower(f)),
    ("reverse", "Reverse (In/Out)",  "swap-horizontal", lambda c, f: c.reverse(f)),
    ("auto",    "Auto",              "fan-auto",        lambda c, f: c.auto(f)),
    ("beep",    "Beep",              "bell-outline",    lambda c, f: c.beep(f)),
    ("reset",   "Reset (Force Off)", "fan-off",         lambda c, f: c.reset(f)),
]

# RJ11 pin mappings (same I2C chip, different cable wiring)
# on/cycle=pin3, close=pin4, open=pin5, off=pin6
RJ11_BUTTONS = [
    ("speed_cycle", "Speed Up / Cycle", "fan-plus",      lambda c, f: c.press(f, 3)),
    ("close_lid",   "Close Lid",        "window-closed", lambda c, f: c.press(f, 4)),
    ("open_lid",    "Open Lid",         "window-open",   lambda c, f: c.press(f, 5)),
]

# ---------------------------------------------------------------------------
# MQTT helpers
# ---------------------------------------------------------------------------
DISCOVERY_PREFIX = "homeassistant"
ADDON_ID = "vanturtle_fan"


def device_payload(opts: dict) -> dict:
    return {
        "identifiers": [f"{ADDON_ID}_{opts['i2c_address']}"],
        "name": "VanTurtle Fan Controller",
        "manufacturer": "VanTurtle",
        "model": "Fan Controller",
        "sw_version": "1.0.0",
    }


def uid(opts, fan_number, suffix):
    return f"{ADDON_ID}_{opts['i2c_address']}_fan{fan_number}_{suffix}"


def obj_id(fan_name, suffix):
    return f"{fan_name.lower().replace(' ', '_')}_{suffix}"


def publish_fan_discovery(client, opts, fan_cfg):
    fn   = fan_cfg["fan_number"]
    name = fan_cfg["fan_name"]
    oid  = obj_id(name, "fan")
    payload = {
        "name": name,
        "unique_id": uid(opts, fn, "fan"),
        "object_id": oid,
        "state_topic":   f"{ADDON_ID}/fan{fn}/state",
        "command_topic": f"{ADDON_ID}/fan{fn}/command",
        "payload_on": "ON",
        "payload_off": "OFF",
        "optimistic": False,
        "device": device_payload(opts),
    }
    client.publish(f"{DISCOVERY_PREFIX}/fan/{ADDON_ID}/{oid}/config",
                   json.dumps(payload), retain=True)
    log.info("Published fan discovery: %s (%s)", name, fan_cfg["fan_type"].upper())


def publish_button_discovery(client, opts, fan_cfg, key, label, icon):
    fn   = fan_cfg["fan_number"]
    name = fan_cfg["fan_name"]
    oid  = obj_id(name, key)
    payload = {
        "name": f"{name} {label}",
        "unique_id": uid(opts, fn, key),
        "object_id": oid,
        "command_topic": f"{ADDON_ID}/fan{fn}/button/{key}",
        "payload_press": "PRESS",
        "icon": f"mdi:{icon}",
        "device": device_payload(opts),
    }
    client.publish(f"{DISCOVERY_PREFIX}/button/{ADDON_ID}/{oid}/config",
                   json.dumps(payload), retain=True)
    log.info("Published button: %s %s", name, label)


def publish_autohold_discovery(client, opts, fan_cfg):
    """RJ45 only — Auto Hold LED binary sensor."""
    fn   = fan_cfg["fan_number"]
    name = fan_cfg["fan_name"]
    oid  = obj_id(name, "autohold")
    payload = {
        "name": f"{name} Auto Hold",
        "unique_id": uid(opts, fn, "autohold"),
        "object_id": oid,
        "state_topic": f"{ADDON_ID}/fan{fn}/autohold",
        "payload_on": "ON",
        "payload_off": "OFF",
        "icon": "mdi:fan-auto",
        "device": device_payload(opts),
    }
    client.publish(f"{DISCOVERY_PREFIX}/binary_sensor/{ADDON_ID}/{oid}/config",
                   json.dumps(payload), retain=True)
    log.info("Published autohold sensor: %s", name)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    opts    = load_options()
    bus     = opts["i2c_bus"]
    address = opts["i2c_address"]

    # Build fan list from flat fan1/fan2 options
    fans = []
    for fn, prefix in ((1, "fan1"), (2, "fan2")):
        if opts.get(f"{prefix}_enabled", False):
            fans.append({
                "fan_number": fn,
                "fan_name":   opts.get(f"{prefix}_name", f"Fan {fn}"),
                "fan_type":   opts.get(f"{prefix}_type", "rj45"),
            })

    if not fans:
        log.error("No fans enabled — enable at least one fan in the add-on configuration.")
        sys.exit(1)

    for fc in fans:
        if fc["fan_type"] not in ("rj45", "rj11"):
            log.error("Invalid fan_type '%s' for fan %s", fc["fan_type"], fc["fan_number"])
            sys.exit(1)

    # ------------------------------------------------------------------
    # Single VanTurtle_RJ45 instance owns the I2C chip.
    # Both fan types share the same controller board and I2C address;
    # the fan_type only determines which pins/methods we call per port.
    # ------------------------------------------------------------------
    log.info("Connecting to VanTurtle controller at I2C bus %d address 0x%02X", bus, address)
    try:
        controller = VanTurtle_RJ45(bus=bus, address=address, no_blink=False)
        log.info("Controller connected.")
    except Exception as e:
        log.error("Failed to connect: %s", e)
        sys.exit(1)

    # In-memory on/off state — controller has no readable power state
    fan_states = {fc["fan_number"]: False for fc in fans}

    # Per-fan button list
    fan_buttons = {
        fc["fan_number"]: (RJ45_BUTTONS if fc["fan_type"] == "rj45" else RJ11_BUTTONS)
        for fc in fans
    }

    # ------------------------------------------------------------------
    # MQTT
    # ------------------------------------------------------------------
    mqtt_host = opts["mqtt_host"]
    mqtt_port = opts["mqtt_port"]
    mqtt_user = opts.get("mqtt_username", "")
    mqtt_pass = opts.get("mqtt_password", "")

    client = mqtt.Client(client_id=ADDON_ID, clean_session=True)
    if mqtt_user:
        client.username_pw_set(mqtt_user, mqtt_pass)

    connected_event = threading.Event()

    def on_connect(c, userdata, flags, rc):
        if rc != 0:
            log.error("MQTT connect failed, rc=%d", rc)
            return
        log.info("Connected to MQTT at %s:%d", mqtt_host, mqtt_port)
        connected_event.set()
        for fc in fans:
            fn = fc["fan_number"]
            c.subscribe(f"{ADDON_ID}/fan{fn}/command")
            for key, _, _, _ in fan_buttons[fn]:
                c.subscribe(f"{ADDON_ID}/fan{fn}/button/{key}")
        log.info("Subscribed to all command topics.")

    def on_message(c, userdata, msg):
        topic   = msg.topic
        payload = msg.payload.decode().strip()
        log.debug("MQTT rx: %s = %s", topic, payload)

        for fc in fans:
            fn    = fc["fan_number"]
            ftype = fc["fan_type"]

            # Fan on/off command
            if topic == f"{ADDON_ID}/fan{fn}/command":
                if payload == "ON" and not fan_states[fn]:
                    log.info("Turning fan %d ON (%s)", fn, ftype.upper())
                    if ftype == "rj45":
                        controller.onoff(fn)
                    else:
                        controller.press(fn, 3)   # RJ11 on = pin 3
                    fan_states[fn] = True
                    c.publish(f"{ADDON_ID}/fan{fn}/state", "ON", retain=True)

                elif payload == "OFF" and fan_states[fn]:
                    log.info("Turning fan %d OFF (%s)", fn, ftype.upper())
                    if ftype == "rj45":
                        controller.reset(fn)      # auto + off = guaranteed off
                    else:
                        controller.press(fn, 6)   # RJ11 off = pin 6
                    fan_states[fn] = False
                    c.publish(f"{ADDON_ID}/fan{fn}/state", "OFF", retain=True)
                return

            # Button commands
            for key, label, _, action_fn in fan_buttons[fn]:
                if topic == f"{ADDON_ID}/fan{fn}/button/{key}" and payload == "PRESS":
                    log.info("Button: fan %d %s -> %s", fn, ftype.upper(), label)
                    try:
                        action_fn(controller, fn)
                        if key == "reset":
                            fan_states[fn] = False
                            c.publish(f"{ADDON_ID}/fan{fn}/state", "OFF", retain=True)
                    except Exception as e:
                        log.error("Button action failed (%s): %s", key, e)
                    return

    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(mqtt_host, mqtt_port, keepalive=60)
    except Exception as e:
        log.error("Could not connect to MQTT broker: %s", e)
        sys.exit(1)

    client.loop_start()

    if not connected_event.wait(timeout=15):
        log.error("Timed out waiting for MQTT connection.")
        sys.exit(1)

    # ------------------------------------------------------------------
    # Publish autodiscovery
    # ------------------------------------------------------------------
    for fc in fans:
        publish_fan_discovery(client, opts, fc)
        for key, label, icon, _ in fan_buttons[fc["fan_number"]]:
            publish_button_discovery(client, opts, fc, key, label, icon)
        if fc["fan_type"] == "rj45":
            publish_autohold_discovery(client, opts, fc)

    # Initial states
    for fc in fans:
        fn = fc["fan_number"]
        client.publish(f"{ADDON_ID}/fan{fn}/state", "OFF", retain=True)
        if fc["fan_type"] == "rj45":
            client.publish(f"{ADDON_ID}/fan{fn}/autohold", "OFF", retain=True)

    # ------------------------------------------------------------------
    # Poll loop — reads RJ45 Auto Hold LED state every 5s
    # ------------------------------------------------------------------
    rj45_fans = [fc for fc in fans if fc["fan_type"] == "rj45"]

    def poll_loop():
        while True:
            time.sleep(5)
            for fc in rj45_fans:
                fn = fc["fan_number"]
                try:
                    state = controller.is_autohold(fn)
                    client.publish(f"{ADDON_ID}/fan{fn}/autohold",
                                   "ON" if state else "OFF", retain=True)
                except Exception as e:
                    log.warning("Failed to read autohold fan %d: %s", fn, e)

    if rj45_fans:
        threading.Thread(target=poll_loop, daemon=True).start()

    # ------------------------------------------------------------------
    # Graceful shutdown
    # ------------------------------------------------------------------
    def shutdown(signum, frame):
        log.info("Shutting down...")
        client.loop_stop()
        client.disconnect()
        sys.exit(0)

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    log.info("VanTurtle add-on running. Waiting for commands...")
    signal.pause()


if __name__ == "__main__":
    main()
