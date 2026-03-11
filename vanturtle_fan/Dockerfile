FROM alpine:3.20

# Install Python and dependencies
RUN apk add --no-cache python3 py3-pip i2c-tools \
    && pip3 install --no-cache-dir --break-system-packages smbus2 paho-mqtt

# Copy addon files
WORKDIR /app
COPY vanturtle.py .
COPY main.py .
COPY run.sh /run.sh

RUN chmod +x /run.sh

CMD ["/run.sh"]
