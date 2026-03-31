"""
Bot del Clima - Buenos Aires
=============================
Manda un mensaje de Telegram todos los días a las 10:30am (hora Argentina)
con el clima del día y recomendación de ropa generada por IA.

HOSTING: Railway (railway.app)
"""

import requests
import json
import logging
import anthropic
from datetime import datetime
import schedule
import time
import pytz

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

TELEGRAM_TOKEN   = "8727309087:AAEWenq1sZ0A7cHSK30CUUtwZUe51rPHa4o"
TELEGRAM_CHAT_ID = "6359768738"
ANTHROPIC_API_KEY = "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"

# Buenos Aires
LAT = -34.6037
LON = -58.3816
TIMEZONE = "America/Argentina/Buenos_Aires"

# Hora de envío
SEND_HOUR   = 10
SEND_MINUTE = 30

# ─────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# TELEGRAM
# ─────────────────────────────────────────────

def send_telegram(message: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
    }
    try:
        r = requests.post(url, json=payload, timeout=10)
        if r.status_code != 200:
            log.error(f"Error Telegram: {r.text}")
        else:
            log.info("Telegram enviado ✓")
    except Exception as e:
        log.error(f"Error enviando Telegram: {e}")

# ─────────────────────────────────────────────
# CLIMA — Open-Meteo (gratis, sin API key)
# ─────────────────────────────────────────────

def get_weather():
    """Obtiene el clima de hoy para Buenos Aires."""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": LAT,
        "longitude": LON,
        "daily": ["temperature_2m_max", "temperature_2m_min", "precipitation_sum", "precipitation_probability_max"],
        "current": ["temperature_2m", "relative_humidity_2m", "weather_code"],
        "timezone": TIMEZONE,
        "forecast_days": 1
    }
    try:
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        log.error(f"Error obteniendo clima: {e}")
        return None

def parse_weather(data: dict) -> dict:
    """Extrae los datos relevantes del clima."""
    daily   = data.get("daily", {})
    current = data.get("current", {})

    temp_max    = daily.get("temperature_2m_max", [None])[0]
    temp_min    = daily.get("temperature_2m_min", [None])[0]
    precip      = daily.get("precipitation_sum", [0])[0] or 0
    precip_prob = daily.get("precipitation_probability_max", [0])[0] or 0
    temp_now    = current.get("temperature_2m")
    humidity    = current.get("relative_humidity_2m")

    return {
        "temp_max": temp_max,
        "temp_min": temp_min,
        "temp_now": temp_now,
        "precip_mm": precip,
        "precip_prob": precip_prob,
        "humidity": humidity,
        "va_a_llover": precip_prob > 40 or precip > 1,
    }

# ─────────────────────────────────────────────
# IA — Recomendación de ropa con Claude
# ─────────────────────────────────────────────

def get_clothing_recommendation(weather: dict) -> str:
    """Genera una recomendación de ropa con Claude."""
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    lluvia_texto = f"con {weather['precip_prob']}% de probabilidad de lluvia" if weather["va_a_llover"] else "sin lluvia"

    prompt = (
        f"El clima hoy en Buenos Aires es: "
        f"temperatura mínima {weather['temp_min']}°C, máxima {weather['temp_max']}°C, "
        f"temperatura actual {weather['temp_now']}°C, {lluvia_texto}. "
        f"Dime en 2-3 oraciones cortas y directas qué ropa recomendás usar hoy. "
        f"Sé específico (ej: remera, campera liviana, paraguas). "
        f"No uses markdown ni listas, solo texto plano."
    )

    try:
        message = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=150,
            messages=[{"role": "user", "content": prompt}]
        )
        return message.content[0].text.strip()
    except Exception as e:
        log.error(f"Error con Claude API: {e}")
        return "No se pudo generar recomendación de ropa hoy."

# ─────────────────────────────────────────────
# ARMAR Y ENVIAR MENSAJE
# ─────────────────────────────────────────────

def send_daily_weather():
    """Función principal: obtiene clima, genera recomendación y envía."""
    log.info("Preparando reporte de clima...")

    data = get_weather()
    if not data:
        send_telegram("❌ No se pudo obtener el clima hoy. Intentá revisar manualmente.")
        return

    w = parse_weather(data)
    ropa = get_clothing_recommendation(w)

    lluvia_emoji = "🌧️" if w["va_a_llover"] else "☀️"
    lluvia_texto = f"💧 Lluvia: {w['precip_prob']}% de probabilidad" if w["va_a_llover"] else "☀️ Sin lluvia"

    hoy = datetime.now(pytz.timezone(TIMEZONE)).strftime("%A %d de %B")

    mensaje = (
        f"🌤️ <b>Clima en Buenos Aires — {hoy}</b>\n\n"
        f"🌡️ Máxima: <b>{w['temp_max']}°C</b> · Mínima: <b>{w['temp_min']}°C</b>\n"
        f"🌡️ Ahora: <b>{w['temp_now']}°C</b>\n"
        f"{lluvia_texto}\n\n"
        f"👕 <b>Qué ponerse:</b>\n{ropa}"
    )

    send_telegram(mensaje)
    log.info("Reporte enviado ✓")

# ─────────────────────────────────────────────
# SCHEDULER
# ─────────────────────────────────────────────

def run():
    log.info("Bot del clima iniciado")
    log.info(f"Enviando reporte todos los días a las {SEND_HOUR:02d}:{SEND_MINUTE:02d} (Buenos Aires)")

    # Programar envío diario
    schedule.every().day.at(f"{SEND_HOUR:02d}:{SEND_MINUTE:02d}").do(send_daily_weather)

    # Enviar uno inmediatamente al arrancar (para verificar que funciona)
    log.info("Enviando reporte de prueba inicial...")
    send_daily_weather()

    # Loop
    while True:
        schedule.run_pending()
        time.sleep(30)

if __name__ == "__main__":
    run()
