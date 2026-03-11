FROM python:3.12-alpine
RUN pip install smbus2 bme680 paho-mqtt
COPY run.sh /run.sh
COPY sensor.py /app/sensor.py
RUN chmod +x /run.sh
CMD ["/run.sh"]

