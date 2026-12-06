#!/bin/sh
# Моніторинг (GD-8): перевіряє /api/health; якщо сервер не відповідає двічі поспіль - перезапускає його.
# Результат видно в журналі: journalctl -u finpulse-healthcheck
URL="${HEALTH_URL:-http://127.0.0.1:8000/api/health}"

check() { curl -fsS --max-time 10 "$URL" >/dev/null 2>&1; }

if check; then
    echo "OK: $URL"
    exit 0
fi
sleep 15
if check; then
    echo "OK після повторної спроби: $URL"
    exit 0
fi
echo "FAIL: $URL не відповідає - перезапуск finpulse.service"
systemctl restart finpulse.service
exit 1
