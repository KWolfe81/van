# VanTurtle Fan Controller — Home Assistant Add-on

This add-on provides Home Assistant support for the **VanTurtle DIY I2C Fan
Controller** — a DIY board designed to control RV/van ventilation fans via
I2C from a Raspberry Pi. It runs inside a privileged HAOS Docker container
to access the I2C bus directly, and exposes all fan controls to Home
Assistant via **MQTT autodiscovery**.

I2C setup instructions are based on the guide by
**[AB Electronics UK](https://www.abelectronics.co.uk/kb/article/1116/using-i2c-devices-with-home-assistant-on-the-raspberry-pi)**.

---

## Requirements

- Home Assistant OS (HAOS)
- Mosquitto broker add-on installed and running (`core-mosquitto`)
- VanTurtle fan controller wired to the I2C bus (default: bus 1, address 0x27)
- MQTT integration enabled in HA
- I2C enabled on HAOS (see below)

---

## Enabling I2C on HAOS

HAOS does not have I2C enabled by default. You must make two changes to the
**hassos-boot** partition of your SD card (the small FAT partition). Mount it
on your computer, make the changes below, then reinsert it into the Pi.

For instructions on mounting the hassos-boot partition on Linux, macOS, or
Windows, see the
[AB Electronics UK guide](https://www.abelectronics.co.uk/kb/article/1116/using-i2c-devices-with-home-assistant-on-the-raspberry-pi).

> **Note:** `i2cdetect` is not available on HAOS. To verify the controller
> is wired correctly, either test it on a standard Raspberry Pi OS install
> first, or simply start the add-on and check the log for a successful
> connection message.

### Change 1 — Edit config.txt

Add these two lines to the **end** of `config.txt` on the hassos-boot
partition:

```
dtparam=i2c_vc=on
dtparam=i2c_arm=on
```

### Change 2 — Create CONFIG/modules/rpi-i2c.conf

Create the folder structure `CONFIG/modules/` on the hassos-boot partition
and add a new file called `rpi-i2c.conf` with the single line:

```
i2c-dev
```

### After reinserting the SD card

HAOS will process the new config on first boot. **A second reboot may be
required** before I2C is fully available.

### Verify I2C is enabled

Once HAOS is back up, open a terminal or connect via SSH and run:

```bash
ls /dev/i2c-*
```

You should see at least one device, e.g. `/dev/i2c-1`. If nothing is listed,
double-check the SD card edits and reboot again.

---

## Installation

### 1. Copy the add-on folder

Place the `vanturtle_fan/` folder into your HA add-ons directory:

```
/addons/vanturtle_fan/
```

The easiest way is via the Samba share add-on or SSH:

```bash
mkdir -p /addons/vanturtle_fan
# Copy all files from this zip into that folder
```

### 2. Install from the add-on store

In Home Assistant:
1. Go to **Settings → Add-ons → Add-on Store**
2. Click the **⋮** menu (top right) → **Check for updates**
3. Find **"VanTurtle Fan Controller"** under Local add-ons
4. Click **Install**

### 3. Configure

Edit the add-on configuration:

**Controller / MQTT settings:**

| Option | Default | Description |
|--------|---------|-------------|
| `i2c_bus` | `1` | I2C bus number (usually 1 on Pi 4/5) |
| `i2c_address` | `39` (0x27) | Decimal I2C address — change if you flipped A0/A1/A2 switches |
| `mqtt_host` | `core-mosquitto` | MQTT broker hostname |
| `mqtt_port` | `1883` | MQTT broker port |
| `mqtt_username` | *(blank)* | MQTT username (if required) |
| `mqtt_password` | *(blank)* | MQTT password (if required) |

**Fan 1:**

| Option | Default | Description |
|--------|---------|-------------|
| `fan1_enabled` | `true` | Enable Fan 1 |
| `fan1_name` | `Fan 1` | Name shown in Home Assistant |
| `fan1_type` | `rj45` | `rj45` or `rj11` — matches the cable type on port 1 |

**Fan 2:**

| Option | Default | Description |
|--------|---------|-------------|
| `fan2_enabled` | `false` | Enable Fan 2 |
| `fan2_name` | `Fan 2` | Name shown in Home Assistant |
| `fan2_type` | `rj11` | `rj45` or `rj11` — matches the cable type on port 2 |

Each fan port is independent — Fan 1 and Fan 2 can be different types. At least one fan must be enabled or the add-on will not start.

**Example config (one RJ45 roof fan + one RJ11 side fan):**
```yaml
i2c_bus: 1
i2c_address: 39
mqtt_host: core-mosquitto
mqtt_port: 1883
mqtt_username: ""
mqtt_password: ""
fan1_enabled: true
fan1_name: "Roof Fan"
fan1_type: rj45
fan2_enabled: true
fan2_name: "Side Fan"
fan2_type: rj11
```

### 4. Start the add-on

Click **Start**. Check the **Log** tab — you should see:
```
Controller connected successfully.
Connected to MQTT broker at core-mosquitto:1883
Published fan discovery: Roof Fan (RJ45)
Published fan discovery: Side Fan (RJ11)
...
VanTurtle add-on running. Waiting for commands.
```

Home Assistant will automatically discover the entities within a few seconds.

---

## Entities created

### RJ45 fan (per enabled fan)
| Entity | Type | Description |
|--------|------|-------------|
| `fan.<name>` | Fan | On/Off control |
| `button.<name>_faster` | Button | Increase speed |
| `button.<name>_slower` | Button | Decrease speed |
| `button.<name>_reverse` | Button | Toggle In/Out airflow direction |
| `button.<name>_auto` | Button | Toggle Auto (thermostat) mode |
| `button.<name>_beep` | Button | Beep the fan (no config change) |
| `button.<name>_reset` | Button | Force fan off (Auto + Off) |
| `binary_sensor.<name>_auto_hold` | Binary sensor | Auto Hold LED state (polls every 5s) |

### RJ11 fan (per enabled fan)
| Entity | Type | Description |
|--------|------|-------------|
| `fan.<name>` | Fan | On/Off control |
| `button.<name>_speed_cycle` | Button | Turn on / cycle through 4 speeds |
| `button.<name>_open_lid` | Button | Open lid |
| `button.<name>_close_lid` | Button | Close lid |

---

## I2C address reference

Default address is **0x27 (decimal: 39)**. If you have changed the A0/A1/A2
switches on the controller board, use this table:

| A2 | A1 | A0 | Address (hex) | Address (decimal) |
|----|----|----|---------------|-------------------|
| 1  | 1  | 1  | 0x27          | 39 ← default      |
| 1  | 1  | 0  | 0x26          | 38                |
| 1  | 0  | 1  | 0x25          | 37                |
| 1  | 0  | 0  | 0x24          | 36                |
| 0  | 1  | 1  | 0x23          | 35                |
| 0  | 1  | 0  | 0x22          | 34                |
| 0  | 0  | 1  | 0x21          | 33                |
| 0  | 0  | 0  | 0x20          | 32                |

---

## Troubleshooting

**"Failed to connect to controller"** — Confirm I2C was enabled correctly
(see above) and the Pi has been rebooted twice since the SD card edits.
Check the wiring between the Pi GPIO header and the VanTurtle controller.

**Entities not appearing in HA** — Make sure the MQTT integration is set up
in HA (Settings → Devices & Services → MQTT) and that the Mosquitto add-on
is running.

**Fan state out of sync** — The controller has no readable on/off state, so
HA tracks it in memory. If the add-on restarts, it assumes all fans are OFF.
Use the **Reset (Force Off)** button (RJ45) or simply toggle off via the fan
entity to re-sync.

---

## Credits

**VanTurtle** — DIY controller hardware, Python library, and project documentation.
The VanTurtle DIY Fan Controller board and `vanturtle.py` library that this add-on
is built on are designed and maintained by VanTurtle.
Website: [https://vanturtle.com](https://vanturtle.com)

**AB Electronics UK** — I2C on HAOS setup guide.
The instructions in this README for enabling I2C on Home Assistant OS are based on
their guide: [Using I2C Devices on the Raspberry Pi with Home Assistant](https://www.abelectronics.co.uk/kb/article/1116/using-i2c-devices-with-home-assistant-on-the-raspberry-pi)
Website: [https://www.abelectronics.co.uk](https://www.abelectronics.co.uk)
