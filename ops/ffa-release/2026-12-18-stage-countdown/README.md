# Countdown to the next stage

The homepage uses the same fresh published event timestamp as its nearest-stage card. It shows days, hours, minutes and seconds in RU/EN. The countdown is absent for unavailable, undated, active and past stages. It never infers match status from time alone.

Deploy: python3 apply.py <arena-static-root> <committed public directory>. Pass --rollback to restore the previous script.
