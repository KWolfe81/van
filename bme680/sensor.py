import bme680
import paho.mqtt.client as mqtt
import json, time

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Connected to MQTT broker")
    else:
        print(f"Failed to connect, reason code: {reason_code}")

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.username_pw_set("kevin", "letmein")
client.connect("homeassistant.local", 1883)
client.loop_start()

sensor = bme680.BME680(i2c_addr=0x77)
sensor.set_humidity_oversample(bme680.OS_2X)
sensor.set_pressure_oversample(bme680.OS_4X)
sensor.set_temperature_oversample(bme680.OS_8X)
sensor.set_filter(bme680.FILTER_SIZE_3)
sensor.set_gas_status(bme680.ENABLE_GAS_MEAS)
sensor.set_gas_heater_temperature(320)
sensor.set_gas_heater_duration(150)
sensor.select_gas_heater_profile(0)

sensors = {
    "temperature": ("°C", "temperature"),
    "humidity": ("%", "humidity"),
    "pressure": ("hPa", "pressure"),
    "gas": ("Ω", None),
}

for name, (unit, device_class) in sensors.items():
    payload = {
        "name": f"BME680 {name.title()}",
        "state_topic": f"bme680/{name}",
        "unit_of_measurement": unit,
        "unique_id": f"bme680_{name}",
        "device": {
            "identifiers": ["bme680"],
            "name": "BME680 Sensor",
            "model": "BME680",
            "manufacturer": "Bosch"
        }
    }
    if device_class:
        payload["device_class"] = device_class
    client.publish(f"homeassistant/sensor/bme680_{name}/config", json.dumps(payload), retain=True)
    print(f"Published discovery for {name}")

while True:
    if sensor.get_sensor_data():
        client.publish("bme680/temperature", round(sensor.data.temperature, 2))
        client.publish("bme680/humidity", round(sensor.data.humidity, 2))
        client.publish("bme680/pressure", round(sensor.data.pressure, 2))
        if sensor.data.heat_stable:
            client.publish("bme680/gas", sensor.data.gas_resistance)
            print(f"Gas resistance: {sensor.data.gas_resistance}")
        print(f"Temp: {sensor.data.temperature} | Humidity: {sensor.data.humidity} | Pressure: {sensor.data.pressure}")
    time.sleep(30)
