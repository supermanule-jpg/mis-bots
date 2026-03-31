"""
Bot de Noticias - Argentina
============================
Manda un resumen de las 5 noticias más importantes de Argentina
todos los días a las 10:30am (hora Argentina) via Telegram.

Fuentes: Infobae, La Nación, Clarín (RSS feeds)
IA: Claude resume y prioriza las noticias
"""

import requests
import time
import logging
import schedule
import pytz
import xml.etree.ElementTree as ET
import anthropic
from datetime import datetime

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

TELEGRAM_TOKEN    = "8727309087:AAEWenq1sZ0A7cHSK30CUUtwZUe51rPHa4o"
TELEGRAM_CHAT_ID  = "6359768738"
ANTHROPIC_API_KEY = "TU_API_KEY_AQUI"  # Reemplazá con tu nuevo API key

TIMEZONE    = "America/Argentina/Buenos_Aires"
SEND_HOUR   = 10
SEND_MINUTE = 35  # 5 minutos después del clima

# RSS feeds de medios argentinos
RSS_FEEDS = [
    {"nombre": "Infobae",   "url": "https://www.infobae.com/feeds/rss/"},
    {"nombre": "La Nación", "url": "https://www.lanacion.com.ar/arc/outboundfeeds/rss/"},
    {"nombre": "Clarín",    "url": "https://www.clarin.com/rss/lo-ultimo/"},
]

NOTICIAS_FINALES = 5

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
        "disable_web_page_preview": True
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
# RSS SCRAPER
# ─────────────────────────────────────────────

def fetch_rss(feed: dict) -> list:
    """Obtiene noticias de un feed RSS."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    try:
        r = requests.get(feed["url"], headers=headers, timeout=15)
        r.raise_for_status()

        root = ET.fromstring(r.content)
        items = root.findall(".//item")

        noticias = []
        for item in items[:10]:  # Máximo 10 por feed
            titulo = item.findtext("title", "").strip()
            link   = item.findtext("link", "").strip()
            desc   = item.findtext("description", "").strip()

            # Limpiar HTML del description
            if desc:
                import re
                desc = re.sub(r"<[^>]+>", "", desc)[:200]

            if titulo:
                noticias.append({
                    "fuente": feed["nombre"],
                    "titulo": titulo,
                    "link":   link,
                    "desc":   desc,
                })

        log.info(f"{feed['nombre']}: {len(noticias)} noticias obtenidas")
        return noticias

    except Exception as e:
        log.error(f"Error con feed {feed['nombre']}: {e}")
        return []

def get_all_news() -> list:
    """Obtiene noticias de todos los feeds."""
    todas = []
    for feed in RSS_FEEDS:
        noticias = fetch_rss(feed)
        todas.extend(noticias)
        time.sleep(1)
    log.info(f"Total noticias obtenidas: {len(todas)}")
    return todas

# ─────────────────────────────────────────────
# IA — Selección y resumen con Claude
# ─────────────────────────────────────────────

def select_and_summarize(noticias: list) -> str:
    """Usa Claude para seleccionar y resumir las 5 noticias más importantes."""
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # Preparar lista de noticias para Claude
    noticias_texto = ""
    for i, n in enumerate(noticias[:30], 1):  # Le mandamos hasta 30 para que elija
        noticias_texto += f"{i}. [{n['fuente']}] {n['titulo']}\n"
        if n['desc']:
            noticias_texto += f"   {n['desc']}\n"

    prompt = (
        f"Tenés estas noticias de Argentina de hoy:\n\n{noticias_texto}\n\n"
        f"Seleccioná las {NOTICIAS_FINALES} más importantes e interesantes para un argentino promedio. "
        f"Priorizá noticias de impacto nacional, política, economía o temas relevantes. "
        f"Evitá el sensacionalismo y noticias de farándula.\n\n"
        f"Para cada noticia seleccionada escribí:\n"
        f"- El número (1 al 5)\n"
        f"- El título original\n"
        f"- Un resumen de 1 oración clara y directa explicando qué pasó\n\n"
        f"Formato exacto:\n"
        f"1. TÍTULO\nResumen en una oración.\n\n"
        f"No uses markdown, asteriscos ni símbolos especiales."
    )

    try:
        message = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=600,
            messages=[{"role": "user", "content": prompt}]
        )
        return message.content[0].text.strip()
    except Exception as e:
        log.error(f"Error con Claude API: {e}")
        # Fallback: mandar las primeras 5 sin resumir
        fallback = ""
        for i, n in enumerate(noticias[:5], 1):
            fallback += f"{i}. {n['titulo']} ({n['fuente']})\n\n"
        return fallback

# ─────────────────────────────────────────────
# ENVIAR NOTICIAS
# ─────────────────────────────────────────────

def send_daily_news():
    """Función principal: obtiene, procesa y envía las noticias."""
    log.info("Preparando noticias del día...")

    noticias = get_all_news()
    if not noticias:
        send_telegram("❌ No se pudieron obtener noticias hoy.")
        return

    resumen = select_and_summarize(noticias)

    hoy = datetime.now(pytz.timezone(TIMEZONE)).strftime("%A %d de %B")

    mensaje = (
        f"📰 <b>Top 5 noticias — {hoy}</b>\n\n"
        f"{resumen}\n\n"
        f"<i>Fuentes: Infobae, La Nación, Clarín</i>"
    )

    send_telegram(mensaje)
    log.info("Noticias enviadas ✓")

# ─────────────────────────────────────────────
# SCHEDULER
# ─────────────────────────────────────────────

def run():
    log.info("Bot de noticias iniciado")
    log.info(f"Enviando noticias todos los días a las {SEND_HOUR:02d}:{SEND_MINUTE:02d} (Buenos Aires)")

    schedule.every().day.at(f"{SEND_HOUR:02d}:{SEND_MINUTE:02d}").do(send_daily_news)

    # Enviar una de prueba al arrancar
    log.info("Enviando noticias de prueba...")
    send_daily_news()

    while True:
        schedule.run_pending()
        time.sleep(30)

if __name__ == "__main__":
    run()
