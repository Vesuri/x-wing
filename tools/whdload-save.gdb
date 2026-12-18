# The registration and concourse route from DOS m06. The host checks the
# Workbench return marker and compares the newly saved pilot against DOS.
source tools/whdload-pilot.gdb
raw_key 0x5f
monitor fields 500
