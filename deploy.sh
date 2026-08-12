#!/bin/bash
set -e
PROJECT_DIR="/var/www/crawler"
LOG_FILE="$PROJECT_DIR/deploy.log"
echo "===== Deploy started: $(date) =====" | tee -a "$LOG_FILE"
cd "$PROJECT_DIR"
source venv/bin/activate
echo "[1/7] Installing dependencies..." | tee -a "$LOG_FILE"
pip install -r requirements.txt >> "$LOG_FILE" 2>&1
echo "[2/7] Making migrations..." | tee -a "$LOG_FILE"
python manage.py makemigrations >> "$LOG_FILE" 2>&1
echo "[3/7] Applying migrations..." | tee -a "$LOG_FILE"
python manage.py migrate >> "$LOG_FILE" 2>&1
echo "[4/7] Collecting static files..." | tee -a "$LOG_FILE"
python manage.py collectstatic --noinput >> "$LOG_FILE" 2>&1
echo "[5/7] Running Django system check..." | tee -a "$LOG_FILE"
python manage.py check >> "$LOG_FILE" 2>&1
echo "[6/7] Validating Nginx config..." | tee -a "$LOG_FILE"
sudo nginx -t >> "$LOG_FILE" 2>&1
echo "[7/7] Restarting Nginx..." | tee -a "$LOG_FILE"
sudo systemctl restart nginx
echo "===== Deploy finished: $(date) =====" | tee -a "$LOG_FILE"
