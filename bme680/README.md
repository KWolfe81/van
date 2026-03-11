Ensure /dev/i2c-\* busses are exposed by enabling in device tree and enabling i2c modules:



https://www.abelectronics.co.uk/kb/article/1116/using-i2c-devices-with-home-assistant-on-the-raspberry-pi



-> /boot/config.txt - Add:



&nbsp;	dtparam=i2c\_vc=on

&nbsp;	dtparam=i2c\_arm=on



-> mkdir /boot/CONFIG

-> mkdir /boot/CONFIG/modules

-> echo -e "i2c-dev" | sudo tee -a /boot/CONFIG/modules/rpi-i2c.conf > /dev/null



