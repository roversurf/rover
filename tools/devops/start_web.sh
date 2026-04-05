#!/bin/sh

cd /home/user/rover/web || exit 1

LOG_FILE="../logs/web.log"

if [ -s "$LOG_FILE" ]; then
    TIMESTAMP=$(date +"%Y-%m-%d_%H-%M-%S")
    gzip -c "$LOG_FILE" > "../logs/web.${TIMESTAMP}.log.gz"
    > "$LOG_FILE"
fi

exec /usr/local/bin/npm start >> "$LOG_FILE" 2>&1
